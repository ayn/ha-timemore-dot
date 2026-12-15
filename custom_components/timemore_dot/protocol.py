"""Timemore TES017 BLE framing, independent of Home Assistant."""

from struct import unpack

SERVICE = "0000fff0-0000-1000-8000-00805f9b34fb"
NOTIFY = "0000fff1-0000-1000-8000-00805f9b34fb"
WRITE = "0000fff2-0000-1000-8000-00805f9b34fb"
MODEL = "00002a24-0000-1000-8000-00805f9b34fb"
HEADER = b"\xa5\x5a"
MAX_PAYLOAD = 64
TARE = 0x0D


def is_dot(manufacturer_data, services):
    """Match both the vendor model marker and the custom service."""
    data = manufacturer_data.get(65535, b"")
    return data[:2] in (b"\x01\x01", b"\x02\x01") and SERVICE in services


def crc16(data: bytes) -> int:
    """Reflected CRC-16/IBM used by the scale, with the MODBUS initial value."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc


def command(opcode: int, code: int, payload: bytes = b"") -> bytes:
    body = HEADER + bytes((opcode, code)) + len(payload).to_bytes(2, "big") + payload
    return body + crc16(body).to_bytes(2, "big")


class Decoder:
    """Recover complete telemetry frames from one BLE connection."""

    def __init__(self):
        self._buffer = bytearray()

    def feed(self, data: bytes) -> list[tuple]:
        self._buffer.extend(data)
        samples = []
        while len(self._buffer) >= 6:
            start = self._buffer.find(HEADER)
            if start == -1:
                # A split frame may start with the last byte of this notification.
                self._buffer[:] = self._buffer[-1:] if self._buffer[-1] == HEADER[0] else b""
                break
            if start:
                del self._buffer[:start]
                if len(self._buffer) < 6:
                    break
            size = int.from_bytes(self._buffer[4:6], "big")
            if size > MAX_PAYLOAD:
                del self._buffer[0]
                continue
            total = size + 8
            if len(self._buffer) < total:
                break
            frame = bytes(self._buffer[:total])
            del self._buffer[:total]
            value = _sample(frame)
            if value is not None:
                samples.append((frame[3], value))
        return samples


def _sample(frame: bytes):
    opcode, code = frame[2:4]
    payload = frame[6:-2]
    checksum = int.from_bytes(frame[-2:], "big")
    # Some firmware emits zero checksums on its uplink. Validate every
    # nonzero checksum, and always enforce opcode, payload length and range.
    if checksum and crc16(frame[:-2]) != checksum:
        return None
    if opcode == 3 and code == TARE and payload in (b"\0", b"\1"):
        return payload == b"\1"
    if opcode not in (1, 2):
        return None
    if opcode == 1 and code == 1 and len(payload) == 9:
        weight, flow, timer, overload = unpack(">ihHB", payload)
        if timer <= 3599 and overload in (0, 1):
            if overload:
                return (None, None, timer)
            return (weight / 10, flow / 10, timer)
    if code == 5 and len(payload) == 2 and payload[1] <= 100:
        return payload[1]
    if code == 6 and len(payload) == 1 and payload[0] in (0, 1):
        return payload[0]
    return None
