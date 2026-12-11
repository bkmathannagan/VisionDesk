import asyncio
import logging
from typing import Dict, Any, Optional, List, Tuple
from common.protocol import serialize, deserialize, create_packet, read_packet
from common.models import DBManager

logger = logging.getLogger("TeacherNetwork")

class StudentSession:
    def __init__(self, mac_address: str, student_name: str, computer_name: str, ip_address: str, 
                 reader: asyncio.StreamReader, writer: asyncio.StreamWriter, student_class: str = ""):
        self.mac_address = mac_address
        self.student_name = student_name
        self.student_class = student_class
        self.computer_name = computer_name
        self.ip_address = ip_address
        self.reader = reader
        self.writer = writer
        self.is_monitoring = False

    async def send_packet(self, command: str, payload: bytes = b''):
        """Sends a framed packet to the student agent."""
        if self.writer and not self.writer.is_closing():
            try:
                packet = create_packet(command, payload)
                self.writer.write(packet)
                await self.writer.drain()
            except Exception as e:
                logger.error(f"Error sending to student {self.student_name} ({self.mac_address}): {e}")
                raise ConnectionError("Failed to write to socket")

class TeacherServer:
    def __init__(self, db_manager: DBManager, 
                 student_connected_callback=None, 
                 student_disconnected_callback=None,
                 frame_received_callback=None,
                 quiz_response_callback=None,
                 chat_message_callback=None,
                 file_submitted_callback=None,
                 process_list_callback=None):
        self.db_manager = db_manager
        
        # UI/Application callbacks
        self.student_connected_callback = student_connected_callback
        self.student_disconnected_callback = student_disconnected_callback
        self.frame_received_callback = frame_received_callback
        self.quiz_response_callback = quiz_response_callback
        self.chat_message_callback = chat_message_callback
        self.file_submitted_callback = file_submitted_callback
        self.process_list_callback = process_list_callback
        
        # active sessions: mac_address -> StudentSession
        self.sessions: Dict[str, StudentSession] = {}
        self.server: Optional[asyncio.AbstractServer] = None
        self.is_running = False

    async def distribute_file(self, filepath: str, target_class: str = "All"):
        """Distributes a file to targeted student sessions over TCP."""
        import os
        if not os.path.exists(filepath):
            return
            
        filename = os.path.basename(filepath)
        with open(filepath, "rb") as f:
            file_bytes = f.read()
            
        payload = serialize({
            "filename": filename,
            "file_data": file_bytes,
            "target_class": target_class
        })
        
        for mac, session in list(self.sessions.items()):
            if target_class == "All" or session.student_class == target_class:
                try:
                    await session.send_packet("DISTRIBUTE_FILE", payload)
                    logger.info(f"Distributed file '{filename}' to student {session.student_name} ({mac})")
                except Exception as e:
                    logger.error(f"Failed to send file to {session.student_name}: {e}")

    async def start(self, host: str = '0.0.0.0', port: int = 8888):
        """Starts the TCP Server."""
        self.is_running = True
        self.server = await asyncio.start_server(self._handle_client_connection, host, port)
        logger.info(f"Teacher TCP Server listening on {host}:{port}")

    async def stop(self):
        """Stops the TCP server and closes all active sessions."""
        self.is_running = False
        if self.server:
            self.server.close()
            await self.server.wait_closed()
            self.server = None
            
        # Close all active connections
        macs = list(self.sessions.keys())
        for mac in macs:
            await self._disconnect_session(mac)
            
        logger.info("Teacher TCP Server stopped.")

    async def _handle_client_connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        """Handles a new student client connection."""
        client_mac: Optional[str] = None
        import os
        
        try:
            # 1. First packet must be registration
            command, payload = await read_packet(reader)
            if command != "REGISTER":
                logger.warning(f"Unexpected initial packet from client: {command}. Closing.")
                writer.close()
                await writer.wait_closed()
                return
                
            reg_info = deserialize(payload)
            student_name = reg_info.get("student_name", "Unknown")
            student_class = reg_info.get("student_class", "")
            computer_name = reg_info.get("computer_name", "Unknown")
            peer_ip = writer.get_extra_info('peername')[0]
            # Always prefer the actual peer IP from the established TCP socket
            ip_address = peer_ip if peer_ip else (reg_info.get("ip_address") or "127.0.0.1")
            client_mac = reg_info.get("mac_address")
            
            if not client_mac:
                logger.warning("Registration missing MAC address. Closing.")
                writer.close()
                await writer.wait_closed()
                return
                
            logger.info(f"Student connected and registered: {student_name} ({student_class}) [{computer_name}] @ {ip_address} [{client_mac}]")
            
            # If session already exists, close it
            if client_mac in self.sessions:
                await self._disconnect_session(client_mac)
                
            # Create session
            session = StudentSession(
                mac_address=client_mac,
                student_name=student_name,
                student_class=student_class,
                computer_name=computer_name,
                ip_address=ip_address,
                reader=reader,
                writer=writer
            )
            self.sessions[client_mac] = session
            
            # Update DB to Online
            student_id = self.db_manager.upsert_student(
                student_name=student_name,
                computer_name=computer_name,
                ip_address=ip_address,
                mac_address=client_mac,
                status="Online",
                student_class=student_class
            )
            self.db_manager.log_event("Student Connected", student_id=student_id)
            
            # Notify UI
            if self.student_connected_callback:
                self.student_connected_callback(client_mac, reg_info)
                
            # Auto-send active web restriction rules to new student session
            if getattr(self, 'web_restrictions_enabled', False):
                payload = serialize({
                    "enabled": True,
                    "blocked_domains": getattr(self, 'blocked_domains', [])
                })
                try:
                    await session.send_packet("SET_WEB_RESTRICTION", payload)
                except Exception:
                    pass

            # 2. Enter message loop
            while self.is_running:
                cmd, pay = await read_packet(reader)
                
                if cmd == "SCREEN_FRAME":
                    # Call frame received callback
                    if self.frame_received_callback:
                        self.frame_received_callback(client_mac, pay)
                elif cmd == "HEARTBEAT_ACK":
                    # Heartbeat response received (handled transparently)
                    pass
                elif cmd == "UPDATE_IDENTITY":
                    params = deserialize(pay)
                    session.student_name = params.get("student_name", session.student_name)
                    session.student_class = params.get("student_class", session.student_class)
                    logger.info(f"Updated identity for {client_mac}: {session.student_name} ({session.student_class})")
                    self.db_manager.upsert_student(
                        student_name=session.student_name,
                        computer_name=session.computer_name,
                        ip_address=session.ip_address,
                        mac_address=client_mac,
                        status="Online",
                        student_class=session.student_class
                    )
                    if self.student_connected_callback:
                        self.student_connected_callback(client_mac, {
                            "student_name": session.student_name,
                            "student_class": session.student_class,
                            "computer_name": session.computer_name,
                            "ip_address": session.ip_address,
                            "mac_address": client_mac
                        })
                elif cmd == "SUBMIT_ASSIGNMENT":
                    params = deserialize(pay)
                    filename = params.get("filename", "submission.bin")
                    file_data = params.get("file_data", b"")
                    s_name = params.get("student_name") or session.student_name
                    s_class = params.get("student_class") or session.student_class or "General"
                    
                    target_dir = os.path.expanduser(f"~/Documents/VisionDesk/Submissions/{s_class}/{s_name}")
                    os.makedirs(target_dir, exist_ok=True)
                    out_path = os.path.join(target_dir, filename)
                    
                    with open(out_path, "wb") as f:
                        f.write(file_data)
                        
                    logger.info(f"Saved student assignment submission to: {out_path}")
                    self.db_manager.log_event(f"Submitted assignment: {filename}", mac_address=client_mac)
                    
                    if self.file_submitted_callback:
                        self.file_submitted_callback({
                            "mac": client_mac,
                            "student_name": s_name,
                            "student_class": s_class,
                            "filename": filename,
                            "filepath": out_path
                        })
                elif cmd == "QUIZ_RESPONSE":
                    params = deserialize(pay)
                    quiz_id = params.get("quiz_id")
                    selected_index = params.get("selected_index")
                    try:
                        is_correct, student_id = self.db_manager.submit_response(
                            quiz_id=quiz_id,
                            mac_address=client_mac,
                            selected_index=selected_index
                        )
                        if self.quiz_response_callback:
                            self.quiz_response_callback(client_mac, quiz_id, selected_index, is_correct)
                    except Exception as e:
                        logger.error(f"Error submitting quiz response in database: {e}")
                elif cmd == "CHAT_MESSAGE":
                    params = deserialize(pay)
                    msg = params.get("message")
                    try:
                        self.db_manager.create_chat_message(client_mac, "Student", msg)
                        if self.chat_message_callback:
                            self.chat_message_callback(client_mac, "Student", msg)
                    except Exception as e:
                        logger.error(f"Error saving student chat message: {e}")
                elif cmd == "PROCESS_LIST_RESPONSE":
                    params = deserialize(pay) if pay else {}
                    procs = params.get("processes", [])
                    if self.process_list_callback:
                        self.process_list_callback(client_mac, procs)
                elif cmd == "WEB_VIOLATION_LOG":
                    params = deserialize(pay) if pay else {}
                    title = params.get("title", "Unknown Site")
                    domain = params.get("matched_domain", "")
                    self.db_manager.log_event(f"Web Violation: {title} (Rule: {domain})", mac_address=client_mac)
                    logger.warning(f"Student {client_mac} attempted to access restricted site: {title}")
                else:
                    logger.debug(f"Received unknown packet from student {client_mac}: {cmd}")
                    
        except (ConnectionError, asyncio.IncompleteReadError) as e:
            logger.info(f"Student connection terminated: {client_mac or 'Unregistered'} - {e}")
        except Exception as e:
            logger.error(f"Error handling connection for student {client_mac or 'Unregistered'}: {e}", exc_info=True)
        finally:
            if client_mac and session:
                await self._disconnect_session(client_mac, session_to_close=session)
            elif writer:
                try:
                    writer.close()
                    await writer.wait_closed()
                except Exception:
                    pass

    async def _disconnect_session(self, mac: str, session_to_close: Optional[StudentSession] = None):
        """Cleanly disconnects and cleans up a student session without race conditions."""
        current_session = self.sessions.get(mac)
        
        # If a specific session was passed, only clean up if it is still the current active session
        if session_to_close is not None and current_session is not session_to_close:
            try:
                session_to_close.writer.close()
                await session_to_close.writer.wait_closed()
            except Exception:
                pass
            return

        session = self.sessions.pop(mac, None)
        if session:
            try:
                session.writer.close()
                await session.writer.wait_closed()
            except Exception:
                pass
                
            # Update DB to Offline
            self.db_manager.update_student_status(mac, "Offline")
            self.db_manager.log_event("Student Disconnected", mac_address=mac)
            
            logger.info(f"Student disconnected: {session.student_name} ({mac})")
            
            # Notify UI
            if self.student_disconnected_callback:
                self.student_disconnected_callback(mac)

    async def start_monitoring(self, mac: str, fps: int = 5, quality: int = 50, size: Tuple[int, int] = (320, 240)):
        """Command student to start capturing and sending screen frames."""
        session = self.sessions.get(mac)
        if session:
            session.is_monitoring = True
            params = {
                "fps": fps,
                "quality": quality,
                "size": list(size)
            }
            try:
                await session.send_packet("START_MONITOR", serialize(params))
                logger.info(f"Sent START_MONITOR to student {session.student_name}")
            except Exception:
                await self._disconnect_session(mac)

    async def stop_monitoring(self, mac: str):
        """Command student to stop screen streaming."""
        session = self.sessions.get(mac)
        if session:
            session.is_monitoring = False
            try:
                await session.send_packet("STOP_MONITOR")
                logger.info(f"Sent STOP_MONITOR to student {session.student_name}")
            except Exception:
                await self._disconnect_session(mac)

    async def start_broadcast(self, recipients: Optional[List[str]] = None):
        """Command all (or specific) connected students to show full screen broadcast."""
        logger.info("Broadcasting START_BROADCAST to students.")
        mac_list = recipients if recipients is not None else list(self.sessions.keys())
        for mac in mac_list:
            session = self.sessions.get(mac)
            if session:
                try:
                    await session.send_packet("START_BROADCAST")
                except Exception:
                    await self._disconnect_session(mac)

    async def stop_broadcast(self, recipients: Optional[List[str]] = None):
        """Command students to close full screen broadcast window."""
        logger.info("Broadcasting STOP_BROADCAST to students.")
        mac_list = recipients if recipients is not None else list(self.sessions.keys())
        for mac in mac_list:
            session = self.sessions.get(mac)
            if session:
                try:
                    await session.send_packet("STOP_BROADCAST")
                except Exception:
                    await self._disconnect_session(mac)

    async def stream_broadcast_frame(self, jpeg_bytes: bytes, recipients: Optional[List[str]] = None):
        """Sends a broadcast frame to all (or specific) students."""
        mac_list = recipients if recipients is not None else list(self.sessions.keys())
        for mac in mac_list:
            session = self.sessions.get(mac)
            if session:
                try:
                    await session.send_packet("BROADCAST_FRAME", jpeg_bytes)
                except Exception:
                    await self._disconnect_session(mac)

    async def stream_audio_chunk(self, pcm_bytes: bytes, recipients: Optional[List[str]] = None):
        """Sends raw PCM audio bytes to targeted student clients."""
        mac_list = recipients if recipients is not None else list(self.sessions.keys())
        payload = serialize({"pcm_data": pcm_bytes})
        for mac in mac_list:
            session = self.sessions.get(mac)
            if session:
                try:
                    await session.send_packet("AUDIO_CHUNK", payload)
                except Exception:
                    await self._disconnect_session(mac)

    async def broadcast_quiz(self, quiz_id: int, question: str, options: List[str]):
        """Command all connected students to start the quiz dialog."""
        logger.info(f"Broadcasting START_QUIZ to students. Quiz ID: {quiz_id}")
        params = {
            "quiz_id": quiz_id,
            "question": question,
            "options": options
        }
        payload = serialize(params)
        macs = list(self.sessions.keys())
        for mac in macs:
            session = self.sessions.get(mac)
            if session:
                try:
                    await session.send_packet("START_QUIZ", payload)
                except Exception:
                    await self._disconnect_session(mac)

    async def end_active_quiz(self):
        """Command all connected students to close the quiz dialog."""
        logger.info("Broadcasting END_QUIZ to students.")
        macs = list(self.sessions.keys())
        for mac in macs:
            session = self.sessions.get(mac)
            if session:
                try:
                    await session.send_packet("END_QUIZ")
                except Exception:
                    await self._disconnect_session(mac)

    async def send_chat_message(self, mac: str, message: str) -> bool:
        """Sends a text message to a specific connected student session."""
        session = self.sessions.get(mac)
        if session:
            try:
                # Save to database locally
                self.db_manager.create_chat_message(mac, "Teacher", message)
                # Send packet
                payload = serialize({"message": message})
                await session.send_packet("CHAT_MESSAGE", payload)
                logger.debug(f"Sent CHAT_MESSAGE to student {mac}")
                return True
            except Exception as e:
                logger.error(f"Error sending chat message to student {mac}: {e}")
                await self._disconnect_session(mac)
        return False

    async def lock_screens(self, macs: Optional[List[str]] = None, message: str = "Attention! Screen locked by teacher."):
        """Sends full screen blackout lock command to targeted students."""
        mac_list = macs if macs is not None else list(self.sessions.keys())
        payload = serialize({"message": message})
        for mac in mac_list:
            session = self.sessions.get(mac)
            if session:
                try:
                    await session.send_packet("LOCK_SCREEN", payload)
                except Exception:
                    await self._disconnect_session(mac)

    async def unlock_screens(self, macs: Optional[List[str]] = None):
        """Sends unlock screen command to targeted students."""
        mac_list = macs if macs is not None else list(self.sessions.keys())
        for mac in mac_list:
            session = self.sessions.get(mac)
            if session:
                try:
                    await session.send_packet("UNLOCK_SCREEN")
                except Exception:
                    await self._disconnect_session(mac)

    async def request_processes(self, mac: str):
        """Requests list of running processes from student."""
        session = self.sessions.get(mac)
        if session:
            try:
                await session.send_packet("GET_PROCESSES")
            except Exception:
                await self._disconnect_session(mac)

    async def kill_process(self, mac: str, pid: Optional[int] = None, name: Optional[str] = None):
        """Commands student agent to terminate a process by PID or name."""
        session = self.sessions.get(mac)
        if session:
            try:
                payload = serialize({"pid": pid, "name": name})
                await session.send_packet("KILL_PROCESS", payload)
            except Exception:
                await self._disconnect_session(mac)

    async def set_web_restrictions(self, enabled: bool = True, blocked_domains: Optional[List[str]] = None):
        """Sends web URL restriction configuration to all connected student clients."""
        logger.info(f"Broadcasting SET_WEB_RESTRICTION to students. Enabled: {enabled}, Domains: {blocked_domains}")
        payload = serialize({
            "enabled": enabled,
            "blocked_domains": blocked_domains
        })
        for mac, session in list(self.sessions.items()):
            try:
                await session.send_packet("SET_WEB_RESTRICTION", payload)
            except Exception:
                await self._disconnect_session(mac)


