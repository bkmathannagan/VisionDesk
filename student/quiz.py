import logging
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog, QLabel, QRadioButton, QPushButton, QVBoxLayout, 
    QHBoxLayout, QButtonGroup, QFrame, QStyle
)

logger = logging.getLogger("StudentQuiz")

STYLE_SHEET = """
QDialog {
    background-color: #121214;
    border: 2px solid #00adb5;
    border-radius: 12px;
}
QLabel {
    color: #e2e2e4;
}
QRadioButton {
    color: #ffffff;
    font-size: 14px;
    padding: 8px;
    spacing: 10px;
}
QRadioButton::indicator {
    width: 18px;
    height: 18px;
    border-radius: 10px;
    border: 2px solid #2d2d37;
}
QRadioButton::indicator:checked {
    background-color: #00adb5;
    border: 2px solid #00cbd3;
}
QPushButton {
    background-color: #00adb5;
    color: #ffffff;
    border: 1px solid #00cbd3;
    border-radius: 8px;
    padding: 10px 20px;
    font-weight: bold;
    font-size: 14px;
}
QPushButton:hover {
    background-color: #00cbd3;
}
QPushButton:disabled {
    background-color: #2c2c35;
    border: 1px solid #3e3e4a;
    color: #80808a;
}
"""

class QuizDialog(QDialog):
    def __init__(self, question: str, options: list, parent=None):
        super().__init__(parent)
        self.question = question
        self.options = options
        self.selected_index = -1
        
        self.setWindowTitle("Classroom Quiz")
        self.setWindowFlags(
            Qt.Dialog |
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint
        )
        self.setFixedSize(500, 360)
        self.setStyleSheet(STYLE_SHEET)
        
        # Override close events to prevent exit
        self.shortcut_esc = QShortcut(QKeySequence("Escape"), self)
        self.shortcut_esc.activated.connect(self.prevent_close)
        
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(20)
        
        # Title Header
        title = QLabel("Classroom Quiz")
        title.setFont(QFont("Segoe UI", 16, QFont.Bold))
        title.setStyleSheet("color: #00adb5;")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        
        # Question label
        lbl_q = QLabel(self.question)
        lbl_q.setFont(QFont("Segoe UI", 12, QFont.Bold))
        lbl_q.setWordWrap(True)
        layout.addWidget(lbl_q)
        
        # Options Group
        self.btn_group = QButtonGroup(self)
        self.btn_group.buttonClicked.connect(self.on_option_selected)
        
        options_layout = QVBoxLayout()
        options_layout.setSpacing(8)
        
        for idx, opt_text in enumerate(self.options):
            radio = QRadioButton(opt_text)
            self.btn_group.addButton(radio, idx)
            options_layout.addWidget(radio)
            
        layout.addLayout(options_layout)
        layout.addStretch()
        
        # Submit Button
        self.btn_submit = QPushButton("Submit Answer")
        self.btn_submit.setEnabled(False)
        self.btn_submit.clicked.connect(self.handle_submit)
        
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.addWidget(self.btn_submit)
        btn_row.addStretch()
        layout.addLayout(btn_row)
        
        self.setLayout(layout)

    def on_option_selected(self, button):
        self.btn_submit.setEnabled(True)

    def handle_submit(self):
        self.selected_index = self.btn_group.checkedId()
        self.accept()

    def prevent_close(self):
        logger.info("Prevented student from pressing Escape to exit Quiz.")

    def keyPressEvent(self, event):
        # Override Escape key to prevent closing
        if event.key() == Qt.Key_Escape:
            event.ignore()
        else:
            super().keyPressEvent(event)

    def reject(self):
        # Prevent rejection (closing window via Alt+F4 etc.)
        pass
