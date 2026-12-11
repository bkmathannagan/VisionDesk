import ctypes
import logging

logger = logging.getLogger("InputSimulator")

# Windows user32.dll constants
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800

KEYEVENTF_KEYUP = 0x0002

class InputSimulator:
    def __init__(self):
        self.user32 = ctypes.windll.user32
        # Enable DPI awareness to ensure SetCursorPos works correctly with Windows scale factor settings
        try:
            self.user32.SetProcessDPIAware()
        except Exception:
            pass

    def mouse_move(self, x: int, y: int):
        """Moves cursor to absolute coordinates x, y."""
        try:
            self.user32.SetCursorPos(x, y)
        except Exception as e:
            logger.error(f"Error in SetCursorPos: {e}")

    def mouse_down(self, button: str, x: int, y: int):
        """Simulates mouse down at x, y."""
        try:
            self.mouse_move(x, y)
            flags = 0
            if button == "left":
                flags = MOUSEEVENTF_LEFTDOWN
            elif button == "right":
                flags = MOUSEEVENTF_RIGHTDOWN
            elif button == "middle":
                flags = MOUSEEVENTF_MIDDLEDOWN
                
            if flags:
                self.user32.mouse_event(flags, 0, 0, 0, 0)
        except Exception as e:
            logger.error(f"Error in mouse_down: {e}")

    def mouse_up(self, button: str, x: int, y: int):
        """Simulates mouse up at x, y."""
        try:
            self.mouse_move(x, y)
            flags = 0
            if button == "left":
                flags = MOUSEEVENTF_LEFTUP
            elif button == "right":
                flags = MOUSEEVENTF_RIGHTUP
            elif button == "middle":
                flags = MOUSEEVENTF_MIDDLEUP
                
            if flags:
                self.user32.mouse_event(flags, 0, 0, 0, 0)
        except Exception as e:
            logger.error(f"Error in mouse_up: {e}")

    def mouse_scroll(self, delta: int):
        """Simulates mouse scroll wheel. delta is positive for up, negative for down."""
        try:
            # delta is typically passed as degree/clicks. On Windows, 1 click is 120 units
            # PySide wheel events yield delta in 1/8 degrees. Standard step is 15 degrees = 120 units.
            self.user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, delta, 0)
        except Exception as e:
            logger.error(f"Error in mouse_scroll: {e}")

    def key_down(self, vk_code: int):
        """Simulates key down for virtual key code."""
        try:
            self.user32.keybd_event(vk_code, 0, 0, 0)
        except Exception as e:
            logger.error(f"Error in key_down: {e}")

    def key_up(self, vk_code: int):
        """Simulates key up for virtual key code."""
        try:
            self.user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)
        except Exception as e:
            logger.error(f"Error in key_up: {e}")
