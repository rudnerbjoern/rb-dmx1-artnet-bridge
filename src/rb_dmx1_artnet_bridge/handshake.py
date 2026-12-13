"""Build the RB-DMX1 startup messages and validate device replies."""

HANDSHAKE_HEADER = bytes.fromhex("00f001000100")
HOST_IDENTITY = b"\x01\x0bPioneerDJ\x02\x0brekordbox"
DEVICE_IDENTITY = b"\x01\x0bPioneerDJ\x02\x08RBDMX1"
# Field 0x05 is shared by the RBDMX1 model and host protocol, not a unit serial.
# https://swiftb0y.github.io/CDJHidProtocol/hid-analysis/handshake.html (table 4)
MODEL_CODE = bytes.fromhex("9302d5e679ed0a9eed73")


def fnv1a(data: bytes) -> bytes:
    value = 0x811C9DC5
    for byte in data:
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value.to_bytes(4, "big")


def pack_nibbles(data: bytes) -> bytes:
    return bytes(nibble for byte in data for nibble in (byte >> 4, byte & 15))


def make_handshake_report(stage: int, contents: bytes) -> bytes:
    return (HANDSHAKE_HEADER + bytes((stage, len(contents) + 2)) + contents).ljust(64, b"\0")


def handshake_response(host_seed: bytes, reply: bytes) -> bytes:
    expected = HANDSHAKE_HEADER + b"\x13\x29" + DEVICE_IDENTITY + b"\x04\x0a"
    if not reply.startswith(expected) or reply[37:39] != b"\x03\x0a":
        raise ValueError("Unexpected RB-DMX1 startup response format")
    seed_nibbles = reply[39:47]
    if len(seed_nibbles) != 8 or any(nibble > 15 for nibble in seed_nibbles):
        raise ValueError("Invalid RB-DMX1 startup challenge")
    device_seed = bytes(
        (hi << 4) | lo for hi, lo in zip(seed_nibbles[::2], seed_nibbles[1::2], strict=True)
    )
    secret = (int.from_bytes(device_seed, "big") ^ 0x680131FB).to_bytes(4, "big")
    if pack_nibbles(fnv1a(host_seed + secret)) != reply[29:37]:
        raise ValueError("RB-DMX1 failed to authenticate its startup response")
    return make_handshake_report(
        0x14,
        HOST_IDENTITY
        + b"\x04\x0a"
        + pack_nibbles(fnv1a(device_seed + secret))
        + b"\x05\x16"
        + pack_nibbles(MODEL_CODE),
    )
