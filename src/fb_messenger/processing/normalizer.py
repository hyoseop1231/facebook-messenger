"""Message normalization across different data source formats.

Converts messages from DYI backup, E2E secure storage, DOM scraping,
and incremental update formats into the unified Message model. Also
provides encoding correction and timestamp conversion utilities.

Migrated from:
    - parse_backup.py: fix_encoding(), parse_dyi_message(), parse_e2e_message()
    - merge_messages.py: normalize_message()
    - update.py: normalize_scraped_message(), parse_dom_timestamp()
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fb_messenger.logging_config import get_logger
from fb_messenger.models.media import (
    FileItem,
    LinkItem,
    MediaItem,
    ReactionItem,
    ShareItem,
)
from fb_messenger.models.message import Message
from fb_messenger.processing.sender import SenderDetector

logger = get_logger(__name__)


def fix_encoding(text: str) -> str:
    """Fix Facebook DYI Latin-1 encoded UTF-8 strings.

    Facebook's DYI (Download Your Information) export encodes UTF-8
    characters as Latin-1 escape sequences. This function reverses
    that encoding to recover the original UTF-8 text.

    Args:
        text: The potentially mis-encoded string from DYI export.

    Returns:
        The correctly decoded UTF-8 string. Returns the original
        text unchanged if re-encoding fails (already correct or
        genuinely Latin-1 content).
    """
    if not text:
        return text
    try:
        return text.encode("latin-1").decode("utf-8")
    except (UnicodeDecodeError, UnicodeEncodeError):
        return text


def parse_dom_timestamp(msg: dict[str, Any]) -> int | None:
    """Convert a DOM-scraped datetime string to millisecond timestamp.

    Handles ISO 8601 datetime strings from the ``<time>`` element's
    ``datetime`` attribute. Supports both timezone-aware formats and
    the ``Z`` suffix for UTC.

    Args:
        msg: A raw message dict from DOM scraping with an optional
            ``"datetime"`` key containing an ISO 8601 string.

    Returns:
        Timestamp in milliseconds since epoch, or None if the datetime
        is missing or unparseable.
    """
    dt_str: str | None = msg.get("datetime")
    if dt_str:
        try:
            dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
            return int(dt.timestamp() * 1000)
        except (ValueError, TypeError):
            logger.debug("dom_timestamp_parse_failed", datetime_str=dt_str)

    label: str | None = msg.get("timestampLabel") or msg.get("timeText")
    if label:
        parsed = _parse_korean_timestamp_label(label)
        if parsed is not None:
            return parsed
    return None


def _parse_korean_timestamp_label(label: str) -> int | None:
    """Parse Messenger's Korean timestamp labels into epoch milliseconds."""
    raw = str(label or "").strip()
    if not raw:
        return None

    normalized = " ".join(raw.replace("\xa0", " ").split())
    now = datetime.now().astimezone()
    normalized_en = normalized.replace("오전", "AM").replace("오후", "PM")
    normalized_clean = normalized_en.replace("(월)", "").replace("(화)", "").replace("(수)", "").replace("(목)", "").replace("(금)", "").replace("(토)", "").replace("(일)", "")

    if normalized.endswith("전"):
        parts = normalized.split()
        if len(parts) == 2 and parts[1] == "전":
            value = parts[0]
            if value.endswith("분"):
                try:
                    minutes = int(value[:-1])
                    return int((now - timedelta(minutes=minutes)).timestamp() * 1000)
                except ValueError:
                    return None
            if value.endswith("시간"):
                try:
                    hours = int(value[:-2])
                    return int((now - timedelta(hours=hours)).timestamp() * 1000)
                except ValueError:
                    return None

    for fmt in (
        "오늘 %p %I:%M",
        "어제 %p %I:%M",
        "%Y년 %m월 %d일 %p %I:%M",
        "%y. %m. %d. %p %I:%M",
    ):
        candidate = normalized_clean
        base = now
        if candidate.startswith("오늘 "):
            candidate = now.strftime("%Y-%m-%d ") + candidate.removeprefix("오늘 ")
            fmt2 = "%Y-%m-%d %p %I:%M"
        elif candidate.startswith("어제 "):
            candidate = (now - timedelta(days=1)).strftime("%Y-%m-%d ") + candidate.removeprefix("어제 ")
            fmt2 = "%Y-%m-%d %p %I:%M"
        else:
            fmt2 = fmt
        try:
            parsed = datetime.strptime(candidate, fmt2)
            parsed = parsed.replace(tzinfo=base.tzinfo)
            return int(parsed.timestamp() * 1000)
        except ValueError:
            continue

    for fmt in ("%Y년 %m월 %d일", "%y. %m. %d."):
        try:
            parsed = datetime.strptime(normalized, fmt)
            parsed = parsed.replace(tzinfo=now.tzinfo)
            return int(parsed.timestamp() * 1000)
        except ValueError:
            continue

    for fmt in ("%m월 %d일 %p %I:%M", "%m월 %d일"):
        try:
            parsed = datetime.strptime(normalized_clean, fmt)
            parsed = parsed.replace(year=now.year, tzinfo=now.tzinfo)
            if parsed > now + timedelta(days=1):
                parsed = parsed.replace(year=parsed.year - 1)
            return int(parsed.timestamp() * 1000)
        except ValueError:
            continue

    if normalized.startswith("오늘"):
        return int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)
    if normalized.startswith("어제"):
        yesterday = now - timedelta(days=1)
        return int(yesterday.replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)
    return None


