"""Keep physical USB access opt-in and share the simulated HIDAPI fixture."""

from unittest.mock import MagicMock

import hid
import pytest

from rb_dmx1_artnet_bridge import device


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--hardware",
        action="store_true",
        help="Run hardware tests on one connected RB-DMX1 (sends blackout frames).",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--hardware"):
        return
    skip = pytest.mark.skip(reason="Pass --hardware to test a connected RB-DMX1")
    for item in items:
        if item.get_closest_marker("hardware"):
            item.add_marker(skip)


@pytest.fixture
def hid_api(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    api = MagicMock(spec=hid)
    api.enumerate.return_value = [{"interface_number": 2, "path": b"test-interface"}]
    api.device.return_value.write.side_effect = len
    monkeypatch.setattr(device, "hid", api)
    return api
