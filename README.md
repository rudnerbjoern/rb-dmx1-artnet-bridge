# RB-DMX1 Art-Net Bridge

[![CI](https://github.com/rudnerbjoern/rb-dmx1-artnet-bridge/actions/workflows/ci.yml/badge.svg?branch=main&event=push)](https://github.com/rudnerbjoern/rb-dmx1-artnet-bridge/actions/workflows/ci.yml)
[![PyPI version](https://img.shields.io/pypi/v/rb-dmx1-artnet-bridge)](https://pypi.org/project/rb-dmx1-artnet-bridge/)
[![Monthly PyPI downloads](https://img.shields.io/pypi/dm/rb-dmx1-artnet-bridge)](https://pypi.org/project/rb-dmx1-artnet-bridge/)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB)](pyproject.toml)
[![MIT License](https://img.shields.io/badge/License-MIT-22863A)](LICENSE)
[![Context7 documentation](https://img.shields.io/badge/Context7-docs-blue)](https://context7.com/rudnerbjoern/rb-dmx1-artnet-bridge)

Forward one Art-Net universe to a Pioneer DJ RB-DMX1 over USB on Windows, macOS
or Linux. Use a sender on the same computer that can stream matching ArtDmx
packets to `127.0.0.1:6454` and leave that UDP endpoint free for the bridge.

```text
Local Art-Net sender  ── UDP 127.0.0.1:6454 ──▶  Python bridge  ── USB HID ──▶  RB-DMX1
```

The bridge uses [HIDAPI](https://pypi.org/project/hidapi/) to communicate with
one connected RB-DMX1. It listens only on the loopback interface and forwards
one Art-Net port address at a time.

| Guide | What it covers |
| --- | --- |
| [Installation and operation](docs/bridge.md) | HIDAPI, CLI, startup, timing, recovery and shutdown |
| [Art-Net senders](docs/artnet.md) | Port-Address mapping, packet layout, a Python sender and QLC+ setup |
| [Python API](docs/python-api.md) | Blocking loop, offline checks, USB sessions and exceptions |

## Quick start

1. Connect one RB-DMX1 to the computer that runs your Art-Net sender.
2. Configure the sender to send ArtDmx packets to `127.0.0.1`, UDP port `6454`,
   with Art-Net port address `0`.
3. [Install the bridge](#install-with-pip) in a Python 3.11+ virtual environment.
   With that environment active, start the bridge in PowerShell or a Unix shell.

```sh
rb-dmx1-artnet-bridge --universe 0
```

The bridge prints `Listening` when it is ready for input. The first matching packet
triggers device startup. Look for `Received ArtDmx` and the channel count to confirm
that the bridge has accepted a frame.

### Command-line options

| Option | Default | Effect |
| --- | --- | --- |
| `--universe N` | `0` | Select the Art-Net port address from `0` through `32767`. |
| `--exit-on-idle` | Off | Run one session without restarts. Exit after 15 seconds without initial input or after a signal timeout. |
| `--help` | | Print usage and exit without opening the device. |

While input is active, the bridge targets one frame every 12 ms using the
latest matching data it has read.
After one second without matching input it sends a **blackout** (all 512 channels
at zero). By default it keeps sending zero frames to maintain the USB session
and resumes output on the next matching packet. Press **Ctrl+C** to stop.
On Ctrl+C during output the bridge attempts a blackout before closing the device.

For continuous operation, leave `--exit-on-idle` off. The bridge retries a failed
frame at the next tick and reopens UDP and USB after persistent errors. The CLI
watchdog replaces a crashed or stalled worker. Keep the sender running because
a new session waits for fresh input. See [automatic recovery](docs/bridge.md#automatic-recovery)
before using the bridge live. An unreachable adapter cannot receive a blackout.

### Device selection

The bridge discovers the device at startup using the shared USB vendor and
product codes `2b73:0022`. It selects interface 2. If HIDAPI reports `-1` for
every interface number, the bridge accepts a single unique path. Ambiguous selections stop
before the bridge opens a device.

There is no serial-number filter, saved USB path or user-specific configuration.
Each startup uses a fresh random challenge. Field `0x05` is the published
[RBDMX1 model code](https://swiftb0y.github.io/CDJHidProtocol/hid-analysis/handshake.html)
for the host protocol. It is the same across units.

### Troubleshooting

| Symptom | What to check |
| --- | --- |
| `Expected one RB-DMX1 HID interface` | Check the USB connection and leave exactly one RB-DMX1 enabled. |
| `Cannot open RB-DMX1` | Close other applications using the interface. On Linux, check that your user has access to the USB device. |
| The bridge stays at `Listening` | Check the sender's destination and Art-Net port address. Send an even number of channels from 2 through 512. |
| The lights go dark after one second | Enable continuous output in the sender, including when channel values stay constant. |
| The UDP port is in use | Check whether another bridge instance or another application is listening on port `6454`. |

## Install with pip

Use Python 3.11 or later. Create and activate a virtual environment if you
do not already have one.

**macOS and Linux**

```sh
python3 -m venv .venv
. .venv/bin/activate
```

**Windows PowerShell**

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

For versions listed on [PyPI](https://pypi.org/project/rb-dmx1-artnet-bridge/),
install the package and check the CLI without opening a device.

```sh
python -m pip install rb-dmx1-artnet-bridge
python -m rb_dmx1_artnet_bridge --help
```

For the original GitHub release, you can also install the verified wheel directly.

```sh
python -m pip install "https://github.com/rudnerbjoern/rb-dmx1-artnet-bridge/releases/download/v0.1.0/rb_dmx1_artnet_bridge-0.1.0-py3-none-any.whl#sha256=bc6664993362756529bd41d4a768634a6304397ad686f6e4a9807aa845ea89bb"
```

To install from a checkout, run `python -m pip install .` at the repository root.
All three methods install `hidapi` automatically.

### Use as a dependency

For the 0.2 series on PyPI, add the following requirement to your project's
existing `dependencies` array in `pyproject.toml`. Then run `python -m pip install .`
in your project.

```toml
[project]
dependencies = [
    "rb-dmx1-artnet-bridge>=0.2.0,<0.3.0",
]
```

### Upgrading from 0.1

Version 0.2.0 changes how the bridge handles failures. By default, the CLI
and Python `run()` retry failed sessions until interrupted. The CLI also
restarts a worker that exits unexpectedly or stalls for ten seconds. Keep
the sender streaming so a new session receives fresh levels.

If your integration expects transport errors to end the session, use
`--exit-on-idle` or `run(universe, exit_on_idle=True)`. This mode also exits
on signal loss. Direct `Device` calls continue to raise errors. In scripts
that call `main()`, place the call under `if __name__ == "__main__":` so
the worker can import the script safely.

## Python API

Import from `rb_dmx1_artnet_bridge`. The following example encodes one frame
without opening a USB device or binding a socket.

```python
from rb_dmx1_artnet_bridge import encode_reports

reports = list(encode_reports(bytes([255, 0, 128])))
assert len(reports) == 9
```

| Export | Purpose |
| --- | --- |
| `run(universe, exit_on_idle=False)` | Run the blocking loop with session recovery in the calling process. |
| `main(argv=None)` | Parse CLI arguments and start the bridge. |
| `decode_dmx(packet, universe)` | Return channel bytes or `None` for invalid or unrelated datagrams. |
| `encode_reports(channels)` | Yield nine HIDAPI reports for one frame. Invalid frame sizes raise `ValueError` on iteration. |
| `Device` | Open one RB-DMX1 and manage its USB session. |
| `handshake_response(host_seed, reply)` | Validate a startup reply and build the next report. Normally handled by `Device.start()`. |
| `ARTNET_PORT`, `INPUT_TIMEOUT`, `REPORT_PERIOD` | UDP port, input timeout in seconds and report interval in seconds. |

### Send a blackout with Device

Use `Device` to send individual frames to a connected RB-DMX1. Disconnect
the DMX output for testing. Call `start()` before the first frame.
Each call to `send()` accepts 1–512 channel bytes and pads unused channels with zeros.
The context manager releases the device without a blackout. The CLI handles continuous output and
signal timeouts.

```python
from rb_dmx1_artnet_bridge import Device

with Device() as device:
    device.start()
    device.send(bytes(512))  # Blackout
```

## Development

Use the [commit message and PR title guide](.github/commit-message-instructions.md)
when preparing changes for review.

Use [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.11–3.15
on Windows, macOS or Linux. Run these commands from
the repository root.

```powershell
uv sync --locked --python 3.15
uv run --locked rb-dmx1-artnet-bridge --help
```

The first command creates `.venv` and installs the project in editable mode with
the development dependencies from `uv.lock`. Select `.venv/bin/python` on macOS
and Linux or `.venv\Scripts\python.exe` on Windows in your editor. The help command
works without a connected device.

The [source package](src/rb_dmx1_artnet_bridge/) separates Art-Net decoding,
the receive loop, the startup protocol and report encoding. Only
[`device.py`](src/rb_dmx1_artnet_bridge/device.py) talks to HIDAPI.

### Preview the project site

Run `uv run --locked --no-dev python -m website.build` from the repository root.
Open the printed loopback URL and press **Ctrl+C** to stop the preview.
To build static files only, append `--output .local-work/bridge-pages`.
Choose a new output directory for each build.

The [project site](website/index.html) links to the Markdown guides on GitHub.
Its address calculator runs locally in the browser without sending ArtDmx.
The [Context7 chat widget](https://context7.com/docs/howto/chat-widget) requires
the site domain to be allowed in the library's widget settings.

Select **GitHub Actions** under **Settings → Pages**. For a public repository
with Pages enabled, the [GitHub Pages workflow](.github/workflows/pages.yml)
deploys on pushes to `main` that match its path filters, including merged pull
requests. A manual run on `main` also builds and deploys the site.

### Tests

The default pytest run simulates the network, clock and HIDAPI calls. It skips
hardware tests even when an RB-DMX1 is connected.

```powershell
uv run --locked pytest
uv run --locked pytest tests/test_artnet.py -v
uv run --locked pytest -k timeout
```

| Test module | Scope |
| --- | --- |
| [Art-Net](tests/test_artnet.py) | Packet validation, address selection and length limits |
| [Reports](tests/test_reports.py) | DMX start code, channel order, HID block boundaries and padding |
| [Bridge](tests/test_bridge.py) | Frame timing, blackout, recovery and shutdown |
| [Watchdog](tests/test_watchdog.py) | Worker progress, restart, cleanup and intentional shutdown |
| [CLI](tests/test_cli.py) | Arguments, diagnostics and exit codes |
| [Handshake](tests/test_handshake.py) | Startup messages, invalid replies and timeouts |
| [Device](tests/test_device.py) | Interface discovery, USB reads and writes, handle cleanup |
| [Documentation](tests/test_documentation.py) | Context7 settings, guide links and executable examples with simulated I/O |
| [Hardware](tests/test_hardware.py) | Optional checks with a real RB-DMX1 over USB |

Shared HIDAPI fixtures live in [conftest.py](tests/conftest.py). Keep fixtures
used by only one module next to its tests.

### Optional hardware tests

Disconnect the DMX output cable before testing. Connect exactly one RB-DMX1
over USB and close other applications that use it. The test simulates Art-Net
input, starts a real USB session and sends only zero values. It checks that
the bridge resumes after a blackout without restarting the device, then
closes the session.

```sh
uv run --locked pytest --hardware -m hardware -v
```

`--hardware` enables access to the device. `-m hardware` selects only the hardware
tests. The command fails if the bridge cannot open a unique device. These checks
verify USB communication. Measuring the physical DMX output requires a receiver.

### Run the CI checks locally

```powershell
uv run --locked ruff format --check
uv run --locked ruff check
uv run --locked mypy
uv run --locked pytest --cov
uv run --locked pytest .github/scripts
```

The coverage run enforces a **90% minimum** across statements and branches.
Use plain `pytest` when working on individual tests. To apply formatting, run
`uv run --locked ruff format`.

[GitHub Actions](.github/workflows/ci.yml) tests pull requests and manual runs on
Windows, macOS and Linux with Python 3.11 through 3.15. Pushing to a feature
branch updates the PR checks without starting a second push run. The Python
3.15 jobs also build a source distribution and a wheel and check the installed
CLI outside the checkout. Run `uv build` to create both packages in `dist/`.

On a push to `main`, CI compares the merged Git tree with the tree tested by
the latest CI run for the merged PR. If the trees match and all 15 jobs passed,
CI runs only the Ubuntu 3.15 job after the comparison. It builds and tests fresh
packages on `main`. A changed tree, missing evidence or an API error triggers
the full matrix. The script tests above simulate GitHub responses locally.

[Dependabot](.github/dependabot.yml) checks Python packages and GitHub Actions
weekly. To refresh dependencies manually, run `uv lock --upgrade`, review the
lockfile diff and rerun the checks. Commit `uv.lock` with dependency changes.

## Releases

Each [GitHub release](https://github.com/rudnerbjoern/rb-dmx1-artnet-bridge/releases)
includes an installable wheel (`.whl`), a Python source distribution (`.tar.gz`)
and SHA-256 checksums. Starting with v0.2.0, each package has a matching
`.sha256` file. The original v0.1.0 release uses `SHA256SUMS`.
To install a downloaded wheel in an active virtual environment,
run `python -m pip install path/to/package.whl` with the actual wheel path.

After a release PR merges and CI succeeds on `main`, the
[release workflow](https://github.com/rudnerbjoern/rb-dmx1-artnet-bridge/actions/workflows/release.yml)
publishes the same tested packages to GitHub, TestPyPI and PyPI in that order.
The [maintainer guide](https://github.com/rudnerbjoern/rb-dmx1-artnet-bridge/blob/main/docs/releases.md)
covers publisher setup, version bumps, first publication and recovery.

## License

[MIT](LICENSE)
