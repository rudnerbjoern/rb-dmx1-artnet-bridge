"""ArtDmx decoding with explicit wire bytes for each invalid header field."""

import pytest

from rb_dmx1_artnet_bridge import decode_dmx

# Protocol 14, port address 0x0102 (little endian), four channels (big endian).
HEADER = b"Art-Net\0\x00P\x00\x0e\x00\x00\x02\x01"
CHANNELS = b"\x00\x7f\xfe\xff"
PACKET = HEADER + b"\x00\x04" + CHANNELS


def test_selects_little_endian_port_address() -> None:
    assert decode_dmx(PACKET, 258) == CHANNELS
    assert decode_dmx(PACKET, 0) is None


@pytest.mark.parametrize(("universe", "size"), [(0, 2), (32767, 512)])
def test_accepts_protocol_limits(universe: int, size: int) -> None:
    channels = bytes(size)
    packet = HEADER[:14] + universe.to_bytes(2, "little") + size.to_bytes(2, "big") + channels
    assert decode_dmx(packet, universe) == channels


@pytest.mark.parametrize(
    "packet",
    [
        pytest.param(PACKET[:17], id="short-header"),
        pytest.param(b"!" + PACKET[1:], id="wrong-signature"),
        pytest.param(PACKET[:8] + b"\x00\x20" + PACKET[10:], id="wrong-opcode"),
        pytest.param(PACKET[:11] + b"\x0d" + PACKET[12:], id="old-protocol"),
        pytest.param(PACKET[:-1], id="truncated-data"),
        pytest.param(PACKET + b"\0", id="trailing-data"),
        pytest.param(HEADER + b"\x00\x00", id="no-channels"),
        pytest.param(HEADER + b"\x00\x03" + CHANNELS[:3], id="odd-length"),
        pytest.param(HEADER + b"\x02\x02" + bytes(514), id="too-many-channels"),
    ],
)
def test_ignores_malformed_packets(packet: bytes) -> None:
    assert decode_dmx(packet, 258) is None
