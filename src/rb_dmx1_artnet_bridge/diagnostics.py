"""Console output must not interrupt a USB session."""

import sys
from contextlib import suppress


def report(message: str, *, error: bool = False) -> None:
    with suppress(OSError, ValueError):
        print(message, file=sys.stderr if error else sys.stdout, flush=True)
