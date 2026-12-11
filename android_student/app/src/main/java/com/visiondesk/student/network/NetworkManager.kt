package com.visiondesk.student.network

import com.visiondesk.student.capture.ScreenCapturer
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.content.Context
import android.os.Build
import android.util.Log
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.Socket

class NetworkManager(private val context: Context) {
    companion object {
        private const val TAG = "NetworkManager"
        private const val BROADCAST_PORT = 9999
        private const val TCP_PORT = 8888
    }

    private val _connectionState = MutableStateFlow("Disconnected")
    val connectionState: StateFlow<String> = _connectionState

    private val _teacherIpState = MutableStateFlow("Auto-Discovering...")
    val teacherIpState: StateFlow<String> = _teacherIpState

    private val _lastMessageState = MutableStateFlow("")
    val lastMessageState: StateFlow<String> = _lastMessageState

    private val _broadcastFrameState = MutableStateFlow<Bitmap?>(null)
    val broadcastFrameState: StateFlow<Bitmap?> = _broadcastFrameState

    private var isRunning = false
    private var tcpSocket: Socket? = null
    private var discoveredTeacherIp: String? = null
    private var manualTeacherIp: String? = null

    private val screenCapturer = ScreenCapturer(context)
    private var monitorJob: Job? = null

    fun setMediaProjection(projection: android.media.projection.MediaProjection?) {
        screenCapturer.setMediaProjection(projection)
    }

    fun start(studentName: String, studentClass: String, manualIp: String? = null) {
        if (isRunning) return
        isRunning = true
        manualTeacherIp = manualIp?.trim()?.takeIf { it.isNotEmpty() }

        _teacherIpState.value = if (manualTeacherIp != null) {
            "$manualTeacherIp (Manual)"
        } else {
            discoveredTeacherIp ?: "Auto-Discovering..."
        }

        CoroutineScope(Dispatchers.IO).launch {
            launch { udpHeartbeatLoop(studentName, studentClass) }
            launch { udpDiscoveryListenerLoop() }
            launch { tcpSupervisorLoop(studentName, studentClass) }
        }
    }

    fun stop() {
        isRunning = false
        stopMonitoringLoop()
        screenCapturer.stop()
        try {
            tcpSocket?.close()
        } catch (e: Exception) {
            Log.e(TAG, "Error closing TCP socket: ${e.message}")
        }
        _connectionState.value = "Disconnected"
    }

    private suspend fun udpHeartbeatLoop(studentName: String, studentClass: String) {
        val socket = DatagramSocket()
        socket.broadcast = true

        while (isRunning) {
            try {
                val payloadMap = mapOf(
                    "cmd" to "STUDENT_HEARTBEAT",
                    "student_name" to studentName,
                    "student_class" to studentClass,
                    "computer_name" to "Android-" + Build.MODEL,
                    "ip_address" to getLocalIpAddress(),
                    "mac_address" to getMacAddress()
                )

                val data = Protocol.serialize(payloadMap)
                
                // Broadcast
                val broadcastAddr = InetAddress.getByName("255.255.255.255")
                val packet = DatagramPacket(data, data.size, broadcastAddr, BROADCAST_PORT)
                socket.send(packet)

                // Unicast to manual IP if specified
                manualTeacherIp?.let { manualIp ->
                    try {
                        val manualAddr = InetAddress.getByName(manualIp)
                        val unicastPacket = DatagramPacket(data, data.size, manualAddr, BROADCAST_PORT)
                        socket.send(unicastPacket)
                    } catch (e: Exception) {
                        Log.e(TAG, "Unicast UDP error to $manualIp: ${e.message}")
                    }
                }

                Log.d(TAG, "Sent UDP discovery heartbeat packet.")
            } catch (e: Exception) {
                Log.e(TAG, "UDP broadcast error: ${e.message}")
            }
            delay(3000)
        }
        socket.close()
    }

