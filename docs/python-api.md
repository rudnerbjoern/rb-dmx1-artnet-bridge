# RB-DMX1 Art-Net Bridge Python API

Install `rb-dmx1-artnet-bridge` in a Python 3.11+ environment. Import the
public API from `rb_dmx1_artnet_bridge`. For continuous local Art-Net input
choose `run`. For a program that already has DMX levels use `Device`
directly. Both open real hardware. Packet and report helpers work offline.

## Run the blocking bridge and handle errors

`run(universe: int, exit_on_idle: bool = False) -> None` binds IPv4
loopback on `ARTNET_PORT` (6454) and opens the device immediately. Validate
the Port-Address before calling it. Unlike the CLI, `run` does not range-check
the integer. The following program requires one connected RB-DMX1. Disconnect
the DMX output for testing. Without a matching sender it returns after about
15 seconds because `exit_on_idle` is enabled. This single-session mode
propagates transport errors to the caller.

With the default `exit_on_idle=False`, `run` retries failed sessions in the
calling process until interrupted. It waits one second between attempts and
requires fresh input after reopening. Use the [CLI watchdog](bridge.md)
for recovery from worker crashes or hangs. Direct `Device` calls still raise
errors without automatic retries.

```python
from rb_dmx1_artnet_bridge import run

address = 0
if not 0 <= address <= 32767:
    raise ValueError("Invalid Art-Net Port-Address")
try:
    run(universe=address, exit_on_idle=True)
except (OSError, RuntimeError, ValueError) as error:
    raise SystemExit(f"Bridge failed: {error}") from error
```

The first valid matching packet starts the USB session. `REPORT_PERIOD`
is 0.012 seconds per frame. During output, after `INPUT_TIMEOUT` (1.0 second)
without a match the example sends one blackout and returns. By default the bridge
repeats blackout frames until matching input resumes. See [shutdown and
timing](bridge.md) for Ctrl+C behavior and write failures.

## Call the CLI parser from Python

`main(argv: Sequence[str] | None = None) -> None` uses the process arguments
when `argv` is `None`. Pass a list without the program name for explicit
options. For example, `main(["--universe", "0", "--exit-on-idle"])` runs the
blocking bridge. Without `--exit-on-idle`, `main` starts a supervised worker.
Call it under an `if __name__ == "__main__":` guard in scripts so the spawned
worker can import the entry module. In single-session mode the CLI converts
`OSError`, `RuntimeError` and `ValueError`
from `run` to `SystemExit(1)`. Invalid arguments raise `SystemExit(2)`.
Help works without hardware.

```python
from rb_dmx1_artnet_bridge import main

try:
    main(["--help"])
except SystemExit as result:
    assert result.code == 0
```

## Decode ArtDmx and encode HID reports offline

`decode_dmx(packet: bytes, universe: int) -> bytes | None` accepts an
[ArtDmx UDP payload](artnet.md) with an even number of channels from 2 to
512. It returns `None` for a malformed packet or address mismatch.

`encode_reports(channels: bytes) -> Iterator[bytes]` accepts **1 to 512**
channel bytes, including odd lengths. It inserts the zero DMX start code
and pads the unused slots. A frame yields nine 65-byte HIDAPI writes.
Each includes a leading zero report ID, six header bytes and 58 data bytes.
The report ID belongs to the HIDAPI write buffer. The underlying unnumbered
USB report is 64 bytes.

```python
from rb_dmx1_artnet_bridge import decode_dmx, encode_reports

packet = bytes.fromhex("41 72 74 2d 4e 65 74 00 00 50 00 0e 00 00 00 00 00 02 ff 40")
levels = decode_dmx(packet, 0)
assert levels == bytes([255, 64])
reports = list(encode_reports(levels))
assert len(reports) == 9
assert all(len(report) == 65 and report[0] == 0 for report in reports)
assert [report[3] for report in reports] == list(range(1, 10))
slots = b"".join(report[7:] for report in reports)
assert slots == b"\0" + levels + bytes(519)
```

A length outside 1–512 raises `ValueError` when the iterator advances.
Do not prepend a start code to the channel bytes.

```python
from rb_dmx1_artnet_bridge import encode_reports

for size in (0, 513):
    reports = encode_reports(bytes(size))
    try:
        next(reports)
    except ValueError as error:
        print(error)
    else:
        raise AssertionError("Invalid frame accepted")
```

## Choose a USB device and send one blackout

`Device()` enumerates USB vendor `0x2B73` and product `0x0022` with HIDAPI
and opens a unique path for interface 2. Repeated entries for one path
count once. If **all** interface numbers are `-1`, it accepts exactly one
unique path across those entries. Missing or ambiguous choices raise
`RuntimeError`. There is no serial-number selection. An open failure can
raise `OSError`. Check permissions and other software using the adapter.

The example needs one connected RB-DMX1. Disconnect the DMX cable before
testing. Stop any running bridge first. Use one startup per session and
let the context manager release the device on success or exception.

```python
from rb_dmx1_artnet_bridge import Device

with Device() as device:
    device.start()
    device.send(bytes(512))
```

