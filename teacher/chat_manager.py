import logging
import asyncio
from datetime import datetime
from typing import Dict, List, Any, Optional
from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtGui import QFont, QColor
from PySide6.QtWidgets import (
    QDialog, QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QListWidget, QListWidgetItem, QTextEdit, QLineEdit, QSplitter,
    QGroupBox, QMessageBox
)
from common.models import DBManager
from teacher.network import TeacherServer

logger = logging.getLogger("TeacherChatManager")

class ChatManagerDialog(QDialog):
    def __init__(self, db_manager: DBManager, server: TeacherServer, loop: asyncio.AbstractEventLoop, network_bridge, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.server = server
        self.loop = loop
        self.network_bridge = network_bridge
        
        self.active_mac: Optional[str] = None
        self.student_items: Dict[str, QListWidgetItem] = {}
        
        self.setWindowTitle("Classroom Chat Manager")
        self.resize(750, 500)
        self.setStyleSheet("""
            QDialog {
                background-color: #121214;
                color: #e2e2e4;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
            QGroupBox {
                color: #00adb5;
                font-weight: bold;
                border: 1px solid #2d2d37;
                border-radius: 8px;
                margin-top: 15px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 0 5px;
                left: 10px;
            }
            QListWidget {
                background-color: #1a1a1e;
                border: 1px solid #2d2d37;
                border-radius: 6px;
                padding: 5px;
                color: #ffffff;
            }
            QListWidget::item {
                background-color: transparent;
                padding: 8px 10px;
                border-radius: 4px;
                color: #ffffff;
            }
            QListWidget::item:hover {
                background-color: #2c2c35;
            }
            QListWidget::item:selected {
                background-color: #00adb5;
                color: #ffffff;
                font-weight: bold;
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
            QPushButton:disabled {
                background-color: #2c2c35;
                color: #80808a;
                border: 1px solid #3e3e4a;
            }
        """)
        
        self.init_ui()
        
        # Connect to network bridge chat signal
        self.network_bridge.chat_message.connect(self.on_chat_message_received)
        
        # Load active students
        self.refresh_student_list()

    def init_ui(self):
        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(15, 15, 15, 15)
        
        splitter = QSplitter(Qt.Horizontal)
        
        # Left Panel: Student Directory
        left_group = QGroupBox("Active Students")
        left_layout = QVBoxLayout()
        self.list_students = QListWidget()
        self.list_students.itemClicked.connect(self.select_student)
        left_layout.addWidget(self.list_students)
        left_group.setLayout(left_layout)
        splitter.addWidget(left_group)
        
        # Right Panel: Chat Room
        right_group = QGroupBox("Conversation")
        right_layout = QVBoxLayout()
        
        self.lbl_chat_title = QLabel("Select a student from the directory to start chatting.")
        self.lbl_chat_title.setFont(QFont("Segoe UI", 10, QFont.Bold))
        self.lbl_chat_title.setStyleSheet("color: #80808a;")
        right_layout.addWidget(self.lbl_chat_title)
        
        self.txt_history = QTextEdit()
        self.txt_history.setReadOnly(True)
        right_layout.addWidget(self.txt_history)
        
        # Input bar
        input_layout = QHBoxLayout()
        self.txt_input = QLineEdit()
        self.txt_input.setPlaceholderText("Type a reply...")
        self.txt_input.setEnabled(False)
        self.txt_input.returnPressed.connect(self.send_reply)
        input_layout.addWidget(self.txt_input)
        
        self.btn_send = QPushButton("Send")
        self.btn_send.setEnabled(False)
        self.btn_send.setObjectName("btn-start-broadcast") # Cyan accent
        self.btn_send.clicked.connect(self.send_reply)
        input_layout.addWidget(self.btn_send)
        
        right_layout.addLayout(input_layout)
        right_group.setLayout(right_layout)
        splitter.addWidget(right_group)
        
        splitter.setSizes([220, 500])
        main_layout.addWidget(splitter)
        self.setLayout(main_layout)

    def refresh_student_list(self):
        """Populates left column list with connected students."""
        self.list_students.clear()
        self.student_items.clear()
        
        sessions = list(self.server.sessions.values())
        for s in sessions:
            item = QListWidgetItem(f"{s.student_name} ({s.computer_name})")
            # Store MAC Address in item role
            item.setData(Qt.UserRole, s.mac_address)
            
            # Icon or status indicator
            item.setForeground(QColor("#ffffff"))
            self.list_students.addItem(item)
            self.student_items[s.mac_address] = item
            
            # If this is the active selected student, keep selection
            if self.active_mac == s.mac_address:
                self.list_students.setCurrentItem(item)

    def select_student(self, item):
        mac = item.data(Qt.UserRole)
        self.active_mac = mac
        
        # Reset any unread notification styling
        item.setFont(QFont("Segoe UI", 9))
        item.setForeground(QColor("#ffffff"))
        
        # Enable controls
        self.txt_input.setEnabled(True)
        self.btn_send.setEnabled(True)
        self.txt_input.setFocus()
        
        # Set title
        self.lbl_chat_title.setText(f"Chatting with: {item.text()}")
        self.lbl_chat_title.setStyleSheet("color: #00adb5;")
        
        # Load chat history from SQLite
        self.load_chat_history(mac)

    def load_chat_history(self, mac: str):
        self.txt_history.clear()
        history = self.db_manager.get_chat_history(mac)
        
        for msg in history:
            sender = msg["Sender"]
            text = msg["Message"]
            dt_str = msg["Timestamp"]
            
            try:
                # Parse timestamp for clean display
                dt = datetime.fromisoformat(dt_str)
                time_str = dt.strftime("%H:%M")
            except Exception:
                time_str = dt_str[:16]
                
            color = "#00adb5" if sender == "Teacher" else "#28a745"
            display_name = "Me" if sender == "Teacher" else "Student"
            
            html = f"""
            <p style="margin: 4px 0; line-height: 1.2;">
                <span style="color: #606065; font-size: 8pt;">[{time_str}]</span>
                <span style="color: {color}; font-weight: bold;"> {display_name}:</span>
                <span style="color: #ffffff;">{text}</span>
            </p>
            """
            self.txt_history.append(html)
            
        # Scroll to bottom
        sb = self.txt_history.verticalScrollBar()
        sb.setValue(sb.maximum())

    def send_reply(self):
        if not self.active_mac:
            return
            
        text = self.txt_input.text().strip()
        if not text:
            return
            
        mac = self.active_mac
        
        # Send packet asynchronously via TCP server loop
        asyncio.run_coroutine_threadsafe(
            self.server.send_chat_message(mac, text),
            self.loop
        )
        
        # Refresh current active chat history
        self.load_chat_history(mac)
        
        # Clear input field
        self.txt_input.clear()
        self.txt_input.setFocus()

    @Slot(str, str, str)
    def on_chat_message_received(self, mac: str, sender: str, message: str):
        """Triggered via Qt Signal when student responds. Appends message or highlights directory."""
        # 1. If chat dialog is closed or student is not selected, highlight student list item
        if mac not in self.student_items:
            # Re-read directories in case list shifted
            self.refresh_student_list()
            
        item = self.student_items.get(mac)
        if item:
            if mac == self.active_mac:
                # Active conversation: append message directly
                self.load_chat_history(mac)
            else:
                # Modifies item to represent unread notification badge
                font = item.font()
                font.setBold(True)
                item.setFont(font)
                item.setForeground(QColor("#ff5a79")) # Pink notification highlight
                
                # Try to raise the Chat Manager Dialog to grab teacher attention
                self.raise_()
                self.activateWindow()
