"""Forward one local Art-Net universe to an RB-DMX1 over USB HID."""

import argparse
from collections.abc import Sequence

from .bridge import run


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--universe", type=int, default=0, help="Art-Net port address (default: 0)")
    parser.add_argument(
        "--exit-on-idle", action="store_true", help="Exit when the Art-Net source stops sending"
    )
    args = parser.parse_args(argv)
    if not 0 <= args.universe <= 32767:
        parser.error("--universe must be in 0..32767")
    try:
        run(args.universe, args.exit_on_idle)
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
