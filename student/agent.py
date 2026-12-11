import asyncio
import logging
import os
import sys
import winreg
import socket
from common.config import load_student_config, save_student_config
from common.protocol import serialize, deserialize
from student.receiver import BroadcastReceiver
from student.network import StudentClient, get_lan_ip, get_mac_address

logger = logging.getLogger("StudentAgent")

class StudentAgent:
    def __init__(self):
        self.config = load_student_config()
        self.receiver = BroadcastReceiver()
        self.client = StudentClient(self.config, self.receiver)
        self.receiver.set_client(self.client)
        
        self.is_running = False
        self.discovered_teacher_ip = None
        self.tcp_task = None
        self.udp_send_task = None
        self.udp_listen_task = None

        # Setup auto start on startup if configured
        self.setup_autostart()

    def show_dashboard(self):
        if self.receiver:
            self.receiver.show_dashboard()

    def setup_autostart(self):
        """Sets or clears registry for auto start based on configuration."""
        enabled = self.config.get("auto_start", True)
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        key_name = "VisionDeskStudent"
        
        executable = sys.executable
        script_path = os.path.abspath(sys.argv[0])
        
        # Format the startup command depending on whether running raw python script or compiled exe
        if script_path.endswith('.py'):
            # Convert python.exe to pythonw.exe to run without CMD window popping up
            if executable.endswith("python.exe"):
                executable = executable.replace("python.exe", "pythonw.exe")
            cmd_str = f'"{executable}" "{script_path}"'
        else:
            cmd_str = f'"{script_path}"'
            
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE)
            if enabled:
                winreg.SetValueEx(key, key_name, 0, winreg.REG_SZ, cmd_str)
                logger.info("Auto-start registry entry configured.")
            else:
                try:
                    winreg.DeleteValue(key, key_name)
                    logger.info("Auto-start registry entry removed.")
                except FileNotFoundError:
                    pass
            winreg.CloseKey(key)
        except Exception as e:
            logger.error(f"Failed to configure registry auto-start: {e}")

    async def start(self):
        """Starts the Student Agent async loops."""
        self.is_running = True
        logger.info("Student Agent starting up...")

        # Start UDP Discovery/Heartbeat loop
        self.udp_send_task = asyncio.create_task(self._udp_broadcast_loop())
        
        # Start UDP Listening loop (to discover teacher IP if set to auto)
        if self.config.get("teacher_ip") == "auto":
            self.udp_listen_task = asyncio.create_task(self._udp_listen_loop())
            
        # Start TCP Reconnection supervisor
        self.tcp_task = asyncio.create_task(self._tcp_supervisor_loop())

    async def stop(self):
        """Stops the agent loops."""
        self.is_running = False
        logger.info("Student Agent shutting down...")
        
        if self.udp_send_task:
            self.udp_send_task.cancel()
        if self.udp_listen_task:
            self.udp_listen_task.cancel()
        if self.tcp_task:
            self.tcp_task.cancel()
            
        await self.client.cleanup()

    async def _udp_broadcast_loop(self):
        """Periodically broadcasts UDP packet to announce presence to Teacher Console."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        
        while self.is_running:
            try:
                # Update current IP details (in case network interface changes)
                self.client.ip = get_lan_ip()
                
                payload = {
                    "cmd": "STUDENT_HEARTBEAT",
                    "student_name": self.client.student_name,
                    "student_class": self.client.student_class,
                    "computer_name": self.client.computer_name,
                    "ip_address": self.client.ip,
                    "mac_address": self.client.mac
                }
                data = serialize(payload)
                # Broadcast on port 9999
                sock.sendto(data, ('<broadcast>', 9999))
                logger.debug("Sent UDP discovery broadcast packet.")
            except Exception as e:
                logger.error(f"Failed to send UDP discovery packet: {e}")
                
            await asyncio.sleep(3)
        sock.close()

    async def _udp_listen_loop(self):
        """Listens for Teacher announcements to auto-discover the teacher's IP address."""
        # Create standard non-blocking UDP socket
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
            logger.info("UDP auto-discovery listener bound to port 9999.")
        except Exception as e:
            logger.error(f"Failed to bind UDP discovery listener: {e}")
            sock.close()
            return

        loop = asyncio.get_running_loop()
        while self.is_running:
            try:
                # Wait for data using loop.sock_recvfrom
                data, addr = await loop.sock_recvfrom(sock, 1024)
                try:
                    payload = deserialize(data)
                    if isinstance(payload, dict) and payload.get("cmd") == "TEACHER_HEARTBEAT":
                        # Always prefer the packet source IP because it's guaranteed to route to the sender.
                        # Only fall back to payload 'ip' if addr is missing.
                        teacher_ip = addr[0] if addr else payload.get("ip")
                        if teacher_ip and teacher_ip != self.discovered_teacher_ip:
                            logger.info(f"Discovered teacher at IP: {teacher_ip}")
                            self.discovered_teacher_ip = teacher_ip
                except Exception as e:
                    logger.debug(f"Error parsing UDP datagram: {e}")
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in UDP listen loop: {e}")
                await asyncio.sleep(1)
                
        sock.close()

    async def _tcp_supervisor_loop(self):
        """Supervises the TCP connection to the teacher and handles auto-reconnect."""
        reconnect_interval = self.config.get("reconnect_interval", 5)
        
        while self.is_running:
            # Skip loop if connection is already active
            if self.client.writer and not self.client.writer.is_closing():
                await asyncio.sleep(2)
                continue

            candidates = []
            config_ip = self.config.get("teacher_ip")
            
            if config_ip and config_ip != "auto":
                candidates.append(config_ip)
            else:
                if self.discovered_teacher_ip:
                    candidates.append(self.discovered_teacher_ip)
                else:
                    # Fallback candidates only if UDP auto-discovery hasn't resolved an IP yet
                    lan_ip = get_lan_ip()
                    for fallback in ["127.0.0.1", lan_ip]:
                        if fallback and fallback not in candidates:
                            candidates.append(fallback)
                        
            port = self.config.get("teacher_port", 8888)
            connected = False
            
            for target_ip in candidates:
                if not self.is_running:
                    break
                try:
                    logger.info(f"Attempting TCP connection to teacher at {target_ip}:{port}")
                    await self.client.connect_and_run(target_ip, port)
                    self.discovered_teacher_ip = target_ip
                    connected = True
                    break
                except Exception as e:
                    logger.debug(f"Connection attempt to {target_ip}:{port} failed: {e}")
                    
            if not connected:
                # Wait before retrying connection cycle
                await asyncio.sleep(reconnect_interval)