    private suspend fun udpDiscoveryListenerLoop() {
        try {
            val socket = DatagramSocket(BROADCAST_PORT)
            socket.reuseAddress = true
            val buffer = ByteArray(2048)

            while (isRunning) {
                val packet = DatagramPacket(buffer, buffer.size)
                socket.receive(packet)

                try {
                    val data = packet.data.copyOf(packet.length)
                    val map = Protocol.deserialize(data)
                    if (map["cmd"] == "TEACHER_HEARTBEAT") {
                        val teacherIp = packet.address.hostAddress ?: map["ip"]?.toString()
                        if (teacherIp != null && teacherIp != discoveredTeacherIp) {
                            discoveredTeacherIp = teacherIp
                            if (manualTeacherIp == null) {
                                _teacherIpState.value = "$teacherIp (Auto)"
                            }
                            Log.i(TAG, "Discovered Teacher IP: $teacherIp")
                        }
                    }
                } catch (e: Exception) {
                    Log.d(TAG, "Error parsing datagram: ${e.message}")
                }
            }
            socket.close()
        } catch (e: Exception) {
            Log.e(TAG, "UDP Listener error: ${e.message}")
        }
    }

    private suspend fun tcpSupervisorLoop(studentName: String, studentClass: String) {
        while (isRunning) {
            if (tcpSocket != null && !tcpSocket!!.isClosed && tcpSocket!!.isConnected) {
                delay(2000)
                continue
            }

            val targetIp = manualTeacherIp ?: discoveredTeacherIp
            if (targetIp == null) {
                _connectionState.value = "Searching for Teacher..."
                delay(3000)
                continue
            }

            try {
                _connectionState.value = "Connecting to $targetIp..."
                tcpSocket = Socket(targetIp, TCP_PORT)
                _connectionState.value = "Connected to Teacher ($targetIp)"

                val outputStream = tcpSocket!!.getOutputStream()
                val inputStream = tcpSocket!!.getInputStream()

                // Send REGISTER packet (Teacher server requires "REGISTER" command & "mac_address")
                val regPayload = Protocol.serialize(
                    mapOf(
                        "student_name" to studentName,
                        "student_class" to studentClass,
                        "computer_name" to "Android-" + Build.MODEL,
                        "ip_address" to getLocalIpAddress(),
                        "mac_address" to getMacAddress()
                    )
                )
                val regPacket = Protocol.createPacket("REGISTER", regPayload)
                outputStream.write(regPacket)
                outputStream.flush()
                Log.i(TAG, "Sent REGISTER packet to Teacher at $targetIp")

                // Read loop for TCP messages
                while (isRunning && tcpSocket != null && !tcpSocket!!.isClosed) {
                    val (cmd, payload) = Protocol.readPacket(inputStream)
                    if (cmd == "BROADCAST_FRAME") {
                        try {
                            if (payload.isNotEmpty()) {
                                val bitmap = BitmapFactory.decodeByteArray(payload, 0, payload.size)
                                if (bitmap != null) {
                                    _broadcastFrameState.value = bitmap
                                }
                            }
                        } catch (e: Exception) {
                            Log.e(TAG, "Error decoding broadcast frame: ${e.message}")
                        }
                    } else {
                        val payloadData = if (payload.isNotEmpty()) {
                            try {
                                Protocol.deserialize(payload)
                            } catch (_: Exception) {
                                emptyMap<String, Any?>()
                            }
                        } else emptyMap<String, Any?>()
                        handleTeacherCommand(cmd, payloadData)
                    }
                }

            } catch (e: Exception) {
                Log.e(TAG, "TCP connection failed: ${e.message}")
                _connectionState.value = "Disconnected"
                _broadcastFrameState.value = null
            } finally {
                try {
                    tcpSocket?.close()
                } catch (_: Exception) {}
                tcpSocket = null
                _broadcastFrameState.value = null
            }

            delay(5000)
        }
    }

