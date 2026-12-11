import asyncio
import logging
import socket
from common.protocol import serialize, deserialize
from common.models import DBManager
from student.network import get_lan_ip

logger = logging.getLogger("TeacherDiscovery")

class DiscoveryServer:
    def __init__(self, db_manager: DBManager, student_discovered_callback=None, teacher_server=None):
        self.db_manager = db_manager
        self.student_discovered_callback = student_discovered_callback
        self.teacher_server = teacher_server
        
        self.is_running = False
        self.listen_task = None
        self.broadcast_task = None
        self.teacher_ip = get_lan_ip()

    async def start(self):
        """Starts discovery broadcasting and listening loops."""
        self.is_running = True
        self.teacher_ip = get_lan_ip()
        
        self.listen_task = asyncio.create_task(self._udp_listen_loop())
        self.broadcast_task = asyncio.create_task(self._udp_announce_loop())
        logger.info("Teacher Discovery Server started.")

    async def stop(self):
        """Stops the discovery loops."""
        self.is_running = False
        if self.listen_task:
            self.listen_task.cancel()
        if self.broadcast_task:
            self.broadcast_task.cancel()
        logger.info("Teacher Discovery Server stopped.")

    async def _udp_listen_loop(self):
        """Listens on UDP port 9999 for Student heartbeat/discovery broadcasts."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, 'SO_REUSEPORT'):
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            except Exception:
                pass
                
        try:
            sock.bind(('', 9999))
            sock.setblocking(False)
            logger.info("Teacher UDP discovery listener bound to port 9999.")
        except Exception as e:
            logger.error(f"Failed to bind UDP discovery listener: {e}")
            sock.close()
            return

        loop = asyncio.get_running_loop()
        while self.is_running:
            try:
                data, addr = await loop.sock_recvfrom(sock, 1024)
                try:
                    payload = deserialize(data)
                    if isinstance(payload, dict) and payload.get("cmd") == "STUDENT_HEARTBEAT":
                        student_name = payload.get("student_name")
                        student_class = payload.get("student_class", "")
                        computer_name = payload.get("computer_name")
                        # Always prefer the packet source IP because it's guaranteed to route to the sender.
                        # Only fall back to payload 'ip_address' if addr is missing.
                        ip_address = addr[0] if addr else payload.get("ip_address")
                        mac_address = payload.get("mac_address")
                        
                        if mac_address:
                            # Authoritative check if student has active TCP connection session
                            is_online = False
                            if self.teacher_server and hasattr(self.teacher_server, 'sessions'):
                                is_online = mac_address in self.teacher_server.sessions
                                
                            status = "Online" if is_online else "Offline"
                            
                            # Upsert to database
                            student_id = self.db_manager.upsert_student(
                                student_name=student_name,
                                computer_name=computer_name,
                                ip_address=ip_address,
                                mac_address=mac_address,
                                status=status,
                                student_class=student_class
                            )
                            
                            # Send a direct unicast announcement back to the student
                            # to bypass Windows broadcast routing issues on virtual adapters.
                            try:
                                reply_payload = {
                                    "cmd": "TEACHER_HEARTBEAT",
                                    "ip": self.teacher_ip
                                }
                                reply_data = serialize(reply_payload)
                                sock.sendto(reply_data, (addr[0], 9999))
                                logger.debug(f"Sent unicast TEACHER_HEARTBEAT reply to student at {addr[0]}")
                            except Exception as ex:
                                logger.warning(f"Failed to send unicast discovery reply to {addr[0]}: {ex}")

                            # Trigger GUI refresh callback if provided
                            if self.student_discovered_callback:
                                self.student_discovered_callback(mac_address, payload)
                                
                except Exception as e:
                    logger.debug(f"Error parsing student UDP datagram: {e}")
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in UDP discovery listen loop: {e}")
                await asyncio.sleep(1)
                
        sock.close()

    async def _udp_announce_loop(self):
        """Periodically broadcasts Teacher announcements for student auto-discovery."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        
        while self.is_running:
            try:
                self.teacher_ip = get_lan_ip()  # Refresh IP if network interface changed
                payload = {
                    "cmd": "TEACHER_HEARTBEAT",
                    "ip": self.teacher_ip
                }
                data = serialize(payload)
                sock.sendto(data, ('<broadcast>', 9999))
                logger.debug("Sent Teacher UDP heartbeat/announcement broadcast.")
            except Exception as e:
                logger.error(f"Failed to broadcast Teacher UDP announcement: {e}")
                
            await asyncio.sleep(3)
        sock.close()
