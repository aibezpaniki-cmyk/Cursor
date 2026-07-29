"""Filesystem anchors for the installed package layout."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

_CONFIG_MARKER = Path("config") / "config.json"
_PYPROJECT = "pyproject.toml"


def resolve_project_root(
    *,
    environ: Mapping[str, str] | None = None,
    cwd: Path | None = None,
    anchor_file: Path | None = None,
) -> Path:
    """
    Resolve the project root directory.

    Order:
    1. ``TAIPU_HOME`` environment variable (must exist as a directory).
       Deprecated fallback: ``TAP_HOME``.
    2. Walk upward from ``cwd`` looking for ``config/config.json``.
    3. ``__file__``-based fallback only when that candidate contains
       ``pyproject.toml`` (editable / source checkout).
    """
    env = environ if environ is not None else os.environ
    home_raw = str(env.get("TAIPU_HOME", "") or "").strip()
    if not home_raw:
        legacy = str(env.get("TAP_HOME", "") or "").strip()
        if legacy:
            home_raw = legacy
    if home_raw:
        home = Path(home_raw).expanduser().resolve()
        if home.is_dir():
            return home
        raise FileNotFoundError(f"TAIPU_HOME/TAP_HOME is set but is not a directory: {home}")

    start = (cwd if cwd is not None else Path.cwd()).resolve()
    for directory in (start, *start.parents):
        marker = directory / _CONFIG_MARKER
        if marker.is_file():
            return directory

    package_file = (
        Path(anchor_file).resolve() if anchor_file is not None else Path(__file__).resolve()
    )
    # src/taipu/paths.py → parents[0]=taipu, [1]=src, [2]=project root
    if len(package_file.parents) >= 3:
        candidate = package_file.parents[2]
        if (candidate / _PYPROJECT).is_file():
            return candidate

    raise FileNotFoundError(
        "Unable to resolve project root. Set TAIPU_HOME, run from a checkout "
        "containing config/config.json, or install in editable mode with "
        "pyproject.toml present."
    )


def __getattr__(name: str) -> Path:
    """Lazy ``PROJECT_ROOT`` so env/CWD at first access are respected."""
    if name == "PROJECT_ROOT":
        return resolve_project_root()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
