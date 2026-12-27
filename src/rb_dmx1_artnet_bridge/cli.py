"""Forward one local Art-Net universe to an RB-DMX1 over USB HID."""

import argparse
from collections.abc import Sequence

from .bridge import run
from .watchdog import supervise


def main(argv: Sequence[str] | None = None) -> None:
    r"""Run the bridge for one decimal Art-Net Port-Address (0..32767).

    Compute --universe as (net << 8) | (subnet << 4) | universe.
    Net 1, Sub-Net 2, Universe 3 give --universe 291 (0x0123).
    The ArtDmx sender puts b"\x23\x01" at packet[14:16], low byte first.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--universe", type=int, default=0, help="Art-Net port address (default: 0)")
    parser.add_argument(
        "--exit-on-idle",
        action="store_true",
        help="Run one session without restarts and exit when the Art-Net source stops sending",
    )
    args = parser.parse_args(argv)
    if not 0 <= args.universe <= 32767:
        parser.error("--universe must be in 0..32767")
    try:
        if args.exit_on_idle:
            run(args.universe, True)
        else:
            supervise(args.universe)
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
