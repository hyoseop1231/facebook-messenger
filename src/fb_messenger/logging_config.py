"""Structured logging configuration with structlog.

Provides consistent, context-rich logging across the application.
Supports two output formats:
    - console: Human-readable colored output for development
    - json: Machine-parseable JSON lines for production/aggregation
"""

from __future__ import annotations

import logging
import sys
from typing import Literal

import structlog


def configure_logging(
    log_level: str = "INFO",
    log_format: Literal["console", "json"] = "console",
) -> None:
    """Initialize the structlog and stdlib logging pipeline.

    This function configures both structlog processors and the standard
    library logging to work together. It should be called once during
    application startup, before any loggers are used.

    Args:
        log_level: Minimum severity level for log output.
            One of: DEBUG, INFO, WARNING, ERROR, CRITICAL.
        log_format: Output rendering style.
            'console' produces colored, human-readable lines.
            'json' produces one JSON object per log event.
    """
    # Resolve the numeric log level from string
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)

    # Shared processors applied to every log event
    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
    ]

    if log_format == "json":
        # JSON renderer for production environments
        renderer: structlog.types.Processor = structlog.processors.JSONRenderer()
    else:
        # Console renderer for local development
        renderer = structlog.dev.ConsoleRenderer(
            colors=sys.stderr.isatty(),
        )

    # Configure structlog
    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # Configure stdlib logging to use structlog formatting
    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )

    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(formatter)

    # Reset root logger configuration
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(numeric_level)

    # Suppress noisy third-party loggers
    for noisy_logger in ("aiohttp", "websockets", "urllib3", "asyncio"):
        logging.getLogger(noisy_logger).setLevel(logging.WARNING)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Obtain a named, bound structlog logger.

    The returned logger supports structured key-value context binding.
    Use this instead of stdlib logging.getLogger() throughout the
    application to ensure consistent structured output.

    Args:
        name: Logger name, typically the module's __name__.

    Returns:
        A bound structlog logger instance ready for use.

    Example::

        logger = get_logger(__name__)
        logger.info("processing_started", file_count=42, source="backup")
        logger.error("extraction_failed", error=str(exc), thread_id="abc123")
    """
    return structlog.get_logger(name)  # type: ignore[no-any-return]
