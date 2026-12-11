import asyncio
import logging
import os
import cv2
import numpy as np
from typing import List, Optional
from student.capture import ScreenCapturer
from teacher.network import TeacherServer

logger = logging.getLogger("TeacherBroadcast")

class AudioBroadcaster:
    """Captures microphone audio using QtMultimedia and streams PCM chunks to students."""
    def __init__(self, server: TeacherServer):
        self.server = server
        self.audio_source = None
        self.io_dev = None
        self.audio_task: Optional[asyncio.Task] = None
        self.is_streaming = False

    def start(self, recipients: Optional[List[str]] = None):
        if self.is_streaming:
            return
        try:
            from PySide6.QtMultimedia import QMediaDevices, QAudioFormat, QAudioSource
            fmt = QAudioFormat()
            fmt.setSampleRate(16000)
            fmt.setChannelCount(1)
            fmt.setSampleFormat(QAudioFormat.Int16)
            
            device = QMediaDevices.defaultAudioInput()
            if not device.isNull():
                self.audio_source = QAudioSource(device, fmt)
                self.io_dev = self.audio_source.start()
                self.is_streaming = True
                self.audio_task = asyncio.create_task(self._audio_loop(recipients))
                logger.info(f"Microphone audio streaming started from device: {device.description()}")
        except Exception as e:
            logger.error(f"Failed to start audio broadcaster: {e}")
            self.is_streaming = False

    def stop(self):
        self.is_streaming = False
        if self.audio_task:
            self.audio_task.cancel()
            self.audio_task = None
        if self.audio_source:
            try:
                self.audio_source.stop()
            except Exception:
                pass
            self.audio_source = None
            self.io_dev = None
        logger.info("Microphone audio streaming stopped.")

    async def _audio_loop(self, recipients: Optional[List[str]] = None):
        while self.is_streaming and self.io_dev:
            try:
                if self.io_dev.bytesAvailable() > 0:
                    pcm_data = self.io_dev.readAll().data()
                    if pcm_data:
                        await self.server.stream_audio_chunk(pcm_data, recipients)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.debug(f"Audio loop error: {e}")
            await asyncio.sleep(0.04) # ~25 FPS audio sampling


