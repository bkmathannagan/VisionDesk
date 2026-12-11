import cv2
import mss
import numpy as np
from PIL import ImageGrab
import logging
from typing import Tuple, Optional

logger = logging.getLogger("ScreenCapturer")

class ScreenCapturer:
    def __init__(self):
        try:
            self._sct = mss.mss()
            self._mss_available = True
        except Exception as e:
            logger.warning(f"Failed to initialize mss (will use Pillow fallback): {e}")
            self._sct = None
            self._mss_available = False

    def get_monitors_count(self) -> int:
        """Returns the number of connected monitors."""
        if self._mss_available and self._sct:
            try:
                return len(self._sct.monitors) - 1
            except Exception:
                pass
        return 1  # Fallback to single primary monitor

    def capture_frame(self, monitor_index: int = 1, size: Optional[Tuple[int, int]] = None, quality: int = 60) -> bytes:
        """
        Captures a screenshot of the specified monitor, resizes it if needed, and encodes it as JPEG.
        Tries Pillow ImageGrab first (most reliable across Windows DPI scales and desktops),
        falling back to mss, and finally falls back to generating a dummy placeholder image.
        """
        frame_bgr = None
        
        # 1. Try Pillow ImageGrab first (Primary / All screens)
        try:
            img = ImageGrab.grab(all_screens=False)
            frame_rgb = np.array(img)
            if frame_rgb.ndim == 3 and frame_rgb.shape[2] >= 3:
                frame_bgr = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2BGR)
        except Exception as e:
            logger.debug(f"Pillow ImageGrab failed: {e}")

        # 2. Try mss as secondary capture method
        if frame_bgr is None and self._mss_available and self._sct:
            try:
                monitors = self._sct.monitors
                if len(monitors) > 0:
                    # Index 1 is primary monitor in mss, index 0 is bounding rectangle of all monitors
                    idx = monitor_index if (0 < monitor_index < len(monitors)) else (1 if len(monitors) > 1 else 0)
                    monitor = monitors[idx]
                    screenshot = self._sct.grab(monitor)
                    frame_bgra = np.array(screenshot)
                    frame_bgr = cv2.cvtColor(frame_bgra, cv2.COLOR_BGRA2BGR)
            except Exception as e:
                logger.warning(f"mss screen capture failed: {e}")
                if "BitBlt" in str(e) or "graphics function failed" in str(e):
                    self._mss_available = False
                
        # 3. Fallback to generating a dummy placeholder image (prevent client crashes in headless environments)
        if frame_bgr is None:
            logger.debug("Generating dummy screen placeholder.")
            frame_bgr = self._generate_dummy_placeholder()
                
        # 4. Resize if a target size is specified
        if size:
            target_width, target_height = size
            if target_width > 0 and target_height > 0:
                frame_bgr = cv2.resize(frame_bgr, (target_width, target_height), interpolation=cv2.INTER_AREA)
                
        # 5. Encode as JPEG
        success, jpeg_bytes = cv2.imencode('.jpg', frame_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
        if not success:
            raise RuntimeError("JPEG compression failed")
            
        return jpeg_bytes.tobytes()

    def _generate_dummy_placeholder(self) -> np.ndarray:
        """Generates a styled placeholder image using OpenCV."""
        width, height = 640, 480
        img = np.zeros((height, width, 3), dtype=np.uint8)
        # Fill with slate gray color
        img[:] = (34, 34, 42)  # BGR format
        
        # Add text labels
        cv2.putText(img, "Screen Capture Unavailable", (80, 220), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (181, 173, 0), 2, cv2.LINE_AA)
        cv2.putText(img, "[Headless / Desktop Locked]", (140, 260), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (138, 128, 128), 1, cv2.LINE_AA)
        return img

    def close(self):
        if self._sct:
            try:
                self._sct.close()
            except Exception:
                pass
            self._sct = None
