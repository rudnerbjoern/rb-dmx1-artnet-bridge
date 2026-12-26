# Install and run RB-DMX1 Art-Net Bridge

Use the CLI to forward **one** local ArtDmx stream to **one** Pioneer DJ
RB-DMX1. Run the sender and bridge on the same host. The bridge has no
remote listener, device selector, virtual output or hardware-free run mode.
After installation, CLI help and [packet decoding](artnet.md) work offline
without USB hardware.

## Install on Windows with PowerShell

Use Python 3.11 or newer. From a writable directory, run the virtual
environment's interpreter directly to avoid activation policy issues.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install rb-dmx1-artnet-bridge
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m rb_dmx1_artnet_bridge --help
```

## Install on macOS or Linux

Use Python 3.11 or newer with venv and pip available.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install rb-dmx1-artnet-bridge
.venv/bin/python -m pip check
.venv/bin/python -m rb_dmx1_artnet_bridge --help
```

## Check HIDAPI and the Python environment

The package requires `hidapi>=0.16.0`. Its Python import is `hid`.
Use the same interpreter for pip and your script. To use the short commands
below, activate the environment with `.\.venv\Scripts\Activate.ps1` in
PowerShell or `. .venv/bin/activate` in a POSIX shell. Alternatively, keep
using the full interpreter path with `-m rb_dmx1_artnet_bridge`.

```python
import sys
from importlib.metadata import version

import hid

print(sys.executable)
print(version("rb-dmx1-artnet-bridge"), version("hidapi"))
print(hid.__file__)
```

This checks installation and import without enumerating USB devices.
Even CLI help imports the binding. For import errors check `python -m pip show
hidapi` in that environment and whether a compatible build exists for your
Python version and operating system. Windows, macOS and Linux are project
targets. Automated tests on those systems simulate USB. Actual device access
depends on the HID backend, permissions and device availability.

## Start the CLI on one Art-Net Port-Address

Connect one RB-DMX1 via USB, close other software using the adapter and
disconnect the DMX output cable for initial checks. In an activated environment
start the bridge first, then [send ArtDmx](artnet.md) to `127.0.0.1:6454`.

```sh
rb-dmx1-artnet-bridge --universe 0
```

`python -m rb_dmx1_artnet_bridge` runs the same CLI. To stop automatically
on idle input on address 291, use the following command separately.
It keeps running as long as valid matching input continues.

```sh
python -m rb_dmx1_artnet_bridge --universe 291 --exit-on-idle
```

| Option | Default | Meaning |
| --- | --- | --- |
| `--universe N` | `0` | Decimal Art-Net Port-Address from 0 to 32767 inclusive. |
| `--exit-on-idle` | Off | Stop after 15 seconds waiting for the first match or after a one-second signal timeout during output. |
| `-h`, `--help` | Off | Print usage without opening a socket or USB device. |

Normal completion and help exit with status 0. Invalid arguments such as
`--universe 32768` print usage and exit with 2. The CLI reports `OSError`
(including `TimeoutError`), `RuntimeError` and `ValueError` from `run` on
stderr and exits with 1. For exception handling in your application see the
[Python API](python-api.md).

## From Listening to the first USB frame

1. The bridge binds an IPv4 UDP socket to `127.0.0.1:6454` and opens the HID
   path. Both steps must succeed before `Listening` appears.
2. While waiting it checks input with a 0.1-second socket timeout. Malformed
   packets and other addresses are ignored. No DMX frames are written yet.
3. The first matching packet triggers `Device.start()`. The device must reply
   at stages `0x13` and `0x15`, each with a three-second wait deadline. After
   acknowledgement, the bridge waits 240 ms, writes the DMX configuration
   and waits another 12 ms.
4. Look for `RB-DMX1 startup acknowledged` and then `Received ArtDmx`.
   The latter gives the first accepted channel count. It appears before the
   first frame write and cannot confirm physical DMX output.

## Frame rate, queueing and signal loss

`REPORT_PERIOD` is 0.012 seconds per **frame** of nine HID writes. This
targets about 83.3 frames per second on the host. USB work and scheduling
can slow it down. Neither the sender's rate nor this target measures the
physical DMX refresh rate. The loop advances a monotonic deadline and resets
it to one period ahead if already due at the pre-write time check.

After startup each cycle reads up to 64 queued datagrams without blocking.
The last valid match read wins, even on the first cycle. The bridge ignores
ArtDmx sequence numbers. A late packet with an older sequence can therefore
replace a newer scene. The HID reports carry no Art-Net sequence number.
Their block numbers 1 through 9 restart for each frame. If no new match
arrives, the bridge repeats the previous levels until timeout. It does
not merge senders or queue every frame for output. Use one sender.
A slower sender can repeat a static scene, for example every 40 ms.
Keep gaps well below `INPUT_TIMEOUT` (1.0 second).

| Event | Default behavior | With `--exit-on-idle` |
| --- | --- | --- |
| No matching input since opening | Keep waiting without startup or writes | Return after about 15 seconds without writing |
| Matching input stops during output | On timeout, keep sending 512 zero channels each cycle | Send one zero frame on timeout and return |
| Matching input resumes after blackout | Resume on the same USB session without a second startup | Restart the process if it already exited |

The initial signal timer starts after USB startup. Only valid matching
packets refresh it. The loop checks elapsed time after reading pending
packets, so timing depends on when it processes input.

## Shutdown and troubleshooting

Press Ctrl+C to stop. Inside the receive loop a `KeyboardInterrupt` before
any match closes without a frame. Once channel data exists the handler
attempts one blackout, including if interrupted during startup. The loop
closes the device in `finally` and the socket context releases the port.
A write failure, unplug or forced termination can prevent blackout. Do not
rely on process termination to put fixtures in a particular state.

| Symptom | Check or action |
| --- | --- |
| Bind error or address already in use | Stop any other listener on UDP 6454. A sender can use an ephemeral source port. Changing `--universe` does not change the socket. |
| `Expected one RB-DMX1 HID interface` | Check USB connection and [interface selection](python-api.md). Leave one matching adapter connected. |
| `Cannot open RB-DMX1` | Close other controller software. Verify that your account can open the selected HID device, including device permissions on Linux. |
| Stuck at `Listening` | Check IPv4 loopback, destination port, Port-Address and even payload length. Try the [Python sender](artnet.md) alone. |
| `did not return startup stage` or rejected response | Check USB connectivity and competing access. Close the session and retry with one RB-DMX1. A startup timeout is independent of Art-Net idle timeouts. |
| `Short HID write` or `HID write failed` | Treat the frame as incomplete. Check the connection and permissions before reopening and starting a fresh session. There is no automatic reconnect. |
| Lights go dark on an unchanged scene | Send full frames continuously. A change-only sender can leave a gap of one second and trigger blackout. Also verify fixture addresses and output with a receiver. |

## Hardware-free tests and hardware limits

From a repository checkout with uv, run `uv run --locked pytest` for the
simulated suite. It exercises datagrams, timing, HID calls and documentation
examples. An optional USB check requires a single connected adapter with
the DMX cable disconnected and all other clients closed. Only then run
`uv run --locked pytest --hardware -m hardware -v`. It uses simulated
Art-Net input and sends zeros over real USB. A physical DMX receiver is
needed to check the output waveform, channel levels or refresh rate.
