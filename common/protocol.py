import asyncio
import struct
import zlib
import msgpack
from typing import Tuple, Any

MAGIC = b'VD01'
HEADER_FORMAT = '>4s16sII'  # Magic (4s), Command (16s), Length (I), Checksum (I)
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)

def serialize(data: Any) -> bytes:
    """Serialize data using MessagePack."""
    return msgpack.packb(data)

def deserialize(data: bytes) -> Any:
    """Deserialize MessagePack data."""
    return msgpack.unpackb(data)

def create_packet(command: str, payload: bytes = b'') -> bytes:
    """
    Creates a binary packet with header and checksum.
    Header structure (28 bytes):
      - Magic: 'VD01' (4 bytes)
      - Command: 16 bytes (padded with null bytes)
      - Payload Length: 4 bytes (uint32)
      - Checksum: 4 bytes (uint32 CRC32 of payload)
    """
    cmd_bytes = command.encode('utf-8')[:16]
    cmd_bytes = cmd_bytes.ljust(16, b'\x00')
    length = len(payload)
    checksum = zlib.crc32(payload) & 0xffffffff
    
    header = struct.pack(HEADER_FORMAT, MAGIC, cmd_bytes, length, checksum)
    return header + payload

async def read_packet(reader: asyncio.StreamReader) -> Tuple[str, bytes]:
    """
    Reads a single packet from the StreamReader.
    Returns (command_str, payload_bytes).
    Raises ConnectionError if connection closed or packet is invalid.
    """
    try:
        header_bytes = await reader.readexactly(HEADER_SIZE)
    except (asyncio.IncompleteReadError, ConnectionError):
        raise ConnectionError("Connection closed while reading header")
        
    magic, cmd_bytes, length, checksum = struct.unpack(HEADER_FORMAT, header_bytes)
    
    if magic != MAGIC:
        raise ValueError(f"Invalid packet magic: {magic}")
        
    # Decode command name (strip null bytes)
    command = cmd_bytes.decode('utf-8', errors='ignore').rstrip('\x00')
    
    try:
        payload = await reader.readexactly(length)
    except (asyncio.IncompleteReadError, ConnectionError):
        raise ConnectionError("Connection closed while reading payload")
        
    # Verify checksum
    calc_checksum = zlib.crc32(payload) & 0xffffffff
    if calc_checksum != checksum:
        raise ValueError(f"Checksum mismatch: expected {checksum}, got {calc_checksum}")
        
    return command, payload
