import asyncio
import logging
import sys
import threading
from PySide6.QtWidgets import QApplication
from common.logger import setup_logging
from common.config import load_teacher_config
from common.models import DBManager
from teacher.network import TeacherServer
from teacher.discovery import DiscoveryServer
from teacher.monitor import MonitorCoordinator
from teacher.broadcast import BroadcastManager
from teacher.dashboard import LoginDialog, TeacherDashboard, NetworkManager

def run_asyncio_loop(loop: asyncio.AbstractEventLoop):
    """Worker function to run the asyncio event loop in a background thread."""
    asyncio.set_event_loop(loop)
    loop.run_forever()

def main():
    # Setup Logger
    logger = setup_logging("teacher_console")
    logger.info("Initializing VisionDesk Teacher Console...")

    # Load Config & DB
    config = load_teacher_config()
    db_manager = DBManager()
    db_manager.log_event("Teacher Console Started")

    # Start PySide6 Application
    app = QApplication(sys.argv)
    
    # 1. Authenticate with Login Screen
    login = LoginDialog(correct_password=config.get("password", "admin"))
    if not login.exec_() or not login.authenticated:
        logger.info("Authentication cancelled or failed. Exiting.")
        db_manager.log_event("Login Attempt Cancelled")
        sys.exit(0)
        
    db_manager.log_event("Teacher Logged In")

    # 2. Create asyncio loop and start background network thread
    loop = asyncio.new_event_loop()
    network_thread = threading.Thread(target=run_asyncio_loop, args=(loop,), daemon=True)
    network_thread.start()

    # 3. Create Network Bridge and Server Instances
    net_bridge = NetworkManager()
    
    # Setup server callbacks to redirect events into thread-safe Qt Signals
    def on_connected(mac, info):
        loop.call_soon_threadsafe(net_bridge.student_connected.emit, mac, info)
        
    def on_disconnected(mac):
        loop.call_soon_threadsafe(net_bridge.student_disconnected.emit, mac)
        
    def on_frame(mac, data):
        loop.call_soon_threadsafe(net_bridge.frame_received.emit, mac, data)
        
    def on_discovered(mac, info):
        loop.call_soon_threadsafe(net_bridge.student_discovered.emit, mac, info)
        
    def on_quiz_response(mac, qid, s_idx, correct):
        loop.call_soon_threadsafe(net_bridge.quiz_response.emit, mac, qid, s_idx, correct)
        
    def on_chat(mac, sender, msg):
        loop.call_soon_threadsafe(net_bridge.chat_message.emit, mac, sender, msg)

    def on_file_submitted(info):
        loop.call_soon_threadsafe(net_bridge.file_submitted.emit, info)

    def on_processes(mac, procs):
        loop.call_soon_threadsafe(net_bridge.process_list_received.emit, mac, procs)

    server = TeacherServer(
        db_manager=db_manager,
        student_connected_callback=on_connected,
        student_disconnected_callback=on_disconnected,
        frame_received_callback=on_frame,
        quiz_response_callback=on_quiz_response,
        chat_message_callback=on_chat,
        file_submitted_callback=on_file_submitted,
        process_list_callback=on_processes
    )
    
    discovery = DiscoveryServer(
        db_manager=db_manager,
        student_discovered_callback=on_discovered,
        teacher_server=server
    )

    broadcast_mgr = BroadcastManager(server=server)
    coordinator = MonitorCoordinator(server=server)

    # Start servers in the background asyncio event loop
    asyncio.run_coroutine_threadsafe(server.start(), loop)
    asyncio.run_coroutine_threadsafe(discovery.start(), loop)

    # 4. Show main Dashboard
    dashboard = TeacherDashboard(
        loop=loop,
        db_manager=db_manager,
        network_manager=net_bridge,
        server=server,
        discovery=discovery,
        broadcast_mgr=broadcast_mgr,
        coordinator=coordinator
    )
    dashboard.show()

    # Run PySide6 event loop (blocks until dashboard is closed)
    exit_code = app.exec()
    
    # 5. Shutdown and clean up background loop
    logger.info("Shutting down background network loop...")
    loop.call_soon_threadsafe(loop.stop())
    network_thread.join(timeout=2.0)
    
    db_manager.log_event("Teacher Console Closed")
    logger.info("Teacher Console exited cleanly.")
    sys.exit(exit_code)

if __name__ == '__main__':
    main()
