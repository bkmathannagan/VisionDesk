package com.visiondesk.student.network

import com.fasterxml.jackson.databind.ObjectMapper
import org.msgpack.jackson.dataformat.MessagePackFactory
import java.io.InputStream
import java.io.OutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.charset.StandardCharsets
import java.util.zip.CRC32

/**
 * Kotlin implementation of the VisionDesk binary framing protocol.
 * Framing format:
 *   - Magic Header: 'VD01' (4 bytes)
 *   - Command Name: 16 bytes (null padded utf-8 string)
 *   - Payload Length: 4 bytes (Big Endian uint32)
 *   - Checksum: 4 bytes (Big Endian uint32 CRC32 of payload)
 *   - Payload: MessagePack encoded data
 */
object Protocol {
    val MAGIC = "VD01".toByteArray(StandardCharsets.US_ASCII)
    const val HEADER_SIZE = 28 // 4 + 16 + 4 + 4

    private val objectMapper = ObjectMapper(MessagePackFactory())

    fun serialize(data: Any): ByteArray {
        return objectMapper.writeValueAsBytes(data)
    }

    fun deserialize(data: ByteArray): Map<String, Any?> {
        @Suppress("UNCHECKED_CAST")
        return objectMapper.readValue(data, Map::class.java) as Map<String, Any?>
    }

    fun createPacket(command: String, payload: ByteArray = ByteArray(0)): ByteArray {
        val buffer = ByteBuffer.allocate(HEADER_SIZE + payload.size)
        buffer.order(ByteOrder.BIG_ENDIAN)

        // Magic (4 bytes)
        buffer.put(MAGIC)

        // Command (16 bytes null-padded)
        val cmdBytes = command.toByteArray(StandardCharsets.UTF_8)
        val paddedCmd = ByteArray(16)
        System.arraycopy(cmdBytes, 0, paddedCmd, 0, minOf(cmdBytes.size, 16))
        buffer.put(paddedCmd)

        // Payload Length (4 bytes uint32)
        buffer.putInt(payload.size)

        // Checksum (4 bytes uint32 CRC32)
        val crc = CRC32()
        crc.update(payload)
        buffer.putInt(crc.value.toInt())

        // Payload
        buffer.put(payload)

        return buffer.array()
    }

    fun readPacket(inputStream: InputStream): Pair<String, ByteArray> {
        val header = ByteArray(HEADER_SIZE)
        var totalRead = 0
        while (totalRead < HEADER_SIZE) {
            val read = inputStream.read(header, totalRead, HEADER_SIZE - totalRead)
            if (read == -1) throw Exception("Stream closed while reading header")
            totalRead += read
        }

        val buffer = ByteBuffer.wrap(header)
        buffer.order(ByteOrder.BIG_ENDIAN)

        // Verify Magic
        val magic = ByteArray(4)
        buffer.get(magic)
        if (!magic.contentEquals(MAGIC)) {
            throw IllegalArgumentException("Invalid magic header")
        }

        // Command string
        val cmdBytes = ByteArray(16)
        buffer.get(cmdBytes)
        val command = String(cmdBytes, StandardCharsets.UTF_8).trimEnd('\u0000')

        // Payload Length & Checksum
        val payloadLength = buffer.int
        val checksum = buffer.int.toLong() and 0xFFFFFFFFL

        // Read Payload
        val payload = ByteArray(payloadLength)
        var payloadRead = 0
        while (payloadRead < payloadLength) {
            val read = inputStream.read(payload, payloadRead, payloadLength - payloadRead)
            if (read == -1) throw Exception("Stream closed while reading payload")
            payloadRead += read
        }

        // Verify CRC32 Checksum
        val crc = CRC32()
        crc.update(payload)
        if (crc.value != checksum) {
            throw IllegalArgumentException("Checksum mismatch: expected $checksum, got ${crc.value}")
        }

        return Pair(command, payload)
    }
}
