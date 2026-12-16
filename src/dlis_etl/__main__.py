"""Module execution entry point for `python -m dlis_etl`."""

import sys

from dlis_etl.cli import main

if __name__ == "__main__":
    sys.exit(main())
