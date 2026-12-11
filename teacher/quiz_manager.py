import logging
import asyncio
from typing import Dict, List, Any, Optional
from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtGui import QFont, QColor
from PySide6.QtWidgets import (
    QDialog, QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QGridLayout, QTableWidget, QTableWidgetItem, QHeaderView, QLineEdit,
    QComboBox, QTextEdit, QTabWidget, QGroupBox, QMessageBox
)
from common.models import DBManager
from teacher.network import TeacherServer

logger = logging.getLogger("TeacherQuizManager")

class QuizManagerDialog(QDialog):
    def __init__(self, db_manager: DBManager, server: TeacherServer, loop: asyncio.AbstractEventLoop, network_bridge, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.server = server
        self.loop = loop
        self.network_bridge = network_bridge
        
        self.active_quiz_id: Optional[int] = None
        self.active_question = ""
        self.active_options: List[str] = []
        self.active_correct_idx = -1
        
        self.setWindowTitle("Classroom Quiz & Attendance")
        self.resize(900, 600)
        self.setStyleSheet(parent.styleSheet() if parent else "")
        
        self.init_ui()
        
        # Connect to network bridge quiz response signal
        self.network_bridge.quiz_response.connect(self.on_quiz_response_received)

    def init_ui(self):
        main_layout = QVBoxLayout()
        
        self.tabs = QTabWidget()
        
        # TAB 1: Active Quiz & Live Submissions
        tab_active = QWidget()
        active_layout = QHBoxLayout()
        
        # Left Panel: Quiz Creator Form
        left_panel = QGroupBox("Quiz Creator")
        left_panel.setFixedWidth(360)
        creator_layout = QVBoxLayout()
        creator_layout.setSpacing(10)
        
        creator_layout.addWidget(QLabel("Question:"))
        self.txt_question = QTextEdit()
        self.txt_question.setPlaceholderText("Enter the question here...")
        self.txt_question.setFixedHeight(70)
        creator_layout.addWidget(self.txt_question)
        
        creator_layout.addWidget(QLabel("Option A:"))
        self.txt_opt_a = QLineEdit()
        self.txt_opt_a.setPlaceholderText("Answer choice A")
        creator_layout.addWidget(self.txt_opt_a)
        
        creator_layout.addWidget(QLabel("Option B:"))
        self.txt_opt_b = QLineEdit()
        self.txt_opt_b.setPlaceholderText("Answer choice B")
        creator_layout.addWidget(self.txt_opt_b)
        
        creator_layout.addWidget(QLabel("Option C:"))
        self.txt_opt_c = QLineEdit()
        self.txt_opt_c.setPlaceholderText("Answer choice C")
        creator_layout.addWidget(self.txt_opt_c)
        
        creator_layout.addWidget(QLabel("Option D:"))
        self.txt_opt_d = QLineEdit()
        self.txt_opt_d.setPlaceholderText("Answer choice D")
        creator_layout.addWidget(self.txt_opt_d)
        
        row_correct = QHBoxLayout()
        row_correct.addWidget(QLabel("Correct Choice:"))
        self.combo_correct = QComboBox()
        self.combo_correct.addItems(["A", "B", "C", "D"])
        row_correct.addWidget(self.combo_correct)
        creator_layout.addLayout(row_correct)
        
        creator_layout.addSpacing(10)
        
        self.btn_launch = QPushButton("Launch Quiz")
        self.btn_launch.setObjectName("btn-start-broadcast") # Cyan accent
        self.btn_launch.clicked.connect(self.launch_quiz)
        creator_layout.addWidget(self.btn_launch)
        
        self.btn_end = QPushButton("End Quiz")
        self.btn_end.setObjectName("btn-stop-broadcast") # Red accent
        self.btn_end.setEnabled(False)
        self.btn_end.clicked.connect(self.end_quiz)
        creator_layout.addWidget(self.btn_end)
        
        creator_layout.addStretch()
        left_panel.setLayout(creator_layout)
        active_layout.addWidget(left_panel)
        
        # Right Panel: Real-time Results Board
        right_panel = QGroupBox("Real-time Submissions")
        board_layout = QVBoxLayout()
        board_layout.setSpacing(10)
        
        # Stats overview row
        stats_layout = QHBoxLayout()
        self.lbl_stats_responses = QLabel("Responses: 0 / 0 (0%)")
        self.lbl_stats_responses.setFont(QFont("Segoe UI", 9, QFont.Bold))
        self.lbl_stats_correct = QLabel("Correct: 0 (0%)")
        self.lbl_stats_correct.setFont(QFont("Segoe UI", 9, QFont.Bold))
        stats_layout.addWidget(self.lbl_stats_responses)
        stats_layout.addWidget(self.lbl_stats_correct)
        board_layout.addLayout(stats_layout)
        
        # Live Table
        self.table_active = QTableWidget()
        self.table_active.setColumnCount(4)
        self.table_active.setHorizontalHeaderLabels(["Student Name", "Computer", "Answer Given", "Status"])
        self.table_active.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        board_layout.addWidget(self.table_active)
        
        right_panel.setLayout(board_layout)
        active_layout.addWidget(right_panel)
        
        tab_active.setLayout(active_layout)
        self.tabs.addTab(tab_active, "Active Quiz")
        
        # TAB 2: History
        tab_history = QWidget()
        history_layout = QHBoxLayout()
        
        # Left Panel: Past Quizzes List
        left_hist = QGroupBox("Past Quizzes")
        left_hist.setFixedWidth(300)
        lh_layout = QVBoxLayout()
        self.table_past_quizzes = QTableWidget()
        self.table_past_quizzes.setColumnCount(2)
        self.table_past_quizzes.setHorizontalHeaderLabels(["Date", "Question"])
        self.table_past_quizzes.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table_past_quizzes.verticalHeader().setVisible(False)
        self.table_past_quizzes.cellClicked.connect(self.load_past_quiz_details)
        lh_layout.addWidget(self.table_past_quizzes)
        left_hist.setLayout(lh_layout)
        history_layout.addWidget(left_hist)
        
        # Right Panel: Results display
        right_hist = QGroupBox("Selected Quiz Results")
        rh_layout = QVBoxLayout()
        
        self.lbl_hist_question = QLabel("Select a quiz from the list to view results.")
        self.lbl_hist_question.setWordWrap(True)
        self.lbl_hist_question.setFont(QFont("Segoe UI", 10, QFont.Bold))
        rh_layout.addWidget(self.lbl_hist_question)
        
        self.table_past_results = QTableWidget()
        self.table_past_results.setColumnCount(3)
        self.table_past_results.setHorizontalHeaderLabels(["Student", "Answer Given", "Is Correct"])
        self.table_past_results.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        rh_layout.addWidget(self.table_past_results)
        
        right_hist.setLayout(rh_layout)
        history_layout.addWidget(right_hist)
        
        tab_history.setLayout(history_layout)
        self.tabs.addTab(tab_history, "Quiz History")
        
        main_layout.addWidget(self.tabs)
        
        # Close button
        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.close)
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.addWidget(btn_close)
        main_layout.addLayout(btn_row)
        
        self.setLayout(main_layout)
        
        # Load history initially
        self.load_past_quizzes()

    def load_past_quizzes(self):
        quizzes = self.db_manager.get_past_quizzes()
        self.table_past_quizzes.setRowCount(len(quizzes))
        for row, q in enumerate(quizzes):
            # Parse Date
            try:
                date_str = q['Timestamp'].split('T')[0]
            except Exception:
                date_str = q['Timestamp']
                
            item_date = QTableWidgetItem(date_str)
            item_date.setData(Qt.UserRole, q['QuizID']) # Store quiz id
            self.table_past_quizzes.setItem(row, 0, item_date)
            self.table_past_quizzes.setItem(row, 1, QTableWidgetItem(q['Question']))

    def load_past_quiz_details(self, row, col):
        quiz_item = self.table_past_quizzes.item(row, 0)
        if not quiz_item:
            return
            
        quiz_id = quiz_item.data(Qt.UserRole)
        quizzes = self.db_manager.get_past_quizzes()
        selected_quiz = next((q for q in quizzes if q['QuizID'] == quiz_id), None)
        
        if not selected_quiz:
            return
            
        # Display Question text
        self.lbl_hist_question.setText(f"Q: {selected_quiz['Question']}\nCorrect Answer: {selected_quiz['Options'][selected_quiz['CorrectIndex']]}")
        
        # Load results
        results = self.db_manager.get_quiz_results(quiz_id)
        self.table_past_results.setRowCount(len(results))
        for idx, r in enumerate(results):
            self.table_past_results.setItem(idx, 0, QTableWidgetItem(r['StudentName']))
            # Answer given
            ans_idx = r['SelectedIndex']
            try:
                ans_text = selected_quiz['Options'][ans_idx]
            except Exception:
                ans_text = f"Choice #{ans_idx}"
            self.table_past_results.setItem(idx, 1, QTableWidgetItem(ans_text))
            
            # Correct status
            is_correct = r['IsCorrect'] == 1
            lbl_status = QTableWidgetItem("Yes" if is_correct else "No")
            lbl_status.setForeground(QColor("green") if is_correct else QColor("red"))
            self.table_past_results.setItem(idx, 2, lbl_status)

    def launch_quiz(self):
        """Launches a new quiz and broadcasts it to students."""
        question = self.txt_question.toPlainText().strip()
        opts = [
            self.txt_opt_a.text().strip(),
            self.txt_opt_b.text().strip(),
            self.txt_opt_c.text().strip(),
            self.txt_opt_d.text().strip()
        ]
        
        # Validate inputs
        if not question or not all(opts):
            QMessageBox.warning(self, "Validation Error", "Please fill in the question and all four choices.")
            return
            
        correct_index = self.combo_correct.currentIndex()
        
        # Save to database
        self.active_quiz_id = self.db_manager.create_quiz(
            question=question,
            options=opts,
            correct_index=correct_index
        )
        self.active_question = question
        self.active_options = opts
        self.active_correct_idx = correct_index
        
        # Send via TCP server
        asyncio.run_coroutine_threadsafe(
            self.server.broadcast_quiz(self.active_quiz_id, question, opts),
            self.loop
        )
        
        logger.info(f"Quiz launched. ID: {self.active_quiz_id}")
        self.db_manager.log_event(f"Quiz Launched: {question[:30]}...")
        
        # Update UI Controls
        self.btn_launch.setEnabled(False)
        self.btn_end.setEnabled(True)
        
        # Initialize results table
        self.setup_live_table()

    def setup_live_table(self):
        """Populates the live responses table with all currently connected active sessions."""
        self.table_active.setRowCount(0)
        sessions = list(self.server.sessions.values())
        self.table_active.setRowCount(len(sessions))
        
        for idx, s in enumerate(sessions):
            self.table_active.setItem(idx, 0, QTableWidgetItem(s.student_name))
            self.table_active.setItem(idx, 1, QTableWidgetItem(s.computer_name))
            self.table_active.setItem(idx, 2, QTableWidgetItem("-")) # Answer
            
            status_item = QTableWidgetItem("Pending")
            status_item.setForeground(QColor("gray"))
            self.table_active.setItem(idx, 3, status_item)
            
            # Store MAC on first item row for lookup
            self.table_active.item(idx, 0).setData(Qt.UserRole, s.mac_address)
            
        self.update_live_stats()

    def update_live_stats(self):
        total = self.table_active.rowCount()
        responses = 0
        corrects = 0
        
        for idx in range(total):
            status = self.table_active.item(idx, 3).text()
            if status != "Pending":
                responses += 1
                if status == "Correct":
                    corrects += 1
                    
        percent = int(responses / total * 100) if total > 0 else 0
        correct_percent = int(corrects / responses * 100) if responses > 0 else 0
        
        self.lbl_stats_responses.setText(f"Responses: {responses} / {total} ({percent}%)")
        self.lbl_stats_correct.setText(f"Correct: {corrects} ({correct_percent}%)")

    @Slot(str, int, int, bool)
    def on_quiz_response_received(self, mac: str, quiz_id: int, selected_index: int, is_correct: bool):
        """Triggered via Qt Signal when student responds. Updates the live table."""
        if not self.active_quiz_id or quiz_id != self.active_quiz_id:
            return
            
        # Find row by MAC address
        for idx in range(self.table_active.rowCount()):
            mac_item = self.table_active.item(idx, 0)
            if mac_item and mac_item.data(Qt.UserRole) == mac:
                # Answer text
                try:
                    ans_text = self.active_options[selected_index]
                except Exception:
                    ans_text = f"Choice #{selected_index}"
                self.table_active.setItem(idx, 2, QTableWidgetItem(ans_text))
                
                # Correctness Status
                status_item = QTableWidgetItem("Correct" if is_correct else "Incorrect")
                status_item.setForeground(QColor("green") if is_correct else QColor("red"))
                self.table_active.setItem(idx, 3, status_item)
                
                break
                
        self.update_live_stats()

    def end_quiz(self):
        """Ends the active quiz, forcing student dialogs to close."""
        if self.active_quiz_id:
            asyncio.run_coroutine_threadsafe(
                self.server.end_active_quiz(),
                self.loop
            )
            logger.info("Quiz ended by teacher.")
            self.db_manager.log_event("Quiz Closed")
            
        self.active_quiz_id = None
        self.btn_launch.setEnabled(True)
        self.btn_end.setEnabled(False)
        
        # Refresh history tab since a new quiz was fully run
        self.load_past_quizzes()
        
        QMessageBox.information(self, "Quiz Finished", "The quiz has been successfully completed. Results have been archived.")
