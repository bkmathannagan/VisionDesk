import asyncio
import logging
import socket
import uuid
import getpass
from typing import Optional, Tuple
from common.protocol import serialize, deserialize, create_packet, read_packet
from student.capture import ScreenCapturer
from student.receiver import BroadcastReceiver
from student.input_sim import InputSimulator

logger = logging.getLogger("StudentNetwork")

def get_lan_ip() -> str:
    """Gets the primary LAN IP address by establishing a dummy UDP connection."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Try connecting to a public IP first (doesn't send packet, just queries OS routing table)
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
    except Exception:
        # Try common private subnets broadcast addresses to trigger OS routing logic
        for target in ('10.255.255.255', '192.168.255.255', '172.31.255.255'):
            try:
                s.connect((target, 1))
                ip = s.getsockname()[0]
                break
            except Exception:
                continue
        else:
            try:
                # Fallback to hostname resolution
                ip = socket.gethostbyname(socket.gethostname())
            except Exception:
                ip = '127.0.0.1'
    finally:
        s.close()
    return ip

def get_mac_address() -> str:
    """Gets the MAC address of the system."""
    mac = uuid.getnode()
    return ':'.join(('%012X' % mac)[i:i+2] for i in range(0, 12, 2))

class StudentClient:
    def __init__(self, config: dict, receiver: BroadcastReceiver):
        self.config = config
        self.receiver = receiver
        self.capturer = ScreenCapturer()
        self.input_sim = InputSimulator()
        
        self.writer: Optional[asyncio.StreamWriter] = None
        self.is_running = False
        
        self.monitor_task: Optional[asyncio.Task] = None
        self.is_monitoring = False
        self.monitor_fps = 5
        self.monitor_quality = 50
        self.monitor_size: Optional[Tuple[int, int]] = (320, 240)

        # Web Restriction Attributes
        self.web_restriction_enabled = False
        self.blocked_domains = ["youtube", "facebook", "instagram", "twitter", "tiktok", "netflix", "roblox"]
        self.web_monitor_task: Optional[asyncio.Task] = None

        self.loop = None
        self.receiver.sig_quiz_answered.connect(self.on_quiz_answered)
        self.receiver.sig_chat_sent.connect(self.on_chat_sent)

        # Network details
        self.ip = get_lan_ip()
        self.mac = get_mac_address()
        self.computer_name = socket.gethostname()
        self.student_name = self.config.get("student_name") or getpass.getuser()
        self.student_class = self.config.get("student_class") or ""

    async def send_update_identity(self, name: str, student_class: str):
        """Sends updated student identity to the teacher server in real time."""
        self.student_name = name
        self.student_class = student_class
        if self.writer and not self.writer.is_closing():
            payload = {
                "student_name": self.student_name,
                "student_class": self.student_class,
                "computer_name": self.computer_name,
                "ip_address": self.ip,
                "mac_address": self.mac
            }
            await self.send_packet("UPDATE_IDENTITY", serialize(payload))
            logger.info("Sent UPDATE_IDENTITY packet to teacher.")

    async def connect_and_run(self, teacher_ip: str, port: int = 8888):
        """Connects to the Teacher TCP server and handles incoming commands."""
        self.loop = asyncio.get_running_loop()
        self.is_running = True
        reader = None
        
        try:
            logger.info(f"Attempting to connect to teacher at {teacher_ip}:{port}")
            reader, self.writer = await asyncio.open_connection(teacher_ip, port)
            logger.info("Connected to Teacher TCP server successfully.")
            
            # Send Registration info
            reg_info = {
                "student_name": self.student_name,
                "student_class": self.student_class,
                "computer_name": self.computer_name,
                "ip_address": self.ip,
                "mac_address": self.mac
            }
            await self.send_packet("REGISTER", serialize(reg_info))
            logger.info("Registration request sent.")
            
            # Update tray icon status to Connected
            if self.loop:
                self.loop.call_soon_threadsafe(self.receiver.update_tray_icon)
            
            # Packet listening loop
            while self.is_running:
                command, payload = await read_packet(reader)
                await self.handle_command(command, payload)
                
        except (ConnectionError, asyncio.CancelledError) as e:
            logger.warning(f"Connection error or shutdown: {e}")
        except Exception as e:
            logger.error(f"Unexpected error in student client: {e}", exc_info=True)
        finally:
            await self.cleanup()

    async def send_packet(self, command: str, payload: bytes = b''):
        """Sends a framed packet to the Teacher Console."""
        if self.writer and not self.writer.is_closing():
            try:
                packet = create_packet(command, payload)
                self.writer.write(packet)
                await self.writer.drain()
            except Exception as e:
                logger.error(f"Error sending packet '{command}': {e}")
                self.is_running = False

    async def handle_command(self, command: str, payload: bytes):
        """Processes commands received from the Teacher Console."""
        logger.debug(f"Received command from teacher: {command}")
        
        if command == "START_MONITOR":
            # Command details: MsgPack dictionary: {fps, quality, size: [w, h]}
            try:
                params = deserialize(payload) if payload else {}
                self.monitor_fps = params.get("fps", 5)
                self.monitor_quality = params.get("quality", 50)
                # Parse optional target size
                size_list = params.get("size")
                self.monitor_size = tuple(size_list) if size_list else (320, 240)
                
                logger.info(f"Starting screen monitoring. FPS: {self.monitor_fps}, Quality: {self.monitor_quality}")
                self.start_monitoring()
            except Exception as e:
                logger.error(f"Error parsing START_MONITOR params: {e}")
                
        elif command == "STOP_MONITOR":
            logger.info("Stopping screen monitoring.")
            self.stop_monitoring()
            
        elif command == "START_BROADCAST":
            logger.info("Teacher screen broadcast started.")
            self.receiver.start()
            
        elif command == "BROADCAST_FRAME":
            # Payload is raw JPEG bytes
            self.receiver.receive_frame(payload)
            
        elif command == "STOP_BROADCAST":
            logger.info("Teacher screen broadcast stopped.")
            self.receiver.stop()
            
        elif command == "DISTRIBUTE_FILE":
            import os
            try:
                params = deserialize(payload)
                filename = params.get("filename", "received_file.bin")
                file_data = params.get("file_data", b"")
                
                target_dir = os.path.expanduser("~/Downloads/VisionDesk")
                os.makedirs(target_dir, exist_ok=True)
                out_path = os.path.join(target_dir, filename)
                
                with open(out_path, "wb") as f:
                    f.write(file_data)
                    
                logger.info(f"Received file from teacher: {out_path}")
                if hasattr(self.receiver, 'show_file_received_notification'):
                    self.receiver.show_file_received_notification(filename, out_path)
            except Exception as e:
                logger.error(f"Error handling DISTRIBUTE_FILE packet: {e}")

        elif command == "START_QUIZ":
            params = deserialize(payload)
            quiz_id = params.get("quiz_id")
            question = params.get("question")
            options = params.get("options")
            self.receiver.launch_quiz(quiz_id, question, options)
            
        elif command == "END_QUIZ":
            self.receiver.close_quiz()
            
        elif command == "REMOTE_MOUSE_MOVE":
            params = deserialize(payload)
            self.input_sim.mouse_move(params["x"], params["y"])
            
        elif command == "REMOTE_MOUSE_PRESS":
            params = deserialize(payload)
            self.input_sim.mouse_down(params["button"], params["x"], params["y"])
            
        elif command == "REMOTE_MOUSE_RELEASE":
            params = deserialize(payload)
            self.input_sim.mouse_up(params["button"], params["x"], params["y"])
            
        elif command == "REMOTE_MOUSE_SCROLL":
            params = deserialize(payload)
            self.input_sim.mouse_scroll(params["delta"])
            
        elif command == "REMOTE_KEY_PRESS":
            params = deserialize(payload)
            self.input_sim.key_down(params["vk"])
            
        elif command == "REMOTE_KEY_RELEASE":
            params = deserialize(payload)
            self.input_sim.key_up(params["vk"])

        elif command == "LOCK_SCREEN":
            params = deserialize(payload) if payload else {}
            msg = params.get("message", "Attention! Screen locked by teacher.")
            logger.info("Locking screen by teacher request.")
            self.receiver.lock_screen(msg)

        elif command == "UNLOCK_SCREEN":
            logger.info("Unlocking screen by teacher request.")
            self.receiver.unlock_screen()

        elif command == "GET_PROCESSES":
            import subprocess
            try:
                out = subprocess.check_output(['tasklist', '/FO', 'CSV', '/NH']).decode('utf-8', errors='ignore')
                lines = [l.strip().split(',') for l in out.strip().split('\n') if l.strip()]
                procs = []
                for parts in lines:
                    if len(parts) >= 2:
                        name = parts[0].strip('"')
                        pid = parts[1].strip('"')
                        mem = parts[-1].strip('"') if len(parts) >= 5 else ""
                        procs.append({"name": name, "pid": pid, "mem": mem})
                procs.sort(key=lambda x: x["name"].lower())
                await self.send_packet("PROCESS_LIST_RESPONSE", serialize({"processes": procs}))
            except Exception as e:
                logger.error(f"Error fetching active processes: {e}")
                await self.send_packet("PROCESS_LIST_RESPONSE", serialize({"processes": [], "error": str(e)}))

        elif command == "KILL_PROCESS":
            import subprocess
            params = deserialize(payload) if payload else {}
            pid = params.get("pid")
            name = params.get("name")
            try:
                if pid:
                    subprocess.run(['taskkill', '/F', '/PID', str(pid)], capture_output=True)
                elif name:
                    subprocess.run(['taskkill', '/F', '/IM', str(name)], capture_output=True)
                await self.send_packet("KILL_PROCESS_RESPONSE", serialize({"success": True, "pid": pid, "name": name}))
            except Exception as e:
                logger.error(f"Error terminating process: {e}")
                await self.send_packet("KILL_PROCESS_RESPONSE", serialize({"success": False, "error": str(e)}))

        elif command == "SET_WEB_RESTRICTION":
            params = deserialize(payload) if payload else {}
            self.web_restriction_enabled = params.get("enabled", True)
            domains = params.get("blocked_domains")
            if domains is not None:
                self.blocked_domains = domains
                
            logger.info(f"Web restriction updated. Enabled: {self.web_restriction_enabled}, Rules: {len(self.blocked_domains)}")
            if self.web_restriction_enabled:
                if not self.web_monitor_task or self.web_monitor_task.done():
                    self.web_monitor_task = asyncio.create_task(self._web_restriction_loop())
            else:
                if self.web_monitor_task:
                    self.web_monitor_task.cancel()
                    self.web_monitor_task = None

        elif command == "AUDIO_CHUNK":
            params = deserialize(payload) if payload else {}
            pcm_bytes = params.get("pcm_data")
            if pcm_bytes:
                self.receiver.sig_audio_chunk.emit(pcm_bytes)

    def on_quiz_answered(self, quiz_id: int, selected_index: int):
        if self.loop and self.is_running:
            logger.info(f"Forwarding quiz answer to teacher loop: quiz_id={quiz_id}, index={selected_index}")
            asyncio.run_coroutine_threadsafe(
                self.send_packet("QUIZ_RESPONSE", serialize({
                    "quiz_id": quiz_id,
                    "selected_index": selected_index
                })),
                self.loop
            )

    def on_chat_sent(self, message: str):
        if self.loop and self.is_running:
            logger.info(f"Forwarding student chat message to teacher: {message}")
            asyncio.run_coroutine_threadsafe(
                self.send_packet("CHAT_MESSAGE", serialize({
                    "message": message
                })),
                self.loop
            )

    def start_monitoring(self):
        """Starts the capture and send loop."""
        self.stop_monitoring()
        self.is_monitoring = True
        self.monitor_task = asyncio.create_task(self._capture_loop())

    def stop_monitoring(self):
        """Stops the capture loop."""
        self.is_monitoring = False
        if self.monitor_task:
            self.monitor_task.cancel()
            self.monitor_task = None

    async def _capture_loop(self):
        """Captures screen frames and streams them over the connection."""
        interval = 1.0 / self.monitor_fps
        while self.is_monitoring:
            start_time = asyncio.get_running_loop().time()
            try:
                # Capture frame reliably using ScreenCapturer (PIL / mss) in thread pool
                jpeg_bytes = await asyncio.to_thread(
                    self.capturer.capture_frame,
                    monitor_index=1,
                    size=self.monitor_size,
                    quality=self.monitor_quality
                )
                
                # Stream the frame packet to teacher
                await self.send_packet("SCREEN_FRAME", jpeg_bytes)
            except Exception as e:
                logger.error(f"Error in capture or transmission: {e}")
                break
                
            # Maintain target FPS
            elapsed = asyncio.get_running_loop().time() - start_time
            sleep_dur = max(0.005, interval - elapsed)
            await asyncio.sleep(sleep_dur)

    async def submit_assignment(self, filepath: str):
        """Sends a completed assignment or file to the teacher console over TCP."""
        import os
        if not os.path.exists(filepath):
            return
            
        filename = os.path.basename(filepath)
        with open(filepath, "rb") as f:
            file_bytes = f.read()
            
        payload = serialize({
            "filename": filename,
            "file_data": file_bytes,
            "student_name": self.student_name,
            "student_class": self.student_class
        })
        await self.send_packet("SUBMIT_ASSIGNMENT", payload)
        logger.info(f"Submitted assignment '{filename}' to teacher console.")

    async def cleanup(self):
        """Clean up connection and stop active tasks."""
        self.is_running = False
        self.stop_monitoring()
        self.receiver.stop()
        
        if self.writer:
            try:
                self.writer.close()
                await self.writer.wait_closed()
            except Exception:
                pass
            self.writer = None
        logger.info("Student client disconnected and cleaned up.")
        
        # Update tray icon status to Disconnected
        if self.loop:
            self.loop.call_soon_threadsafe(self.receiver.update_tray_icon)

    async def _web_restriction_loop(self):
        """Monitors active foreground window titles and closes windows matching blocked web domains."""
        import ctypes
        last_logged_title = ""
        WM_CLOSE = 0x0010
        
        def get_fg_info():
            try:
                hwnd = ctypes.windll.user32.GetForegroundWindow()
                length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buf = ctypes.create_unicode_buffer(length + 1)
                    ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
                    return hwnd, buf.value
            except Exception:
                pass
            return None, ""

        while self.is_running and self.web_restriction_enabled:
            try:
                hwnd, title = await asyncio.to_thread(get_fg_info)
                title_lower = title.lower() if title else ""
                if title_lower and hwnd:
                    for raw_domain in self.blocked_domains:
                        raw_clean = raw_domain.strip().lower()
                        if not raw_clean:
                            continue
                            
                        # Extract core keyword: e.g. "youtube.com" -> "youtube", "https://facebook.com" -> "facebook"
                        keyword = raw_clean.replace("https://", "").replace("http://", "").replace("www.", "")
                        if "/" in keyword:
                            keyword = keyword.split("/")[0]
                        if "." in keyword:
                            keyword = keyword.split(".")[0]
                            
                        if keyword and (keyword in title_lower or raw_clean in title_lower):
                            # Close the restricted browser tab/window cleanly
                            ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
                            
                            if title_lower != last_logged_title:
                                last_logged_title = title_lower
                                logger.warning(f"Web restriction enforced: Closed '{title}' matching rule '{raw_domain}'")
                                
                                if self.loop:
                                    self.loop.call_soon_threadsafe(
                                        self.receiver.show_web_violation_banner,
                                        title,
                                        raw_domain
                                    )
                                    
                                await self.send_packet("WEB_VIOLATION_LOG", serialize({
                                    "title": title,
                                    "matched_domain": raw_domain,
                                    "student_name": self.student_name,
                                    "student_class": self.student_class
                                }))
                            break
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.debug(f"Error in web restriction loop: {e}")
            await asyncio.sleep(1.0)

