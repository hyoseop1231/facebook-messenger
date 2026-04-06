"""Message processing, normalization, and merge operations.

Handles encoding correction, sender normalization, timestamp parsing,
deduplication, and data format conversion between extraction sources.
"""

from fb_messenger.processing.normalizer import (
    MessageNormalizer,
    fix_encoding,
    iso_to_timestamp_ms,
    parse_dom_timestamp,
    timestamp_ms_to_iso,
)
from fb_messenger.processing.sender import SenderDetector

__all__ = [
    "MessageNormalizer",
    "SenderDetector",
    "fix_encoding",
    "iso_to_timestamp_ms",
    "parse_dom_timestamp",
    "timestamp_ms_to_iso",
]
