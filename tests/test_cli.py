"""Command-line defaults, validation and exit codes without opening a device."""

from unittest.mock import MagicMock

import pytest

from rb_dmx1_artnet_bridge import cli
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