- `start() -> None` performs the startup exchange and configures timing.
  Opening the device alone does not start output.
- `send(channels: bytes) -> None` writes one frame synchronously using
  `encode_reports`. It does not check whether you called `start()`, pace
  repeated frames, monitor timeouts or retry failed writes.
- `close() -> None` releases the handle. Repeated closes are safe. The
  context manager calls `close()` without sending any blackout. If needed,
  send `bytes(512)` while the session is still open. Sending a valid frame
  after close raises `RuntimeError`. Create a new `Device` to reopen.
- `write(report: bytes) -> None` is a low-level HIDAPI write. Negative or
  short writes raise `OSError`. For normal DMX data use `send`.
- `wait_for_stage(stage: int) -> bytes` waits for a 64-byte reply matching
  the startup header and stage. Its deadline is three seconds per call.
  `TimeoutError` is an `OSError` subclass. A rejected acknowledgement raises
  `ValueError` in `start`.

## Diagnose Device.start() and Device.send() failures

Stop the bridge and other USB clients. Connect one RB-DMX1 and disconnect
the DMX output cable for this test. Run the following Python script from
an environment with the bridge installed. It opens the adapter, starts it
once and sends one all-zero frame. It needs no Art-Net sender.

```python
from rb_dmx1_artnet_bridge import Device

operation = "Device()"
try:
    with Device() as device:
        operation = "Device.start()"
        device.start()
        operation = "Device.send()"
        device.send(bytes(512))
        operation = "Device.close()"
except (OSError, RuntimeError, ValueError) as error:
    raise SystemExit(f"{operation}: {type(error).__name__}: {error}") from None

print("Device.send() completed all nine HID writes")
```

The script adds the operation name and exception type to the library's
message and exits with a nonzero status on failure. A successful write
confirms only the host-side transfer. The last line below comes from the
script and the first from `Device.start()`.

```text
RB-DMX1 startup acknowledged; DMX timing configured
Device.send() completed all nine HID writes
```

### Startup stage timeout

Example errors from separate runs:

```text
Device.start(): TimeoutError: RB-DMX1 did not return startup stage 0x13
Device.start(): TimeoutError: RB-DMX1 did not return startup stage 0x15
```

Each `wait_for_stage()` call has its own three-second deadline. Stage
`0x13` waits for the initial challenge. Stage `0x15` waits for the
acknowledgement after the host sends its response. A short read, an
unexpected header or another stage can arrive without satisfying the wait.
A matching acknowledgement with invalid contents can instead raise
`ValueError: RB-DMX1 rejected the startup response`.

Record the missing stage. Let the context manager close the session,
check the USB connection, stop competing clients and reconnect the adapter
before rerunning the script. `--exit-on-idle` controls Art-Net input and
cannot change these USB deadlines. Catch `TimeoutError` before `OSError`
if you need separate handlers.

### Short HID write during startup or frame output

```text
Device.start(): OSError: Short HID write: 64 bytes
Device.send(): OSError: Short HID write: 64 bytes
```

The number is the byte count returned by HIDAPI. Both operations request
**65 bytes per write** including the leading zero report ID. A return of
64 is short even though the USB report itself is 64 bytes. A negative
return instead produces `OSError: HID write failed: <backend message>`.

If `start()` fails, stop before sending frames. If `send()` fails, earlier
blocks may already have reached the device. The remaining blocks are
skipped and even a blackout can be incomplete. Check the cable, power and
USB access. After correcting the problem, open a fresh session, call
`start()` and resend a complete frame. There is no automatic retry.

### Closed device

```text
Device.start(): RuntimeError: The RB-DMX1 device is closed
Device.send(): RuntimeError: The RB-DMX1 device is closed
```

This indicates use after `close()` or after leaving the `with` block.
Check the indentation of the calls and stop any background writer before
the block ends. Keep both calls inside the same open context as above.
Calling `start()` on a closed object cannot reopen it. Create a new
`Device()` and start it once. Closing a handle does not send a blackout.

## Check a startup reply without a USB device

`handshake_response(host_seed: bytes, reply: bytes) -> bytes` is the
low-level helper used by `Device.start()`. It accepts the original eight
host seed bytes and a stage `0x13` reply without a HIDAPI report ID. It
returns the 64-byte stage `0x14` report without that ID. It raises `ValueError`
for an unexpected startup prefix or challenge marker, an invalid challenge
or failed authentication. `Device.wait_for_stage` checks the full reply
length before the wrapper calls this helper.

Use this fixed test vector only for offline checks. Real sessions use a
fresh random seed generated by the device wrapper.

```python
from rb_dmx1_artnet_bridge import handshake_response

seed = bytes(range(8))
reply = bytes.fromhex(
    "00f001000100 1329 010b50696f6e656572444a02085242444d5831"
    "040a 07010f0d060c0c02 030a 0102030405060708"
).ljust(64, b"\0")
response = handshake_response(seed, reply)
assert len(response) == 64 and response[6] == 0x14
try:
    handshake_response(seed, b"")
except ValueError as error:
    print(error)
else:
    raise AssertionError("Invalid startup reply accepted")
```