def timestamp_ms_to_iso(timestamp_ms: int) -> str | None:
    """Convert a millisecond timestamp to ISO 8601 string.

    Args:
        timestamp_ms: Timestamp in milliseconds since epoch.

    Returns:
        ISO 8601 formatted datetime string, or None if the timestamp
        is zero or negative.
    """
    if timestamp_ms <= 0:
        return None
    try:
        dt = datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC)
        return dt.isoformat()
    except (OSError, ValueError, OverflowError):
        return None


def iso_to_timestamp_ms(iso_str: str) -> int | None:
    """Convert an ISO 8601 string to millisecond timestamp.

    Args:
        iso_str: ISO 8601 formatted datetime string.

    Returns:
        Timestamp in milliseconds since epoch, or None if unparseable.
    """
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return int(dt.timestamp() * 1000)
    except (ValueError, TypeError):
        return None


class MessageNormalizer:
    """Converts messages from various source formats to unified Message model.

    Handles four different source formats:
    1. DYI backup (parse_backup.py format)
    2. E2E secure storage (parse_backup.py format)
    3. DOM scraping (extract_recent.py format)
    4. Incremental update scraping (update.py format)

    Usage::

        normalizer = MessageNormalizer()
        msg = normalizer.normalize_dyi_message(raw_dyi_dict)
        msg = normalizer.normalize_e2e_message(raw_e2e_dict)
        msg = normalizer.normalize_dom_message(raw_dom_dict, source="dom_scraping")
        msg = normalizer.normalize_scraped_message(raw_scraped_dict)
    """

    def __init__(self, sender_detector: SenderDetector | None = None) -> None:
        """Initialize the normalizer with an optional sender detector.

        Args:
            sender_detector: A SenderDetector instance for sender name
                normalization. If None, a default instance is created.
        """
        self._sender = sender_detector or SenderDetector()

    def normalize_dyi_message(self, msg: dict[str, Any]) -> Message:
        """Normalize a DYI backup format message.

        Handles Latin-1 encoding correction, sender normalization,
        timestamp conversion, and media attachment extraction for
        the Facebook DYI (Download Your Information) export format.

        Args:
            msg: Raw message dict from a DYI backup JSON file.

        Returns:
            A unified Message model instance.
        """
        sender_raw = msg.get("sender_name", "")
        sender_fixed = fix_encoding(sender_raw)
        sender_label = self._sender.normalize_sender(sender_fixed)

        ts_ms: int = msg.get("timestamp_ms", 0)
        dt: str | None = None
        if ts_ms:
            dt = datetime.fromtimestamp(ts_ms / 1000).isoformat()

        content = fix_encoding(msg.get("content", ""))

        # Build the message with required fields
        message_data: dict[str, Any] = {
            "sender": sender_label,
            "sender_name": sender_fixed,
            "timestamp_ms": ts_ms,
            "datetime": dt,
            "text": content,
            "source": "dyi",
        }

        # Photos
        photos: list[dict[str, Any]] = msg.get("photos", [])
        if photos:
            message_data["photos"] = [
                MediaItem(
                    uri=p.get("uri", ""),
                    creation_timestamp=p.get("creation_timestamp"),
                )
                for p in photos
            ]

        # Videos
        videos: list[dict[str, Any]] = msg.get("videos", [])
        if videos:
            message_data["videos"] = [
                MediaItem(
                    uri=v.get("uri", ""),
                    creation_timestamp=v.get("creation_timestamp"),
                )
                for v in videos
            ]

        # Audio files
        audio_files: list[dict[str, Any]] = msg.get("audio_files", [])
        if audio_files:
            message_data["audio_files"] = [
                MediaItem(
                    uri=a.get("uri", ""),
                    creation_timestamp=a.get("creation_timestamp"),
                )
                for a in audio_files
            ]

        # GIFs
        gifs: list[dict[str, Any]] = msg.get("gifs", [])
        if gifs:
            message_data["gifs"] = [MediaItem(uri=g.get("uri", "")) for g in gifs]

        # Files
        files: list[dict[str, Any]] = msg.get("files", [])
        if files:
            message_data["files"] = [
                FileItem(
                    uri=f.get("uri", ""),
                    name=fix_encoding(f.get("name", "")),
                )
                for f in files
            ]

        # Sticker
        sticker: dict[str, Any] | None = msg.get("sticker")
        if sticker:
            message_data["sticker"] = MediaItem(uri=sticker.get("uri", ""))

        # Share
        share: dict[str, Any] | None = msg.get("share")
        if share:
            message_data["share"] = ShareItem(
                link=share.get("link", ""),
                text=fix_encoding(share.get("share_text", "")),
            )

        # Reactions
        reactions: list[dict[str, Any]] = msg.get("reactions", [])
        if reactions:
            message_data["reactions"] = [
                ReactionItem(
                    reaction=fix_encoding(r.get("reaction", "")),
                    actor=fix_encoding(r.get("actor", "")),
                )
                for r in reactions
            ]

        # Call duration
        if msg.get("call_duration") is not None:
            message_data["call_duration"] = msg["call_duration"]

        # Unsent flag
        if msg.get("is_unsent"):
            message_data["is_unsent"] = True

        return Message(**message_data)

    def normalize_e2e_message(self, msg: dict[str, Any]) -> Message:
        """Normalize an E2E secure storage format message.

        Handles the different field naming conventions used in
        Facebook's E2E encrypted backup format (camelCase keys,
        "senderName" instead of "sender_name", etc.).

        Args:
            msg: Raw message dict from an E2E backup JSON file.

        Returns:
            A unified Message model instance.
        """
        sender_raw: str = msg.get("senderName", "")
        sender_label = self._sender.normalize_sender(sender_raw)

        ts_ms: int = msg.get("timestamp", 0)
        dt: str | None = None
        if ts_ms:
            dt = datetime.fromtimestamp(ts_ms / 1000).isoformat()

        text: str = msg.get("text", "")
        msg_type: str = msg.get("type", "text")

        message_data: dict[str, Any] = {
            "sender": sender_label,
            "sender_name": sender_raw,
            "timestamp_ms": ts_ms,
            "datetime": dt,
            "text": text,
            "source": "e2e",
        }

        # Message type (only include if not "text")
        if msg_type != "text":
            message_data["msg_type"] = msg_type

        # Media
        media: list[dict[str, Any]] = msg.get("media", [])
        if media:
            message_data["media"] = [MediaItem(uri=m.get("uri", "")) for m in media]

        # Reactions
        reactions: list[dict[str, Any]] = msg.get("reactions", [])
        if reactions:
            message_data["reactions"] = [
                ReactionItem(
                    reaction=r.get("reaction", ""),
                    actor=r.get("actor", ""),
                )
                for r in reactions
            ]

        # Unsent flag (E2E uses camelCase)
        if msg.get("isUnsent"):
            message_data["is_unsent"] = True

        return Message(**message_data)

    def normalize_dom_message(
        self,
        msg: dict[str, Any],
        source: str = "dom_scraping",
    ) -> Message:
        """Normalize a message from merge_messages.py format.

        Handles the generic normalization used when merging messages
        from different sources. Preserves all media fields that may
        be present from any original source.

        Args:
            msg: Raw message dict in the merge_messages format.
            source: Source label to assign (default: "dom_scraping").

        Returns:
            A unified Message model instance.
        """
        text: str = msg.get("text", msg.get("content", ""))
        sender: str = msg.get("sender", "unknown")

        message_data: dict[str, Any] = {
            "text": text,
            "sender": sender,
            "source": source,
        }

        # Timestamp handling
        if msg.get("timestamp_ms"):
            ts_ms: int = msg["timestamp_ms"]
            message_data["timestamp_ms"] = ts_ms
            message_data["datetime"] = msg.get("datetime") or datetime.fromtimestamp(ts_ms / 1000).isoformat()
        elif msg.get("datetime"):
            message_data["datetime"] = msg["datetime"]

        # Copy all media fields
        media_keys = (
            "photos",
            "images",
            "videos",
            "audio_files",
            "audios",
            "gifs",
            "files",
            "sticker",
            "stickers",
            "share",
            "reactions",
            "links",
        )
        for key in media_keys:
            if msg.get(key):
                message_data[key] = msg[key]

        # Additional fields
        if msg.get("sender_name"):
            message_data["sender_name"] = msg["sender_name"]
        if msg.get("call_duration") is not None:
            message_data["call_duration"] = msg["call_duration"]
        if msg.get("is_unsent"):
            message_data["is_unsent"] = True
        if msg.get("timeText"):
            message_data["timeText"] = msg["timeText"]

        return Message(**message_data)

    def normalize_scraped_message(self, msg: dict[str, Any]) -> Message:
        """Normalize a DOM-scraped message from update.py format.

        Converts raw DOM scraping output (with images/videos/audios as
        separate lists with "src" keys) into the unified format with
        a consolidated "media" list.

        Args:
            msg: Raw message dict from DOM scraping extraction.

        Returns:
            A unified Message model instance.
        """
        ts_ms: int | None = parse_dom_timestamp(msg)
        sender: str = msg.get("sender", "unknown")

        dt: str | None = datetime.fromtimestamp(ts_ms / 1000).isoformat() if ts_ms else msg.get("datetime")

        sender_name = self._sender.sender_name_for_label(sender)

        message_data: dict[str, Any] = {
            "sender": sender,
            "sender_name": sender_name,
            "timestamp_ms": ts_ms or 0,
            "datetime": dt,
            "text": msg.get("text", ""),
            "source": "dom_scraping",
        }

        # Consolidate images/videos/audios into media list while preserving
        # typed DOM fields so downstream sync can keep media/file/link detail.
        media_items: list[MediaItem] = []

        images: list[dict[str, Any]] = msg.get("images", [])
        image_items: list[MediaItem] = []
        for img in images:
            item = MediaItem(
                uri=img.get("src", ""),
                src=img.get("src", ""),
                width=img.get("width"),
                height=img.get("height"),
            )
            image_items.append(item)
            media_items.append(item)
        if image_items:
            message_data["images"] = image_items

        videos: list[dict[str, Any]] = msg.get("videos", [])
        video_items: list[MediaItem] = []
        for vid in videos:
            item = MediaItem(
                uri=vid.get("src", ""),
                src=vid.get("src", ""),
                poster=vid.get("poster", ""),
            )
            video_items.append(item)
            media_items.append(item)
        if video_items:
            message_data["videos"] = video_items

        audios: list[dict[str, Any]] = msg.get("audios", [])
        audio_items: list[MediaItem] = []
        for aud in audios:
            item = MediaItem(uri=aud.get("src", ""), src=aud.get("src", ""))
            audio_items.append(item)
            media_items.append(item)
        if audio_items:
            message_data["audios"] = audio_items

        files: list[dict[str, Any]] = msg.get("files", [])
        if files:
            message_data["files"] = [
                FileItem(
                    uri=f.get("url", ""),
                    name=f.get("name", ""),
                )
                for f in files
                if f.get("url")
            ]

        links: list[dict[str, Any]] = msg.get("links", [])
        if links:
            message_data["links"] = [
                LinkItem(
                    url=link.get("url", ""),
                    text=link.get("text", ""),
                )
                for link in links
                if link.get("url")
            ]

        stickers: list[dict[str, Any]] = msg.get("stickers", [])
        if stickers:
            message_data["stickers"] = [
                MediaItem(src=sticker.get("src", ""), uri=sticker.get("src", ""), label=sticker.get("label", ""))
                for sticker in stickers
                if sticker.get("src") or sticker.get("label")
            ]

        if media_items:
            message_data["media"] = media_items

        return Message(**message_data)
