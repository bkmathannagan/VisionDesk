import asyncio
import logging
from typing import Dict, Tuple, Set
from teacher.network import TeacherServer

logger = logging.getLogger("TeacherMonitor")

class MonitorCoordinator:
    def __init__(self, server: TeacherServer):
        self.server = server
        
        # Tracks active viewing modes for students: mac_address -> mode ("thumbnail" or "fullscreen")
        self.active_monitors: Dict[str, str] = {}
        
        # Default settings
        self.thumbnail_fps = 2
        self.thumbnail_quality = 40
        self.thumbnail_size = (320, 240)
        
        self.fullscreen_fps = 10
        self.fullscreen_quality = 70
        self.fullscreen_size = (1280, 720)

    async def register_viewer(self, mac_address: str, mode: str = "thumbnail"):
        """
        Registers a student being actively viewed in the UI.
        If the student is already being monitored in fullscreen, keep fullscreen mode.
        """
        if mac_address not in self.server.sessions:
            logger.warning(f"Attempted to monitor disconnected student: {mac_address}")
            return
            
        current_mode = self.active_monitors.get(mac_address)
        
        # If mode changed or not monitored, send TCP start monitor command
        if current_mode != mode:
            self.active_monitors[mac_address] = mode
            await self._update_stream_settings(mac_address)

    async def unregister_viewer(self, mac_address: str):
        """Unregisters a student from active viewing list. Stops stream if no active viewers."""
        if mac_address in self.active_monitors:
            del self.active_monitors[mac_address]
            await self.server.stop_monitoring(mac_address)
            logger.info(f"Stopped monitoring student: {mac_address}")

    async def set_fps(self, mac_address: str, fps: int):
        """Updates the monitoring FPS for a specific student (useful in full-screen zoom view)."""
        if mac_address in self.active_monitors:
            if self.active_monitors[mac_address] == "fullscreen":
                self.fullscreen_fps = fps
            else:
                self.thumbnail_fps = fps
            await self._update_stream_settings(mac_address)

    async def _update_stream_settings(self, mac_address: str):
        """Sends the appropriate START_MONITOR TCP command with current size/fps/quality settings."""
        mode = self.active_monitors.get(mac_address)
        if not mode:
            return
            
        if mode == "fullscreen":
            fps = self.fullscreen_fps
            quality = self.fullscreen_quality
            size = self.fullscreen_size
        else:
            fps = self.thumbnail_fps
            quality = self.thumbnail_quality
            size = self.thumbnail_size
            
        await self.server.start_monitoring(mac_address, fps=fps, quality=quality, size=size)
        logger.info(f"Monitoring student {mac_address} in {mode} mode. FPS: {fps}, Size: {size}")
        
    async def stop_all(self):
        """Stops monitoring for all registered student sessions."""
        macs = list(self.active_monitors.keys())
        for mac in macs:
            await self.unregister_viewer(mac)
