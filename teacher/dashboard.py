import asyncio
import logging
import os
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from PySide6.QtCore import Qt, Signal, Slot, QObject, QTimer, QSize, QEvent
from PySide6.QtGui import QPixmap, QImage, QColor, QIcon, QPainter, QBrush, QPen, QFont
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton, QVBoxLayout,
    QHBoxLayout, QGridLayout, QScrollArea, QDialog, QLineEdit, QMessageBox,
    QComboBox, QTabWidget, QTableWidget, QTableWidgetItem, QHeaderView,
    QFrame, QSizePolicy, QGroupBox, QSpinBox, QStyle, QFileDialog,
    QInputDialog, QMenu
)
from common.config import load_teacher_config, save_teacher_config, get_resource_path
from common.models import DBManager
from teacher.discovery import DiscoveryServer
from teacher.network import TeacherServer
from teacher.monitor import MonitorCoordinator
from teacher.broadcast import BroadcastManager
from teacher.quiz_manager import QuizManagerDialog
from teacher.chat_manager import ChatManagerDialog

logger = logging.getLogger("TeacherDashboard")

# Dark Theme StyleSheet
STYLE_SHEET = """
QMainWindow, QDialog {
    background-color: #121214;
    color: #e2e2e4;
    font-family: 'Segoe UI', Arial, sans-serif;
}
QLabel {
    color: #e2e2e4;
}
QFrame#sidebar {
    background-color: #1a1a1e;
    border-right: 1px solid #282830;
}
QFrame#card {
    background-color: #1c1c22;
    border: 1px solid #2d2d37;
    border-radius: 12px;
}
QFrame#card:hover {
    border: 1px solid #00adb5;
    background-color: #22222a;
}
QPushButton {
    background-color: #2c2c35;
    color: #ffffff;
    border: 1px solid #3e3e4a;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #383845;
    border: 1px solid #505060;
}
QPushButton:pressed {
    background-color: #22222a;
}
QPushButton#btn-start-broadcast {
    background-color: #00adb5;
    border: 1px solid #00cbd3;
}
QPushButton#btn-start-broadcast:hover {
    background-color: #00cbd3;
}
QPushButton#btn-stop-broadcast {
    background-color: #e94560;
    border: 1px solid #ff5a79;
}
QPushButton#btn-stop-broadcast:hover {
    background-color: #ff5a79;
}
QPushButton#btn-pause-broadcast {
    background-color: #f5a623;
    border: 1px solid #ffba49;
}
QPushButton#btn-pause-broadcast:hover {
    background-color: #ffba49;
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
QComboBox {
    background-color: #1e1e24;
    border: 1px solid #33333d;
    border-radius: 6px;
    padding: 6px 12px;
    color: #ffffff;
    min-width: 80px;
}
QComboBox::drop-down {
    border: 0px;
}
QComboBox QAbstractItemView {
    background-color: #1e1e24;
    color: #ffffff;
    selection-background-color: #00adb5;
}
QScrollArea {
    border: 0px;
    background-color: transparent;
}
QScrollBar:vertical {
    border: none;
    background: #121214;
    width: 10px;
    margin: 0px;
}
QScrollBar::handle:vertical {
    background: #2d2d37;
    min-height: 20px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover {
    background: #00adb5;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    border: none;
    background: none;
}
QTabWidget::pane {
    border: 1px solid #2d2d37;
    background-color: #1a1a1e;
    border-radius: 8px;
}
QTabBar::tab {
    background-color: #121214;
    border: 1px solid #2d2d37;
    border-bottom: none;
    padding: 8px 16px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 2px;
}
QTabBar::tab:selected {
    background-color: #1a1a1e;
    border-bottom: 1px solid #1a1a1e;
    color: #00adb5;
}
QTableWidget {
    background-color: #1a1a1e;
    gridline-color: #2d2d37;
    border: none;
    color: #e2e2e4;
}
QHeaderView::section {
    background-color: #121214;
    color: #00adb5;
    padding: 6px;
    border: 1px solid #2d2d37;
    font-weight: bold;
}
"""

class NetworkManager(QObject):
    """Bridge object that emits Qt Signals when network/discovery events arrive."""
    student_connected = Signal(str, dict)       # mac, details
    student_disconnected = Signal(str)          # mac
    frame_received = Signal(str, bytes)         # mac, jpeg_bytes
    student_discovered = Signal(str, dict)      # mac, details
    quiz_response = Signal(str, int, int, bool) # mac, quiz_id, selected_index, is_correct
    chat_message = Signal(str, str, str)        # mac, sender, message
    file_submitted = Signal(dict)               # file submission details
    process_list_received = Signal(str, list)   # mac, processes list


class LoginDialog(QDialog):
    def __init__(self, correct_password: str):
        super().__init__()
        self.correct_password = correct_password
        self.authenticated = False
        
        self.setWindowTitle("VisionDesk Login")
        self.setFixedSize(360, 220)
        self.setWindowFlags(Qt.Dialog | Qt.CustomizeWindowHint | Qt.WindowTitleHint)
        self.setStyleSheet(STYLE_SHEET)
        
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(15)
        
        title_label = QLabel("Teacher Console Login")
        title_label.setFont(QFont("Segoe UI", 16, QFont.Bold))
        title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(title_label)
        
        self.pwd_input = QLineEdit()
        self.pwd_input.setPlaceholderText("Enter password...")
        self.pwd_input.setEchoMode(QLineEdit.Password)
        self.pwd_input.returnPressed.connect(self.handle_login)
        layout.addWidget(self.pwd_input)
        
        btn_layout = QHBoxLayout()
        self.btn_login = QPushButton("Login")
        self.btn_login.setObjectName("btn-start-broadcast") # cyan accent
        self.btn_login.clicked.connect(self.handle_login)
        
        self.btn_exit = QPushButton("Exit")
        self.btn_exit.clicked.connect(self.reject)
        
        btn_layout.addWidget(self.btn_exit)
        btn_layout.addWidget(self.btn_login)
        layout.addLayout(btn_layout)
        
        self.setLayout(layout)

    def handle_login(self):
        entered = self.pwd_input.text()
        if entered == self.correct_password:
            self.authenticated = True
            self.accept()
        else:
            QMessageBox.critical(self, "Access Denied", "Incorrect password. Please try again.")
            self.pwd_input.clear()
            self.pwd_input.setFocus()


class StudentCardWidget(QFrame):
    double_clicked = Signal(str)
    right_clicked = Signal(str, object)

    def __init__(self, mac_address: str, student_name: str, computer_name: str, ip_address: str, student_class: str = ""):
        super().__init__()
        self.mac_address = mac_address
        self.student_name = student_name
        self.student_class = student_class
        self.computer_name = computer_name
        self.ip_address = ip_address
        
        self.setObjectName("card")
        self.setFixedSize(260, 225)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        
        self.init_ui()

    def contextMenuEvent(self, event):
        self.right_clicked.emit(self.mac_address, event.globalPos())
        event.accept()

    def init_ui(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)
        
        # Live screen / placeholder box
        self.screen_box = QLabel(self)
        self.screen_box.setFixedSize(240, 135)
        self.screen_box.setStyleSheet("background-color: #121214; border-radius: 6px; border: 1px solid #2d2d37;")
        self.screen_box.setAlignment(Qt.AlignCenter)
        self.show_placeholder()
        layout.addWidget(self.screen_box)
        
        # Details row 1: Name, Class Badge, and Online Dot
        row1 = QHBoxLayout()
        row1.setSpacing(4)
        
        self.lbl_name = QLabel(self.student_name, self)
        self.lbl_name.setFont(QFont("Segoe UI", 10, QFont.Bold))
        self.lbl_name.setStyleSheet("color: #ffffff;")
        
        self.lbl_class_badge = QLabel(self.student_class or "", self)
        self.lbl_class_badge.setFont(QFont("Segoe UI", 7.5, QFont.Bold))
        self.lbl_class_badge.setStyleSheet("""
            background-color: #00adb5;
            color: #121214;
            border-radius: 4px;
            padding: 1px 5px;
        """)
        if not self.student_class:
            self.lbl_class_badge.setVisible(False)
            
        self.lbl_dot = QLabel("🟢", self)  # Green dot for online
        self.lbl_dot.setFixedWidth(18)
        
        row1.addWidget(self.lbl_name)
        row1.addWidget(self.lbl_class_badge)
        row1.addStretch()
        row1.addWidget(self.lbl_dot, 0, Qt.AlignRight)
        layout.addLayout(row1)
        
        # Details row 2: Computer & IP
        self.lbl_details = QLabel(f"{self.computer_name} | {self.ip_address}", self)
        self.lbl_details.setFont(QFont("Segoe UI", 8))
        self.lbl_details.setStyleSheet("color: #a0a0a5;")
        layout.addWidget(self.lbl_details)
        
        self.setLayout(layout)

    def update_student_details(self, name: str, student_class: str, comp: str, ip: str):
        self.student_name = name
        self.student_class = student_class
        self.computer_name = comp
        self.ip_address = ip
        
        self.lbl_name.setText(self.student_name)
        if self.student_class:
            self.lbl_class_badge.setText(self.student_class)
            self.lbl_class_badge.setVisible(True)
        else:
            self.lbl_class_badge.setVisible(False)
            
        self.lbl_details.setText(f"{self.computer_name} | {self.ip_address}")

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.double_clicked.emit(self.mac_address)

    def update_thumbnail(self, jpeg_bytes: bytes):
        """Loads and scales the screen frame image to fit card thumbnail."""
        pixmap = QPixmap()
        if pixmap.loadFromData(jpeg_bytes, "JPG"):
            scaled = pixmap.scaled(self.screen_box.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.screen_box.setPixmap(scaled)
        else:
            self.show_placeholder()

    def show_placeholder(self):
        """Draws a beautiful placeholder icon when student is not active."""
        pixmap = QPixmap(240, 135)
        pixmap.fill(QColor("#121214"))
        
        # Draw a custom screen/pc logo
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor("#00adb5"), 2))
        painter.setBrush(QBrush(QColor("#1a1a24")))
        
        # Draw monitor body
        painter.drawRoundedRect(60, 25, 120, 75, 5, 5)
        # Draw screen stand
        painter.drawRect(110, 100, 20, 15)
        painter.drawRect(95, 115, 50, 5)
        
        # Draw initials in the middle of monitor
        painter.setPen(QPen(QColor("#80808a")))
        painter.setFont(QFont("Segoe UI", 14, QFont.Bold))
        initials = "".join([part[0].upper() for part in self.student_name.split() if part])[:3]
        painter.drawText(60, 25, 120, 75, Qt.AlignCenter, initials or "PC")
        painter.end()
        
        self.screen_box.setPixmap(pixmap)

    def set_offline(self):
        self.lbl_dot.setText("🔴")
        self.lbl_name.setStyleSheet("color: #80808a;")
        self.lbl_details.setStyleSheet("color: #606065;")
        # Grey out screen box
        pixmap = QPixmap(240, 135)
        pixmap.fill(QColor("#18181b"))
        self.screen_box.setPixmap(pixmap)


