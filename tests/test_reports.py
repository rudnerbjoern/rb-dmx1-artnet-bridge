"""DMX frame boundaries, channel order and HIDAPI report layout."""

import pytest

from rb_dmx1_artnet_bridge import encode_reports


@pytest.mark.parametrize("size", [1, 57, 58, 512])
def test_reports_preserve_start_code_channels_and_padding(size: int) -> None:
    channels = (bytes(range(256)) * 2)[:size]
    reports = list(encode_reports(channels))
    assert len(reports) == 9
    for block, report in enumerate(reports, start=1):
        assert len(report) == 65
        assert report[:7] == bytes((0, 0, 17, block, 0, 9, 0))
    slots = b"".join(report[7:] for report in reports)
    assert slots == b"\0" + channels + bytes(521 - size)


@pytest.mark.parametrize("size", [0, 513])
def test_rejects_invalid_frame_lengths(size: int) -> None:
    with pytest.raises(ValueError, match="1 to 512"):
        list(encode_reports(bytes(size)))
