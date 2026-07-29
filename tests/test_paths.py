"""Tests for project-root resolution and --config CLI."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from taipu.main import parse_args
from taipu.paths import resolve_project_root


class ResolveProjectRootTests(unittest.TestCase):
    def test_taipu_home_env_wins(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            # CWD marker must not override TAIPU_HOME.
            cwd = home / "workdir"
            cwd.mkdir()
            (cwd / "config").mkdir()
            (cwd / "config" / "config.json").write_text("{}", encoding="utf-8")

            root = resolve_project_root(
                environ={"TAIPU_HOME": str(home)},
                cwd=cwd,
                anchor_file=home / "src" / "taipu" / "paths.py",
            )
            self.assertEqual(root, home)

    def test_deprecated_tap_home_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            root = resolve_project_root(
                environ={"TAP_HOME": str(home)},
                cwd=home / "empty",
                anchor_file=home / "src" / "taipu" / "paths.py",
            )
            self.assertEqual(root, home)

    def test_cwd_walk_finds_config_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp).resolve()
            nested = project / "a" / "b"
            nested.mkdir(parents=True)
            (project / "config").mkdir()
            (project / "config" / "config.json").write_text("{}", encoding="utf-8")

            # No TAIPU_HOME; anchor points somewhere without pyproject.
            root = resolve_project_root(
                environ={},
                cwd=nested,
                anchor_file=nested / "not-a-package" / "paths.py",
            )
            self.assertEqual(root, project)

    def test_file_fallback_requires_pyproject(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp).resolve()
            pkg = project / "src" / "taipu"
            pkg.mkdir(parents=True)
            anchor = pkg / "paths.py"
            anchor.write_text("# stub\n", encoding="utf-8")
            (project / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")

            # Empty CWD tree with no config/config.json.
            empty = project / "empty-cwd"
            empty.mkdir()

            root = resolve_project_root(
                environ={},
                cwd=empty,
                anchor_file=anchor,
            )
            self.assertEqual(root, project)

    def test_file_fallback_rejected_without_pyproject(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp).resolve()
            pkg = project / "src" / "taipu"
            pkg.mkdir(parents=True)
            anchor = pkg / "paths.py"
            anchor.write_text("# stub\n", encoding="utf-8")
            empty = project / "empty-cwd"
            empty.mkdir()

            with self.assertRaises(FileNotFoundError):
                resolve_project_root(
                    environ={},
                    cwd=empty,
                    anchor_file=anchor,
                )

    def test_invalid_tap_home_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            resolve_project_root(
                environ={"TAIPU_HOME": "/definitely/missing/tap-home-xyz"},
                cwd=Path.cwd(),
            )


class ConfigCliTests(unittest.TestCase):
    def test_parse_args_config_flag(self) -> None:
        args = parse_args(["--config", "/tmp/custom-config.json"])
        self.assertEqual(args.config, Path("/tmp/custom-config.json"))

    def test_parse_args_config_default_none(self) -> None:
        args = parse_args([])
        self.assertIsNone(args.config)


if __name__ == "__main__":
    unittest.main()