class FullScreenViewer(QMainWindow):
    def __init__(self, mac_address: str, student_name: str, monitor_coordinator: MonitorCoordinator, parent_dashboard, student_class: str = ""):
        super().__init__()
        self.mac_address = mac_address
        self.student_name = student_name
        self.student_class = student_class
        self.coordinator = monitor_coordinator
        self.dashboard = parent_dashboard
        
        title_str = f"{student_name} ({student_class})" if student_class else student_name
        self.setWindowTitle(f"Monitoring: {title_str}")
        self.resize(1024, 768)
        self.setStyleSheet(STYLE_SHEET)
        
        # Fit-to-screen state
        self.fit_to_screen = True
        self.remote_control_active = False
        self.current_pixmap = None
        
        self.init_ui()
        
        # Inform coordinator to switch this student stream to fullscreen mode (high FPS/res)
        asyncio.run_coroutine_threadsafe(
            self.coordinator.register_viewer(self.mac_address, mode="fullscreen"),
            self.dashboard.loop
        )

    def init_ui(self):
        central = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Toolbar header
        toolbar = QFrame()
        toolbar.setStyleSheet("background-color: #1a1a1e; border-bottom: 1px solid #2d2d37;")
        toolbar_layout = QHBoxLayout()
        toolbar_layout.setContentsMargins(15, 6, 15, 6)
        
        title_str = f"Live Screen — {self.student_name} [{self.student_class}]" if self.student_class else f"Live Screen — {self.student_name}"
        lbl_title = QLabel(title_str)
        lbl_title.setFont(QFont("Segoe UI", 11, QFont.Bold))
        toolbar_layout.addWidget(lbl_title)
        
        toolbar_layout.addStretch()
        
        # FPS Selector
        toolbar_layout.addWidget(QLabel("Refresh Rate:"))
        self.fps_combo = QComboBox()
        self.fps_combo.addItems(["2 FPS", "5 FPS", "10 FPS"])
        self.fps_combo.setCurrentIndex(2) # Default to 10 FPS
        self.fps_combo.currentIndexChanged.connect(self.change_fps)
        toolbar_layout.addWidget(self.fps_combo)
        
        # View Size
        self.btn_zoom = QPushButton("Fit Window")
        self.btn_zoom.setCheckable(True)
        self.btn_zoom.setChecked(True)
        self.btn_zoom.clicked.connect(self.toggle_zoom)
        toolbar_layout.addWidget(self.btn_zoom)
        
        # Remote Control Status Banner
        self.lbl_control_status = QLabel("🎮 Remote Control ACTIVE")
        self.lbl_control_status.setFont(QFont("Segoe UI", 9.5, QFont.Bold))
        self.lbl_control_status.setStyleSheet("color: #00adb5; background-color: #122428; border: 1px solid #00adb5; border-radius: 4px; padding: 2px 8px;")
        self.lbl_control_status.setVisible(False)
        toolbar_layout.addWidget(self.lbl_control_status)
        
        # Remote Control Button
        self.btn_control = QPushButton("Remote Control")
        self.btn_control.setCheckable(True)
        self.btn_control.setChecked(False)
        self.btn_control.clicked.connect(self.toggle_remote_control)
        toolbar_layout.addWidget(self.btn_control)
        
        toolbar.setLayout(toolbar_layout)
        layout.addWidget(toolbar)
        
        # Scroll Area for image
        self.scroll = QScrollArea()
        self.scroll.setAlignment(Qt.AlignCenter)
        self.scroll.setStyleSheet("background-color: #121214;")
        
        self.lbl_screen = QLabel()
        self.lbl_screen.setAlignment(Qt.AlignCenter)
        self.scroll.setWidget(self.lbl_screen)
        layout.addWidget(self.scroll)
        
        central.setLayout(layout)
        self.setCentralWidget(central)

    def toggle_zoom(self):
        self.fit_to_screen = self.btn_zoom.isChecked()
        self.btn_zoom.setText("Fit Window" if self.fit_to_screen else "Original Size")
        # trigger repaint
        if hasattr(self, 'current_pixmap') and self.current_pixmap:
            self.display_pixmap(self.current_pixmap)

    def change_fps(self, index):
        fps_vals = [2, 5, 10]
        fps = fps_vals[index]
        asyncio.run_coroutine_threadsafe(
            self.coordinator.set_fps(self.mac_address, fps),
            self.dashboard.loop
        )

    def update_frame(self, jpeg_bytes: bytes):
        """Pushes a new frame to the window."""
        pixmap = QPixmap()
        if pixmap.loadFromData(jpeg_bytes, "JPG"):
            self.current_pixmap = pixmap
            self.display_pixmap(pixmap)

    def display_pixmap(self, pixmap: QPixmap):
        if self.fit_to_screen:
            # Scale to fit scroll area viewport, minus some safety margin
            target_size = self.scroll.viewport().size()
            scaled = pixmap.scaled(target_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.lbl_screen.setPixmap(scaled)
            self.scroll.setWidgetResizable(True)
        else:
            self.lbl_screen.setPixmap(pixmap)
            self.scroll.setWidgetResizable(False)
            self.lbl_screen.adjustSize()

    def toggle_remote_control(self):
        self.remote_control_active = self.btn_control.isChecked()
        if self.remote_control_active:
            self.btn_control.setText("Release Control")
            self.btn_control.setStyleSheet("background-color: #00adb5; border: 1px solid #00cbd3; color: white;")
            if hasattr(self, 'lbl_control_status'):
                self.lbl_control_status.setVisible(True)
            self.lbl_screen.setMouseTracking(True)
            self.setFocusPolicy(Qt.StrongFocus)
            self.setFocus()
            self.lbl_screen.installEventFilter(self)
        else:
            self.btn_control.setText("Remote Control")
            self.btn_control.setStyleSheet("")
            if hasattr(self, 'lbl_control_status'):
                self.lbl_control_status.setVisible(False)
            self.lbl_screen.setMouseTracking(False)
            self.lbl_screen.removeEventFilter(self)

    def eventFilter(self, obj, event) -> bool:
        if obj == self.lbl_screen and self.remote_control_active:
            etype = event.type()
            if etype == QEvent.MouseMove:
                self.send_mouse_event("REMOTE_MOUSE_MOVE", event)
                return True
            elif etype == QEvent.MouseButtonPress:
                self.send_mouse_event("REMOTE_MOUSE_PRESS", event)
                return True
            elif etype == QEvent.MouseButtonRelease:
                self.send_mouse_event("REMOTE_MOUSE_RELEASE", event)
                return True
            elif etype == QEvent.Wheel:
                self.send_wheel_event(event)
                return True
        return super().eventFilter(obj, event)

    def translate_coordinates(self, pos) -> Optional[Tuple[int, int]]:
        if not self.current_pixmap:
            return None
            
        x_pos = pos.x()
        y_pos = pos.y()
        
        lbl_size = self.lbl_screen.size()
        pixmap_size = self.current_pixmap.size()
        
        if lbl_size.width() <= 0 or lbl_size.height() <= 0 or pixmap_size.width() <= 0 or pixmap_size.height() <= 0:
            return None
            
        pixmap_scaled = self.lbl_screen.pixmap()
        p_width = pixmap_scaled.width() if pixmap_scaled else lbl_size.width()
        p_height = pixmap_scaled.height() if pixmap_scaled else lbl_size.height()
        
        dx = (lbl_size.width() - p_width) // 2
        dy = (lbl_size.height() - p_height) // 2
        
        x_rel = x_pos - dx
        y_rel = y_pos - dy
        
        if 0 <= x_rel <= p_width and 0 <= y_rel <= p_height:
            scale_x = pixmap_size.width() / float(p_width)
            scale_y = pixmap_size.height() / float(p_height)
            x_student = int(x_rel * scale_x)
            y_student = int(y_rel * scale_y)
            return x_student, y_student
        return None

    def send_mouse_event(self, cmd: str, event):
        coords = self.translate_coordinates(event.pos())
        if coords:
            x, y = coords
            btn_str = "left"
            if hasattr(event, 'button'):
                btn = event.button()
                if btn == Qt.RightButton:
                    btn_str = "right"
                elif btn == Qt.MiddleButton:
                    btn_str = "middle"
            self.send_control_packet(cmd, {"button": btn_str, "x": x, "y": y})

    def send_wheel_event(self, event):
        delta = event.angleDelta().y()
        self.send_control_packet("REMOTE_MOUSE_SCROLL", {"delta": delta})

    def map_qt_key_to_vk(self, key: int) -> Optional[int]:
        # Letter keys map directly: ord('A')=65 matches Qt.Key_A=65 and VK_A=0x41=65
        if Qt.Key_A <= key <= Qt.Key_Z:
            return key
        if Qt.Key_0 <= key <= Qt.Key_9:
            return key
        if Qt.Key_F1 <= key <= Qt.Key_F12:
            return 0x70 + (key - Qt.Key_F1)
            
        VK_MAPPING = {
            Qt.Key_Backspace: 0x08,
            Qt.Key_Tab: 0x09,
            Qt.Key_Clear: 0x0C,
            Qt.Key_Return: 0x0D,
            Qt.Key_Enter: 0x0D,
            Qt.Key_Shift: 0x10,
            Qt.Key_Control: 0x11,
            Qt.Key_Alt: 0x12,
            Qt.Key_Pause: 0x13,
            Qt.Key_CapsLock: 0x14,
            Qt.Key_Escape: 0x1B,
            Qt.Key_Space: 0x20,
            Qt.Key_PageUp: 0x21,
            Qt.Key_PageDown: 0x22,
            Qt.Key_End: 0x23,
            Qt.Key_Home: 0x24,
            Qt.Key_Left: 0x25,
            Qt.Key_Up: 0x26,
            Qt.Key_Right: 0x27,
            Qt.Key_Down: 0x28,
            Qt.Key_Print: 0x2C,
            Qt.Key_Insert: 0x2D,
            Qt.Key_Delete: 0x2E,
            Qt.Key_Asterisk: 0x6A,
            # Common symbols
            Qt.Key_Plus: 0xBB,
            Qt.Key_Comma: 0xBC,
            Qt.Key_Minus: 0xBD,
            Qt.Key_Period: 0xBE,
            Qt.Key_Slash: 0xBF,
            Qt.Key_Semicolon: 0xBA,
            Qt.Key_Equal: 0xBB,
            # Windows keys
            Qt.Key_Meta: 0x5B
        }
        return VK_MAPPING.get(key)

    def keyPressEvent(self, event):
        if self.remote_control_active:
            vk = self.map_qt_key_to_vk(event.key())
            if vk:
                self.send_control_packet("REMOTE_KEY_PRESS", {"vk": vk})
                return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if self.remote_control_active:
            vk = self.map_qt_key_to_vk(event.key())
            if vk:
                self.send_control_packet("REMOTE_KEY_RELEASE", {"vk": vk})
                return
        super().keyReleaseEvent(event)

    def send_control_packet(self, command: str, payload_dict: dict):
        from common.protocol import serialize
        session = self.dashboard.server.sessions.get(self.mac_address)
        if session:
            asyncio.run_coroutine_threadsafe(
                session.send_packet(command, serialize(payload_dict)),
                self.dashboard.loop
            )

    def closeEvent(self, event):
        # Disable remote control on close
        if self.remote_control_active:
            self.lbl_screen.removeEventFilter(self)
            
        asyncio.run_coroutine_threadsafe(
            self.coordinator.unregister_viewer(self.mac_address),
            self.dashboard.loop
        )
        self.dashboard.viewer_closed(self.mac_address)
        event.accept()


class SettingsDialog(QDialog):
    def __init__(self, db_manager: DBManager, parent_dashboard, initial_tab: int = 0):
        super().__init__(parent_dashboard)
        self.db_manager = db_manager
        self.dashboard = parent_dashboard
        self.config = load_teacher_config()
        self.initial_tab = initial_tab
        
        self.setWindowTitle("VisionDesk Settings & Reports")
        self.resize(680, 480)
        self.setStyleSheet(STYLE_SHEET)
        
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout()
        
        tabs = QTabWidget()
        
        # Tab 1: General
        tab_general = QWidget()
        gen_layout = QVBoxLayout()
        gen_layout.setContentsMargins(20, 20, 20, 20)
        gen_layout.setSpacing(12)
        
        row_tname = QHBoxLayout()
        row_tname.addWidget(QLabel("Teacher Name:"))
        self.txt_tname = QLineEdit(self.config.get("teacher_name", "Teacher"))
        row_tname.addWidget(self.txt_tname)
        gen_layout.addLayout(row_tname)
        
        row_cname = QHBoxLayout()
        row_cname.addWidget(QLabel("Classroom Name:"))
        self.txt_cname = QLineEdit(self.config.get("classroom_name", "Computer Lab"))
        row_cname.addWidget(self.txt_cname)
        gen_layout.addLayout(row_cname)
        
        row_pwd = QHBoxLayout()
        row_pwd.addWidget(QLabel("Login Password:"))
        self.txt_pwd = QLineEdit(self.config.get("password", "admin"))
        row_pwd.addWidget(self.txt_pwd)
        gen_layout.addLayout(row_pwd)
        
        gen_layout.addStretch()
        tab_general.setLayout(gen_layout)
        tabs.addTab(tab_general, "General")
        
        # Tab 2: Broadcast/Quality
        tab_perf = QWidget()
        perf_layout = QVBoxLayout()
        perf_layout.setContentsMargins(20, 20, 20, 20)
        perf_layout.setSpacing(12)
        
        row_mon = QHBoxLayout()
        row_mon.addWidget(QLabel("Broadcast Monitor Index:"))
        self.spin_mon = QSpinBox()
        self.spin_mon.setRange(0, 10)
        self.spin_mon.setValue(self.config.get("broadcast_monitor", 0))
        row_mon.addWidget(self.spin_mon)
        perf_layout.addLayout(row_mon)
        
        row_fps = QHBoxLayout()
        row_fps.addWidget(QLabel("Default Monitor FPS:"))
        self.combo_fps = QComboBox()
        self.combo_fps.addItems(["2", "5", "10"])
        self.combo_fps.setCurrentText(str(self.config.get("fps", 5)))
        row_fps.addWidget(self.combo_fps)
        perf_layout.addLayout(row_fps)
        
        row_qual = QHBoxLayout()
        row_qual.addWidget(QLabel("JPEG Stream Quality (10-100):"))
        self.spin_qual = QSpinBox()
        self.spin_qual.setRange(10, 100)
        self.spin_qual.setValue(self.config.get("jpeg_quality", 60))
        row_qual.addWidget(self.spin_qual)
        perf_layout.addLayout(row_qual)
        
        perf_layout.addStretch()
        tab_perf.setLayout(perf_layout)
        tabs.addTab(tab_perf, "Performance")
        
        # Tab 3: Logs & Reports Export
        tab_logs = QWidget()
        logs_layout = QVBoxLayout()
        logs_layout.setContentsMargins(12, 12, 12, 12)
        logs_layout.setSpacing(10)
        
        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)
        filter_row.addWidget(QLabel("Filter by Class:"))
        
        self.combo_log_class = QComboBox()
        self.combo_log_class.addItem("All Classes")
        unique_classes = self.db_manager.get_unique_classes()
        for c in unique_classes:
            self.combo_log_class.addItem(c)
        self.combo_log_class.currentTextChanged.connect(self.load_logs)
        filter_row.addWidget(self.combo_log_class)
        filter_row.addStretch()
        
        self.btn_export_attendance = QPushButton("Export Attendance CSV")
        self.btn_export_attendance.setObjectName("btn-start-broadcast")
        self.btn_export_attendance.clicked.connect(self.export_attendance)
        filter_row.addWidget(self.btn_export_attendance)
        
        self.btn_export_logs = QPushButton("Export Activity CSV")
        self.btn_export_logs.clicked.connect(self.export_logs_data)
        filter_row.addWidget(self.btn_export_logs)
        
        self.btn_clear_logs = QPushButton("Clear Logs")
        self.btn_clear_logs.clicked.connect(self.clear_logs)
        filter_row.addWidget(self.btn_clear_logs)
        
        logs_layout.addLayout(filter_row)
        
        self.table_logs = QTableWidget()
        self.table_logs.setColumnCount(5)
        self.table_logs.setHorizontalHeaderLabels(["Timestamp", "Student", "Class", "Computer", "Action"])
        self.table_logs.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_logs.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        logs_layout.addWidget(self.table_logs)
        
        tab_logs.setLayout(logs_layout)
        tabs.addTab(tab_logs, "Logs & Reports")
        
        # Tab 4: About Developer
        tab_about = QWidget()
        about_layout = QVBoxLayout()
        about_layout.setContentsMargins(20, 20, 20, 20)
        about_layout.setSpacing(15)
        about_layout.setAlignment(Qt.AlignCenter)
        
        about_card = QFrame()
        about_card.setObjectName("card")
        about_card.setStyleSheet("""
            QFrame#card {
                background-color: #1a1a22;
                border: 1px solid #2d2d37;
                border-radius: 12px;
                padding: 20px;
            }
        """)
        card_layout = QVBoxLayout(about_card)
        card_layout.setSpacing(10)
        card_layout.setAlignment(Qt.AlignCenter)
        
        lbl_logo = QLabel()
        logo_pixmap = QPixmap(get_resource_path("assets/logo.png"))
        if not logo_pixmap.isNull():
            lbl_logo.setPixmap(logo_pixmap.scaledToHeight(90, Qt.SmoothTransformation))
        else:
            lbl_logo.setText("M Designs")
            lbl_logo.setFont(QFont("Segoe UI", 24, QFont.Bold))
            lbl_logo.setStyleSheet("color: #00adb5;")
        lbl_logo.setAlignment(Qt.AlignCenter)
        card_layout.addWidget(lbl_logo)
        
        lbl_desc = QLabel("Classroom Monitoring & Broadcasting System")
        lbl_desc.setFont(QFont("Segoe UI", 10, QFont.Bold))
        lbl_desc.setStyleSheet("color: #e2e2e4;")
        lbl_desc.setAlignment(Qt.AlignCenter)
        card_layout.addWidget(lbl_desc)
        
        # Divider line
        divider = QFrame()
        divider.setFrameShape(QFrame.HLine)
        divider.setFrameShadow(QFrame.Sunken)
        divider.setStyleSheet("background-color: #2d2d37;")
        card_layout.addWidget(divider)
        
        # Details
        lbl_web = QLabel('Website: <a href="https://mdesignsrmd.com/" style="color: #00adb5; text-decoration: none;">https://mdesignsrmd.com/</a>')
        lbl_web.setOpenExternalLinks(True)
        lbl_web.setFont(QFont("Segoe UI", 10))
        lbl_web.setAlignment(Qt.AlignCenter)
        card_layout.addWidget(lbl_web)
        
        lbl_phone = QLabel("Contact: (+91) 99946 34644")
        lbl_phone.setFont(QFont("Segoe UI", 10))
        lbl_phone.setStyleSheet("color: #a0a0a5;")
        lbl_phone.setAlignment(Qt.AlignCenter)
        card_layout.addWidget(lbl_phone)
        
        about_layout.addWidget(about_card)
        tab_about.setLayout(about_layout)
        tabs.addTab(tab_about, "About Developer")
        
        tabs.currentChanged.connect(self.tab_changed)
        tabs.setCurrentIndex(self.initial_tab)
        
        main_layout.addWidget(tabs)
        
        # Dialog buttons
        btn_layout = QHBoxLayout()
        btn_save = QPushButton("Save Settings")
        btn_save.setObjectName("btn-start-broadcast")
        btn_save.clicked.connect(self.save_settings)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        
        btn_layout.addStretch()
        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_save)
        main_layout.addLayout(btn_layout)
        
        self.setLayout(main_layout)
        self.load_logs()

    def tab_changed(self, index):
        if index == 2:
            self.load_logs()

    def load_logs(self):
        class_sel = self.combo_log_class.currentText() if hasattr(self, 'combo_log_class') else "All Classes"
        class_filter = "All" if class_sel == "All Classes" else class_sel
        
        logs = self.db_manager.get_logs(limit=500, class_filter=class_filter)
        self.table_logs.setRowCount(len(logs))
        for row, entry in enumerate(logs):
            try:
                dt = datetime.fromisoformat(entry['Timestamp'])
                time_str = dt.strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                time_str = entry['Timestamp']
                
            self.table_logs.setItem(row, 0, QTableWidgetItem(time_str))
            self.table_logs.setItem(row, 1, QTableWidgetItem(entry.get('StudentName') or 'System'))
            self.table_logs.setItem(row, 2, QTableWidgetItem(entry.get('StudentClass') or 'N/A'))
            self.table_logs.setItem(row, 3, QTableWidgetItem(entry.get('ComputerName') or 'N/A'))
            self.table_logs.setItem(row, 4, QTableWidgetItem(entry.get('Action') or ''))

    def export_attendance(self):
        class_sel = self.combo_log_class.currentText() if hasattr(self, 'combo_log_class') else "All Classes"
        class_filter = "All" if class_sel == "All Classes" else class_sel
        
        filepath, _ = QFileDialog.getSaveFileName(self, "Export Student Attendance CSV", "student_attendance.csv", "CSV Files (*.csv)")
        if filepath:
            try:
                count = self.db_manager.export_attendance_csv(filepath, class_filter=class_filter)
                QMessageBox.information(self, "Export Complete", f"Successfully exported {count} attendance record(s) to:\n{filepath}")
            except Exception as e:
                QMessageBox.critical(self, "Export Error", f"Failed to export attendance CSV: {e}")

    def export_logs_data(self):
        class_sel = self.combo_log_class.currentText() if hasattr(self, 'combo_log_class') else "All Classes"
        class_filter = "All" if class_sel == "All Classes" else class_sel
        
        filepath, _ = QFileDialog.getSaveFileName(self, "Export Activity Logs CSV", "activity_logs.csv", "CSV Files (*.csv)")
        if filepath:
            try:
                count = self.db_manager.export_logs_csv(filepath, class_filter=class_filter)
                QMessageBox.information(self, "Export Complete", f"Successfully exported {count} log record(s) to:\n{filepath}")
            except Exception as e:
                QMessageBox.critical(self, "Export Error", f"Failed to export activity logs CSV: {e}")

    def clear_logs(self):
        reply = QMessageBox.question(self, "Clear Logs", "Are you sure you want to delete all activity logs from the database?",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.db_manager.clear_logs()
            self.load_logs()

    def save_settings(self):
        self.config["teacher_name"] = self.txt_tname.text()
        self.config["classroom_name"] = self.txt_cname.text()
        self.config["password"] = self.txt_pwd.text()
        self.config["broadcast_monitor"] = self.spin_mon.value()
        self.config["fps"] = int(self.combo_fps.currentText())
        self.config["jpeg_quality"] = self.spin_qual.value()
        
        save_teacher_config(self.config)
        self.accept()


class ProcessManagerDialog(QDialog):
    """Dialog displaying active processes on a student machine with search & kill capability."""
    def __init__(self, mac_address: str, student_name: str, server: TeacherServer, loop: asyncio.AbstractEventLoop, network_manager: NetworkManager, parent=None):
        super().__init__(parent)
        self.mac_address = mac_address
        self.student_name = student_name
        self.server = server
        self.loop = loop
        self.network_manager = network_manager
        self.processes = []
        
        self.setWindowTitle(f"Active Processes — {student_name}")
        self.resize(650, 480)
        self.setStyleSheet(STYLE_SHEET)
        
        self.init_ui()
        self.network_manager.process_list_received.connect(self.on_process_list)
        self.refresh_processes()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)
        
        lbl_title = QLabel(f"Running Applications on {self.student_name}'s Computer")
        lbl_title.setFont(QFont("Segoe UI", 12, QFont.Bold))
        lbl_title.setStyleSheet("color: #00adb5;")
        layout.addWidget(lbl_title)
        
        # Search / Filter Bar
        row_filter = QHBoxLayout()
        self.txt_filter = QLineEdit()
        self.txt_filter.setPlaceholderText("Filter processes by name or PID...")
        self.txt_filter.textChanged.connect(self.filter_processes)
        row_filter.addWidget(self.txt_filter)
        
        btn_refresh = QPushButton("Refresh List")
        btn_refresh.clicked.connect(self.refresh_processes)
        row_filter.addWidget(btn_refresh)
        layout.addLayout(row_filter)
        
        # Processes Table
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Process Name", "PID", "Memory Usage", "Action"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        layout.addWidget(self.table)
        
        self.setLayout(layout)

    def refresh_processes(self):
        asyncio.run_coroutine_threadsafe(
            self.server.request_processes(self.mac_address),
            self.loop
        )

    @Slot(str, list)
    def on_process_list(self, mac: str, procs: list):
        if mac == self.mac_address:
            self.processes = procs
            self.display_processes(procs)

    def filter_processes(self):
        query = self.txt_filter.text().strip().lower()
        filtered = [p for p in self.processes if not query or query in p.get('name', '').lower() or query in str(p.get('pid', ''))]
        self.display_processes(filtered)

    def display_processes(self, procs: list):
        self.table.setRowCount(len(procs))
        for row, proc in enumerate(procs):
            name = proc.get("name", "Unknown")
            pid = proc.get("pid", "")
            mem = proc.get("mem", "")
            
            self.table.setItem(row, 0, QTableWidgetItem(name))
            self.table.setItem(row, 1, QTableWidgetItem(str(pid)))
            self.table.setItem(row, 2, QTableWidgetItem(str(mem)))
            
            btn_kill = QPushButton("Terminate")
            btn_kill.setStyleSheet("background-color: #e94560; color: white; padding: 3px 8px; border-radius: 4px;")
            btn_kill.clicked.connect(lambda _, p=pid, n=name: self.kill_target_process(p, n))
            self.table.setCellWidget(row, 3, btn_kill)

    def kill_target_process(self, pid, name):
        reply = QMessageBox.question(
            self,
            "Terminate Process",
            f"Are you sure you want to terminate process '{name}' (PID: {pid}) on {self.student_name}'s computer?",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            asyncio.run_coroutine_threadsafe(
                self.server.kill_process(self.mac_address, pid=pid, name=name),
                self.loop
            )
            QTimer.singleShot(1000, self.refresh_processes)


class WebRestrictionDialog(QDialog):
    """Dialog for configuring active web URL & domain restrictions on student computers."""
    def __init__(self, server: TeacherServer, loop: asyncio.AbstractEventLoop, parent=None):
        super().__init__(parent)
        self.server = server
        self.loop = loop
        
        self.setWindowTitle("Web & URL Restrictions — VisionDesk")
        self.resize(520, 380)
        self.setStyleSheet(STYLE_SHEET)
        
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)
        
        lbl_title = QLabel("Student Web Browser Restrictions")
        lbl_title.setFont(QFont("Segoe UI", 13, QFont.Bold))
        lbl_title.setStyleSheet("color: #00adb5;")
        layout.addWidget(lbl_title)
        
        lbl_desc = QLabel("Enter domain keywords to automatically block/minimize on student computers during class (comma separated):")
        lbl_desc.setFont(QFont("Segoe UI", 9))
        lbl_desc.setStyleSheet("color: #a0a0ab;")
        lbl_desc.setWordWrap(True)
        layout.addWidget(lbl_desc)
        
        self.txt_domains = QTextEdit()
        self.txt_domains.setPlainText("youtube, facebook, instagram, twitter, tiktok, netflix, roblox, twitch, game")
        self.txt_domains.setStyleSheet("background-color: #1a1a22; color: #ffffff; border: 1px solid #2d2d3a; border-radius: 6px; padding: 8px;")
        layout.addWidget(self.txt_domains)
        
        row_btn = QHBoxLayout()
        
        btn_enable = QPushButton("Enable & Apply Rules")
        btn_enable.setObjectName("btn-start-broadcast")
        btn_enable.setStyleSheet("background-color: #00adb5; color: white; font-weight: bold; padding: 8px 16px;")
        btn_enable.clicked.connect(lambda: self.apply_rules(enabled=True))
        
        btn_disable = QPushButton("Disable Restrictions")
        btn_disable.setStyleSheet("background-color: #e94560; color: white; font-weight: bold; padding: 8px 16px;")
        btn_disable.clicked.connect(lambda: self.apply_rules(enabled=False))
        
        row_btn.addWidget(btn_disable)
        row_btn.addStretch()
        row_btn.addWidget(btn_enable)
        layout.addLayout(row_btn)
        
        self.setLayout(layout)

    def apply_rules(self, enabled: bool):
        raw_text = self.txt_domains.toPlainText()
        domains = [d.strip().lower() for d in raw_text.split(",") if d.strip()]
        
        asyncio.run_coroutine_threadsafe(
            self.server.set_web_restrictions(enabled=enabled, blocked_domains=domains),
            self.loop
        )
        status_str = "ENABLED" if enabled else "DISABLED"
        QMessageBox.information(self, "Web Restriction Updated", f"Web restrictions have been {status_str} for all connected students.")
        self.accept()


