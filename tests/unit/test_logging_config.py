"""Unit tests for logging configuration."""

from __future__ import annotations

import logging

from fb_messenger.logging_config import configure_logging, get_logger


class TestConfigureLogging:
    def test_configure_console_format(self) -> None:
        configure_logging(log_level="DEBUG", log_format="console")
        root = logging.getLogger()
        assert root.level == logging.DEBUG
        assert len(root.handlers) >= 1

    def test_configure_json_format(self) -> None:
        configure_logging(log_level="WARNING", log_format="json")
        root = logging.getLogger()
        assert root.level == logging.WARNING

    def test_configure_suppresses_noisy_loggers(self) -> None:
        configure_logging()
        for name in ("aiohttp", "websockets", "urllib3", "asyncio"):
            assert logging.getLogger(name).level == logging.WARNING

    def test_configure_default_level(self) -> None:
        configure_logging()
        root = logging.getLogger()
        assert root.level == logging.INFO


class TestGetLogger:
    def test_returns_bound_logger(self) -> None:
        logger = get_logger("test_module")
        assert logger is not None

    def test_logger_has_info_method(self) -> None:
        logger = get_logger("test_module")
        assert hasattr(logger, "info")
        assert hasattr(logger, "warning")
        assert hasattr(logger, "error")
