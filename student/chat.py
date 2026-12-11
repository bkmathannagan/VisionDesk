import logging
from datetime import datetime
from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog, QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QLineEdit, QTextEdit, QFrame
)

logger = logging.getLogger("StudentChat")

class ChatDialog(QDialog):
    sig_message_sent = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Classroom Chat with Teacher")
        self.resize(380, 480)
        self.setWindowFlags(Qt.Window | Qt.WindowCloseButtonHint | Qt.WindowStaysOnTopHint)
        
        # Stylesheet matching global dark theme
        self.setStyleSheet("""
            QDialog {
                background-color: #121214;
                color: #e2e2e4;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
            QTextEdit {
                background-color: #1a1a1e;
                border: 1px solid #2d2d37;
                border-radius: 8px;
                padding: 10px;
                color: #e2e2e4;
            }
            QLineEdit {
                background-color: #1e1e24;
                border: 1px solid #33333d;
                border-radius: 6px;
                padding: 8px;
                color: #ffffff;
            }
            QLineEdit:focus {
                border: 1px solid #00adb5;
            }
            QPushButton {
                background-color: #00adb5;
                color: #ffffff;
                border: 1px solid #00cbd3;
                border-radius: 6px;
                padding: 8px 15px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #00cbd3;
            }
        """)
        
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(10)
        
        # Header Info
        lbl_info = QLabel("VisionDesk Chat Channel")
        lbl_info.setFont(QFont("Segoe UI", 10, QFont.Bold))
        lbl_info.setStyleSheet("color: #00adb5;")
        layout.addWidget(lbl_info)
        
        # Conversation history
        self.txt_history = QTextEdit()
        self.txt_history.setReadOnly(True)
        layout.addWidget(self.txt_history)
        
        # Input row
        row = QHBoxLayout()
        self.txt_input = QLineEdit()
        self.txt_input.setPlaceholderText("Type a message...")
        self.txt_input.returnPressed.connect(self.send_message)
        row.addWidget(self.txt_input)
        
        btn_send = QPushButton("Send")
        btn_send.clicked.connect(self.send_message)
        row.addWidget(btn_send)
        
        layout.addLayout(row)
        self.setLayout(layout)

    def add_message(self, sender: str, text: str):
        """Formats and appends a message inside the chat log."""
        timestamp = datetime.now().strftime("%H:%M")
        
        if sender == "Teacher":
            color = "#00adb5"  # Cyan
            display_name = "Teacher"
        else:
            color = "#28a745"  # Green
            display_name = "Me"
            
        html = f"""
        <p style="margin: 4px 0; line-height: 1.2;">
            <span style="color: {color}; font-weight: bold;">[{timestamp}] {display_name}:</span>
            <span style="color: #ffffff;">{text}</span>
        </p>
        """
        self.txt_history.append(html)
        
        # Ensure scrollbar scrolls to bottom
        sb = self.txt_history.verticalScrollBar()
        sb.setValue(sb.maximum())

    def send_message(self):
        text = self.txt_input.text().strip()
        if not text:
            return
            
        # Add locally
        self.add_message("Me", text)
        
        # Emit signal to notify TCP client
        self.sig_message_sent.emit(text)
        
        # Clear input field
        self.txt_input.clear()

    def closeEvent(self, event):
        # Override closeEvent to just hide the modeless window instead of destroying it
        event.accept()
