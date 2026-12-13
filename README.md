# RB-DMX1 Art-Net Bridge

[![CI](https://github.com/rudnerbjoern/rb-dmx1-artnet-bridge/actions/workflows/ci.yml/badge.svg?branch=main&event=push)](https://github.com/rudnerbjoern/rb-dmx1-artnet-bridge/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB)](pyproject.toml)
[![MIT License](https://img.shields.io/badge/License-MIT-22863A)](LICENSE)

Forward one Art-Net universe to a Pioneer DJ RB-DMX1 over USB on Windows, macOS
or Linux. Any application or script on the same computer that sends ArtDmx
packets to `127.0.0.1:6454` can drive the bridge.

```text
Local Art-Net sender  ── UDP 127.0.0.1:6454 ──▶  Python bridge  ── USB HID ──▶  RB-DMX1
```

The bridge uses [HIDAPI](https://pypi.org/project/hidapi/) to communicate with
one connected RB-DMX1. It listens only on the loopback interface and forwards
one Art-Net port address at a time.

## Quick start

1. Connect one RB-DMX1 to the computer that runs your Art-Net sender.
2. Configure the sender to send ArtDmx packets to `127.0.0.1`, UDP port `6454`,
   with Art-Net port address `0`.
3. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run
   these commands from the repository root in PowerShell or a Unix shell.

```sh
uv sync --locked --no-dev --python 3.15
uv run --locked --no-dev rb-dmx1-artnet-bridge --universe 0
```

The bridge prints `Listening` when it is ready for input. The first matching packet
triggers device startup. Look for `Received ArtDmx` and the channel count to confirm
that the bridge has accepted a frame.

### Command-line options

| Option | Default | Effect |
| --- | --- | --- |
| `--universe N` | `0` | Select the Art-Net port address from `0` through `32767`. |
| `--exit-on-idle` | Off | Exit after 15 seconds without initial input or after a signal timeout. |
| `--help` | | Print usage and exit without opening the device. |

While input is active, the bridge sends the latest matching frame every 12 ms.
After one second without matching input it sends a **blackout** (all 512 channels
at zero). By default it keeps sending zero frames to maintain the USB session
and resumes output on the next matching packet. Press **Ctrl+C** to stop.
If output is active, the bridge sends a blackout before closing the device.

### Device selection

The bridge discovers the device at startup using the shared USB vendor and
product codes `2b73:0022`. It selects interface 2. If HIDAPI reports no interface
numbers, the bridge accepts a single unique path. Ambiguous selections stop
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

The package requires Python 3.11 or later. To install from this checkout without
uv, use the commands for your platform. The installation includes the `hidapi`
dependency. You can also run the installed module with
`python -m rb_dmx1_artnet_bridge` using the environment's Python interpreter.

**macOS and Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/rb-dmx1-artnet-bridge --universe 0
```

**Windows PowerShell**

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\rb-dmx1-artnet-bridge.exe --universe 0
```

## Python API

Use `Device` to send individual frames. Call `start()` before the first write.
Each call to `send()` accepts 1–512 channel bytes and pads unused channels with zeros.
The context manager releases the device. The CLI handles continuous output and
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

Use uv and Python 3.11–3.15 on Windows, macOS or Linux. Run these commands from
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
| [CLI](tests/test_cli.py) | Arguments, diagnostics and exit codes |
| [Handshake](tests/test_handshake.py) | Startup messages, invalid replies and timeouts |
| [Device](tests/test_device.py) | Interface discovery, USB reads and writes, handle cleanup |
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
```

The coverage run enforces a **90% minimum** across statements and branches.
Use plain `pytest` when working on individual tests. To apply formatting, run
`uv run --locked ruff format`.

[GitHub Actions](.github/workflows/ci.yml) runs these checks on Windows, macOS and
Linux with Python 3.11 through 3.15 on pushes, pull requests and manual runs.
The Python 3.15 jobs also build a source distribution and a wheel and check the
installed CLI outside the checkout. Run `uv build` to create both packages in `dist/`.

[Dependabot](.github/dependabot.yml) checks Python packages and GitHub Actions
weekly. To refresh dependencies manually, run `uv lock --upgrade`, review the
lockfile diff and rerun the checks. Commit `uv.lock` with dependency changes.

## Releases

Each [GitHub release](https://github.com/rudnerbjoern/rb-dmx1-artnet-bridge/releases)
includes an installable wheel (`.whl`), a Python source distribution (`.tar.gz`)
and `SHA256SUMS`. To install a downloaded wheel in an active virtual environment,
run `python -m pip install path/to/package.whl` with the actual wheel path.

Maintainers can download the `python-distributions` artifact from a successful
CI run to inspect the packages before publishing.

1. Set the release version in `pyproject.toml`, run `uv lock` and commit both files
   together. For subsequent patch releases, `uv version --bump patch` updates both.
2. Push a new tag in the form `vMAJOR.MINOR.PATCH` on the release commit.
   For example, version `0.1.0` requires the tag `v0.1.0`.
3. The [release workflow](.github/workflows/release.yml) checks the tag against
   the package version and runs the full CI matrix. After all checks pass, it
   publishes the tested Linux job's platform-independent wheel and source archive
   with checksums and generated release notes on GitHub.

## License

[MIT](LICENSE)
