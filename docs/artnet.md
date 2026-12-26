# Send ArtDmx to RB-DMX1 Art-Net Bridge

[Start the bridge](bridge.md) on the sender's computer. Target IPv4 unicast
`127.0.0.1`, UDP destination port `6454` (`ARTNET_PORT`). The bridge binds
only to that loopback address. It has no configurable bind address, LAN
input, ArtPoll discovery response, ArtSync processing or sACN decoder.
Use a sender that can target the bridge directly and leave its port free.

## Map Net, Sub-Net and Universe to --universe

The CLI takes the complete 15-bit [Art-Net Port-Address](https://art-net.org.uk/art-net-glossary/).
Use the sender's zero-based fields. Net occupies bits 14–8, Sub-Net bits
7–4 and Universe bits 3–0. The top bit of the two-byte field stays zero.

For **Net 1, Sub-Net 2, Universe 3**, compute
`(1 << 8) | (2 << 4) | 3 = 256 + 32 + 3 = 291` (hex `0x0123`).
Run `rb-dmx1-artnet-bridge --universe 291` on the receiver.
`--universe 3` would select Net 0, Sub-Net 0, Universe 3.

In the ArtDmx UDP payload, byte 14 is SubUni, combining Sub-Net and
Universe as `(2 << 4) | 3 = 0x23`. Byte 15 is Net, here `0x01`.
This is the little-endian representation of 291, `b"\x23\x01"`.

USB output always drives the same adapter. Changing the address filters
incoming packets. It does not change the UDP port or shift DMX channels.

| Net (0–127) | Sub-Net (0–15) | Universe (0–15) | CLI argument | Bytes at offsets 14–15 (hex) |
| --- | --- | --- | --- | --- |
| 0 | 0 | 0 | `--universe 0` | `00 00` |
| 0 | 1 | 0 | `--universe 16` | `10 00` |
| 1 | 2 | 3 | `--universe 291` | `23 01` |
| 127 | 15 | 15 | `--universe 32767` | `ff 7f` |

```python
net, subnet, universe = 1, 2, 3
address = (net << 8) | (subnet << 4) | universe
wire = address.to_bytes(2, "little")
assert address == 291 == 0x0123
assert wire == b"\x23\x01"
assert int.from_bytes(wire, "little") == address
print(f"rb-dmx1-artnet-bridge --universe {address}")  # --universe 291
```

Use these bit widths only with fields in the ranges above. Some applications
number their first output 1 while transmitting address 0. Check the actual
Art-Net mapping before choosing the CLI value.

## ArtDmx packet layout and byte order

An ArtDmx UDP payload consists of an 18-byte header followed by one byte
per DMX channel. Offsets below start at zero in the bytes you pass to
Python's `socket.sendto`. The operating system adds the UDP and IP headers.
The [Art-Net specification](https://art-net.org.uk/downloads/art-net.pdf)
calls the opcode OpDmx. Its numeric value is `0x5000`, sent low byte first.

`decode_dmx(packet, universe)` takes the UDP payload as `bytes` and the
expected full Port-Address as an integer. It returns channel bytes on success.
Both malformed data and a different address return `None`. To isolate an
address mismatch, inspect bytes 14–15 and retry with the packet's address.
The decoder compares all 16 bits directly. It does not mask a reserved bit
or enforce the CLI range on the caller's integer.

| Byte offsets (inclusive) | Field | Encoding and example bytes (hex) |
| --- | --- | --- |
| 0–7 | ID | ASCII `Art-Net` followed by a zero byte (`41 72 74 2d 4e 65 74 00`) |
| 8–9 | OpCode | Little-endian `0x5000` → `00 50` |
| 10–11 | ProtVerHi, ProtVerLo | Big-endian version 14 → `00 0e`. The decoder accepts 14 or higher. |
| 12 | Sequence | `00` disables sequencing. The bridge ignores this field. |
| 13 | Physical | `00` in this example. The bridge ignores this field. |
| 14–15 | SubUni, Net | Little-endian Port-Address 291 → `23 01`. Must match the receiver. |
| 16–17 | LengthHi, LengthLo | Big-endian channel count 4 → `00 04` |
| 18 onward | Data | Exactly the declared channel bytes, here `ff 00 80 00` |

Encode only the channel count in the length field. For an even count
`n` from 2 through 512, `LengthHi = n >> 8` and `LengthLo = n & 0xff`.
Two channels use `00 02`, 256 use `01 00` and 512 use `02 00`.
The complete UDP payload must be exactly `18 + n` bytes (20 to 530).

Omit the DMX start code. The decoder treats the first payload byte as
channel 1, even if a sender mistakenly includes a start code within an
otherwise valid payload.

## Build and decode an ArtDmx packet offline

This Python helper builds the UDP payload for `sendto`. It is example
code, separate from the bridge API. It rejects odd lengths instead of
silently changing the channel data. For a three-channel fixture, append
one zero channel for an even ArtDmx length. Use complete channel values
from 0 to 255. The bridge performs no fixture patching or scaling.

```python
from rb_dmx1_artnet_bridge import decode_dmx


def build_artdmx(port_address: int, channels: bytes) -> bytes:
    """Build an ArtDmx UDP payload for 127.0.0.1 port 6454."""
    if not 0 <= port_address <= 32767:
        raise ValueError("Port-Address must be in 0..32767")
    count = len(channels)
    if not 2 <= count <= 512 or count % 2:
        raise ValueError("Expected an even channel count from 2 through 512")
    return (
        b"Art-Net\0"
        + (0x5000).to_bytes(2, "little")  # OpDmx: 00 50
        + (14).to_bytes(2, "big")  # Protocol version: 00 0e
        + b"\x00\x00"  # Sequence, Physical
        + port_address.to_bytes(2, "little")
        + count.to_bytes(2, "big")  # LengthHi, LengthLo
        + channels  # Channel 1 first, no start code
    )


levels = bytes([255, 0, 128, 0])
packet = build_artdmx(291, levels)
assert packet == bytes.fromhex("41 72 74 2d 4e 65 74 00 00 50 00 0e 00 00 23 01 00 04 ff 00 80 00")
assert build_artdmx(0, bytes(512))[16:18] == b"\x02\x00"
assert decode_dmx(packet, 291) == levels
assert decode_dmx(packet, 0) is None
assert decode_dmx(packet[:-1], 291) is None
assert decode_dmx(packet + b"\0", 291) is None
```

## Map DMX channels 1 through 512

Channel `n` occupies payload index `n - 1`. A short frame always starts at
channel 1. USB encoding fills the rest with zeros, so a short update clears
previous levels beyond its end. Maintain the complete state in your sender
if other channels need to stay active.

```python
from rb_dmx1_artnet_bridge import decode_dmx

channels = bytearray(512)
channels[0] = 32
channels[511] = 200
header = bytes.fromhex("41 72 74 2d 4e 65 74 00 00 50 00 0e 00 00 00 00 02 00")
frame = decode_dmx(header + bytes(channels), 0)
assert frame is not None
assert (frame[0], frame[511]) == (32, 200)
```

## Send continuous ArtDmx from Python over UDP

Run `rb-dmx1-artnet-bridge --universe 0` in a separate terminal with one
RB-DMX1 connected. Disconnect the DMX output for testing. Wait for
`Listening`, then run this script on the same host. It sends zeros for
about two seconds at a nominal 25 frames per second. It needs no USB
access of its own. The OS chooses a source port for the unbound socket.

```python
import socket
import time

from rb_dmx1_artnet_bridge import ARTNET_PORT, decode_dmx

address = 0
channels = bytes(512)
packet = (
    b"Art-Net\0\x00\x50\x00\x0e\x00\x00"
    + address.to_bytes(2, "little")
    + len(channels).to_bytes(2, "big")
    + channels
)
assert decode_dmx(packet, address) == channels

with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
    for _ in range(50):
        sender.sendto(packet, ("127.0.0.1", ARTNET_PORT))
        time.sleep(0.04)
```

Expect `Received ArtDmx with 512 channels` on the bridge after USB startup.
A successful `sendto` alone does not confirm delivery. For a live sender,
rebuild the packet when levels change and continue transmitting when they
stay constant. After one second without matching input the active bridge
sends zeros. By default it keeps running until Ctrl+C.

## Route QLC+ or another lighting application

The [QLC+ 5 Art-Net plugin documentation](https://docs.qlcplus.org/v5/plugins/art-net)
describes loopback output and universe mapping. This is a configuration
to try, without a verified end-to-end compatibility claim.

1. Start `rb-dmx1-artnet-bridge --universe 0` with the DMX output disconnected.
2. In QLC+, patch universe 1 to the Art-Net **output** on the loopback
   interface. Check that the destination is `127.0.0.1` on UDP 6454.
3. Check the output's Art-Net Universe setting. The default mapping for
   QLC+ universe 1 is 0. An override must match `--universe`.
4. Choose **Full** transmission for continuous 512-channel frames. Enable
   output with all levels zero. Check the bridge's reported channel count.

If the plugin also binds the receive port, the two applications may conflict
or datagrams may go to the wrong socket. Stop QLC+ and try the standalone
Python sender to isolate the problem. A setup that requires exclusive use of
the same endpoint cannot run alongside this bridge. Other applications
need the same loopback destination, Port-Address, valid ArtDmx lengths and
continuous output. Discovery-only or broadcast-only operation is insufficient.
