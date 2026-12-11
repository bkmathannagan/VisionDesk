import platform
import getpass
import socket
import os
import sys
from PySide6.QtCore import Qt, Slot, QTimer
from PySide6.QtGui import QFont, QIcon, QPixmap, QColor
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QPushButton, QFrame, QSizePolicy, QApplication, QLineEdit,
    QDialog, QMessageBox
)
from common.config import get_resource_path, save_student_config

# Modern Dark Theme for the Student Client Dashboard
STUDENT_STYLE_SHEET = """
QMainWindow, QDialog {
    background-color: #121214;
    color: #e2e2e4;
    font-family: 'Segoe UI', Arial, sans-serif;
}
QLabel {
    color: #e2e2e4;
}
QFrame#card {
    background-color: #1c1c22;
    border: 1px solid #2d2d37;
    border-radius: 12px;
    padding: 15px;
}
QFrame#status-card {
    background-color: #181824;
    border: 1px solid #00adb5;
    border-radius: 12px;
    padding: 15px;
}
QLineEdit {
    background-color: #121216;
    border: 1px solid #2d2d3c;
    border-radius: 6px;
    padding: 6px 10px;
    color: #ffffff;
    font-family: 'Segoe UI', sans-serif;
    font-size: 11px;
}
QLineEdit:focus {
    border: 1px solid #00adb5;
}
QPushButton {
    background-color: #2c2c35;
    color: #ffffff;
    border: 1px solid #3e3e4a;
    border-radius: 8px;
    padding: 10px 20px;
    font-weight: bold;
    font-family: 'Segoe UI', sans-serif;
    font-size: 11px;
}
QPushButton:hover {
    background-color: #383845;
    border: 1px solid #505060;
}
QPushButton:pressed {
    background-color: #22222a;
}
QPushButton#btn-connect-ip {
    background-color: #00adb5;
    border: 1px solid #00cbd3;
    color: #ffffff;
    padding: 6px 12px;
    border-radius: 6px;
}
QPushButton#btn-connect-ip:hover {
    background-color: #00cbd3;
}
QPushButton#btn-auto-ip {
    background-color: #22222c;
    border: 1px solid #333342;
    color: #00adb5;
    padding: 4px 8px;
    border-radius: 5px;
    font-size: 10px;
}
QPushButton#btn-auto-ip:hover {
    background-color: #2c2c38;
    color: #00cbd3;
}
QPushButton#btn-chat {
    background-color: #00adb5;
    border: 1px solid #00cbd3;
    color: #ffffff;
}
QPushButton#btn-chat:hover {
    background-color: #00cbd3;
}
QPushButton#btn-exit {
    background-color: #e94560;
    border: 1px solid #ff5a79;
    color: #ffffff;
}
QPushButton#btn-exit:hover {
    background-color: #ff5a79;
}
"""

class StudentIdentityDialog(QDialog):
    def __init__(self, current_name: str = "", current_class: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Student Registration — VisionDesk")
        self.setFixedSize(380, 250)
        self.setWindowFlags(Qt.Dialog | Qt.CustomizeWindowHint | Qt.WindowTitleHint)
        self.setStyleSheet(STUDENT_STYLE_SHEET)
        
        self.student_name = current_name
        self.student_class = current_class
        
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(25, 20, 25, 20)
        layout.setSpacing(12)
        
        lbl_title = QLabel("Enter Student Identity")
        lbl_title.setFont(QFont("Segoe UI", 14, QFont.Bold))
        lbl_title.setStyleSheet("color: #00adb5;")
        lbl_title.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_title)
        
        lbl_desc = QLabel("Please enter your name and class to display on Teacher Monitor:")
        lbl_desc.setFont(QFont("Segoe UI", 8.5))
        lbl_desc.setStyleSheet("color: #a0a0a5;")
        lbl_desc.setWordWrap(True)
        lbl_desc.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_desc)
        
        self.txt_name = QLineEdit()
        self.txt_name.setPlaceholderText("Student Full Name (e.g. John Doe)")
        self.txt_name.setText(self.student_name)
        layout.addWidget(self.txt_name)
        
        self.txt_class = QLineEdit()
        self.txt_class.setPlaceholderText("Class / Grade (e.g. Class 10-A)")
        self.txt_class.setText(self.student_class)
        layout.addWidget(self.txt_class)
        
        btn_save = QPushButton("Save & Join Classroom")
        btn_save.setObjectName("btn-connect-ip")
        btn_save.clicked.connect(self.save_and_accept)
        layout.addWidget(btn_save)
        
        self.setLayout(layout)

    def save_and_accept(self):
        name = self.txt_name.text().strip()
        s_class = self.txt_class.text().strip()
        if not name:
            QMessageBox.warning(self, "Input Required", "Please enter your Student Name.")
            return
        if not s_class:
            QMessageBox.warning(self, "Input Required", "Please enter your Class / Grade.")
            return
        self.student_name = name
        self.student_class = s_class
        self.accept()


