"""Command-line defaults, validation and exit codes without opening a device."""

from unittest.mock import MagicMock

import pytest

from rb_dmx1_artnet_bridge import cli, decode_dmx
from rb_dmx1_artnet_bridge import run as run_bridge


@pytest.fixture
def run(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mocked_run = MagicMock(spec=run_bridge)
    monkeypatch.setattr(cli, "run", mocked_run)
    return mocked_run


def test_defaults(run: MagicMock) -> None:
    cli.main([])
    run.assert_called_once_with(0, False)


def test_passes_options(run: MagicMock) -> None:
    cli.main(["--universe", "32767", "--exit-on-idle"])
    run.assert_called_once_with(32767, True)


def test_cli_port_address_matches_artdmx_wire_bytes(run: MagicMock) -> None:
    cli.main(["--universe", "291"])
    address = run.call_args.args[0]
    assert address == (1 << 8) | (2 << 4) | 3
    header = b"Art-Net\0\x00\x50\x00\x0e\x00\x00"
    packet = header + b"\x23\x01" + b"\x00\x02" + b"\x7f\xff"
    assert decode_dmx(packet, address) == b"\x7f\xff"
    assert decode_dmx(packet, 3) is None


@pytest.mark.parametrize("universe", ["-1", "32768", "invalid"])
def test_invalid_universe(
    run: MagicMock, capsys: pytest.CaptureFixture[str], universe: str
) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main(["--universe", universe])
    assert exc.value.code == 2
    assert "--universe" in capsys.readouterr().err
    run.assert_not_called()


def test_reports_driver_errors(run: MagicMock, capsys: pytest.CaptureFixture[str]) -> None:
    run.side_effect = OSError("device busy")
    with pytest.raises(SystemExit) as exc:
        cli.main([])
    assert exc.value.code == 1
    assert "device busy" in capsys.readouterr().err
