"""Absolute stdio entry point. Run with python -I -B from any client directory."""

import sys
from pathlib import Path

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from panorama.__main__ import main

    main()
