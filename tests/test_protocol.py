"""Synthetic and published protocol vectors."""
import struct

from custom_components.timemore_dot.protocol import Decoder, command, is_dot


def test_published_command_vectors():
    assert command(2, 5).hex() == "a55a020500005a51"
    assert command(3, 6, b"\0").hex() == "a55a0306000100e8a7"


def test_discovery_requires_vendor_type_and_service():
    custom = ["0000fff0-0000-1000-8000-00805f9b34fb"]
    assert is_dot({65535: b"\x01\x01"}, custom)
    assert is_dot({65535: b"\x02\x01\x80"}, custom)
    assert not is_dot({65535: b"\x02\x02"}, custom)
    assert not is_dot({65535: b"\x01\x01"}, [])
    assert not is_dot({}, custom)


def test_fragmented_notification_and_crc_modes():
    # Synthetic telemetry with the zero checksum observed on Dot notifications.
    packet = bytes.fromhex("a55a01010009") + struct.pack(">ihHB", -123, 15, 42, 0) + b"\0\0"
    read_battery = command(2, 5, bytes([3, 74]))
    decoder = Decoder()
    assert decoder.feed(b"noise" + packet[:5]) == []
    assert decoder.feed(packet[5:] + read_battery) == [(1, (-12.3, 1.5, 42)), (5, 74)]


def test_invalid_payloads_and_write_ack_do_not_become_samples():
    decoder = Decoder()
    sample = command(1, 1, struct.pack(">ihHB", 123, 15, 42, 1))
    assert decoder.feed(sample) == [(1, (None, None, 42))]
    assert decoder.feed(command(3, 6, b"\1")) == []
    assert decoder.feed(command(2, 6, b"\0")) == [(6, 0)]
    assert decoder.feed(command(2, 5, b"\0\xff")) == []
    assert decoder.feed(command(2, 5, b"\1\x33")[:-1] + b"\1") == []
    bogus_length = bytes.fromhex("a55a0101ffff")
    assert decoder.feed(bogus_length + command(2, 5, b"\1\x33")) == [(5, 51)]