class TeacherDashboard(QMainWindow):
    def __init__(self, loop: asyncio.AbstractEventLoop, 
                 db_manager: DBManager, 
                 network_manager: NetworkManager,
                 server: TeacherServer, 
                 discovery: DiscoveryServer, 
                 broadcast_mgr: BroadcastManager, 
                 coordinator: MonitorCoordinator):
        super().__init__()
        self.loop = loop
        self.db_manager = db_manager
        self.network_manager = network_manager
        self.server = server
        self.discovery = discovery
        self.broadcast_mgr = broadcast_mgr
        self.coordinator = coordinator
        
        # Tracks active fullscreen viewers: mac -> FullScreenViewer
        self.viewers: Dict[str, FullScreenViewer] = {}
        
        self.setWindowTitle("VisionDesk Teacher Console")
        self.resize(1200, 800)
        self.setStyleSheet(STYLE_SHEET)
        
        self.init_ui()
        self.setup_signal_slots()
        
        # Reset DB on start and fetch students
        self.db_manager.set_all_students_offline()
        
        # Start periodic GUI refresh timer
        self.refresh_timer = QTimer()
        self.refresh_timer.timeout.connect(self.refresh_student_list)
        self.refresh_timer.start(3000) # Every 3 seconds
        
        # Load initial list
        self.refresh_student_list()

    def init_ui(self):
        central = QWidget()
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Scrollable Sidebar Container
        sidebar_scroll = QScrollArea()
        sidebar_scroll.setWidgetResizable(True)
        sidebar_scroll.setFixedWidth(275)
        sidebar_scroll.setStyleSheet("""
            QScrollArea {
                background-color: #1a1a1e;
                border: none;
                border-right: 1px solid #282830;
            }
            QWidget#sidebar_content {
                background-color: #1a1a1e;
            }
        """)
        
        sidebar_content = QWidget()
        sidebar_content.setObjectName("sidebar_content")
        sidebar_layout = QVBoxLayout(sidebar_content)
        sidebar_layout.setContentsMargins(16, 16, 16, 16)
        sidebar_layout.setSpacing(12)
        
        # Title Header
        title_label = QLabel("VisionDesk")
        title_label.setFont(QFont("Segoe UI", 18, QFont.Bold))
        title_label.setStyleSheet("color: #00adb5;")
        sidebar_layout.addWidget(title_label)
        
        # 1. Classroom Information Card
        info_card = QFrame()
        info_card.setObjectName("card")
        info_card.setStyleSheet("""
            QFrame#card {
                background-color: #181822;
                border: 1px solid #2d2d3a;
                border-radius: 10px;
            }
        """)
        info_layout = QVBoxLayout(info_card)
        info_layout.setContentsMargins(12, 12, 12, 12)
        info_layout.setSpacing(6)
        
        lbl_info_title = QLabel("Classroom Information")
        lbl_info_title.setFont(QFont("Segoe UI", 11, QFont.Bold))
        lbl_info_title.setStyleSheet("color: #00adb5; margin-bottom: 2px;")
        info_layout.addWidget(lbl_info_title)
        
        config = load_teacher_config()
        self.lbl_tname = QLabel(f"Teacher: {config.get('teacher_name', 'Teacher')}")
        self.lbl_tname.setFont(QFont("Segoe UI", 9))
        self.lbl_tname.setStyleSheet("color: #e2e2e4;")
        
        self.lbl_cname = QLabel(f"Room: {config.get('classroom_name', 'Computer Lab')}")
        self.lbl_cname.setFont(QFont("Segoe UI", 9))
        self.lbl_cname.setStyleSheet("color: #e2e2e4;")
        
        self.lbl_ip = QLabel(f"IP Address: {self.discovery.teacher_ip}")
        self.lbl_ip.setFont(QFont("Segoe UI", 9, QFont.Bold))
        self.lbl_ip.setStyleSheet("color: #00adb5;")
        
        self.lbl_stats = QLabel("Connected: 0 Students")
        self.lbl_stats.setFont(QFont("Segoe UI", 9, QFont.Bold))
        self.lbl_stats.setStyleSheet("color: #ffffff;")
        
        self.lbl_status = QLabel("Broadcast: OFF")
        self.lbl_status.setFont(QFont("Segoe UI", 9, QFont.Bold))
        self.lbl_status.setStyleSheet("color: #e94560;")
        
        info_layout.addWidget(self.lbl_tname)
        info_layout.addWidget(self.lbl_cname)
        info_layout.addWidget(self.lbl_ip)
        info_layout.addWidget(self.lbl_stats)
        info_layout.addWidget(self.lbl_status)
        sidebar_layout.addWidget(info_card)
        
        # 2. Broadcast Controls Section
        lbl_ctrl_title = QLabel("Broadcast Controls")
        lbl_ctrl_title.setFont(QFont("Segoe UI", 9, QFont.Bold))
        lbl_ctrl_title.setStyleSheet("color: #80808a; margin-top: 4px;")
        sidebar_layout.addWidget(lbl_ctrl_title)
        
        # Multi-Monitor Display Picker
        mon_row = QHBoxLayout()
        mon_row.setSpacing(6)
        lbl_mon = QLabel("Display:")
        lbl_mon.setStyleSheet("color: #a0a0ab; font-size: 11px;")
        mon_row.addWidget(lbl_mon)
        
        self.combo_monitor = QComboBox()
        self.combo_monitor.setStyleSheet("""
            QComboBox {
                background-color: #242432;
                color: #ffffff;
                border: 1px solid #333345;
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 11px;
            }
        """)
        try:
            from student.capture import ScreenCapturer
            cap_temp = ScreenCapturer()
            mon_count = cap_temp.get_monitors_count()
            cap_temp.close()
        except Exception:
            mon_count = 1
            
        self.combo_monitor.addItem("Monitor 1 (Primary)")
        for m in range(2, mon_count + 1):
            self.combo_monitor.addItem(f"Monitor {m} (Secondary)")
        mon_row.addWidget(self.combo_monitor, 1)
        sidebar_layout.addLayout(mon_row)

        # Microphone Audio Toggle Button
        self.btn_mic = QPushButton("🎙️ Mic Audio: OFF")
        self.btn_mic.setCheckable(True)
        self.btn_mic.setChecked(False)
        self.btn_mic.setStyleSheet("""
            QPushButton {
                background-color: #242432;
                color: #a0a0ab;
                border: 1px solid #333345;
                border-radius: 6px;
                padding: 6px;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:checked {
                background-color: #00adb5;
                color: #ffffff;
                border: 1px solid #00cbd3;
            }
        """)
        self.btn_mic.clicked.connect(self.toggle_mic_audio)
        sidebar_layout.addWidget(self.btn_mic)

        self.btn_broadcast = QPushButton("Start Broadcast")
        self.btn_broadcast.setObjectName("btn-start-broadcast")
        self.btn_broadcast.clicked.connect(self.toggle_broadcast)
        sidebar_layout.addWidget(self.btn_broadcast)
        
        self.btn_pause = QPushButton("Pause Broadcast")
        self.btn_pause.setObjectName("btn-pause-broadcast")
        self.btn_pause.setEnabled(False)
        self.btn_pause.clicked.connect(self.toggle_pause_broadcast)
        sidebar_layout.addWidget(self.btn_pause)
        
        self.btn_record = QPushButton("Record Broadcast")
        self.btn_record.setObjectName("btn-record-broadcast")
        self.btn_record.setEnabled(False)
        self.btn_record.clicked.connect(self.toggle_recording)
        sidebar_layout.addWidget(self.btn_record)
        
        self.btn_whiteboard = QPushButton("Screen Whiteboard")
        self.btn_whiteboard.setObjectName("btn-start-broadcast") # Cyan accent
        self.btn_whiteboard.clicked.connect(self.toggle_whiteboard)
        sidebar_layout.addWidget(self.btn_whiteboard)
        
        self.btn_quiz = QPushButton("Classroom Quiz")
        self.btn_quiz.setObjectName("btn-start-broadcast") # Cyan accent
        self.btn_quiz.clicked.connect(self.open_quiz_manager)
        sidebar_layout.addWidget(self.btn_quiz)
        
        self.btn_chat = QPushButton("Classroom Chat")
        self.btn_chat.setObjectName("btn-start-broadcast") # Cyan accent
        self.btn_chat.clicked.connect(self.open_chat_manager)
        sidebar_layout.addWidget(self.btn_chat)
        
        self.btn_files = QPushButton("File Manager")
        self.btn_files.setObjectName("btn-start-broadcast") # Cyan accent
        self.btn_files.clicked.connect(self.open_file_manager)
        sidebar_layout.addWidget(self.btn_files)
        
        self.btn_web_restrictions = QPushButton("🌐 Web Restrictions")
        self.btn_web_restrictions.setObjectName("btn-start-broadcast") # Cyan accent
        self.btn_web_restrictions.clicked.connect(self.open_web_restrictions)
        sidebar_layout.addWidget(self.btn_web_restrictions)
        
        self.btn_lock_screens = QPushButton("🔒 Lock All Screens")
        self.btn_lock_screens.setObjectName("btn-stop-broadcast") # Red accent
        self.btn_lock_screens.clicked.connect(self.lock_all_screens)
        sidebar_layout.addWidget(self.btn_lock_screens)

        self.btn_unlock_screens = QPushButton("🔓 Unlock All Screens")
        self.btn_unlock_screens.setObjectName("btn-start-broadcast") # Cyan accent
        self.btn_unlock_screens.clicked.connect(self.unlock_all_screens)
        sidebar_layout.addWidget(self.btn_unlock_screens)
        
        # 3. Utility Controls Section
        self.btn_export_reports = QPushButton("Export Reports")
        self.btn_export_reports.setObjectName("btn-start-broadcast") # Cyan accent
        self.btn_export_reports.clicked.connect(self.open_reports)
        sidebar_layout.addWidget(self.btn_export_reports)
        
        self.btn_settings = QPushButton("Settings")
        self.btn_settings.clicked.connect(self.open_settings)
        sidebar_layout.addWidget(self.btn_settings)
        
        self.btn_refresh = QPushButton("Manual Refresh")
        self.btn_refresh.clicked.connect(self.refresh_student_list)
        sidebar_layout.addWidget(self.btn_refresh)
        
        sidebar_layout.addStretch()
        
        # 4. Company Details Card
        company_card = QFrame()
        company_card.setObjectName("card")
        company_card.setStyleSheet("""
            QFrame#card {
                background-color: #16161d;
                border: 1px solid #2d2d38;
                border-radius: 8px;
            }
        """)
        company_layout = QVBoxLayout(company_card)
        company_layout.setContentsMargins(10, 10, 10, 10)
        company_layout.setSpacing(5)
        
        lbl_logo = QLabel()
        logo_path = get_resource_path("assets/logo.png")
        if os.path.exists(logo_path):
            logo_pixmap = QPixmap(logo_path)
            if not logo_pixmap.isNull():
                lbl_logo.setPixmap(logo_pixmap.scaled(200, 38, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                lbl_logo.setText("M Designs")
                lbl_logo.setFont(QFont("Segoe UI", 11, QFont.Bold))
                lbl_logo.setStyleSheet("color: #00adb5;")
        else:
            lbl_logo.setText("M Designs")
            lbl_logo.setFont(QFont("Segoe UI", 11, QFont.Bold))
            lbl_logo.setStyleSheet("color: #00adb5;")
            
        lbl_logo.setAlignment(Qt.AlignCenter)
        company_layout.addWidget(lbl_logo)
        
        lbl_web = QLabel('<a href="https://mdesignsrmd.com/" style="color: #00adb5; text-decoration: none; font-weight: bold;">mdesignsrmd.com</a>')
        lbl_web.setOpenExternalLinks(True)
        lbl_web.setAlignment(Qt.AlignCenter)
        lbl_web.setFont(QFont("Segoe UI", 9))
        company_layout.addWidget(lbl_web)
        
        lbl_phone = QLabel("Call: (+91) 99946 34644")
        lbl_phone.setAlignment(Qt.AlignCenter)
        lbl_phone.setFont(QFont("Segoe UI", 8.5))
        lbl_phone.setStyleSheet("color: #a0a0ab;")
        company_layout.addWidget(lbl_phone)
        
        sidebar_layout.addWidget(company_card)
        
        sidebar_scroll.setWidget(sidebar_content)
        layout.addWidget(sidebar_scroll)
        
        # Main Grid Area
        grid_area = QWidget()
        grid_layout = QVBoxLayout()
        grid_layout.setContentsMargins(20, 20, 20, 20)
        grid_layout.setSpacing(15)
        
        header = QHBoxLayout()
        grid_lbl = QLabel("Live Student Monitor Grid")
        grid_lbl.setFont(QFont("Segoe UI", 14, QFont.Bold))
        header.addWidget(grid_lbl)
        
        header.addStretch()
        
        self.lbl_counter = QLabel("Showing 0 of 0 Students")
        self.lbl_counter.setFont(QFont("Segoe UI", 9))
        self.lbl_counter.setStyleSheet("color: #a0a0a5;")
        header.addWidget(self.lbl_counter)
        
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Filter by Name, Class, IP...")
        self.txt_search.setFixedWidth(220)
        self.txt_search.textChanged.connect(self.filter_students)
        header.addWidget(self.txt_search)
        
        grid_layout.addLayout(header)
        
        # Scroll area for grid
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        
        self.grid_container = QWidget()
        self.grid_layout_flow = QGridLayout(self.grid_container)
        self.grid_layout_flow.setSpacing(15)
        self.grid_layout_flow.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        
        scroll.setWidget(self.grid_container)
        grid_layout.addWidget(scroll)
        
        grid_area.setLayout(grid_layout)
        layout.addWidget(grid_area)
        
        central.setLayout(layout)
        self.setCentralWidget(central)

    def setup_signal_slots(self):
        self.network_manager.student_connected.connect(self.on_student_connected)
        self.network_manager.student_disconnected.connect(self.on_student_disconnected)
        self.network_manager.frame_received.connect(self.on_frame_received)
        self.network_manager.student_discovered.connect(self.on_student_discovered)

    @Slot(str, dict)
    def on_student_connected(self, mac: str, details: dict):
        logger.info(f"UI: Student connected: {details.get('student_name')}")
        self.refresh_student_list()
        
        # Automatically register connection in monitor coordinator for thumbnail streaming
        asyncio.run_coroutine_threadsafe(
            self.coordinator.register_viewer(mac, mode="thumbnail"),
            self.loop
        )

    @Slot(str)
    def on_student_disconnected(self, mac: str):
        logger.info(f"UI: Student disconnected: {mac}")
        
        # Close viewer window if open
        if mac in self.viewers:
            self.viewers[mac].close()
            
        self.refresh_student_list()

    @Slot(str, bytes)
    def on_frame_received(self, mac: str, jpeg_bytes: bytes):
        # 1. Update thumbnail in the main grid
        card = self.find_student_card(mac)
        if card:
            card.update_thumbnail(jpeg_bytes)
            
        # 2. Update fullscreen viewer if open
        viewer = self.viewers.get(mac)
        if viewer:
            viewer.update_frame(jpeg_bytes)

    @Slot(str, dict)
    def on_student_discovered(self, mac: str, details: dict):
        # Only refresh grid if student is new and not yet present in cards
        if not self.find_student_card(mac):
            self.refresh_student_list()

    def find_student_card(self, mac: str) -> Optional[StudentCardWidget]:
        for i in range(self.grid_layout_flow.count()):
            widget = self.grid_layout_flow.itemAt(i).widget()
            if isinstance(widget, StudentCardWidget) and widget.mac_address == mac:
                return widget
        return None

    def refresh_student_list(self):
        """Syncs the SQLite database records and active TCP connection sessions to the grid display."""
        students = self.db_manager.get_all_students()
        
        # Authoritative active TCP session set
        active_tcp_macs = set(self.server.sessions.keys()) if (hasattr(self, 'server') and self.server) else set()
        
        # Force authoritative status based on active TCP socket connection
        for s in students:
            is_active = s['MACAddress'] in active_tcp_macs
            s['Status'] = "Online" if is_active else "Offline"
        
        # Sort Online students first, then alphabetically by name
        students.sort(key=lambda s: (0 if s['Status'] == 'Online' else 1, (s.get('StudentName') or '').lower()))
        
        # Update sidebar counts
        connected_count = len(active_tcp_macs)
        self.lbl_stats.setText(f"Connected: {connected_count} Students")
        
        # Maintain existing cards, update their properties or add new ones
        existing_macs = set()
        for i in range(self.grid_layout_flow.count()):
            widget = self.grid_layout_flow.itemAt(i).widget()
            if isinstance(widget, StudentCardWidget):
                existing_macs.add(widget.mac_address)
                
        # Re-grid cards:
        db_macs = {s['MACAddress'] for s in students}
        
        # Clear out widgets that are no longer in the DB
        for mac in list(existing_macs):
            if mac not in db_macs:
                card = self.find_student_card(mac)
                if card:
                    self.grid_layout_flow.removeWidget(card)
                    card.deleteLater()
                    
        # Update or add cards
        cols = 3  # Dynamically arrange in grid columns
        for index, student in enumerate(students):
            mac = student['MACAddress']
            name = student['StudentName']
            s_class = student.get('StudentClass') or ""
            comp = student['ComputerName']
            ip = student['IPAddress']
            status = student['Status']
            
            card = self.find_student_card(mac)
            if not card:
                card = StudentCardWidget(mac, name, comp, ip, s_class)
                card.double_clicked.connect(self.open_fullscreen_monitor)
                card.right_clicked.connect(self.show_student_context_menu)
                
                # Add to layout
                row = index // cols
                col = index % cols
                self.grid_layout_flow.addWidget(card, row, col)
            else:
                # Update details if they changed
                card.update_student_details(name, s_class, comp, ip)
                
            # Update status color authoritatively based on active TCP session
            if status == "Online":
                card.lbl_dot.setText("🟢")
                card.lbl_name.setStyleSheet("color: #ffffff;")
                card.lbl_details.setStyleSheet("color: #a0a0a5;")
                
                # If connected, and not in monitor coordinator, request thumbnail stream
                if mac not in self.coordinator.active_monitors:
                    asyncio.run_coroutine_threadsafe(
                        self.coordinator.register_viewer(mac, mode="thumbnail"),
                        self.loop
                    )
            else:
                card.set_offline()
                # Stop coordinator session if registered
                if mac in self.coordinator.active_monitors:
                    asyncio.run_coroutine_threadsafe(
                        self.coordinator.unregister_viewer(mac),
                        self.loop
                    )

        # Apply filtering rule to grid cards
        self.filter_students()

    def filter_students(self):
        """Filters cards in grid display by student name, class, computer, or IP address."""
        query = self.txt_search.text().strip().lower() if hasattr(self, 'txt_search') else ""
        visible_count = 0
        total_count = 0
        
        for i in range(self.grid_layout_flow.count()):
            widget = self.grid_layout_flow.itemAt(i).widget()
            if isinstance(widget, StudentCardWidget):
                total_count += 1
                match = (
                    not query or
                    query in widget.student_name.lower() or
                    query in widget.student_class.lower() or
                    query in widget.computer_name.lower() or
                    query in widget.ip_address.lower()
                )
                widget.setVisible(match)
                if match:
                    visible_count += 1
                    
        if hasattr(self, 'lbl_counter'):
            self.lbl_counter.setText(f"Showing {visible_count} of {total_count} Students")

    def open_fullscreen_monitor(self, mac: str):
        """Opens the full screen monitor window for the double-clicked student card."""
        card = self.find_student_card(mac)
        if not card or card.lbl_dot.text() == "🔴":
            # Don't open if student offline
            return
            
        if mac in self.viewers:
            self.viewers[mac].raise_()
            self.viewers[mac].activateWindow()
        else:
            viewer = FullScreenViewer(mac, card.student_name, self.coordinator, self, card.student_class)
            self.viewers[mac] = viewer
            viewer.show()

    def viewer_closed(self, mac: str):
        if mac in self.viewers:
            del self.viewers[mac]

    def toggle_mic_audio(self):
        is_on = self.btn_mic.isChecked()
        self.btn_mic.setText("🎙️ Mic Audio: ON" if is_on else "🎙️ Mic Audio: OFF")
        self.broadcast_mgr.toggle_mic(is_on)

    def toggle_broadcast(self):
        """Starts or stops the screen broadcast to students."""
        if not self.broadcast_mgr.is_broadcasting:
            # Start
            config = load_teacher_config()
            monitor_index = self.combo_monitor.currentIndex() + 1 if hasattr(self, 'combo_monitor') else config.get("broadcast_monitor", 1)
            fps = config.get("fps", 10)
            quality = config.get("jpeg_quality", 60)
            
            asyncio.run_coroutine_threadsafe(
                self.broadcast_mgr.start(monitor_index, fps, quality),
                self.loop
            )
            
            self.btn_broadcast.setText("Stop Broadcast")
            self.btn_broadcast.setObjectName("btn-stop-broadcast")
            self.btn_broadcast.setStyleSheet("background-color: #e94560;")
            self.btn_pause.setEnabled(True)
            self.btn_pause.setText("Pause Broadcast")
            
            self.btn_record.setEnabled(True)
            self.btn_record.setText("Record Broadcast")
            self.btn_record.setStyleSheet("")
            
            self.lbl_status.setText("Broadcast: LIVE")
            self.lbl_status.setStyleSheet("color: #00adb5;")
            self.db_manager.log_event("Broadcast Started")
        else:
            # Stop
            if self.broadcast_mgr.is_recording:
                path_link = self.broadcast_mgr.record_filepath
                self.broadcast_mgr.stop_recording()
                QMessageBox.information(
                    self, 
                    "Recording Saved", 
                    f"The screen recording has been saved successfully to:\n\n{path_link}"
                )
            
            self.btn_record.setEnabled(False)
            self.btn_record.setText("Record Broadcast")
            self.btn_record.setStyleSheet("")
            
            asyncio.run_coroutine_threadsafe(
                self.broadcast_mgr.stop(),
                self.loop
            )
            
            self.btn_broadcast.setText("Start Broadcast")
            self.btn_broadcast.setObjectName("btn-start-broadcast")
            self.btn_broadcast.setStyleSheet("background-color: #00adb5;")
            self.btn_pause.setEnabled(False)
            self.btn_pause.setText("Pause Broadcast")
            
            self.lbl_status.setText("Broadcast: OFF")
            self.lbl_status.setStyleSheet("color: #e94560;")
            self.db_manager.log_event("Broadcast Stopped")

    def toggle_pause_broadcast(self):
        """Pauses or resumes screen broadcast."""
        if self.broadcast_mgr.is_broadcasting:
            if not self.broadcast_mgr.is_paused:
                self.broadcast_mgr.pause()
                self.btn_pause.setText("Resume Broadcast")
                self.lbl_status.setText("Broadcast: PAUSED")
                self.lbl_status.setStyleSheet("color: #f5a623;")
            else:
                self.broadcast_mgr.resume()
                self.btn_pause.setText("Pause Broadcast")
                self.lbl_status.setText("Broadcast: LIVE")
                self.lbl_status.setStyleSheet("color: #00adb5;")

    def toggle_recording(self):
        if not self.broadcast_mgr.is_recording:
            # Start recording
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_dir = os.path.expanduser("~/Videos/VisionDesk")
            filepath = os.path.join(output_dir, f"broadcast_{timestamp}.mp4")
            
            try:
                self.broadcast_mgr.start_recording(filepath)
                self.btn_record.setText("Stop Recording")
                self.btn_record.setStyleSheet("background-color: #e94560; border: 1px solid #ff5a79;")
                logger.info("Broadcast recording started.")
            except Exception as e:
                QMessageBox.critical(self, "Recording Error", f"Failed to start screen recording: {e}")
        else:
            # Stop recording
            path_link = self.broadcast_mgr.record_filepath
            self.broadcast_mgr.stop_recording()
            self.btn_record.setText("Record Broadcast")
            self.btn_record.setStyleSheet("")
            
            QMessageBox.information(
                self, 
                "Recording Saved", 
                f"The screen recording has been saved successfully to:\n\n{path_link}"
            )
            logger.info(f"Broadcast recording saved to: {path_link}")

    def open_reports(self):
        dialog = SettingsDialog(self.db_manager, self, initial_tab=2)
        dialog.exec()

    def open_settings(self):
        dialog = SettingsDialog(self.db_manager, self, initial_tab=0)
        if dialog.exec() == QDialog.Accepted or dialog.result() == QDialog.Accepted:
            # Refresh config details on sidebar
            config = load_teacher_config()
            self.lbl_tname.setText(f"Teacher: {config.get('teacher_name')}")
            self.lbl_cname.setText(f"Room: {config.get('classroom_name')}")
            
            # Re-read grid to apply changes
            self.refresh_student_list()

    def open_quiz_manager(self):
        dialog = QuizManagerDialog(self.db_manager, self.server, self.loop, self.network_manager, self)
        dialog.exec_()

    def open_chat_manager(self):
        dialog = ChatManagerDialog(self.db_manager, self.server, self.loop, self.network_manager, self)
        dialog.exec_()

    def open_file_manager(self):
        from teacher.file_manager import FileManagerDialog
        dialog = FileManagerDialog(self.db_manager, self.server, self.loop, self.network_manager, self)
        dialog.exec()

    def open_web_restrictions(self):
        dialog = WebRestrictionDialog(self.server, self.loop, self)
        dialog.exec()

    def toggle_whiteboard(self):
        from teacher.whiteboard import WhiteboardOverlay, WhiteboardToolbar
        if not hasattr(self, 'whiteboard_overlay') or not self.whiteboard_overlay:
            self.whiteboard_overlay = WhiteboardOverlay()
            self.whiteboard_toolbar = WhiteboardToolbar(self.whiteboard_overlay)
            self.whiteboard_overlay.toolbar = self.whiteboard_toolbar
            
        if self.whiteboard_toolbar.isVisible():
            self.whiteboard_toolbar.close_whiteboard()
        else:
            self.whiteboard_overlay.set_drawing_enabled(True)
            self.whiteboard_toolbar.show()
            self.whiteboard_toolbar.raise_()
            self.whiteboard_toolbar.activateWindow()

    def lock_all_screens(self):
        msg, ok = QInputDialog.getText(
            self, 
            "Lock All Student Screens", 
            "Enter message to display on student screens:", 
            QLineEdit.Normal, 
            "Attention! Please pay attention to the teacher."
        )
        if ok:
            asyncio.run_coroutine_threadsafe(
                self.server.lock_screens(message=msg),
                self.loop
            )
            QMessageBox.information(self, "Screens Locked", "Screen lock command sent to all connected students.")

    def unlock_all_screens(self):
        asyncio.run_coroutine_threadsafe(
            self.server.unlock_screens(),
            self.loop
        )
        QMessageBox.information(self, "Screens Unlocked", "Unlock command sent to all connected students.")

    def lock_single_student(self, mac: str):
        card = self.find_student_card(mac)
        name = card.student_name if card else "Student"
        msg, ok = QInputDialog.getText(
            self, 
            f"Lock {name}'s Screen", 
            f"Enter lock message for {name}:", 
            QLineEdit.Normal, 
            "Attention! Screen locked by teacher."
        )
        if ok:
            asyncio.run_coroutine_threadsafe(
                self.server.lock_screens([mac], message=msg),
                self.loop
            )

    def unlock_single_student(self, mac: str):
        asyncio.run_coroutine_threadsafe(
            self.server.unlock_screens([mac]),
            self.loop
        )

    def open_process_manager(self, mac: str):
        card = self.find_student_card(mac)
        student_name = card.student_name if card else "Student"
        dialog = ProcessManagerDialog(mac, student_name, self.server, self.loop, self.network_manager, self)
        dialog.exec()

    def open_remote_control(self, mac: str):
        viewer = self.open_fullscreen_monitor(mac)
        if viewer:
            if not viewer.btn_control.isChecked():
                viewer.btn_control.setChecked(True)
                viewer.toggle_remote_control()

    def show_student_context_menu(self, mac: str, global_pos):
        card = self.find_student_card(mac)
        if not card or card.lbl_dot.text() == "🔴":
            return
            
        menu = QMenu(self)
        
        act_view = menu.addAction("🖥️ Full Screen Live View")
        act_view.triggered.connect(lambda: self.open_fullscreen_monitor(mac))
        
        act_remote = menu.addAction("🎮 Take Remote Control (Mouse & Keyboard)")
        act_remote.triggered.connect(lambda: self.open_remote_control(mac))
        
        menu.addSeparator()
        
        act_lock = menu.addAction("🔒 Lock Screen")
        act_lock.triggered.connect(lambda: self.lock_single_student(mac))
        
        act_unlock = menu.addAction("🔓 Unlock Screen")
        act_unlock.triggered.connect(lambda: self.unlock_single_student(mac))
        
        menu.addSeparator()
        
        act_procs = menu.addAction("⚙️ Manage Active Processes")
        act_procs.triggered.connect(lambda: self.open_process_manager(mac))
        
        act_chat = menu.addAction("💬 Send Private Chat")
        act_chat.triggered.connect(self.open_chat_manager)
        
        menu.exec(global_pos)

    def closeEvent(self, event):
        # Stop servers and loops
        asyncio.run_coroutine_threadsafe(self.broadcast_mgr.stop(), self.loop)
        asyncio.run_coroutine_threadsafe(self.coordinator.stop_all(), self.loop)
        asyncio.run_coroutine_threadsafe(self.server.stop(), self.loop)
        asyncio.run_coroutine_threadsafe(self.discovery.stop(), self.loop)
        
        self.broadcast_mgr.close()
        
        event.accept()
