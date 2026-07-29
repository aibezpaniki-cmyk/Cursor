"""Filesystem anchors for the installed package layout."""

from __future__ import annotations

from pathlib import Path

# src/tap/paths.py → parents[0]=tap, [1]=src, [2]=project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]
