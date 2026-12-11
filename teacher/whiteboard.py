import sys
import logging
import os
from PySide6.QtCore import Qt, Signal, Slot, QPoint, QRect, QLine
from PySide6.QtGui import QPainter, QPen, QColor, QPixmap, QImage, QFont, QCursor, QRegion, QPolygon
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QColorDialog, 
    QSpinBox, QLabel, QFrame, QDialog, QApplication, QFileDialog, QInputDialog, QLineEdit, QComboBox
)

logger = logging.getLogger("WhiteboardOverlay")

class WhiteboardOverlay(QWidget):
    """Overlay window for freehand drawing, geometric shapes, text annotations, and desktop overlay during screen broadcasts."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.FramelessWindowHint | 
            Qt.WindowStaysOnTopHint | 
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        
        screen = QApplication.primaryScreen()
        if screen:
            self.setGeometry(screen.geometry())
            
        self.drawing = False
        self.last_point = QPoint()
        self.start_point = QPoint()
        self.current_point = QPoint()
        self.toolbar = None
        
        # Modes: "desktop" (screen overlay) or "whiteboard" (solid white canvas)
        self.canvas_mode = "desktop"
        
        # Active tool: "draw", "eraser", "line", "rect", "ellipse", "arrow", "text"
        self.active_tool = "draw"
        
        # Current drawing properties
        self.pen_color = QColor(255, 40, 0, 230) # Default vibrant red
        self.pen_width = 4
        
        # Pixmap buffer for drawings
        self.buffer = QPixmap(self.size())
        self.buffer.fill(Qt.transparent)
        
        # Enable drawing mode by default
        self.set_drawing_enabled(True)

    def update_input_mask(self):
        """Cuts out a hole in the overlay's input region where the toolbar is located so clicks hit toolbar controls."""
        if not self.toolbar or not self.toolbar.isVisible():
            self.clearMask()
            return
            
        full_region = QRegion(self.rect())
        tb_geo = self.toolbar.geometry()
        local_tb_rect = QRect(
            self.mapFromGlobal(tb_geo.topLeft()),
            tb_geo.size()
        )
        mask = full_region.subtracted(QRegion(local_tb_rect))
        self.setMask(mask)

    def set_canvas_mode(self, mode: str):
        """Toggles between 'desktop' (overlay over desktop) and 'whiteboard' (solid white canvas)."""
        self.canvas_mode = mode
        self.update()

    def set_tool(self, tool: str):
        """Sets the active tool ('draw', 'eraser', 'line', 'rect', 'ellipse', 'arrow', 'text')."""
        self.active_tool = tool
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() > self.buffer.width() or event.size().height() > self.buffer.height():
            new_buffer = QPixmap(event.size())
            new_buffer.fill(Qt.transparent)
            painter = QPainter(new_buffer)
            painter.drawPixmap(0, 0, self.buffer)
            painter.end()
            self.buffer = new_buffer
        self.update_input_mask()

    def set_drawing_enabled(self, enabled: bool):
        """Toggles input transparent state so user can draw or click through."""
        self.setAttribute(Qt.WA_TransparentForMouseEvents, not enabled)
        self.setWindowFlag(Qt.WindowTransparentForInput, not enabled)
        # Force PySide6 / Win32 native window handle update
        self.setWindowFlags(self.windowFlags())
        
        self.show()
        if enabled:
            self.raise_()
            self.activateWindow()
            if self.toolbar:
                self.toolbar.raise_()
                self.toolbar.activateWindow()
                self.update_input_mask()

    def clear_canvas(self):
        self.buffer.fill(Qt.transparent)
        self.update()

    def save_canvas_image(self):
        """Saves current whiteboard annotations to an image file."""
        filepath, _ = QFileDialog.getSaveFileName(
            self, 
            "Save Whiteboard Image", 
            os.path.expanduser("~/Pictures/whiteboard_annotation.png"), 
            "PNG Image (*.png);;JPEG Image (*.jpg)"
        )
        if filepath:
            try:
                # Create composition image matching full window size
                composite = QPixmap(self.size())
                if self.canvas_mode == "whiteboard":
                    composite.fill(Qt.white)
                else:
                    # Capture screen snapshot for background if in desktop mode
                    screen = QApplication.primaryScreen()
                    if screen:
                        composite = screen.grabWindow(0)
                    else:
                        composite.fill(Qt.white)
                
                # Draw buffer over composite
                painter = QPainter(composite)
                painter.drawPixmap(0, 0, self.buffer)
                painter.end()
                
                composite.save(filepath)
                logger.info(f"Whiteboard saved to {filepath}")
            except Exception as e:
                logger.error(f"Failed to save whiteboard image: {e}")

    def _draw_freehand(self, point: QPoint, is_move: bool = False):
        painter = QPainter(self.buffer)
        painter.setRenderHint(QPainter.Antialiasing)
        
        if self.active_tool == "eraser":
            painter.setCompositionMode(QPainter.CompositionMode_Clear)
            pen = QPen(Qt.transparent, self.pen_width * 6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        else:
            painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
            pen = QPen(self.pen_color, self.pen_width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            
        painter.setPen(pen)
        if is_move:
            painter.drawLine(self.last_point, point)
        else:
            painter.drawPoint(point)
        painter.end()
        self.update()

    def _commit_shape(self, start: QPoint, end: QPoint):
        """Draws the final shape into the persistent buffer pixmap."""
        painter = QPainter(self.buffer)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
        pen = QPen(self.pen_color, self.pen_width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        
        rect = QRect(start, end).normalized()
        
        if self.active_tool == "line":
            painter.drawLine(start, end)
        elif self.active_tool == "rect":
            painter.drawRect(rect)
        elif self.active_tool == "ellipse":
            painter.drawEllipse(rect)
        elif self.active_tool == "arrow":
            # Draw arrow line and head
            painter.drawLine(start, end)
            self._draw_arrow_head(painter, start, end)
            
        painter.end()
        self.update()

    def _draw_arrow_head(self, painter: QPainter, start: QPoint, end: QPoint):
        import math
        dx = end.x() - start.x()
        dy = end.y() - start.y()
        angle = math.atan2(dy, dx)
        arrow_size = max(12, self.pen_width * 3)
        
        p1 = QPoint(
            int(end.x() - arrow_size * math.cos(angle - math.pi / 6)),
            int(end.y() - arrow_size * math.sin(angle - math.pi / 6))
        )
        p2 = QPoint(
            int(end.x() - arrow_size * math.cos(angle + math.pi / 6)),
            int(end.y() - arrow_size * math.sin(angle + math.pi / 6))
        )
        polygon = QPolygon([end, p1, p2])
        painter.drawPolygon(polygon)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            pos_global = event.globalPosition().toPoint()
            if self.toolbar and self.toolbar.isVisible():
                if self.toolbar.geometry().contains(pos_global):
                    self.drawing = False
                    return
            
            pos = event.position().toPoint()
            self.drawing = True
            self.start_point = pos
            self.last_point = pos
            self.current_point = pos
            
            if self.active_tool == "text":
                text, ok = QInputDialog.getText(self, "Add Text Annotation", "Enter text to display:")
                if ok and text:
                    painter = QPainter(self.buffer)
                    painter.setRenderHint(QPainter.Antialiasing)
                    font = QFont("Segoe UI", self.pen_width * 3 + 8, QFont.Bold)
                    painter.setFont(font)
                    painter.setPen(QPen(self.pen_color))
                    painter.drawText(pos, text)
                    painter.end()
                    self.update()
                self.drawing = False
            elif self.active_tool in ("draw", "eraser"):
                self._draw_freehand(pos, is_move=False)

    def mouseMoveEvent(self, event):
        if (event.buttons() & Qt.LeftButton) and self.drawing:
            pos_global = event.globalPosition().toPoint()
            if self.toolbar and self.toolbar.isVisible():
                if self.toolbar.geometry().contains(pos_global):
                    self.drawing = False
                    return
            
            pos = event.position().toPoint()
            self.current_point = pos
            
            if self.active_tool in ("draw", "eraser"):
                self._draw_freehand(pos, is_move=True)
                self.last_point = pos
            else:
                # Shape tools show live preview via paintEvent
                self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.drawing:
            pos = event.position().toPoint()
            if self.active_tool in ("line", "rect", "ellipse", "arrow"):
                self._commit_shape(self.start_point, pos)
            self.drawing = False
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        if self.canvas_mode == "whiteboard":
            # Solid white canvas background
            painter.fillRect(self.rect(), QColor(255, 255, 255, 255))
        else:
            # Alpha = 1 ensures Win32 layered window catches all mouse clicks while remaining visually transparent!
            painter.fillRect(self.rect(), QColor(0, 0, 0, 1))
            
        # Draw committed drawings
        painter.drawPixmap(0, 0, self.buffer)
        
        # Draw live shape preview while dragging
        if self.drawing and self.active_tool in ("line", "rect", "ellipse", "arrow"):
            painter.setRenderHint(QPainter.Antialiasing)
            pen = QPen(self.pen_color, self.pen_width, Qt.DashLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            rect = QRect(self.start_point, self.current_point).normalized()
            
            if self.active_tool == "line":
                painter.drawLine(self.start_point, self.current_point)
            elif self.active_tool == "rect":
                painter.drawRect(rect)
            elif self.active_tool == "ellipse":
                painter.drawEllipse(rect)
            elif self.active_tool == "arrow":
                painter.drawLine(self.start_point, self.current_point)
                self._draw_arrow_head(painter, self.start_point, self.current_point)


class WhiteboardToolbar(QWidget):
    """Floating toolbar window to control Whiteboard & Annotation tools."""
    def __init__(self, overlay: WhiteboardOverlay, parent=None):
        super().__init__(parent)
        self.overlay = overlay
        self.overlay.toolbar = self
        self.drag_position = QPoint()
        
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        
        self.init_ui()
        self.position_toolbar()

    def position_toolbar(self):
        screen = QApplication.primaryScreen()
        if screen:
            screen_geo = screen.geometry()
            x = screen_geo.x() + (screen_geo.width() - 860) // 2
            y = screen_geo.y() + 30
            self.setGeometry(x, y, 860, 50)
            if hasattr(self, 'overlay') and self.overlay:
                self.overlay.update_input_mask()

    def moveEvent(self, event):
        super().moveEvent(event)
        if hasattr(self, 'overlay') and self.overlay:
            self.overlay.update_input_mask()

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, 'overlay') and self.overlay:
            self.overlay.update_input_mask()

    def init_ui(self):
        container = QFrame(self)
        container.setObjectName("container")
        container.setCursor(Qt.SizeAllCursor) # Toolbar can be dragged around screen
        container.setStyleSheet("""
            QFrame#container {
                background-color: #1a1a24;
                border: 2px solid #00adb5;
                border-radius: 25px;
            }
            QPushButton, QComboBox {
                background-color: #282836;
                color: #ffffff;
                border: 1px solid #3e3e4e;
                border-radius: 15px;
                padding: 4px 10px;
                font-weight: bold;
                font-size: 11px;
            }
            QPushButton:hover, QComboBox:hover {
                background-color: #38384a;
                border: 1px solid #00adb5;
            }
            QPushButton:checked {
                background-color: #00adb5;
                color: #121214;
            }
        """)
        
        layout = QHBoxLayout(container)
        layout.setContentsMargins(10, 5, 10, 5)
        layout.setSpacing(6)
        
        lbl_title = QLabel("🎨 Whiteboard")
        lbl_title.setFont(QFont("Segoe UI", 9.5, QFont.Bold))
        lbl_title.setStyleSheet("color: #00adb5;")
        layout.addWidget(lbl_title)
        
        # Canvas Mode Toggle (Whiteboard vs Desktop Overlay)
        self.btn_mode = QPushButton("📄 White Board")
        self.btn_mode.setCursor(Qt.PointingHandCursor)
        self.btn_mode.setCheckable(True)
        self.btn_mode.setChecked(False)
        self.btn_mode.clicked.connect(self.toggle_canvas_mode)
        layout.addWidget(self.btn_mode)
        
        # Tool Selector Combo
        self.combo_tools = QComboBox()
        self.combo_tools.addItems([
            "✏️ Pen", 
            "🧹 Eraser", 
            "📏 Line", 
            "⬜ Rectangle", 
            "⭕ Circle", 
            "➔ Arrow", 
            "🔤 Text"
        ])
        self.combo_tools.setCursor(Qt.PointingHandCursor)
        self.combo_tools.currentIndexChanged.connect(self.tool_changed)
        layout.addWidget(self.combo_tools)
        
        # Color Picker Button
        self.btn_color = QPushButton("🎨 Color")
        self.btn_color.setCursor(Qt.PointingHandCursor)
        self.btn_color.setStyleSheet("background-color: #ff2800; color: white; border-radius: 15px; font-weight: bold;")
        self.btn_color.clicked.connect(self.pick_color)
        layout.addWidget(self.btn_color)
        
        # Thickness Spinner
        lbl_size = QLabel("Size:")
        lbl_size.setStyleSheet("color: #e2e2e4;")
        layout.addWidget(lbl_size)
        self.spin_size = QSpinBox()
        self.spin_size.setRange(2, 40)
        self.spin_size.setValue(4)
        self.spin_size.setStyleSheet("background-color: #282836; color: white; border-radius: 6px; padding: 2px 6px;")
        self.spin_size.valueChanged.connect(self.change_size)
        layout.addWidget(self.spin_size)
        
        # Save Image Button
        btn_save = QPushButton("💾 Save")
        btn_save.setCursor(Qt.PointingHandCursor)
        btn_save.clicked.connect(self.overlay.save_canvas_image)
        layout.addWidget(btn_save)
        
        # Clear button
        btn_clear = QPushButton("Clear All")
        btn_clear.setCursor(Qt.PointingHandCursor)
        btn_clear.clicked.connect(self.overlay.clear_canvas)
        layout.addWidget(btn_clear)
        
        # Close button
        btn_close = QPushButton("✖")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet("background-color: #e94560; color: white; border-radius: 15px;")
        btn_close.clicked.connect(self.close_whiteboard)
        layout.addWidget(btn_close)
        
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(container)
        self.setLayout(main_layout)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag_position = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_position)
            event.accept()

    def toggle_canvas_mode(self):
        if self.btn_mode.isChecked():
            self.btn_mode.setText("🖥️ Desktop Overlay")
            self.overlay.set_canvas_mode("whiteboard")
        else:
            self.btn_mode.setText("📄 White Board")
            self.overlay.set_canvas_mode("desktop")

    def tool_changed(self, index):
        tool_map = {
            0: "draw",
            1: "eraser",
            2: "line",
            3: "rect",
            4: "ellipse",
            5: "arrow",
            6: "text"
        }
        tool = tool_map.get(index, "draw")
        self.overlay.set_tool(tool)
        self.overlay.set_drawing_enabled(True)

    def pick_color(self):
        color = QColorDialog.getColor(self.overlay.pen_color, self, "Select Annotation Color")
        if color.isValid():
            self.overlay.pen_color = color
            self.btn_color.setStyleSheet(f"background-color: {color.name()}; color: white; border-radius: 15px; font-weight: bold;")
            self.overlay.set_drawing_enabled(True)

    def change_size(self, val):
        self.overlay.pen_width = val

    def close_whiteboard(self):
        self.overlay.clear_canvas()
        self.overlay.hide()
        self.hide()
