## RB-DMX1 Art-Net Bridge VERSION

The bridge now retries interrupted USB and UDP sessions. The CLI watchdog
restarts a worker that exits unexpectedly or stops making progress for ten
seconds. Windows receivers also ignore oversized UDP packets.

**Upgrading from 0.1:** The default CLI and Python `run()` keep retrying
after a transport failure. Use `--exit-on-idle` or `exit_on_idle=True` for
a single session that also ends on signal loss. Review the
[upgrade guide](https://github.com/rudnerbjoern/rb-dmx1-artnet-bridge/blob/vVERSION/README.md#upgrading-from-01)
before updating an integration.

See the [bridge guide](https://github.com/rudnerbjoern/rb-dmx1-artnet-bridge/blob/vVERSION/docs/bridge.md)
and [Art-Net sender examples](https://github.com/rudnerbjoern/rb-dmx1-artnet-bridge/blob/vVERSION/docs/artnet.md).

### Install RB-DMX1 Art-Net Bridge

Use Python 3.11 or newer in a virtual environment. Once this version is
available on [PyPI](https://pypi.org/project/rb-dmx1-artnet-bridge/), install it with

```sh
python -m pip install rb-dmx1-artnet-bridge==VERSION
python -m rb_dmx1_artnet_bridge --help
```

You can also install the attached wheel directly. The source archive
includes the bridge, tests and integration guides. The help command works
without a connected RB-DMX1. Live output requires the USB adapter.

### Verify downloads

On Linux, run `sha256sum --check <filename>.sha256` from the download directory.
On macOS, run `shasum -a 256 -c <filename>.sha256` in the same directory.
On Windows, run `Get-FileHash .\<filename> -Algorithm SHA256` in PowerShell and
compare the hash with the first field of the matching checksum file.
Replace `<filename>` with the full package filename.

### Install the downloaded wheel

```sh
python -m pip install ./rb_dmx1_artnet_bridge-VERSION-py3-none-any.whl
python -m rb_dmx1_artnet_bridge --help
```
