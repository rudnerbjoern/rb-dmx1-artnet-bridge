"""Decode local ArtDmx datagrams for one port address."""

ARTNET_PORT = 6454
ARTNET_DMX = b"Art-Net\0\x00\x50"


def decode_dmx(packet: bytes, universe: int) -> bytes | None:
    """Return channel bytes for a matching ArtDmx UDP payload, otherwise None.

    The 18-byte header starts with b"Art-Net\\0" and the little-endian
    opcode 0x5000 (00 50). Bytes 10:12 hold the big-endian version (>=14).
    Sequence and Physical are ignored. Bytes 14:16 hold the little-endian
    Port-Address. Bytes 16:18 hold the big-endian channel count, which must
    be even (2..512) and equal len(packet) - 18. See docs/artnet.md for a
    Python packet builder.
    """
    if len(packet) < 18 or not packet.startswith(ARTNET_DMX):
        return None
    version = int.from_bytes(packet[10:12], "big")
    port_address = int.from_bytes(packet[14:16], "little")
    size = int.from_bytes(packet[16:18], "big")
    if version < 14 or port_address != universe or not 2 <= size <= 512 or size % 2:
        return None
    if len(packet) != 18 + size:
        return None
    return packet[18:]
