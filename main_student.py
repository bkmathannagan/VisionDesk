import asyncio
import logging
import sys
import threading
from PySide6.QtWidgets import QApplication
from common.logger import setup_logging
from student.agent import StudentAgent

def run_asyncio_loop(loop: asyncio.AbstractEventLoop):
    """Worker function to run the asyncio event loop in a background thread."""
    asyncio.set_event_loop(loop)
    loop.run_forever()

def main():
    # Setup Logger
    logger = setup_logging("student_agent")
    logger.info("Initializing VisionDesk Student Agent...")

    # Start PySide6 Application
    # Using QApplication is necessary because the agent needs to show the full screen QMainWindow
    # when the teacher starts a broadcast.
    app = QApplication(sys.argv)
    
    # Enable quitOnLastWindowClosed = False so that when a broadcast window closes,
    # the QApplication background loop continues running!
    app.setQuitOnLastWindowClosed(False)

    # Create asyncio loop and start background network thread
    loop = asyncio.new_event_loop()
    network_thread = threading.Thread(target=run_asyncio_loop, args=(loop,), daemon=True)
    network_thread.start()

    # Create and start the Student Agent supervisor
    agent = StudentAgent()
    agent.show_dashboard()
    asyncio.run_coroutine_threadsafe(agent.start(), loop)

    # Run PySide6 event loop
    exit_code = app.exec()
    
    # Shutdown and clean up background loop
    logger.info("Shutting down background network loop...")
    asyncio.run_coroutine_threadsafe(agent.stop(), loop)
    loop.call_soon_threadsafe(loop.stop())
    network_thread.join(timeout=2.0)
    
    logger.info("Student Agent exited.")
    sys.exit(exit_code)

if __name__ == '__main__':
    main()
