"""Base interfaces and types for message extraction.

Defines the extraction mode enum and the Extractor protocol that all
extraction implementations must satisfy, ensuring a consistent API
across DYI backup parsing, E2E storage parsing, and DOM scraping.
"""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from fb_messenger.models.thread import ThreadData


class ExtractionMode(Enum):
    """Determines the scope of message extraction.

    Attributes:
        FULL: Extract all messages from the source without filtering.
        INCREMENTAL: Extract only messages newer than the last recorded
            timestamp, enabling efficient delta updates.
        RECENT: Extract messages since the E2E encryption cutover date,
            covering the post-encryption period only.
    """

    FULL = "full"
    INCREMENTAL = "incremental"
    RECENT = "recent"


class ExtractResult:
    """Container for extraction results with metadata.

    Attributes:
        data: The extracted thread data with all messages.
        source: Human-readable identifier for the extraction source
            (e.g., "dyi", "e2e", "dom_scraping").
        message_count: Total number of messages extracted.
        metadata: Additional extraction metadata (timing, errors, etc.).
    """

    __slots__ = ("data", "message_count", "metadata", "source")

    def __init__(
        self,
        data: ThreadData,
        source: str,
        message_count: int,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.data = data
        self.source = source
        self.message_count = message_count
        self.metadata = metadata or {}

    def __repr__(self) -> str:
        return f"ExtractResult(source={self.source!r}, message_count={self.message_count})"


class Extractor(Protocol):
    """Protocol defining the interface for all message extractors.

    Implementations must provide an async ``extract`` method that returns
    an ``ExtractResult`` containing the extracted messages and metadata.

    Example::

        class DYIExtractor:
            async def extract(
                self,
                mode: ExtractionMode = ExtractionMode.FULL,
                since_timestamp_ms: int | None = None,
            ) -> ExtractResult:
                ...
    """

    async def extract(
        self,
        mode: ExtractionMode = ExtractionMode.FULL,
        since_timestamp_ms: int | None = None,
    ) -> ExtractResult:
        """Extract messages from the data source.

        Args:
            mode: Extraction scope (full, incremental, or recent).
            since_timestamp_ms: For incremental mode, the timestamp in
                milliseconds after which to extract messages. Ignored
                for FULL and RECENT modes.

        Returns:
            An ExtractResult containing the thread data, source
            identifier, message count, and any extraction metadata.
        """
        ...
