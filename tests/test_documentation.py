"""Check the Context7 sources and execute the published examples without I/O."""

import json
import re
import shlex
import socket
import time
from pathlib import Path
from unittest.mock import MagicMock, call

import pytest

import rb_dmx1_artnet_bridge as api
from rb_dmx1_artnet_bridge import bridge, cli, device

ROOT = Path(__file__).resolve().parents[1]
GUIDES = ("bridge.md", "artnet.md", "python-api.md")
FENCE = re.compile(r"^```python\n(.*?)^```$", re.MULTILINE | re.DOTALL)


def test_context7_sources_and_rules() -> None:
    """Check the project's subset of the Context7 schema offline on every CI job."""
    config = json.loads((ROOT / "context7.json").read_text(encoding="utf-8"))
    assert set(config) == {
        "$schema",
        "projectTitle",
        "description",
        "folders",
        "excludeFiles",
        "rules",
    }
    assert config["$schema"] == "https://context7.com/schema/context7.json"
    assert config["projectTitle"] == "RB-DMX1 Art-Net Bridge"
    assert isinstance(config["description"], str)
    assert 10 <= len(config["description"]) <= 500
    assert config["folders"] == ["docs"]
    assert config["excludeFiles"] == ["releases.md"]
    docs = ROOT / "docs"
    sources = {path.relative_to(docs).as_posix() for path in docs.rglob("*.md")}
    assert sources.difference(config["excludeFiles"]) == set(GUIDES)
    rules = config["rules"]
    assert isinstance(rules, list)
    assert 1 <= len(rules) <= 50
    assert all(isinstance(rule, str) and rule.strip() and len(rule) <= 255 for rule in rules)
    assert len(set(rules)) == len(rules)


def test_guide_links_and_public_api() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for name in GUIDES:
        assert f"](docs/{name})" in readme
        guide = (ROOT / "docs" / name).read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)]+)\)", guide):
            if not target.startswith("https://"):
                assert (ROOT / "docs" / target).is_file(), (name, target)
    reference = (ROOT / "docs/python-api.md").read_text(encoding="utf-8")
    assert set(api.__all__) <= set(re.findall(r"\w+", reference))


def test_cli_examples(monkeypatch: pytest.MonkeyPatch) -> None:
    guide = (ROOT / "docs/bridge.md").read_text(encoding="utf-8")
    commands = re.findall(r"^```sh\n(.*?)^```$", guide, re.MULTILINE | re.DOTALL)
    run = MagicMock()
    monkeypatch.setattr(cli, "run", run)
    supervise = MagicMock()
    monkeypatch.setattr(cli, "supervise", supervise)
    for block in commands:
        for line in block.splitlines():
            args = shlex.split(line)
            if args[:3] == ["python", "-m", "rb_dmx1_artnet_bridge"]:
                cli.main(args[3:])
            elif args[:1] == ["rb-dmx1-artnet-bridge"]:
                cli.main(args[1:])
    supervise.assert_called_once_with(0)
    run.assert_called_once_with(291, True)


SENDER = "Send continuous ArtDmx from Python over UDP"
RUN = "Run the blocking bridge and handle errors"
DIAGNOSTIC = "Diagnose Device.start() and Device.send() failures"
DIRECT = {"Send a blackout with Device", "Choose a USB device and send one blackout", DIAGNOSTIC}


def examples() -> list[tuple[str, str, int, str]]:
    blocks = []
    for path in [ROOT / "README.md", *(ROOT / "docs" / name for name in GUIDES)]:
        source = path.read_text(encoding="utf-8")
        matches = list(FENCE.finditer(source))
        assert matches, path
        assert len(matches) == source.count("```python"), path
        for match in matches:
            section = re.findall(r"^##+ (.+)$", source[: match.start()], re.MULTILINE)[-1]
            line = source.count("\n", 0, match.start(1)) + 1
            blocks.append((path.relative_to(ROOT).as_posix(), section, line, match[1]))
    return blocks


EXAMPLES = examples()


def test_documented_artdmx_builder() -> None:
    (example,) = [code for _, _, _, code in EXAMPLES if "def build_artdmx(" in code]
    namespace: dict[str, object] = {}
    exec(example, namespace)
    build = namespace["build_artdmx"]
    assert callable(build)

    for address in (0, 291, 32767):
        for count in range(2, 513, 2):
            channels = (bytes(range(256)) * 2)[:count]
            packet = build(address, channels)
            assert packet[:14] == bytes.fromhex("41 72 74 2d 4e 65 74 00 00 50 00 0e 00 00")
            assert packet[14:18] == bytes([address & 255, address >> 8, count >> 8, count & 255])
            assert api.decode_dmx(packet, address) == channels

    for count in (0, 1, 3, 511, 513, 514):
        with pytest.raises(ValueError, match="channel count"):
            build(0, bytes(count))
    for address in (-1, 32768):
        with pytest.raises(ValueError, match="Port-Address"):
            build(address, bytes(2))


