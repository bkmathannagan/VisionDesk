import logging
import os
import queue
import threading
from datetime import datetime
import cv2
import numpy as np
from PySide6.QtCore import Qt, Signal, Slot, QEvent
from PySide6.QtGui import QPixmap, QKeySequence, QShortcut, QFont
from PySide6.QtWidgets import (
    QMainWindow, QLabel, QVBoxLayout, QWidget, QFrame, QHBoxLayout, QPushButton
)

logger = logging.getLogger("StudentDisplay")

class BroadcastWindow(QMainWindow):
    # Signal to receive new frame bytes safely from a background thread
    frame_signal = Signal(bytes)

    def __init__(self, receiver=None):
        super().__init__()
        self.receiver = receiver
        self.setWindowTitle("Teacher Broadcast")
        
        # Set borderless, full screen and always-on-top
        self.setWindowFlags(
            Qt.Window |
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint
        )
        self.setWindowState(Qt.WindowFullScreen)
        
        # UI Setup
        self.label = QLabel(self)
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setStyleSheet("background-color: #121214;")
        self.label.setMouseTracking(True)
        self.label.installEventFilter(self)
        
        # Placeholder Card layout for initial loading / connecting state
        self.placeholder = QWidget(self.label)
        pl_layout = QVBoxLayout(self.placeholder)
        pl_layout.setAlignment(Qt.AlignCenter)
        pl_layout.setSpacing(10)
        
        lbl_pl_title = QLabel("VisionDesk Classroom Broadcast")
        lbl_pl_title.setFont(QFont("Segoe UI", 18, QFont.Bold))
        lbl_pl_title.setStyleSheet("color: #00adb5;")
        lbl_pl_title.setAlignment(Qt.AlignCenter)
        
        lbl_pl_status = QLabel("Connecting to teacher broadcast stream...\nThe live screen broadcast will appear here shortly.")
        lbl_pl_status.setFont(QFont("Segoe UI", 11))
        lbl_pl_status.setStyleSheet("color: #a0a0b0;")
        lbl_pl_status.setAlignment(Qt.AlignCenter)
        
        pl_layout.addWidget(lbl_pl_title)
        pl_layout.addWidget(lbl_pl_status)
        self.placeholder.setLayout(pl_layout)
        self.placeholder.setStyleSheet("""
            QWidget {
                background-color: #1a1a22;
                border: 1px solid #2d2d3c;
                border-radius: 12px;
                padding: 30px;
            }
        """)
        self.has_received_frame = False
        
        # Layout
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.label)
        
        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)
        
        # Recording attributes
        self.is_recording = False
        self.video_writer = None
        self.record_filepath = None
        self.record_fps = 10
        self.record_queue = queue.Queue()
        self.record_thread = None
        
        # Overlay UI
        self.init_overlay()
        
        # Connect signal
        self.frame_signal.connect(self.display_frame)
        
        # Disable common close shortcuts (Alt+F4, Ctrl+W) by registering them as shortcuts that do nothing
        self.disable_close_shortcuts()
        
        # Shortcut to toggle recording (F10)
        self.shortcut_record = QShortcut(QKeySequence("F10"), self)
        self.shortcut_record.activated.connect(self.toggle_recording)
        
        # Shortcut to toggle chat (F11)
        self.shortcut_chat = QShortcut(QKeySequence("F11"), self)
        self.shortcut_chat.activated.connect(self.trigger_chat_from_window)

    def init_overlay(self):
        self.overlay = QFrame(self)
        self.overlay.setObjectName("overlay")
        self.overlay.setStyleSheet("""
            QFrame#overlay {
                background-color: rgba(20, 20, 24, 200);
                border: 1px solid rgba(0, 173, 181, 150);
                border-top: none;
                border-radius: 0 0 8px 8px;
                padding: 6px 12px;
            }
            QLabel {
                color: #ffffff;
                font-weight: bold;
                font-family: 'Segoe UI', sans-serif;
            }
            QPushButton {
                background-color: #2c2c35;
                color: #ffffff;
                border: 1px solid #3e3e4a;
                border-radius: 4px;
                padding: 4px 10px;
                font-weight: bold;
                font-family: 'Segoe UI', sans-serif;
            }
            QPushButton:hover {
                background-color: #383845;
            }
        """)
        
        overlay_layout = QHBoxLayout(self.overlay)
        overlay_layout.setContentsMargins(10, 4, 10, 4)
        overlay_layout.setSpacing(15)
        
        self.lbl_rec_status = QLabel("Press F10 to Record")
        self.lbl_rec_status.setFont(QFont("Segoe UI", 9))
        self.btn_rec_control = QPushButton("Record")
        self.btn_rec_control.clicked.connect(self.toggle_recording)
        
        overlay_layout.addWidget(self.lbl_rec_status)
        overlay_layout.addWidget(self.btn_rec_control)
        
        self.overlay.setLayout(overlay_layout)
        self.overlay.adjustSize()
        self.overlay.hide()

    def show_overlay(self):
        self.overlay.adjustSize()
        x = (self.width() - self.overlay.width()) // 2
        self.overlay.move(x, 0)
        self.overlay.show()
        self.overlay.raise_()

    def hide_overlay(self):
        self.overlay.hide()

    def eventFilter(self, obj, event) -> bool:
        if obj == self.label and event.type() == QEvent.MouseMove:
            y = event.position().y() if hasattr(event, 'position') else event.y()
            if y < 40:
                self.show_overlay()
            elif y > 80:
                self.hide_overlay()
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):
        if hasattr(self, 'overlay') and self.overlay and self.overlay.isVisible():
            x = (self.width() - self.overlay.width()) // 2
            self.overlay.move(x, 0)
        if hasattr(self, 'placeholder') and self.placeholder and not self.has_received_frame:
            self.placeholder.adjustSize()
            px = (self.width() - self.placeholder.width()) // 2
            py = (self.height() - self.placeholder.height()) // 2
            self.placeholder.move(max(0, px), max(0, py))
        super().resizeEvent(event)
        
    def disable_close_shortcuts(self):
        # Override standard keys to prevent student bypass
        self.shortcut_close = QShortcut(QKeySequence("Alt+F4"), self)
        self.shortcut_close.activated.connect(self.prevent_close)
        
        self.shortcut_ctrl_w = QShortcut(QKeySequence("Ctrl+W"), self)
        self.shortcut_ctrl_w.activated.connect(self.prevent_close)
        
    def prevent_close(self):
        logger.info("Prevented student from closing the broadcast window.")

    def closeEvent(self, event):
        # Prevent manual closing from other UI means
        event.ignore()

    def update_frame(self, jpeg_bytes: bytes):
        """Thread-safe method called from network thread to queue a frame for drawing."""
        self.frame_signal.emit(jpeg_bytes)

    @Slot(bytes)
    def display_frame(self, jpeg_bytes: bytes):
        """Executes in main GUI thread: decodes JPEG and updates the label pixmap."""
        try:
            # Queue frame bytes if recording
            if self.is_recording:
                self.record_queue.put(jpeg_bytes)

            pixmap = QPixmap()
            if pixmap.loadFromData(jpeg_bytes, "JPG"):
                if not self.has_received_frame:
                    self.has_received_frame = True
                    if hasattr(self, 'placeholder') and self.placeholder:
                        self.placeholder.hide()
                    self.label.setStyleSheet("background-color: black;")
                # Scale pixmap to fit the label, keeping aspect ratio
                scaled_pixmap = pixmap.scaled(
                    self.label.size(),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation
                )
                self.label.setPixmap(scaled_pixmap)
            else:
                logger.error("Failed to load QPixmap from JPEG bytes")
        except Exception as e:
            logger.error(f"Error displaying broadcast frame: {e}")
            
    def toggle_recording(self):
        if not self.is_recording:
            # We need an active frame first
            if not self.label.pixmap() or self.label.pixmap().isNull():
                logger.warning("No active frame received yet. Cannot record.")
                return
                
            # Output path
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_dir = os.path.expanduser("~/Videos/VisionDesk_Lessons")
            os.makedirs(output_dir, exist_ok=True)
            self.record_filepath = os.path.join(output_dir, f"lesson_{timestamp}.mp4")
            
            try:
                # Use incoming frame resolution
                width = self.label.pixmap().width()
                height = self.label.pixmap().height()
                
                # Setup video writer
                fourcc = cv2.VideoWriter_fourcc(*'mp4v')
                self.video_writer = cv2.VideoWriter(self.record_filepath, fourcc, self.record_fps, (width, height))
                
                # Clear queue
                while not self.record_queue.empty():
                    try:
                        self.record_queue.get_nowait()
                    except queue.Empty:
                        break
                        
                self.is_recording = True
                self.record_thread = threading.Thread(target=self._record_worker, daemon=True)
                self.record_thread.start()
                
                self.lbl_rec_status.setText("[REC] Recording...")
                self.lbl_rec_status.setStyleSheet("color: #e94560; font-weight: bold;")
                self.btn_rec_control.setText("Stop")
                
                logger.info(f"Lesson recording started: {self.record_filepath}")
            except Exception as e:
                logger.error(f"Failed to start lesson recording: {e}")
                self.is_recording = False
                self.video_writer = None
        else:
            self.stop_recording()

    def stop_recording(self):
        if not self.is_recording:
            return
            
        self.is_recording = False
        # Add exit sentinel to queue
        self.record_queue.put(None)
        
        if self.record_thread:
            self.record_thread.join(timeout=1.0)
            self.record_thread = None
            
        if self.video_writer:
            try:
                self.video_writer.release()
            except Exception:
                pass
            self.video_writer = None
            
        self.lbl_rec_status.setText("Press F10 to Record")
        self.lbl_rec_status.setStyleSheet("color: #ffffff;")
        self.btn_rec_control.setText("Record")
        
        logger.info(f"Lesson recording saved: {self.record_filepath}")

    def _record_worker(self):
        while self.is_recording or not self.record_queue.empty():
            try:
                item = self.record_queue.get(timeout=0.1)
                if item is None: # Exit sentinel
                    break
            except queue.Empty:
                continue
                
            try:
                frame = cv2.imdecode(np.frombuffer(item, np.uint8), cv2.IMREAD_COLOR)
                if frame is not None and self.video_writer:
                    writer_w = self.label.pixmap().width()
                    writer_h = self.label.pixmap().height()
                    if frame.shape[1] != writer_w or frame.shape[0] != writer_h:
                        frame = cv2.resize(frame, (writer_w, writer_h))
                    self.video_writer.write(frame)
            except Exception as e:
                logger.error(f"Error in record worker writing frame: {e}")
            finally:
                self.record_queue.task_done()

    def force_close(self):
        """Allows internal code to close the window (bypassing closeEvent block)."""
        self.stop_recording()
        self.closeEvent = lambda event: event.accept()
        self.close()

    def trigger_chat_from_window(self):
        """Triggers the modeless chat window to open from receiver thread-safe context."""
        if self.receiver:
            self.receiver.receive_chat_message("")


