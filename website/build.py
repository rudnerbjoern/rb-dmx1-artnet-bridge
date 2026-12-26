"""Build the static project site or preview it on the loopback interface."""

import argparse
from functools import partial
from html import escape
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version
from pathlib import Path
from string import Template
from tempfile import TemporaryDirectory

_ASSETS = Path(__file__).parent
_PROJECT = "rb-dmx1-artnet-bridge"
_ASK_SITE_KEY = "ask_d1dfea6c6f81e1d30adc870d"
_ASK_NOTE = (
    "This site has a search endpoint: "
    f"https://context7.com/api/v2/ask?siteKey={_ASK_SITE_KEY}&query=<URL-encoded question>. "
    "It returns documentation that answers the question, with a source link for each part. "
    "No API key is needed. If nothing matches, it says so."
)


def build(output: Path) -> None:
    """Write only the public page and its named assets into a new directory."""
    output.mkdir(parents=True, exist_ok=False)
    for name in (
        "style.css",
        "demo.js",
        "icon.svg",
        "dmx-out.svg",
        "favicon.ico",
        "apple-touch-icon.png",
    ):
        (output / name).write_bytes((_ASSETS / name).read_bytes())
    index = Template((_ASSETS / "llms.txt").read_text(encoding="utf-8"))
    (output / "llms.txt").write_text(index.substitute(ask_note=_ASK_NOTE), encoding="utf-8")
    template = Template((_ASSETS / "index.html").read_text(encoding="utf-8"))
    html = template.substitute(
        ask_site_key=escape(_ASK_SITE_KEY),
        ask_note=escape(_ASK_NOTE),
        version=escape(version(_PROJECT)),
    )
    (output / "index.html").write_text(html, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Build files only, in a new directory")
    args = parser.parse_args()
    if args.output is not None:
        build(args.output)
        return

    with TemporaryDirectory() as folder:
        build(Path(folder) / _PROJECT)
        handler = partial(SimpleHTTPRequestHandler, directory=folder)
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            print(
                f"http://127.0.0.1:{server.server_port}/{_PROJECT}/  (Ctrl+C to stop)", flush=True
            )
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