def test_io_examples_present() -> None:
    assert {SENDER, RUN, *DIRECT} <= {section for _, section, _, _ in EXAMPLES}


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        ("0x13", "Device.start(): TimeoutError: RB-DMX1 did not return startup stage 0x13"),
        ("0x15", "Device.start(): TimeoutError: RB-DMX1 did not return startup stage 0x15"),
        ("config", "Device.start(): OSError: Short HID write: 64 bytes"),
        ("frame", "Device.send(): OSError: Short HID write: 64 bytes"),
        ("closed", "Device.send(): RuntimeError: The RB-DMX1 device is closed"),
    ],
)
def test_device_diagnostic_example(
    failure: str, message: str, hid_api: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    (example,) = [code for _, section, _, code in EXAMPLES if section == DIAGNOSTIC]
    handle = hid_api.device.return_value
    clock = MagicMock()
    monkeypatch.setattr(device, "time", clock)
    if failure in ("0x13", "0x15"):
        # Exercise the real read deadline for the selected stage without USB.
        clock.monotonic.side_effect = [0, 0, 3]
        handle.read.return_value = []
        monkeypatch.setattr(
            api.Device, "_handshake", lambda self: self.wait_for_stage(int(failure, 16))
        )
    elif failure == "closed":
        monkeypatch.setattr(api.Device, "start", api.Device.close)
    else:
        monkeypatch.setattr(api.Device, "_handshake", MagicMock())
        # Fail configuration or the second frame block. Any further write fails the test.
        handle.write.side_effect = [64] if failure == "config" else [65, 65, 64]

    with pytest.raises(SystemExit) as exc:
        exec(example, {"__name__": "__main__"})
    assert exc.value.code == message
    assert message in (ROOT / "docs/python-api.md").read_text(encoding="utf-8").splitlines()
    handle.close.assert_called_once()


@pytest.mark.parametrize(
    ("path", "section", "line", "code"),
    EXAMPLES,
    ids=[f"{path}:{line}" for path, _, line, _ in EXAMPLES],
)
def test_python_example(
    path: str,
    section: str,
    line: int,
    code: str,
    monkeypatch: pytest.MonkeyPatch,
    hid_api: MagicMock,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Each example starts with fresh globals. Keep the real parser, loop and encoder.
    udp = MagicMock()
    endpoint = udp.return_value.__enter__.return_value
    endpoint.recv.side_effect = [TimeoutError]
    monkeypatch.setattr(socket, "socket", udp)
    clock = MagicMock()
    clock.monotonic.side_effect = [0.0, 0.0, 15.0]
    monkeypatch.setattr(bridge, "time", clock)
    sleep = MagicMock()
    monkeypatch.setattr(time, "sleep", sleep)
    handshake = MagicMock()
    monkeypatch.setattr(api.Device, "_handshake", handshake)

    program = compile("\n" * (line - 1) + code, path, "exec")
    exec(program, {"__name__": "__main__"})

    if section == DIAGNOSTIC:
        output = capsys.readouterr().out
        assert output in (ROOT / path).read_text(encoding="utf-8")
        assert output.endswith("Device.send() completed all nine HID writes\n")

    handle = hid_api.device.return_value
    if section == SENDER:
        udp.assert_called_once_with(socket.AF_INET, socket.SOCK_DGRAM)
        endpoint.bind.assert_not_called()
        assert endpoint.sendto.call_count == 50
        for packet, target in (entry.args for entry in endpoint.sendto.call_args_list):
            assert target == ("127.0.0.1", 6454)
            assert api.decode_dmx(packet, 0) == bytes(512)
        assert sleep.call_args_list == [call(0.04)] * 50
    elif section == RUN:
        endpoint.bind.assert_called_once_with(("127.0.0.1", 6454))
        endpoint.recv.assert_called_once()
        handle.write.assert_not_called()
        handle.close.assert_called_once()
    else:
        udp.assert_not_called()

    if section in DIRECT:
        handshake.assert_called_once()
        assert handle.write.call_count == 10  # Configuration, then one frame.
        assert handle.write.call_args_list[1:] == [
            call(report) for report in api.encode_reports(bytes(512))
        ]
        handle.close.assert_called_once()
    else:
        handshake.assert_not_called()
        if section != RUN:
            hid_api.enumerate.assert_not_called()
