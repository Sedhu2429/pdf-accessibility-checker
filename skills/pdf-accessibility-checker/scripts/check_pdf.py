#!/usr/bin/env python3
"""Run the checker from a skill folder without installing it: python3 scripts/check_pdf.py file.pdf --format md"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # needed under python -I
from pdf_a11y.cli import main  # noqa: E402

sys.exit(main())
