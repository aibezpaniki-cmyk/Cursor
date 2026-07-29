"""Packaging and import-path smoke tests (Phase 1)."""

from __future__ import annotations

import importlib
import sys
import unittest

from tap.config import Config
from tap.paths import PROJECT_ROOT


class PackagingTests(unittest.TestCase):
    def test_project_root_points_at_repo(self) -> None:
        self.assertTrue((PROJECT_ROOT / "pyproject.toml").is_file())
        self.assertTrue((PROJECT_ROOT / "config" / "config.example.json").is_file())

    def test_tap_package_importable(self) -> None:
        import tap

        self.assertTrue(hasattr(tap, "__version__"))

    def test_telegram_client_not_shadowing_stdlib_style_name(self) -> None:
        """Ensure Bot API client lives under tap.clients, not tap.telegram."""
        module = importlib.import_module("tap.clients.telegram_client")
        self.assertTrue(hasattr(module, "TelegramPublisher"))
        with self.assertRaises(ModuleNotFoundError):
            importlib.import_module("tap.telegram")

    def test_no_sys_path_hacks_in_sources(self) -> None:
        roots = [PROJECT_ROOT / "src", PROJECT_ROOT / "tests"]
        needle_insert = "sys.path." + "insert"
        needle_append = "sys.path." + "append"
        offenders: list[str] = []
        for root in roots:
            for path in root.rglob("*.py"):
                text = path.read_text(encoding="utf-8")
                if needle_insert in text or needle_append in text:
                    offenders.append(str(path.relative_to(PROJECT_ROOT)))
        self.assertEqual(offenders, [])

    def test_config_example_parses(self) -> None:
        path = PROJECT_ROOT / "config" / "config.example.json"
        config = Config(path, allow_placeholders=True)
        self.assertTrue(config.bot_token)
        self.assertTrue(config.channel_id)
        self.assertIn(config.ai_provider, Config.ALLOWED_AI_MODES)
        safe = config.as_dict()
        self.assertIn("BOT_TOKEN", safe)
        self.assertIn("AI_PROVIDERS", safe)

    def test_project_root_getattr_lazy(self) -> None:
        import tap.paths as paths_mod

        root = paths_mod.PROJECT_ROOT
        self.assertTrue((root / "pyproject.toml").is_file())

    def test_console_script_entrypoint_resolvable(self) -> None:
        from tap.main import main

        self.assertTrue(callable(main))

    def test_src_layout_not_on_sys_path_as_bare_modules(self) -> None:
        """Installing the package must not rely on bare ``import database``."""
        # After editable install, ``database`` as a top-level module must not resolve
        # from our package tree (it lives under tap).
        if "database" in sys.modules:
            del sys.modules["database"]
        with self.assertRaises(ModuleNotFoundError):
            importlib.import_module("database")


if __name__ == "__main__":
    unittest.main()