class StudentDashboard(QMainWindow):
    def __init__(self, receiver):
        super().__init__()
        self.receiver = receiver
        self.client = None
        
        self.setWindowTitle("VisionDesk Student Client")
        self.setFixedSize(680, 560)
        self.setStyleSheet(STUDENT_STYLE_SHEET)
        
        # System Tray icon click behavior: hide instead of close
        self.setWindowFlags(Qt.Window | Qt.CustomizeWindowHint | Qt.WindowTitleHint | Qt.WindowMinMaxButtonsHint | Qt.WindowCloseButtonHint)
        
        self.init_ui()
        
        # Start timer to refresh status info
        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self.update_status_info)
        self.refresh_timer.start(2000) # Every 2 seconds

    def set_client(self, client):
        self.client = client
        if self.client:
            if hasattr(self, 'txt_teacher_ip'):
                cfg_ip = self.client.config.get("teacher_ip", "auto")
                self.txt_teacher_ip.setText(cfg_ip)
            if hasattr(self, 'txt_student_name'):
                self.txt_student_name.setText(self.client.student_name or "")
            if hasattr(self, 'txt_student_class'):
                self.txt_student_class.setText(self.client.student_class or "")
                
            self.update_system_info()
            self.update_status_info()
            
            # Prompt for Name and Class if missing
            if not self.client.student_name or not self.client.student_class:
                QTimer.singleShot(300, self.prompt_student_identity)

    def prompt_student_identity(self):
        if not self.client:
            return
        dlg = StudentIdentityDialog(
            current_name=self.client.student_name or "",
            current_class=self.client.student_class or "",
            parent=self
        )
        if dlg.exec() == QDialog.Accepted:
            self.txt_student_name.setText(dlg.student_name)
            self.txt_student_class.setText(dlg.student_class)
            self.save_identity_profile()

    def init_ui(self):
        central = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)
        
        # 1. Header Banner
        header = QHBoxLayout()
        header_text_layout = QVBoxLayout()
        
        title_label = QLabel("VisionDesk Student")
        title_label.setFont(QFont("Segoe UI", 16, QFont.Bold))
        title_label.setStyleSheet("color: #00adb5;")
        header_text_layout.addWidget(title_label)
        
        subtitle_label = QLabel("Classroom Remote Monitoring & Learning Client")
        subtitle_label.setFont(QFont("Segoe UI", 9))
        subtitle_label.setStyleSheet("color: #80808a;")
        header_text_layout.addWidget(subtitle_label)
        
        header.addLayout(header_text_layout)
        header.addStretch()
        
        # Glow Indicator
        self.lbl_glow = QLabel("●")
        self.lbl_glow.setFont(QFont("Segoe UI", 20))
        self.lbl_glow.setStyleSheet("color: #e94560;") # Red by default (disconnected)
        header.addWidget(self.lbl_glow)
        
        layout.addLayout(header)
        
        # Divider Line
        divider = QFrame()
        divider.setFrameShape(QFrame.HLine)
        divider.setStyleSheet("background-color: #2d2d37;")
        layout.addWidget(divider)
        
        # 2. Main Columns Layout
        columns = QHBoxLayout()
        columns.setSpacing(15)
        
        # Left Panel: Student Profile & System Info
        left_panel = QFrame()
        left_panel.setObjectName("card")
        left_layout = QVBoxLayout(left_panel)
        left_layout.setSpacing(8)
        
        lbl_sys_title = QLabel("Student Profile")
        lbl_sys_title.setFont(QFont("Segoe UI", 11, QFont.Bold))
        lbl_sys_title.setStyleSheet("color: #00adb5; margin-bottom: 2px;")
        left_layout.addWidget(lbl_sys_title)
        
        # Student Name Input
        left_layout.addWidget(QLabel("Student Name:"))
        self.txt_student_name = QLineEdit()
        self.txt_student_name.setPlaceholderText("Enter your full name...")
        left_layout.addWidget(self.txt_student_name)
        
        # Student Class Input
        left_layout.addWidget(QLabel("Class / Section:"))
        self.txt_student_class = QLineEdit()
        self.txt_student_class.setPlaceholderText("e.g. Class 10-A")
        left_layout.addWidget(self.txt_student_class)
        
        btn_save_prof = QPushButton("Update Profile")
        btn_save_prof.setObjectName("btn-connect-ip")
        btn_save_prof.clicked.connect(self.save_identity_profile)
        left_layout.addWidget(btn_save_prof)
        
        # System Info summary
        self.lbl_hostname = QLabel("Hostname: Loading...")
        self.lbl_hostname.setFont(QFont("Segoe UI", 8.5))
        self.lbl_hostname.setStyleSheet("color: #a0a0a5; margin-top: 4px;")
        left_layout.addWidget(self.lbl_hostname)
        
        self.lbl_ip = QLabel("IP Address: Loading...")
        self.lbl_ip.setFont(QFont("Segoe UI", 8.5))
        self.lbl_ip.setStyleSheet("color: #a0a0a5;")
        left_layout.addWidget(self.lbl_ip)
        
        left_layout.addStretch()
        columns.addWidget(left_panel, 1)
        
        # Right Panel: Connection Status & Teacher IP Controls
        right_panel = QFrame()
        right_panel.setObjectName("status-card")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setSpacing(8)
        
        lbl_conn_title = QLabel("Connection Status")
        lbl_conn_title.setFont(QFont("Segoe UI", 11, QFont.Bold))
        lbl_conn_title.setStyleSheet("color: #ffffff; margin-bottom: 2px;")
        right_layout.addWidget(lbl_conn_title)
        
        self.lbl_status = QLabel("Status: Disconnected")
        self.lbl_status.setFont(QFont("Segoe UI", 10, QFont.Bold))
        self.lbl_status.setStyleSheet("color: #e94560;")
        right_layout.addWidget(self.lbl_status)
        
        self.lbl_teacher_ip = QLabel("Teacher IP: None")
        self.lbl_teacher_ip.setFont(QFont("Segoe UI", 9))
        right_layout.addWidget(self.lbl_teacher_ip)
        
        self.lbl_mon_status = QLabel("Screen Streaming: Inactive")
        self.lbl_mon_status.setFont(QFont("Segoe UI", 9))
        right_layout.addWidget(self.lbl_mon_status)
        
        # Teacher IP Config Inputs
        lbl_ip_hdr = QLabel("Set Teacher IP:")
        lbl_ip_hdr.setFont(QFont("Segoe UI", 9, QFont.Bold))
        lbl_ip_hdr.setStyleSheet("color: #00adb5; margin-top: 4px;")
        right_layout.addWidget(lbl_ip_hdr)
        
        ip_row = QHBoxLayout()
        ip_row.setSpacing(6)
        
        self.txt_teacher_ip = QLineEdit()
        self.txt_teacher_ip.setPlaceholderText("IP (e.g. 10.54.20.59 or auto)")
        self.txt_teacher_ip.returnPressed.connect(self.save_and_connect_ip)
        ip_row.addWidget(self.txt_teacher_ip, 1)
        
        btn_connect_ip = QPushButton("Connect")
        btn_connect_ip.setObjectName("btn-connect-ip")
        btn_connect_ip.clicked.connect(self.save_and_connect_ip)
        ip_row.addWidget(btn_connect_ip)
        right_layout.addLayout(ip_row)
        
        auto_row = QHBoxLayout()
        btn_auto = QPushButton("Use Auto-Discovery")
        btn_auto.setObjectName("btn-auto-ip")
        btn_auto.clicked.connect(self.use_auto_discovery)
        auto_row.addWidget(btn_auto, 0, Qt.AlignLeft)
        auto_row.addStretch()
        right_layout.addLayout(auto_row)
        
        columns.addWidget(right_panel, 1)
        layout.addLayout(columns)
        
        # 3. Action Buttons Row
        buttons_row = QHBoxLayout()
        buttons_row.setSpacing(10)
        
        btn_submit = QPushButton("Submit Assignment")
        btn_submit.setObjectName("btn-connect-ip")
        btn_submit.clicked.connect(self.submit_assignment_dialog)
        
        btn_chat = QPushButton("Open Chat")
        btn_chat.setObjectName("btn-chat")
        btn_chat.clicked.connect(self.open_chat)
        
        btn_hide = QPushButton("Hide to Tray")
        btn_hide.clicked.connect(self.hide_to_tray)
        
        btn_exit = QPushButton("Exit Client")
        btn_exit.setObjectName("btn-exit")
        btn_exit.clicked.connect(QApplication.quit)
        
        buttons_row.addWidget(btn_submit)
        buttons_row.addWidget(btn_chat)
        buttons_row.addWidget(btn_hide)
        buttons_row.addWidget(btn_exit)
        
        layout.addLayout(buttons_row)
        
        # 4. Company Branding Card (M Designs)
        company_card = QFrame()
        company_card.setObjectName("card")
        company_card.setStyleSheet("""
            QFrame#card {
                background-color: #171720;
                border: 1px solid #2d2d3c;
                border-radius: 10px;
                padding: 10px 15px;
            }
        """)
        company_layout = QHBoxLayout(company_card)
        company_layout.setContentsMargins(15, 8, 15, 8)
        company_layout.setSpacing(15)
        
        # Logo Image
        lbl_logo = QLabel()
        logo_path = get_resource_path("assets/logo.png")
        if os.path.exists(logo_path):
            logo_pixmap = QPixmap(logo_path)
            if not logo_pixmap.isNull():
                lbl_logo.setPixmap(logo_pixmap.scaled(180, 42, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                lbl_logo.setText("M Designs")
                lbl_logo.setFont(QFont("Segoe UI", 12, QFont.Bold))
                lbl_logo.setStyleSheet("color: #00adb5;")
        else:
            lbl_logo.setText("M Designs")
            lbl_logo.setFont(QFont("Segoe UI", 12, QFont.Bold))
            lbl_logo.setStyleSheet("color: #00adb5;")
        company_layout.addWidget(lbl_logo)
        
        company_layout.addStretch()
        
        # Details Layout (Website + Contact)
        company_details_layout = QVBoxLayout()
        company_details_layout.setSpacing(2)
        company_details_layout.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        
        lbl_comp_name = QLabel("Developed & Supported by M Designs")
        lbl_comp_name.setFont(QFont("Segoe UI", 9.5, QFont.Bold))
        lbl_comp_name.setStyleSheet("color: #00adb5;")
        lbl_comp_name.setAlignment(Qt.AlignRight)
        
        lbl_comp_web = QLabel('Website: <a href="https://mdesignsrmd.com/" style="color: #00adb5; text-decoration: none; font-weight: bold;">https://mdesignsrmd.com/</a>')
        lbl_comp_web.setOpenExternalLinks(True)
        lbl_comp_web.setFont(QFont("Segoe UI", 8.5))
        lbl_comp_web.setAlignment(Qt.AlignRight)
        
        lbl_comp_phone = QLabel("Call / Support: (+91) 99946 34644")
        lbl_comp_phone.setFont(QFont("Segoe UI", 8.5))
        lbl_comp_phone.setStyleSheet("color: #a0a0ab;")
        lbl_comp_phone.setAlignment(Qt.AlignRight)
        
        company_details_layout.addWidget(lbl_comp_name)
        company_details_layout.addWidget(lbl_comp_web)
        company_details_layout.addWidget(lbl_comp_phone)
        
        company_layout.addLayout(company_details_layout)
        layout.addWidget(company_card)
        
        central.setLayout(layout)
        self.setCentralWidget(central)
        
        # Set app icon if available
        if os.path.exists(logo_path):
            self.setWindowIcon(QIcon(logo_path))

    def save_identity_profile(self):
        """Saves Student Name and Class to config and updates live identity on Teacher server."""
        name = self.txt_student_name.text().strip()
        s_class = self.txt_student_class.text().strip()
        
        if not name or not s_class:
            QMessageBox.warning(self, "Input Required", "Please enter both Student Name and Class/Section.")
            return
            
        if self.client:
            self.client.config["student_name"] = name
            self.client.config["student_class"] = s_class
            save_student_config(self.client.config)
            
            self.client.student_name = name
            self.client.student_class = s_class
            
            # Send real-time update to teacher if connected
            if self.client.loop:
                import asyncio
                asyncio.run_coroutine_threadsafe(
                    self.client.send_update_identity(name, s_class),
                    self.client.loop
                )
                
            QMessageBox.information(self, "Profile Updated", f"Identity updated as:\nName: {name}\nClass: {s_class}")
            self.update_system_info()

    def update_system_info(self):
        """Populates the static system info."""
        if not self.client:
            return
            
        self.lbl_hostname.setText(f"Hostname: {self.client.computer_name}")
        self.lbl_ip.setText(f"IP Address: {self.client.ip}")

    def update_status_info(self):
        """Refreshes status and connection details."""
        if not self.client:
            return
            
        is_connected = self.client.writer and not self.client.writer.is_closing()
        
        if is_connected:
            self.lbl_status.setText("Status: Connected")
            self.lbl_status.setStyleSheet("color: #00adb5;")
            self.lbl_glow.setStyleSheet("color: #00adb5;")
            
            peername = self.client.writer.get_extra_info('peername')
            t_ip = peername[0] if peername else "Unknown"
            self.lbl_teacher_ip.setText(f"Teacher IP: {t_ip}")
            
            mon_active = "Active" if self.client.is_monitoring else "Inactive"
            mon_color = "#00adb5" if self.client.is_monitoring else "#80808a"
            self.lbl_mon_status.setText(f"Screen Streaming: {mon_active}")
            self.lbl_mon_status.setStyleSheet(f"color: {mon_color};")
        else:
            current_target = self.client.config.get("teacher_ip", "auto")
            self.lbl_status.setText("Status: Connecting...")
            self.lbl_status.setStyleSheet("color: #e94560;")
            self.lbl_glow.setStyleSheet("color: #e94560;")
            self.lbl_teacher_ip.setText(f"Target Teacher IP: {current_target}")
            self.lbl_mon_status.setText("Screen Streaming: Inactive")
            self.lbl_mon_status.setStyleSheet("color: #80808a;")

    def save_and_connect_ip(self):
        """Saves entered Teacher IP to config and triggers immediate reconnection."""
        new_ip = self.txt_teacher_ip.text().strip()
        if not new_ip:
            new_ip = "auto"
            self.txt_teacher_ip.setText("auto")
            
        if self.client:
            self.client.config["teacher_ip"] = new_ip
            save_student_config(self.client.config)
            
            # Close writer to trigger immediate reconnection cycle in TCP supervisor
            if self.client.writer and not self.client.writer.is_closing():
                try:
                    self.client.writer.close()
                except Exception:
                    pass
            
            self.lbl_status.setText(f"Status: Connecting to {new_ip}...")
            self.lbl_status.setStyleSheet("color: #f5a623;")
            self.lbl_glow.setStyleSheet("color: #f5a623;")

    def use_auto_discovery(self):
        """Resets IP setting to auto-discovery mode."""
        self.txt_teacher_ip.setText("auto")
        self.save_and_connect_ip()

    def submit_assignment_dialog(self):
        """Allows student to select a file and upload it to the teacher console."""
        from PySide6.QtWidgets import QFileDialog
        filepath, _ = QFileDialog.getOpenFileName(self, "Select Assignment/File to Submit", "", "All Files (*.*)")
        if filepath and os.path.exists(filepath):
            if not self.client or not self.client.writer or self.client.writer.is_closing():
                QMessageBox.warning(self, "Not Connected", "You must be connected to the Teacher Console to submit assignments.")
                return
                
            filename = os.path.basename(filepath)
            size_kb = os.path.getsize(filepath) / 1024.0
            
            import asyncio
            asyncio.run_coroutine_threadsafe(
                self.client.submit_assignment(filepath),
                self.client.loop
            )
            QMessageBox.information(self, "Assignment Submitted", f"File '{filename}' ({size_kb:.1f} KB) has been submitted to the teacher.")

    def open_chat(self):
        self.receiver.receive_chat_message("")

    def hide_to_tray(self):
        self.hide()

    def closeEvent(self, event):
        # Override close button to hide to tray instead of quitting
        event.ignore()
        self.hide()
