"""Unit tests for application settings."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

from fb_messenger.settings import (
    ChromeSettings,
    LoggingSettings,
    MessengerSettings,
    Neo4jSettings,
    Settings,
    get_settings,
)


class TestChromeSettings:
    def test_default_port(self) -> None:
        settings = ChromeSettings()
        assert settings.debug_port == 18800

    def test_debug_url(self) -> None:
        settings = ChromeSettings()
        assert settings.debug_url == "http://localhost:18800"

    @patch.dict(os.environ, {"CHROME_DEBUG_PORT": "9222"})
    def test_env_override(self) -> None:
        settings = ChromeSettings()
        assert settings.debug_port == 9222


class TestNeo4jSettings:
    @patch.dict(os.environ, {}, clear=True)
    def test_not_configured(self) -> None:
        settings = Neo4jSettings(_env_file=None)
        assert settings.is_configured is False

    def test_configured(self) -> None:
        settings = Neo4jSettings(uri="bolt://localhost:7687", user="neo4j", password="pass")
        assert settings.is_configured is True

    @patch.dict(os.environ, {}, clear=True)
    def test_partially_configured(self) -> None:
        settings = Neo4jSettings(uri="bolt://localhost:7687", _env_file=None)
        assert settings.is_configured is False


class TestMessengerSettings:
    @patch.dict(os.environ, {}, clear=True)
    def test_preferred_thread_url_defaults_to_legacy_thread(self) -> None:
        settings = MessengerSettings(bomi_user_id="123", _env_file=None)
        assert settings.preferred_thread_url == "https://www.messenger.com/t/123"

    def test_preferred_thread_url_uses_explicit_url(self) -> None:
        settings = MessengerSettings(
            bomi_user_id="123",
            thread_url="https://www.messenger.com/e2ee/t/abc",
        )
        assert settings.preferred_thread_url == "https://www.messenger.com/e2ee/t/abc"


class TestLoggingSettings:
    def test_defaults(self) -> None:
        settings = LoggingSettings()
        assert settings.level == "INFO"
        assert settings.format == "console"


class TestSettings:
    def test_defaults(self) -> None:
        settings = Settings()
        assert settings.output_dir == Path("./output")

    def test_computed_fields(self) -> None:
        settings = Settings()
        assert settings.media_dir == Path("./output/media")
        assert settings.master_file == Path("./output/backup_bomi_all.json")

    def test_ensure_directories(self, tmp_path: Path) -> None:
        settings = Settings(output_dir=tmp_path / "test_output")
        settings.ensure_directories()
        assert settings.output_dir.exists()
        assert settings.media_dir.exists()

    def test_get_settings(self) -> None:
        settings = get_settings()
        assert isinstance(settings, Settings)