class LockScreenWindow(QMainWindow):
    """Full-screen blackout window displayed when teacher locks student screen."""
    def __init__(self, message: str = "Attention! Screen locked by teacher.", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Screen Locked — VisionDesk")
        self.setWindowFlags(
            Qt.Window | 
            Qt.FramelessWindowHint | 
            Qt.WindowStaysOnTopHint
        )
        self.setWindowState(Qt.WindowFullScreen)
        self.setStyleSheet("background-color: #0d0d11;")
        
        # Central Layout
        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setAlignment(Qt.AlignCenter)
        
        # Container Card
        card = QFrame()
        card.setFixedWidth(540)
        card.setStyleSheet("""
            QFrame {
                background-color: #16161f;
                border: 2px solid #00adb5;
                border-radius: 20px;
                padding: 40px;
            }
        """)
        card_layout = QVBoxLayout(card)
        card_layout.setAlignment(Qt.AlignCenter)
        card_layout.setSpacing(15)
        
        lbl_icon = QLabel("🔒")
        lbl_icon.setFont(QFont("Segoe UI", 64))
        lbl_icon.setAlignment(Qt.AlignCenter)
        
        lbl_title = QLabel("Screen Locked by Teacher")
        lbl_title.setFont(QFont("Segoe UI", 22, QFont.Bold))
        lbl_title.setStyleSheet("color: #e94560;")
        lbl_title.setAlignment(Qt.AlignCenter)
        
        self.lbl_msg = QLabel(message or "Please pay attention to the classroom session.")
        self.lbl_msg.setFont(QFont("Segoe UI", 13))
        self.lbl_msg.setStyleSheet("color: #e2e2e8;")
        self.lbl_msg.setWordWrap(True)
        self.lbl_msg.setAlignment(Qt.AlignCenter)
        
        lbl_sub = QLabel("Keyboard and mouse input are temporarily disabled.")
        lbl_sub.setFont(QFont("Segoe UI", 10, QFont.Bold))
        lbl_sub.setStyleSheet("color: #00adb5;")
        lbl_sub.setAlignment(Qt.AlignCenter)
        
        card_layout.addWidget(lbl_icon)
        card_layout.addWidget(lbl_title)
        card_layout.addWidget(self.lbl_msg)
        card_layout.addWidget(lbl_sub)
        
        layout.addWidget(card)
        central.setLayout(layout)
        self.setCentralWidget(central)
        
        # Block shortcuts
        self.disable_close_shortcuts()

    def update_message(self, message: str):
        if hasattr(self, 'lbl_msg') and message:
            self.lbl_msg.setText(message)
        
    def disable_close_shortcuts(self):
        self.shortcut_close = QShortcut(QKeySequence("Alt+F4"), self)
        self.shortcut_close.activated.connect(lambda: None)
        self.shortcut_ctrl_w = QShortcut(QKeySequence("Ctrl+W"), self)
        self.shortcut_ctrl_w.activated.connect(lambda: None)
        self.shortcut_esc = QShortcut(QKeySequence("Escape"), self)
        self.shortcut_esc.activated.connect(lambda: None)

    def closeEvent(self, event):
        event.ignore()

    def force_close(self):
        self.closeEvent = lambda event: event.accept()
        self.close()

