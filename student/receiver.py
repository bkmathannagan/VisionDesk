import logging
import os
from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtGui import QFont
from student.display import BroadcastWindow
from student.quiz import QuizDialog

logger = logging.getLogger("StudentReceiver")

class BroadcastReceiver(QObject):
    # Signals to run UI actions on the Qt Main Thread
    sig_start_broadcast = Signal()
    sig_stop_broadcast = Signal()
    sig_frame_received = Signal(bytes)
    
    # Quiz Signals
    sig_start_quiz = Signal(int, str, list)
    sig_end_quiz = Signal()
    sig_quiz_answered = Signal(int, int) # quiz_id, selected_index

    # Chat Signals
    sig_chat_incoming = Signal(str)
    sig_chat_sent = Signal(str)

    # File Received Signal
    sig_file_received = Signal(str, str) # filename, saved_path

    # Lock Screen Signals
    sig_lock_screen = Signal(str) # message
    sig_unlock_screen = Signal()

    # Audio Signal
    sig_audio_chunk = Signal(bytes)

    def __init__(self):
        super().__init__()
        self.window = None
        self.quiz_dialog = None
        self.chat_dialog = None
        self.dashboard = None
        self.lock_window = None
        self.audio_sink = None
        self.audio_io = None
        
        # Connect internal signals to thread-safe slots
        self.sig_start_broadcast.connect(self._on_start)
        self.sig_stop_broadcast.connect(self._on_stop)
        self.sig_frame_received.connect(self._on_frame)
        self.sig_start_quiz.connect(self._on_start_quiz)
        self.sig_end_quiz.connect(self._on_end_quiz)
        self.sig_chat_incoming.connect(self._on_chat_incoming)
        self.sig_file_received.connect(self._on_file_received)
        self.sig_lock_screen.connect(self._on_lock_screen)
        self.sig_unlock_screen.connect(self._on_unlock_screen)
        self.sig_audio_chunk.connect(self._on_audio_chunk)

    @Slot(bytes)
    def _on_audio_chunk(self, pcm_data: bytes):
        try:
            from PySide6.QtMultimedia import QMediaDevices, QAudioFormat, QAudioSink
            if not self.audio_sink:
                fmt = QAudioFormat()
                fmt.setSampleRate(16000)
                fmt.setChannelCount(1)
                fmt.setSampleFormat(QAudioFormat.Int16)
                
                device = QMediaDevices.defaultAudioOutput()
                self.audio_sink = QAudioSink(device, fmt)
                self.audio_io = self.audio_sink.start()
                
            if self.audio_io:
                self.audio_io.write(pcm_data)
        except Exception as e:
            logger.debug(f"Audio playback error: {e}")

    def show_file_received_notification(self, filename: str, saved_path: str):
        self.sig_file_received.emit(filename, saved_path)

    @Slot(str, str)
    def _on_file_received(self, filename: str, saved_path: str):
        from PySide6.QtWidgets import QMessageBox
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        
        reply = QMessageBox.information(
            None,
            "File Received from Teacher",
            f"The teacher has sent you a file:\n\n{filename}\n\nSaved to: {saved_path}\n\nWould you like to open the folder containing this file?",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(saved_path)))

    def show_web_violation_banner(self, title: str, domain: str):
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.warning(
            None,
            "Web Access Blocked — VisionDesk",
            f"Access to '{title}' is restricted by your teacher during class.\n\nRule Matched: {domain}\n\nThe browser window has been closed."
        )

        # Setup System Tray Icon if not in test mode
        if not os.environ.get("VISIONDESK_TEST"):
            self.init_tray_icon()

    @Slot(int, int, int, result=bytes)
    def grab_screen_slot(self, width, height, quality) -> bytes:
        """Captures the primary monitor screen using ScreenCapturer."""
        try:
            if not hasattr(self, '_capturer') or not self._capturer:
                from student.capture import ScreenCapturer
                self._capturer = ScreenCapturer()
            size = (width, height) if width > 0 and height > 0 else None
            return self._capturer.capture_frame(monitor_index=1, size=size, quality=quality)
        except Exception as e:
            logger.error(f"Error in native grab_screen_slot: {e}")
            return b''

    def set_client(self, client):
        """Sets the student client reference and updates the tray icon and dashboard details."""
        self.client = client
        if self.dashboard:
            self.dashboard.set_client(client)
        self.update_tray_icon()

    def update_tray_icon(self):
        """Dynamically updates the tray icon context menu and tooltip with student information."""
        if not hasattr(self, 'tray') or not self.tray:
            return
            
        from PySide6.QtWidgets import QMenu, QApplication
        from PySide6.QtGui import QFont
        
        menu = QMenu()
        
        # Open Console Action (Dashboard)
        act_open = menu.addAction("Open VisionDesk Client")
        act_open.setFont(QFont("Segoe UI", 9, QFont.Bold))
        act_open.triggered.connect(self._on_open_dashboard)
        
        menu.addSeparator()
        
        if hasattr(self, 'client') and self.client:
            student_name = self.client.student_name
            ip = self.client.ip
            is_connected = self.client.writer and not self.client.writer.is_closing()
            status_text = "Connected" if is_connected else "Connecting..."
            
            tooltip = f"VisionDesk Student Agent\nName: {student_name}\nIP: {ip}\nStatus: {status_text}"
            self.tray.setToolTip(tooltip)
            
            act_name = menu.addAction(f"Name: {student_name}")
            act_name.setEnabled(False)
            
            act_ip = menu.addAction(f"IP Address: {ip}")
            act_ip.setEnabled(False)
            
            act_status = menu.addAction(f"Status: {status_text}")
            act_status.setEnabled(False)
            
            menu.addSeparator()
            
            act_chat = menu.addAction("Open Classroom Chat")
            act_chat.triggered.connect(self._on_open_chat_manually)
        else:
            self.tray.setToolTip("VisionDesk Student Agent")
            
            act_loading = menu.addAction("Initializing...")
            act_loading.setEnabled(False)
            
        menu.addSeparator()
        
        act_exit = menu.addAction("Exit")
        act_exit.triggered.connect(QApplication.quit)
        
        self.tray.setContextMenu(menu)

        if self.dashboard:
            self.dashboard.update_status_info()

    def init_tray_icon(self):
        """Configures the system tray icon for student manual chat access and opens Dashboard."""
        from PySide6.QtWidgets import QSystemTrayIcon
        from PySide6.QtGui import QIcon
        from common.config import get_resource_path
        from student.dashboard import StudentDashboard
        
        # Initialize the Student Dashboard window
        if not self.dashboard:
            self.dashboard = StudentDashboard(self)
            if hasattr(self, 'client') and self.client:
                self.dashboard.set_client(self.client)
        
        try:
            self.tray = QSystemTrayIcon(self)
            logo_path = get_resource_path("assets/logo.png")
            if os.path.exists(logo_path):
                self.tray.setIcon(QIcon(logo_path))
            else:
                self.tray.setIcon(QIcon())
                
            self.update_tray_icon()
            
            self.tray.activated.connect(self._on_tray_activated)
            self.tray.show()
        except Exception as e:
            logger.warning(f"Failed to initialize system tray icon: {e}")
            
        # Auto-display the Dashboard panel when student app launches
        self._on_open_dashboard()

    def _on_open_chat_manually(self):
        self.sig_chat_incoming.emit("")

    def show_dashboard(self):
        self._on_open_dashboard()

    def _on_open_dashboard(self):
        if not self.dashboard:
            from student.dashboard import StudentDashboard
            self.dashboard = StudentDashboard(self)
            if hasattr(self, 'client') and self.client:
                self.dashboard.set_client(self.client)
                
        self.dashboard.show()
        self.dashboard.showNormal()
        self.dashboard.raise_()
        self.dashboard.activateWindow()

    def _on_tray_activated(self, reason):
        from PySide6.QtWidgets import QSystemTrayIcon
        if reason in (QSystemTrayIcon.DoubleClick, QSystemTrayIcon.Trigger):
            self._on_open_dashboard()

    @Slot()
    def _on_start(self):
        """Creates and shows the borderless full-screen broadcast window."""
        if not self.window:
            logger.info("Starting broadcast: showing full screen viewer.")
            self.window = BroadcastWindow(self)
            self.window.show()
        else:
            logger.debug("Broadcast window already active.")

    @Slot()
    def _on_stop(self):
        """Closes and cleans up the broadcast window."""
        if self.window:
            logger.info("Stopping broadcast: closing full screen viewer.")
            self.window.force_close()
            self.window = None
        else:
            logger.debug("No broadcast window to stop.")

    @Slot(bytes)
    def _on_frame(self, jpeg_bytes: bytes):
        """Passes received frame data to the window."""
        if self.window:
            self.window.update_frame(jpeg_bytes)

    @Slot(int, str, list)
    def _on_start_quiz(self, quiz_id: int, question: str, options: list):
        """Launches the quiz popup dialog."""
        self._on_end_quiz() # Close any existing dialog first
        
        logger.info(f"Opening quiz dialog for quiz_id: {quiz_id}")
        self.quiz_dialog = QuizDialog(question, options)
        
        # Blocks until student submits or end_quiz kills it
        result = self.quiz_dialog.exec_()
        
        if result == QuizDialog.Accepted and self.quiz_dialog:
            selected_idx = self.quiz_dialog.selected_index
            logger.info(f"Quiz answered: Selected Index {selected_idx}")
            self.sig_quiz_answered.emit(quiz_id, selected_idx)
            
        self.quiz_dialog = None

    @Slot()
    def _on_end_quiz(self):
        """Forces the active quiz dialog to close."""
        if self.quiz_dialog:
            logger.info("Closing active quiz dialog by teacher request.")
            # Bypass reject blocker by temporarily replacing reject function
            self.quiz_dialog.reject = lambda: QDialog.reject(self.quiz_dialog)
            self.quiz_dialog.reject()
            self.quiz_dialog = None

    # Thread-safe methods called from asyncio thread:
    
    def start(self):
        """Trigger broadcast window display from networking thread."""
        self.sig_start_broadcast.emit()

    def stop(self):
        """Trigger broadcast window teardown from networking thread."""
        self.sig_stop_broadcast.emit()

    def receive_frame(self, jpeg_bytes: bytes):
        """Trigger frame update from networking thread."""
        self.sig_frame_received.emit(jpeg_bytes)

    def launch_quiz(self, quiz_id: int, question: str, options: list):
        """Trigger quiz dialog from networking thread."""
        self.sig_start_quiz.emit(quiz_id, question, options)

    def close_quiz(self):
        """Trigger quiz closing from networking thread."""
        self.sig_end_quiz.emit()

    @Slot(str)
    def _on_chat_incoming(self, message: str):
        """Launches the chat dialog and appends incoming message."""
        from student.chat import ChatDialog
        if not self.chat_dialog:
            self.chat_dialog = ChatDialog()
            self.chat_dialog.sig_message_sent.connect(self.sig_chat_sent.emit)
            
        if message:
            self.chat_dialog.add_message("Teacher", message)
            
        self.chat_dialog.show()
        self.chat_dialog.raise_()
        self.chat_dialog.activateWindow()

    def receive_chat_message(self, message: str):
        """Trigger chat incoming from networking thread."""
        self.sig_chat_incoming.emit(message)

    @Slot(str)
    def _on_lock_screen(self, message: str):
        """Displays full-screen blackout lock window."""
        from student.display import LockScreenWindow
        if not self.lock_window:
            self.lock_window = LockScreenWindow(message)
        else:
            self.lock_window.update_message(message)
        self.lock_window.show()
        self.lock_window.showFullScreen()
        self.lock_window.raise_()
        self.lock_window.activateWindow()

    @Slot()
    def _on_unlock_screen(self):
        """Closes the full-screen blackout lock window."""
        if self.lock_window:
            self.lock_window.force_close()
            self.lock_window = None

    def lock_screen(self, message: str = ""):
        self.sig_lock_screen.emit(message)

    def unlock_screen(self):
        self.sig_unlock_screen.emit()




