import os
import logging
from datetime import datetime
from PySide6.QtCore import Qt, Slot, QTimer, QUrl
from PySide6.QtGui import QFont, QIcon, QDesktopServices
from PySide6.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QPushButton, QLineEdit, QComboBox, QTableWidget, 
    QTableWidgetItem, QHeaderView, QFileDialog, QMessageBox, 
    QTabWidget, QFrame, QTextEdit
)
from common.models import DBManager
from common.config import get_resource_path

logger = logging.getLogger("FileManager")

class FileManagerDialog(QDialog):
    def __init__(self, db_manager: DBManager, server, loop, network_manager, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.server = server
        self.loop = loop
        self.network_manager = network_manager
        
        self.setWindowTitle("VisionDesk File & Assignment Manager")
        self.resize(750, 520)
        
        self.base_submissions_dir = os.path.expanduser("~/Documents/VisionDesk/Submissions")
        os.makedirs(self.base_submissions_dir, exist_ok=True)
        
        self.init_ui()
        
        # Connect to network signal for incoming submissions
        if hasattr(self.network_manager, 'file_submitted'):
            self.network_manager.file_submitted.connect(self.on_file_submitted)

    def init_ui(self):
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(15, 15, 15, 15)
        
        tabs = QTabWidget()
        
        # Tab 1: Distribute Files / Worksheets
        tab_send = QWidget()
        send_layout = QVBoxLayout(tab_send)
        send_layout.setContentsMargins(15, 15, 15, 15)
        send_layout.setSpacing(12)
        
        lbl_send_title = QLabel("Distribute Files & Worksheets to Students")
        lbl_send_title.setFont(QFont("Segoe UI", 12, QFont.Bold))
        lbl_send_title.setStyleSheet("color: #00adb5;")
        send_layout.addWidget(lbl_send_title)
        
        # File selector row
        file_row = QHBoxLayout()
        file_row.addWidget(QLabel("Select File:"))
        self.txt_send_path = QLineEdit()
        self.txt_send_path.setPlaceholderText("Click Browse to select a file...")
        file_row.addWidget(self.txt_send_path)
        
        btn_browse = QPushButton("Browse...")
        btn_browse.clicked.connect(self.browse_file_to_send)
        file_row.addWidget(btn_browse)
        send_layout.addLayout(file_row)
        
        # Target class selector row
        target_row = QHBoxLayout()
        target_row.addWidget(QLabel("Target Students:"))
        self.combo_target_class = QComboBox()
        self.combo_target_class.addItem("All Connected Students")
        for c in self.db_manager.get_unique_classes():
            self.combo_target_class.addItem(f"Class: {c}")
        target_row.addWidget(self.combo_target_class)
        target_row.addStretch()
        
        btn_send = QPushButton("Send File to Students")
        btn_send.setObjectName("btn-start-broadcast")
        btn_send.setStyleSheet("background-color: #00adb5; color: white; padding: 8px 16px; font-weight: bold;")
        btn_send.clicked.connect(self.send_file_to_students)
        target_row.addWidget(btn_send)
        send_layout.addLayout(target_row)
        
        # Distribution Activity Log
        send_layout.addWidget(QLabel("Distribution Log:"))
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setStyleSheet("background-color: #121216; color: #00cbd3; font-family: Consolas; font-size: 11px;")
        send_layout.addWidget(self.log_output)
        
        tabs.addTab(tab_send, "Distribute Files")
        
        # Tab 2: Received Submissions
        tab_sub = QWidget()
        sub_layout = QVBoxLayout(tab_sub)
        sub_layout.setContentsMargins(12, 12, 12, 12)
        sub_layout.setSpacing(10)
        
        top_sub_row = QHBoxLayout()
        lbl_sub_title = QLabel("Received Student Assignments")
        lbl_sub_title.setFont(QFont("Segoe UI", 12, QFont.Bold))
        lbl_sub_title.setStyleSheet("color: #00adb5;")
        top_sub_row.addWidget(lbl_sub_title)
        top_sub_row.addStretch()
        
        btn_open_folder = QPushButton("Open Submissions Folder")
        btn_open_folder.clicked.connect(self.open_submissions_folder)
        top_sub_row.addWidget(btn_open_folder)
        
        btn_refresh_sub = QPushButton("Refresh List")
        btn_refresh_sub.clicked.connect(self.load_submissions)
        top_sub_row.addWidget(btn_refresh_sub)
        
        sub_layout.addLayout(top_sub_row)
        
        self.table_sub = QTableWidget()
        self.table_sub.setColumnCount(5)
        self.table_sub.setHorizontalHeaderLabels(["Student Name", "Class", "File Name", "Size", "Received Time"])
        self.table_sub.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_sub.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        sub_layout.addWidget(self.table_sub)
        
        btn_file_row = QHBoxLayout()
        btn_open_selected = QPushButton("Open Selected File")
        btn_open_selected.setStyleSheet("background-color: #00adb5; color: white; font-weight: bold;")
        btn_open_selected.clicked.connect(self.open_selected_submission)
        btn_file_row.addStretch()
        btn_file_row.addWidget(btn_open_selected)
        sub_layout.addLayout(btn_file_row)
        
        tabs.addTab(tab_sub, "Received Submissions")
        
        main_layout.addWidget(tabs)
        
        btn_close_layout = QHBoxLayout()
        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.accept)
        btn_close_layout.addStretch()
        btn_close_layout.addWidget(btn_close)
        main_layout.addLayout(btn_close_layout)
        
        self.setLayout(main_layout)
        self.load_submissions()

    def browse_file_to_send(self):
        filepath, _ = QFileDialog.getOpenFileName(self, "Select File to Distribute", "", "All Files (*.*)")
        if filepath:
            self.txt_send_path.setText(filepath)

    def send_file_to_students(self):
        filepath = self.txt_send_path.text().strip()
        if not filepath or not os.path.exists(filepath):
            QMessageBox.warning(self, "Invalid File", "Please select a valid file to send.")
            return
            
        target_sel = self.combo_target_class.currentText()
        target_class = "All" if target_sel == "All Connected Students" else target_sel.replace("Class: ", "").strip()
        
        filename = os.path.basename(filepath)
        size_kb = os.path.getsize(filepath) / 1024.0
        
        self.log_output.append(f"[{datetime.now().strftime('%H:%M:%S')}] Preparing to send '{filename}' ({size_kb:.1f} KB) to {target_sel}...")
        
        import asyncio
        asyncio.run_coroutine_threadsafe(
            self.server.distribute_file(filepath, target_class),
            self.loop
        )
        
        self.log_output.append(f"[{datetime.now().strftime('%H:%M:%S')}] Distribution packet dispatched successfully.")
        QMessageBox.information(self, "File Dispatched", f"File '{filename}' has been dispatched to {target_sel}.")

    def load_submissions(self):
        """Scans the ~/Documents/VisionDesk/Submissions directory and populates table."""
        submissions = []
        if os.path.exists(self.base_submissions_dir):
            for root, dirs, files in os.walk(self.base_submissions_dir):
                for f in files:
                    full_path = os.path.join(root, f)
                    rel_path = os.path.relpath(full_path, self.base_submissions_dir)
                    parts = rel_path.split(os.sep)
                    
                    s_class = parts[0] if len(parts) > 2 else "General"
                    s_name = parts[1] if len(parts) > 2 else (parts[0] if len(parts) > 1 else "Unknown")
                    
                    mtime = os.path.getmtime(full_path)
                    dt_str = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S")
                    size_str = f"{os.path.getsize(full_path) / 1024.0:.1f} KB"
                    
                    submissions.append({
                        "name": s_name,
                        "class": s_class,
                        "filename": f,
                        "size": size_str,
                        "time": dt_str,
                        "path": full_path,
                        "mtime": mtime
                    })
                    
        # Sort newest first
        submissions.sort(key=lambda x: x["mtime"], reverse=True)
        
        self.table_sub.setRowCount(len(submissions))
        for row, sub in enumerate(submissions):
            item_name = QTableWidgetItem(sub["name"])
            item_name.setData(Qt.UserRole, sub["path"]) # Store full path
            
            self.table_sub.setItem(row, 0, item_name)
            self.table_sub.setItem(row, 1, QTableWidgetItem(sub["class"]))
            self.table_sub.setItem(row, 2, QTableWidgetItem(sub["filename"]))
            self.table_sub.setItem(row, 3, QTableWidgetItem(sub["size"]))
            self.table_sub.setItem(row, 4, QTableWidgetItem(sub["time"]))

    def open_submissions_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.base_submissions_dir))

    def open_selected_submission(self):
        row = self.table_sub.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Selection Required", "Please select a submission from the table.")
            return
            
        item = self.table_sub.item(row, 0)
        file_path = item.data(Qt.UserRole)
        if file_path and os.path.exists(file_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(file_path))
        else:
            QMessageBox.critical(self, "File Not Found", "The selected file no longer exists.")

    @Slot(dict)
    def on_file_submitted(self, info: dict):
        self.load_submissions()
        filename = info.get("filename", "")
        student = info.get("student_name", "")
        self.log_output.append(f"[{datetime.now().strftime('%H:%M:%S')}] Received submission '{filename}' from {student}.")
