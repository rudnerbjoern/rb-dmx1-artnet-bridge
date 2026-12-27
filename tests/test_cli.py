"""Command-line defaults, validation and exit codes without opening a device."""

import runpy
import sys
from unittest.mock import MagicMock

import pytest

from rb_dmx1_artnet_bridge import cli, decode_dmx, watchdog
from rb_dmx1_artnet_bridge import run as run_bridge


@pytest.fixture
def run(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mocked_run = MagicMock(spec=run_bridge)
    monkeypatch.setattr(cli, "run", mocked_run)
    return mocked_run


@pytest.fixture
def supervise(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mock = MagicMock(spec=watchdog.supervise)
    monkeypatch.setattr(cli, "supervise", mock)
    return mock


def test_module_entry_point(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only running the package as __main__ should invoke the CLI."""
    monkeypatch.setattr(sys, "argv", ["rb_dmx1_artnet_bridge", "--help"])
    runpy.run_module("rb_dmx1_artnet_bridge")
    assert capsys.readouterr() == ("", "")

    with pytest.raises(SystemExit) as exc:
        runpy.run_module("rb_dmx1_artnet_bridge", run_name="__main__")
    assert exc.value.code == 0
    result = capsys.readouterr()
    assert result.err == ""
    assert "--universe" in result.out
    assert "--exit-on-idle" in result.out


def test_defaults(supervise: MagicMock) -> None:
    cli.main([])
    supervise.assert_called_once_with(0)


def test_passes_options(run: MagicMock) -> None:
    cli.main(["--universe", "32767", "--exit-on-idle"])
    run.assert_called_once_with(32767, True)


def test_cli_port_address_matches_artdmx_wire_bytes(supervise: MagicMock) -> None:
    cli.main(["--universe", "291"])
    address = supervise.call_args.args[0]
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
        cli.main(["--exit-on-idle"])
    assert exc.value.code == 1
    assert "device busy" in capsys.readouterr().err
