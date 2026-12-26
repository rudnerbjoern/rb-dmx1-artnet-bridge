# Send ArtDmx to RB-DMX1 Art-Net Bridge

[Start the bridge](bridge.md) on the sender's computer. Target IPv4 unicast
`127.0.0.1`, UDP destination port `6454` (`ARTNET_PORT`). The bridge binds
only to that loopback address. It has no configurable bind address, LAN
input, ArtPoll discovery response, ArtSync processing or sACN decoder.
Use a sender that can target the bridge directly and leave its port free.

## Map Net, Sub-Net and Universe to --universe

The CLI takes the complete 15-bit [Art-Net Port-Address](https://art-net.org.uk/art-net-glossary/).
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
assert address == 291
assert address.to_bytes(2, "little") == b"\x23\x01"
```

Use these bit widths only with fields in the ranges above. Some applications
number their first output 1 while transmitting address 0. Check the actual
Art-Net mapping before choosing the CLI value.

## Build and decode an ArtDmx packet offline

`decode_dmx(packet, universe)` takes the UDP payload as `bytes` and the
expected full Port-Address as an integer. It returns channel bytes on success.
Both malformed data and a different address return `None`. To isolate an
address mismatch, inspect bytes 14–15 and retry with the packet's address.
The decoder compares all 16 bits directly. It does not mask a reserved bit
or enforce the CLI range on the caller's integer.

| Offset | Size | What the bridge accepts |
| --- | --- | --- |
| 0 | 8 | ASCII `Art-Net` followed by a zero byte |
| 8 | 2 | ArtDmx opcode `0x5000` in little-endian order (`00 50`) |
| 10 | 2 | Protocol version at least 14, big-endian |
| 12, 13 | 1 each | Sequence and Physical fields, ignored by the bridge |
| 14 | 2 | Matching Port-Address, little-endian |
| 16 | 2 | Even channel count from 2 through 512, big-endian |
| 18 | Declared count | Exactly that many channel bytes, with no trailing bytes |

Omit the DMX start code. The decoder treats the first payload byte as
channel 1, even if a sender mistakenly includes a start code within an
otherwise valid payload.

This example uses a three-channel fixture starting at DMX channel 1. Append
one zero channel for an even ArtDmx length. Use complete channel values
from 0 to 255. The bridge performs no fixture patching or scaling.

```python
from rb_dmx1_artnet_bridge import decode_dmx

address = 291
levels = bytes([255, 0, 128, 0])
packet = (
    b"Art-Net\0\x00\x50\x00\x0e\x00\x00"
    + address.to_bytes(2, "little")
    + len(levels).to_bytes(2, "big")
    + levels
)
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
