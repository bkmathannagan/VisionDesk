import os
import sqlite3
import json
import csv
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple

DB_DIR = os.path.expanduser("~/.gemini/antigravity/database")
DB_PATH = os.path.join(DB_DIR, "school.db")

class DBManager:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self.init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self) -> None:
        """Initializes database schema."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            # Create Students table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS Students (
                    StudentID INTEGER PRIMARY KEY AUTOINCREMENT,
                    StudentName TEXT,
                    StudentClass TEXT,
                    ComputerName TEXT,
                    IPAddress TEXT,
                    MACAddress TEXT UNIQUE,
                    Status TEXT,
                    LastSeen TEXT
                )
            """)
            # Ensure StudentClass column exists for upgraded databases
            try:
                cursor.execute("ALTER TABLE Students ADD COLUMN StudentClass TEXT DEFAULT ''")
            except sqlite3.OperationalError:
                pass # Column already exists

            # Create Logs table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS Logs (
                    LogID INTEGER PRIMARY KEY AUTOINCREMENT,
                    StudentID INTEGER,
                    Action TEXT,
                    Timestamp TEXT,
                    FOREIGN KEY (StudentID) REFERENCES Students(StudentID) ON DELETE SET NULL
                )
            """)
            # Create Quizzes table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS Quizzes (
                    QuizID INTEGER PRIMARY KEY AUTOINCREMENT,
                    Question TEXT,
                    Options TEXT,
                    CorrectIndex INTEGER,
                    Timestamp TEXT
                )
            """)
            # Create QuizResponses table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS QuizResponses (
                    ResponseID INTEGER PRIMARY KEY AUTOINCREMENT,
                    QuizID INTEGER,
                    StudentID INTEGER,
                    SelectedIndex INTEGER,
                    IsCorrect INTEGER,
                    Timestamp TEXT,
                    FOREIGN KEY (QuizID) REFERENCES Quizzes(QuizID) ON DELETE CASCADE,
                    FOREIGN KEY (StudentID) REFERENCES Students(StudentID) ON DELETE SET NULL
                )
            """)
            # Create ChatMessages table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS ChatMessages (
                    MessageID INTEGER PRIMARY KEY AUTOINCREMENT,
                    StudentID INTEGER,
                    Sender TEXT,
                    Message TEXT,
                    Timestamp TEXT,
                    FOREIGN KEY (StudentID) REFERENCES Students(StudentID) ON DELETE SET NULL
                )
            """)
            conn.commit()

    def upsert_student(self, student_name: str, computer_name: str, ip_address: str, mac_address: str, status: str = "Online", student_class: str = "") -> int:
        """Inserts or updates a student in the database. Returns StudentID."""
        now_str = datetime.now().isoformat()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Check if student already exists by MAC
            cursor.execute("SELECT StudentID, StudentName, StudentClass, ComputerName, IPAddress, Status FROM Students WHERE MACAddress = ?", (mac_address,))
            row = cursor.fetchone()
            
            if row:
                student_id = row['StudentID']
                # Update info if changed
                cursor.execute("""
                    UPDATE Students 
                    SET StudentName = ?, StudentClass = ?, ComputerName = ?, IPAddress = ?, Status = ?, LastSeen = ?
                    WHERE StudentID = ?
                """, (student_name, student_class, computer_name, ip_address, status, now_str, student_id))
            else:
                cursor.execute("""
                    INSERT INTO Students (StudentName, StudentClass, ComputerName, IPAddress, MACAddress, Status, LastSeen)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (student_name, student_class, computer_name, ip_address, mac_address, status, now_str))
                student_id = cursor.lastrowid
                
            conn.commit()
            return student_id

    def update_student_status(self, mac_address: str, status: str) -> None:
        """Updates the online status and LastSeen for a student."""
        now_str = datetime.now().isoformat()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE Students 
                SET Status = ?, LastSeen = ?
                WHERE MACAddress = ?
            """, (status, now_str, mac_address))
            conn.commit()

    def set_all_students_offline(self) -> None:
        """Resets all student statuses to Offline (e.g. on teacher startup)."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE Students SET Status = 'Offline'")
            conn.commit()

    def log_event(self, action: str, student_id: Optional[int] = None, mac_address: Optional[str] = None) -> None:
        """Logs an action to the database."""
        now_str = datetime.now().isoformat()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Resolve student_id if mac_address is provided
            if student_id is None and mac_address is not None:
                cursor.execute("SELECT StudentID FROM Students WHERE MACAddress = ?", (mac_address,))
                row = cursor.fetchone()
                if row:
                    student_id = row['StudentID']
                    
            cursor.execute("""
                INSERT INTO Logs (StudentID, Action, Timestamp)
                VALUES (?, ?, ?)
            """, (student_id, action, now_str))
            conn.commit()

    def get_all_students(self) -> List[Dict[str, Any]]:
        """Returns all students."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM Students ORDER BY Status DESC, StudentName ASC")
            return [dict(row) for row in cursor.fetchall()]

    def get_unique_classes(self) -> List[str]:
        """Returns distinct non-empty class names from the database."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT StudentClass FROM Students WHERE StudentClass IS NOT NULL AND StudentClass != '' ORDER BY StudentClass ASC")
            return [row[0] for row in cursor.fetchall()]

    def get_logs(self, limit: int = 500, class_filter: str = "All") -> List[Dict[str, Any]]:
        """Returns logs with student details, optionally filtered by class."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if class_filter and class_filter != "All":
                cursor.execute("""
                    SELECT l.LogID, l.Action, l.Timestamp, s.StudentName, s.StudentClass, s.ComputerName, s.IPAddress 
                    FROM Logs l
                    LEFT JOIN Students s ON l.StudentID = s.StudentID
                    WHERE s.StudentClass = ?
                    ORDER BY l.Timestamp DESC
                    LIMIT ?
                """, (class_filter, limit))
            else:
                cursor.execute("""
                    SELECT l.LogID, l.Action, l.Timestamp, s.StudentName, s.StudentClass, s.ComputerName, s.IPAddress 
                    FROM Logs l
                    LEFT JOIN Students s ON l.StudentID = s.StudentID
                    ORDER BY l.Timestamp DESC
                    LIMIT ?
                """, (limit,))
            return [dict(row) for row in cursor.fetchall()]

    def export_attendance_csv(self, file_path: str, class_filter: str = "All") -> int:
        """Exports student attendance roster to a CSV file. Returns count of rows exported."""
        students = self.get_all_students()
        if class_filter and class_filter != "All":
            students = [s for s in students if (s.get('StudentClass') or "") == class_filter]
            
        with open(file_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(["Student ID", "Student Name", "Class / Section", "Computer Name", "IP Address", "Status", "Last Seen"])
            for s in students:
                dt_str = s.get('LastSeen') or ""
                try:
                    dt = datetime.fromisoformat(dt_str)
                    dt_str = dt.strftime("%Y-%m-%d %H:%M:%S")
                except Exception:
                    pass
                writer.writerow([
                    s.get('StudentID', ''),
                    s.get('StudentName', ''),
                    s.get('StudentClass', ''),
                    s.get('ComputerName', ''),
                    s.get('IPAddress', ''),
                    s.get('Status', ''),
                    dt_str
                ])
        return len(students)

    def export_logs_csv(self, file_path: str, class_filter: str = "All") -> int:
        """Exports activity logs to a CSV file. Returns count of rows exported."""
        logs = self.get_logs(limit=2000, class_filter=class_filter)
        with open(file_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(["Log ID", "Timestamp", "Student Name", "Class / Section", "Computer Name", "IP Address", "Action"])
            for log in logs:
                dt_str = log.get('Timestamp') or ""
                try:
                    dt = datetime.fromisoformat(dt_str)
                    dt_str = dt.strftime("%Y-%m-%d %H:%M:%S")
                except Exception:
                    pass
                writer.writerow([
                    log.get('LogID', ''),
                    dt_str,
                    log.get('StudentName', 'System'),
                    log.get('StudentClass', ''),
                    log.get('ComputerName', ''),
                    log.get('IPAddress', ''),
                    log.get('Action', '')
                ])
        return len(logs)

    def clear_logs(self) -> None:
        """Clears all logs."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM Logs")
            conn.commit()

    def create_quiz(self, question: str, options: List[str], correct_index: int) -> int:
        """Creates a quiz in the database. Returns QuizID."""
        now_str = datetime.now().isoformat()
        options_str = json.dumps(options)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO Quizzes (Question, Options, CorrectIndex, Timestamp)
                VALUES (?, ?, ?, ?)
            """, (question, options_str, correct_index, now_str))
            conn.commit()
            return cursor.lastrowid

    def submit_response(self, quiz_id: int, mac_address: str, selected_index: int) -> Tuple[bool, int]:
        """Saves a quiz response. Returns (is_correct, student_id)."""
        now_str = datetime.now().isoformat()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Get Student ID
            cursor.execute("SELECT StudentID FROM Students WHERE MACAddress = ?", (mac_address,))
            student_row = cursor.fetchone()
            if not student_row:
                raise ValueError(f"Student with MAC {mac_address} not found")
            student_id = student_row['StudentID']
            
            # Get Correct Index of Quiz
            cursor.execute("SELECT CorrectIndex FROM Quizzes WHERE QuizID = ?", (quiz_id,))
            quiz_row = cursor.fetchone()
            if not quiz_row:
                raise ValueError(f"Quiz with ID {quiz_id} not found")
            correct_index = quiz_row['CorrectIndex']
            
            is_correct = 1 if (selected_index == correct_index) else 0
            
            # Upsert response (if student resubmits or first time)
            cursor.execute("SELECT ResponseID FROM QuizResponses WHERE QuizID = ? AND StudentID = ?", (quiz_id, student_id))
            resp_row = cursor.fetchone()
            
            if resp_row:
                cursor.execute("""
                    UPDATE QuizResponses 
                    SET SelectedIndex = ?, IsCorrect = ?, Timestamp = ?
                    WHERE ResponseID = ?
                """, (selected_index, is_correct, now_str, resp_row['ResponseID']))
            else:
                cursor.execute("""
                    INSERT INTO QuizResponses (QuizID, StudentID, SelectedIndex, IsCorrect, Timestamp)
                    VALUES (?, ?, ?, ?, ?)
                """, (quiz_id, student_id, selected_index, is_correct, now_str))
                
            conn.commit()
            return bool(is_correct), student_id

    def get_quiz_results(self, quiz_id: int) -> List[Dict[str, Any]]:
        """Returns all student responses for a quiz."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT r.SelectedIndex, r.IsCorrect, r.Timestamp, s.StudentName, s.ComputerName, s.IPAddress
                FROM QuizResponses r
                JOIN Students s ON r.StudentID = s.StudentID
                WHERE r.QuizID = ?
                ORDER BY s.StudentName ASC
            """, (quiz_id,))
            return [dict(row) for row in cursor.fetchall()]

    def get_past_quizzes(self) -> List[Dict[str, Any]]:
        """Returns a list of all quizzes created."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM Quizzes ORDER BY Timestamp DESC")
            rows = cursor.fetchall()
            results = []
            for row in rows:
                  d = dict(row)
                  d['Options'] = json.loads(d['Options'])
                  results.append(d)
            return results

    def create_chat_message(self, mac_address: str, sender: str, message: str) -> None:
        """Saves a chat message between teacher and student in the DB."""
        now_str = datetime.now().isoformat()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT StudentID FROM Students WHERE MACAddress = ?", (mac_address,))
            row = cursor.fetchone()
            if not row:
                return
            student_id = row[0]
            
            cursor.execute("""
                INSERT INTO ChatMessages (StudentID, Sender, Message, Timestamp)
                VALUES (?, ?, ?, ?)
            """, (student_id, sender, message, now_str))
            conn.commit()

    def get_chat_history(self, mac_address: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Retrieves message history for a specific student MAC."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT CM.Sender, CM.Message, CM.Timestamp
                FROM ChatMessages CM
                JOIN Students S ON CM.StudentID = S.StudentID
                WHERE S.MACAddress = ?
                ORDER BY CM.MessageID ASC
                LIMIT ?
            """, (mac_address, limit))
            rows = cursor.fetchall()
            return [{"Sender": r[0], "Message": r[1], "Timestamp": r[2]} for r in rows]
