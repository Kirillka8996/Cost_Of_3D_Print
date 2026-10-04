#!/usr/bin/env python3
"""Cost of Print — расчёт себестоимости и цены 3D-печатных деталей."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from costcalc.app import run  # noqa: E402

if __name__ == "__main__":
    sys.exit(run())