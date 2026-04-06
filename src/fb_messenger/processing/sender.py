"""Sender detection and normalization for Python-side processing.

Provides sender name normalization that maps various name variants
to canonical labels. The JavaScript-side sender detection (aria-label,
bubble position, profile image) remains embedded in the CDP extraction
scripts; this module handles post-extraction Python-side normalization.

Migrated from: parse_backup.py normalize_sender()
"""

from __future__ import annotations

from fb_messenger.logging_config import get_logger

logger = get_logger(__name__)

# Canonical sender labels (using literal Korean to avoid codepoint errors)
SENDER_MANUL: str = "\ub9c8\ub20c"
SENDER_HYOSEOP: str = "\ud6a8\uc12d"
SENDER_UNKNOWN: str = "unknown"

# Variants that map to SENDER_MANUL
_MANUL_VARIANTS: tuple[str, ...] = (
    "\ubcf4\ubbf8",
    "\ubc15\ubcf4\ubbf8",
    "\ub9c8\ub20c",
    "Bomi",
)

# Variants that map to SENDER_HYOSEOP
_HYOSEOP_VARIANTS: tuple[str, ...] = (
    "Hyo",
    "Kim",
    "\ud6a8\uc12d",
    "Hyo-Seop",
    "hyoseop",
)


class SenderDetector:
    """Python-side sender normalization and post-processing.

    Maps various name variants from DYI backups, E2E storage, and DOM
    scraping to canonical sender labels for consistent data representation.

    The JavaScript sender detection code (3-method chain: aria-label,
    bubble position, profile image) is embedded in the extraction JS
    and runs inside the browser; this class handles the Python-side
    normalization that happens after extraction.

    Usage::

        detector = SenderDetector()
        label = detector.normalize_sender("박보미")  # returns "마눌"
        label = detector.normalize_sender("Hyo-Seop Kim")  # returns "효섭"
    """

    def __init__(
        self,
        manul_variants: tuple[str, ...] | None = None,
        hyoseop_variants: tuple[str, ...] | None = None,
    ) -> None:
        """Initialize with optional custom variant lists.

        Args:
            manul_variants: Name substrings that map to the "manul"
                sender label. Defaults to the built-in Korean/English
                variants for Bomi.
            hyoseop_variants: Name substrings that map to the "hyoseop"
                sender label. Defaults to the built-in Korean/English
                variants for Hyo-Seop.
        """
        self._manul_variants = manul_variants or _MANUL_VARIANTS
        self._hyoseop_variants = hyoseop_variants or _HYOSEOP_VARIANTS

    def normalize_sender(self, name: str) -> str:
        """Convert a sender name to its canonical label.

        Checks the input name against known variants for each sender.
        The matching is substring-based to handle compound names like
        "Hyo-Seop Kim" or "박보미 (Bomi)".

        Args:
            name: The raw sender name from any data source.

        Returns:
            The canonical sender label: "마눌", "효섭", or the
            original name if no variant matches.
        """
        if not name:
            return SENDER_UNKNOWN

        for variant in self._manul_variants:
            if variant in name:
                return SENDER_MANUL

        for variant in self._hyoseop_variants:
            if variant in name:
                return SENDER_HYOSEOP

        logger.debug("sender_no_match", raw_name=name)
        return name

    def sender_name_for_label(self, label: str) -> str:
        """Return a display name for a canonical sender label.

        Provides the reverse mapping from canonical labels to full
        display names, used when constructing normalized messages
        from DOM scraping data that only has the label.

        Args:
            label: A canonical sender label ("마눌" or "효섭").

        Returns:
            The full display name for the label.
        """
        if label == SENDER_MANUL:
            return "\ubc15\ubcf4\ubbf8"  # "박보미"
        if label == SENDER_HYOSEOP:
            return "Hyo-Seop Kim"
        return label