    private fun handleTeacherCommand(cmd: String, payload: Map<String, Any?>) {
        Log.i(TAG, "Received Teacher command: $cmd")
        when (cmd) {
            "CHAT_MSG", "CHAT_MESSAGE" -> {
                val sender = payload["sender"] ?: "Teacher"
                val text = payload["message"] ?: ""
                _lastMessageState.value = "$sender: $text"
            }
            "START_MONITOR" -> {
                val fps = (payload["fps"] as? Number)?.toInt() ?: 5
                val quality = (payload["quality"] as? Number)?.toInt() ?: 50
                val sizeList = payload["size"] as? List<*>
                val width = (sizeList?.getOrNull(0) as? Number)?.toInt() ?: 320
                val height = (sizeList?.getOrNull(1) as? Number)?.toInt() ?: 240

                _lastMessageState.value = "Teacher started monitoring"
                startMonitoringLoop(fps, quality, width, height)
            }
            "STOP_MONITOR" -> {
                stopMonitoringLoop()
                _lastMessageState.value = "Teacher stopped monitoring"
            }
            "START_BROADCAST" -> {
                _lastMessageState.value = "Teacher started screen broadcast!"
            }
            "STOP_BROADCAST" -> {
                _broadcastFrameState.value = null
                _lastMessageState.value = "Teacher stopped screen broadcast."
            }
            "LOCK_SCREEN" -> {
                _lastMessageState.value = "Screen Locked by Teacher"
            }
            "UNLOCK_SCREEN" -> {
                _lastMessageState.value = "Screen Unlocked"
            }
        }
    }

    private fun startMonitoringLoop(fps: Int, quality: Int, width: Int, height: Int) {
        stopMonitoringLoop()
        monitorJob = CoroutineScope(Dispatchers.IO).launch {
            val interval = 1000L / maxOf(1, fps)
            while (isRunning && isActive) {
                val jpegBytes = screenCapturer.captureFrameJpeg(width, height, quality)
                if (jpegBytes != null && tcpSocket != null && !tcpSocket!!.isClosed && tcpSocket!!.isConnected) {
                    try {
                        val packet = Protocol.createPacket("SCREEN_FRAME", jpegBytes)
                        val os = tcpSocket?.getOutputStream()
                        os?.write(packet)
                        os?.flush()
                    } catch (e: Exception) {
                        Log.e(TAG, "Error sending SCREEN_FRAME: ${e.message}")
                    }
                }
                delay(interval)
            }
        }
    }

    private fun stopMonitoringLoop() {
        monitorJob?.cancel()
        monitorJob = null
    }

    private fun getMacAddress(): String {
        try {
            val interfaces = java.net.NetworkInterface.getNetworkInterfaces()
            while (interfaces.hasMoreElements()) {
                val intf = interfaces.nextElement()
                val addrs = intf.hardwareAddress
                if (addrs != null && addrs.isNotEmpty()) {
                    val sb = StringBuilder()
                    for (b in addrs) {
                        sb.append(String.format("%02X:", b))
                    }
                    if (sb.length > 0) sb.deleteCharAt(sb.length - 1)
                    return sb.toString()
                }
            }
        } catch (e: Exception) {
            Log.e(TAG, "MAC lookup error: ${e.message}")
        }
        val id = (Build.MANUFACTURER + Build.MODEL + Build.BOARD).hashCode()
        return String.format("02:00:00:%02X:%02X:%02X", (id shr 16) and 0xFF, (id shr 8) and 0xFF, id and 0xFF)
    }

    private fun getLocalIpAddress(): String {
        try {
            val interfaces = java.net.NetworkInterface.getNetworkInterfaces()
            while (interfaces.hasMoreElements()) {
                val intf = interfaces.nextElement()
                val addrs = intf.inetAddresses
                while (addrs.hasMoreElements()) {
                    val addr = addrs.nextElement()
                    if (!addr.isLoopbackAddress && addr is java.net.Inet4Address) {
                        return addr.hostAddress ?: "127.0.0.1"
                    }
                }
            }
        } catch (e: Exception) {
            Log.e(TAG, "IP lookup error: ${e.message}")
        }
        return "127.0.0.1"
    }
}