class BroadcastManager:
    def __init__(self, server: TeacherServer):
        self.server = server
        self.capturer = ScreenCapturer()
        self.audio_broadcaster = AudioBroadcaster(server)
        
        self.broadcast_task: Optional[asyncio.Task] = None
        self.is_broadcasting = False
        self.is_paused = False
        self.is_mic_enabled = False
        self.recipients: Optional[List[str]] = None
        
        self.fps = 10
        self.quality = 60
        self.monitor_index = 1

        # Recording attributes
        self.is_recording = False
        self.video_writer: Optional[cv2.VideoWriter] = None
        self.record_filepath: Optional[str] = None

    def toggle_mic(self, enabled: bool):
        self.is_mic_enabled = enabled
        if self.is_broadcasting and self.is_mic_enabled:
            self.audio_broadcaster.start(self.recipients)
        else:
            self.audio_broadcaster.stop()

    async def start(self, monitor_index: int = 1, fps: int = 10, quality: int = 60, recipients: Optional[List[str]] = None):
        """Starts screen broadcasting to students."""
        if self.is_broadcasting:
            await self.stop()
            
        self.monitor_index = monitor_index
        self.fps = fps
        self.quality = quality
        self.recipients = recipients
        self.is_broadcasting = True
        self.is_paused = False
        
        # Send start command to clients
        await self.server.start_broadcast(recipients)
        
        # Start capture and stream loop
        self.broadcast_task = asyncio.create_task(self._broadcast_loop())
        
        # Start microphone audio if enabled
        if self.is_mic_enabled:
            self.audio_broadcaster.start(recipients)
            
        logger.info(f"Broadcast started. Monitor: {monitor_index}, FPS: {fps}, Quality: {quality}, Mic: {self.is_mic_enabled}")

    async def stop(self):
        """Stops screen broadcasting."""
        self.stop_recording()
        self.audio_broadcaster.stop()
        self.is_broadcasting = False
        self.is_paused = False
        
        if self.broadcast_task:
            self.broadcast_task.cancel()
            try:
                await self.broadcast_task
            except asyncio.CancelledError:
                pass
            self.broadcast_task = None
            
        # Send stop command to clients
        await self.server.stop_broadcast(self.recipients)
        logger.info("Broadcast stopped.")

    def pause(self):
        """Pauses the stream (keeps broadcast window open on clients but stops sending frames)."""
        if self.is_broadcasting and not self.is_paused:
            self.is_paused = True
            logger.info("Broadcast paused.")

    def resume(self):
        """Resumes the stream after pause."""
        if self.is_broadcasting and self.is_paused:
            self.is_paused = False
            logger.info("Broadcast resumed.")

    async def _broadcast_loop(self):
        """Captures teacher screen and sends frames to students."""
        interval = 1.0 / self.fps
        while self.is_broadcasting:
            start_time = asyncio.get_running_loop().time()
            
            if not self.is_paused:
                try:
                    # Capture screen in executor thread pool to avoid blocking the main event loop
                    jpeg_bytes = await asyncio.to_thread(
                        self.capturer.capture_frame,
                        monitor_index=self.monitor_index,
                        size=None,  # Send full size for broadcast
                        quality=self.quality
                    )
                    
                    # Send frame to all target students
                    await self.server.stream_broadcast_frame(jpeg_bytes, self.recipients)
                    
                    # Write to video if recording
                    if self.is_recording and self.video_writer:
                        await asyncio.to_thread(self._write_record_frame, jpeg_bytes)
                except Exception as e:
                    logger.error(f"Error in teacher broadcast capture/streaming: {e}")
                    
            # Maintain target FPS
            elapsed = asyncio.get_running_loop().time() - start_time
            sleep_dur = max(0.005, interval - elapsed)
            await asyncio.sleep(sleep_dur)

    def start_recording(self, filepath: str):
        """Starts saving broadcast frames to an MP4 video file."""
        if not self.is_broadcasting:
            logger.warning("Cannot start recording: not currently broadcasting.")
            return
        if self.is_recording:
            logger.warning("Recording already in progress.")
            return

        try:
            # Dynamically determine resolution of active monitor
            sample_bytes = self.capturer.capture_frame(monitor_index=self.monitor_index, size=None, quality=self.quality)
            sample_img = cv2.imdecode(np.frombuffer(sample_bytes, np.uint8), cv2.IMREAD_COLOR)
            if sample_img is None:
                raise RuntimeError("Failed to decode sample frame for resolution mapping.")
            
            height, width, _ = sample_img.shape
            
            # Ensure parent folder exists
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            
            # Initialize VideoWriter
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            self.video_writer = cv2.VideoWriter(filepath, fourcc, self.fps, (width, height))
            
            self.record_filepath = filepath
            self.is_recording = True
            logger.info(f"Screen recording started. Saving to: {filepath} ({width}x{height} @ {self.fps} FPS)")
        except Exception as e:
            logger.error(f"Failed to start screen recording: {e}", exc_info=True)
            self.is_recording = False
            self.video_writer = None
            raise e

    def stop_recording(self):
        """Stops recording and releases the video writer."""
        if not self.is_recording:
            return
            
        self.is_recording = False
        if self.video_writer:
            try:
                self.video_writer.release()
                logger.info("Screen recording stopped. Video file released.")
            except Exception as e:
                logger.error(f"Error releasing video writer: {e}")
            finally:
                self.video_writer = None

    def _write_record_frame(self, jpeg_bytes: bytes):
        try:
            if self.video_writer:
                frame = cv2.imdecode(np.frombuffer(jpeg_bytes, np.uint8), cv2.IMREAD_COLOR)
                if frame is not None:
                    self.video_writer.write(frame)
        except Exception as e:
            logger.error(f"Error writing recording frame: {e}")

    def close(self):
        """Closes screen capturer resources."""
        self.capturer.close()
