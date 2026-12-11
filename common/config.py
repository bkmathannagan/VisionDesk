import os
import json

CONFIG_DIR = os.path.expanduser("~/.gemini/antigravity/config")
os.makedirs(CONFIG_DIR, exist_ok=True)

TEACHER_CONFIG_PATH = os.path.join(CONFIG_DIR, "teacher_config.json")
STUDENT_CONFIG_PATH = os.path.join(CONFIG_DIR, "student_config.json")

DEFAULT_TEACHER_CONFIG = {
    "teacher_name": "Teacher",
    "classroom_name": "Computer Lab",
    "fps": 5,
    "jpeg_quality": 60,
    "thumbnail_size": [320, 240],
    "broadcast_monitor": 0,
    "theme": "dark",
    "password": "admin"
}

DEFAULT_STUDENT_CONFIG = {
    "student_name": "",
    "student_class": "",
    "teacher_ip": "auto",
    "auto_connect": True,
    "auto_start": True,
    "reconnect_interval": 5
}

def load_teacher_config() -> dict:
    if os.path.exists(TEACHER_CONFIG_PATH):
        try:
            with open(TEACHER_CONFIG_PATH, "r", encoding="utf-8") as f:
                config = json.load(f)
                # Merge with defaults in case of missing keys
                return {**DEFAULT_TEACHER_CONFIG, **config}
        except Exception:
            return DEFAULT_TEACHER_CONFIG.copy()
    return DEFAULT_TEACHER_CONFIG.copy()

def save_teacher_config(config: dict) -> None:
    try:
        with open(TEACHER_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=4)
    except Exception as e:
        print(f"Failed to save teacher config: {e}")

def load_student_config() -> dict:
    if os.path.exists(STUDENT_CONFIG_PATH):
        try:
            with open(STUDENT_CONFIG_PATH, "r", encoding="utf-8") as f:
                config = json.load(f)
                return {**DEFAULT_STUDENT_CONFIG, **config}
        except Exception:
            return DEFAULT_STUDENT_CONFIG.copy()
    return DEFAULT_STUDENT_CONFIG.copy()

def save_student_config(config: dict) -> None:
    try:
        with open(STUDENT_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=4)
    except Exception as e:
        print(f"Failed to save student config: {e}")

def get_resource_path(relative_path: str) -> str:
    """Get absolute path to resource, works for dev and for PyInstaller."""
    import sys
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), relative_path)
