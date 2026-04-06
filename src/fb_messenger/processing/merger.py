"""Message merging, deduplication, and incremental update logic.

Combines messages from multiple sources (DYI backup, E2E storage,
DOM scraping) into a unified, deduplicated, chronologically sorted
dataset. Supports both full merge and incremental merge operations.

Migrated from:
    - merge_messages.py: Full merge with deduplication
    - update.py: Incremental merge with existing key comparison
"""

from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from fb_messenger.logging_config import get_logger
from fb_messenger.models.thread import DateRange, ThreadData
from fb_messenger.processing.normalizer import MessageNormalizer

if TYPE_CHECKING:
    from pathlib import Path

    from fb_messenger.models.message import Message
    from fb_messenger.settings import Settings

logger = get_logger(__name__)


class MessageMerger:
    """Merge messages from multiple data sources with deduplication.

    Provides both full merge (combining backup and scraped data) and
    incremental merge (adding new messages to existing master data)
    capabilities. All operations preserve message ordering and remove
    duplicates based on timestamp + text content.

    Usage::

        merger = MessageMerger(settings)

        # Full merge of backup and recent data
        result = merger.merge(backup_path, recent_path)

        # Incremental merge of new messages into existing master data
        updated = merger.incremental_merge(master_data, new_messages)
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._output_dir: Path = settings.output_dir
        self._master_file: Path = settings.master_file
        self._bomi_id: str = settings.messenger.bomi_user_id
        self._normalizer = MessageNormalizer()

    def merge(
        self,
        backup_path: Path | None = None,
        recent_path: Path | None = None,
    ) -> ThreadData:
        """Merge backup and recent data files into a unified ThreadData.

        Loads messages from both source files, normalizes them,
        deduplicates, and sorts chronologically.

        Args:
            backup_path: Path to the backup JSON file (parse_backup output).
                Defaults to output_dir / "backup_bomi_all.json".
            recent_path: Path to the recent scraping JSON file.
                Defaults to output_dir / "recent_bomi_latest.json".

        Returns:
            A ThreadData containing all merged and deduplicated messages.
        """
        if backup_path is None:
            backup_path = self._output_dir / "backup_bomi_all.json"
        if recent_path is None:
            recent_path = self._output_dir / "recent_bomi_latest.json"

        logger.info(
            "merge_start",
            backup_path=str(backup_path),
            recent_path=str(recent_path),
        )

        # Load backup messages
        backup_msgs: list[dict[str, Any]] = []
        if backup_path.exists():
            backup_data = self._load_json(backup_path)
            if backup_data:
                raw_msgs = backup_data.get("messages", [])
                backup_msgs = [self._normalize_message(m, "dyi_backup") for m in raw_msgs]
                logger.info("merge_backup_loaded", count=len(backup_msgs))
        else:
            logger.warning("merge_backup_not_found", path=str(backup_path))

        # Load recent scraping messages
        recent_msgs: list[dict[str, Any]] = []
        if recent_path.exists():
            recent_data = self._load_json(recent_path)
            if recent_data:
                raw_msgs = recent_data.get("messages", [])
                recent_msgs = [self._normalize_message(m, "dom_scraping") for m in raw_msgs]
                logger.info("merge_recent_loaded", count=len(recent_msgs))
        else:
            logger.warning("merge_recent_not_found", path=str(recent_path))

        if not backup_msgs and not recent_msgs:
            logger.warning("merge_no_data")
            return ThreadData(source="facebook_backup_merged")

        # Merge and deduplicate
        all_msgs: list[dict[str, Any]] = self.merge_messages([backup_msgs, recent_msgs])

        return self._build_thread_data(all_msgs, operation="merged")

    def merge_messages(
        self,
        sources: list[list[dict[str, Any]]],
    ) -> list[dict[str, Any]]:
        """Merge multiple message lists with deduplication and sorting.

        Concatenates all source lists, removes duplicates, and sorts
        by timestamp in chronological order.

        Args:
            sources: List of message list groups to merge together.

        Returns:
            Deduplicated and chronologically sorted message list.
        """
        combined: list[dict[str, Any]] = []
        for source in sources:
            combined.extend(source)

        logger.debug("merge_pre_dedup", total=len(combined))
        unique = self.deduplicate(combined)
        logger.debug(
            "merge_post_dedup",
            unique=len(unique),
            removed=len(combined) - len(unique),
        )

        # Sort chronologically
        unique.sort(key=self._sort_key)
        return unique

    def deduplicate(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Remove duplicate messages based on timestamp + text content.

        Uses the first 200 characters of text combined with the
        timestamp as a deduplication key.

        Args:
            messages: List of message dicts to deduplicate.

        Returns:
            List with duplicates removed, preserving first occurrence.
        """
        seen: set[str] = set()
        unique: list[dict[str, Any]] = []
        for m in messages:
            text = (m.get("text") or "")[:200]
            ts = m.get("timestamp_ms") or m.get("datetime") or ""
            key = f"{ts}:{text}"
            if key not in seen:
                seen.add(key)
                unique.append(m)
        return unique

    def build_existing_keys(self, messages: list[dict[str, Any]]) -> set[str]:
        """Build a set of deduplication keys from existing messages.

        Creates keys from timestamp + first 100 chars of text, matching
        the format used in incremental update deduplication.

        Args:
            messages: Existing message dicts to generate keys for.

        Returns:
            Set of "timestamp_ms:text_prefix" key strings.
        """
        keys: set[str] = set()
        for m in messages:
            ts = m.get("timestamp_ms", 0)
            text = (m.get("text") or "")[:100]
            keys.add(f"{ts}:{text}")
        return keys

    def incremental_merge(
        self,
        master_data: dict[str, Any],
        new_messages: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Merge new messages into existing master data incrementally.

        Adds only messages that do not already exist in the master
        dataset (based on timestamp + text deduplication), then
        rebuilds the master data with updated statistics.

        Args:
            master_data: The existing master data dict with "messages" key.
            new_messages: List of new message dicts to merge in.

        Returns:
            Updated master data dict with merged messages and statistics.
        """
        existing_msgs: list[dict[str, Any]] = master_data.get("messages", [])
        existing_keys: set[str] = self.build_existing_keys(existing_msgs)

        added: list[dict[str, Any]] = []
        for m in new_messages:
            ts = m.get("timestamp_ms", 0)
            text = (m.get("text") or "")[:100]
            key = f"{ts}:{text}"
            if key not in existing_keys and ts > 0:
                added.append(m)
                existing_keys.add(key)

        logger.info(
            "incremental_merge",
            existing=len(existing_msgs),
            new_candidates=len(new_messages),
            actually_added=len(added),
        )

        if not added:
            return master_data

        all_messages = existing_msgs + added
        all_messages.sort(key=lambda m: m.get("timestamp_ms", 0))

        # Rebuild statistics
        sender_counts: dict[str, int] = {}
        source_counts: dict[str, int] = {}
        for m in all_messages:
            s = m.get("sender", "unknown")
            sender_counts[s] = sender_counts.get(s, 0) + 1
            src = m.get("source", "unknown")
            source_counts[src] = source_counts.get(src, 0) + 1

        first_date = all_messages[0]["datetime"][:10] if all_messages and all_messages[0].get("datetime") else "?"
        last_date = all_messages[-1]["datetime"][:10] if all_messages and all_messages[-1].get("datetime") else "?"

        now = datetime.now(tz=UTC).isoformat()

        result: dict[str, Any] = {
            "source": "facebook_backup_merged",
            "sources": source_counts,
            "thread_id": self._bomi_id,
            "thread_name": "\ub9c8\ub20c (\ubc15\ubcf4\ubbf8)",
            "participants": ["\ud6a8\uc12d (Hyo-Seop Kim)", "\ub9c8\ub20c (\ubc15\ubcf4\ubbf8)"],
            "date_range": {"from": first_date, "to": last_date},
            "total_messages": len(all_messages),
            "sender_counts": sender_counts,
            "updated_at": now,
            "messages": all_messages,
        }

        return result

    def create_backup(self, filepath: Path) -> Path | None:
        """Create a timestamped backup of the specified file.

        Renames the existing file to include a timestamp suffix,
        preserving it as a backup before overwriting.

        Args:
            filepath: Path to the file to back up.

        Returns:
            Path to the backup file, or None if the source file
            does not exist.
        """
        if not filepath.exists():
            logger.debug("create_backup_no_file", path=str(filepath))
            return None

        timestamp_str = datetime.now(tz=UTC).strftime("%Y%m%d_%H%M%S")
        backup_name = f"{filepath.stem}.{timestamp_str}.bak{filepath.suffix}"
        backup_path = filepath.parent / backup_name

        try:
            shutil.move(str(filepath), str(backup_path))
            logger.info("backup_created", source=str(filepath), backup=str(backup_path))
            return backup_path
        except OSError as exc:
            logger.error("backup_failed", error=str(exc), path=str(filepath))
            return None

    def save_master(self, data: dict[str, Any], filepath: Path | None = None) -> Path:
        """Save master data to a JSON file with optional backup.

        Creates a backup of the existing file (if any) before saving.

        Args:
            data: The master data dict to serialize.
            filepath: Target file path. Defaults to settings.master_file.

        Returns:
            Path to the saved file.
        """
        if filepath is None:
            filepath = self._master_file

        self._settings.ensure_directories()

        # Backup existing file
        if filepath.exists():
            self.create_backup(filepath)

        with filepath.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        size_mb = filepath.stat().st_size / (1024 * 1024)
        logger.info("master_saved", path=str(filepath), size_mb=round(size_mb, 1))

        return filepath

    def load_master(self) -> tuple[dict[str, Any] | None, int]:
        """Load the master data file and determine the last timestamp.

        Returns:
            A tuple of (master_data_dict_or_None, last_timestamp_ms).
            Returns (None, 0) if the master file does not exist.
        """
        if not self._master_file.exists():
            logger.info("master_file_not_found", path=str(self._master_file))
            return None, 0

        data = self._load_json(self._master_file)
        if data is None:
            return None, 0

        messages = data.get("messages", [])
        if not messages:
            return data, 0

        last_ts: int = max(m.get("timestamp_ms", 0) for m in messages)
        logger.info(
            "master_loaded",
            message_count=len(messages),
            last_ts=last_ts,
        )
        return data, last_ts

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _load_json(path: Path) -> dict[str, Any] | None:
        """Load and return a JSON file's contents.

        Args:
            path: Path to the JSON file.

        Returns:
            Parsed JSON dict, or None on error.
        """
        try:
            with path.open("r", encoding="utf-8") as f:
                result: dict[str, Any] = json.load(f)
                return result
        except (json.JSONDecodeError, OSError) as exc:
            logger.error("json_load_failed", path=str(path), error=str(exc))
            return None

    @staticmethod
    def _normalize_message(msg: dict[str, Any], source: str) -> dict[str, Any]:
        """Normalize a raw message dict into merge-compatible format.

        Preserves all original fields while ensuring consistent keys
        for text, sender, timestamp, and media fields.

        Args:
            msg: Raw message dict from any source.
            source: Source label to apply (e.g. "dyi_backup", "dom_scraping").

        Returns:
            Normalized message dict suitable for merging.
        """
        entry: dict[str, Any] = {
            "text": msg.get("text", msg.get("content", "")),
            "sender": msg.get("sender", "unknown"),
            "source": source,
        }

        # Timestamp unification
        if msg.get("timestamp_ms"):
            entry["timestamp_ms"] = msg["timestamp_ms"]
            entry["datetime"] = msg.get("datetime") or datetime.fromtimestamp(msg["timestamp_ms"] / 1000).isoformat()
        elif msg.get("datetime"):
            entry["datetime"] = msg["datetime"]
        else:
            entry["datetime"] = None

        # Media fields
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
                entry[key] = msg[key]

        # Additional fields
        if msg.get("sender_name"):
            entry["sender_name"] = msg["sender_name"]
        if msg.get("call_duration") is not None:
            entry["call_duration"] = msg["call_duration"]
        if msg.get("is_unsent"):
            entry["is_unsent"] = True
        if msg.get("timeText"):
            entry["timeText"] = msg["timeText"]

        return entry

    @staticmethod
    def _sort_key(m: dict[str, Any]) -> float:
        """Generate a sort key for chronological message ordering.

        Prefers timestamp_ms when available, falls back to parsing
        the datetime ISO string.

        Args:
            m: Message dict with optional timestamp_ms and datetime keys.

        Returns:
            Numeric sort key (milliseconds since epoch, or 0).
        """
        if m.get("timestamp_ms"):
            return float(m["timestamp_ms"])
        if m.get("datetime"):
            try:
                dt = datetime.fromisoformat(m["datetime"])
                return dt.timestamp() * 1000
            except (ValueError, TypeError):
                pass
        return 0.0

    def _build_thread_data(
        self,
        messages: list[dict[str, Any]],
        operation: str = "merged",
    ) -> ThreadData:
        """Build a ThreadData object from merged message dicts.

        Computes statistics and converts raw dicts to Message model
        instances via the normalizer.

        Args:
            messages: Merged and sorted message dicts.
            operation: Label for the merge operation.

        Returns:
            A complete ThreadData object with all statistics populated.
        """
        # Compute statistics
        sender_counts: dict[str, int] = {}
        source_counts: dict[str, int] = {}
        for m in messages:
            s = m.get("sender", "unknown")
            sender_counts[s] = sender_counts.get(s, 0) + 1
            src = m.get("source", "unknown")
            source_counts[src] = source_counts.get(src, 0) + 1

        first_date = messages[0].get("datetime", "")[:10] if messages and messages[0].get("datetime") else ""
        last_date = messages[-1].get("datetime", "")[:10] if messages and messages[-1].get("datetime") else ""

        now = datetime.now(tz=UTC).isoformat()

        # Normalize into Message models
        normalized: list[Message] = []
        for m in messages:
            src = m.get("source", "")
            normalized.append(self._normalizer.normalize_dom_message(m, source=src))

        return ThreadData(
            source="facebook_backup_merged",
            thread_id=self._bomi_id,
            thread_name="\ub9c8\ub20c (\ubc15\ubcf4\ubbf8)",
            participants=["\ud6a8\uc12d (Hyo-Seop Kim)", "\ub9c8\ub20c (\ubc15\ubcf4\ubbf8)"],
            date_range=DateRange(from_date=first_date, to_date=last_date),
            total_messages=len(normalized),
            sender_counts=sender_counts,
            source_counts=source_counts,
            messages=normalized,
            merged_at=now,
        )
