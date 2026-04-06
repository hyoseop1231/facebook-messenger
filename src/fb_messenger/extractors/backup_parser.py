"""Backup ZIP file parser for DYI and E2E encrypted message archives.

Parses Facebook backup ZIP files (both DYI pre-E2E and E2E encrypted
formats) and converts their contents into unified ExtractResult objects.

Migrated from: parse_backup.py
"""

from __future__ import annotations

import json
import zipfile
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from fb_messenger.extractors.base import ExtractResult
from fb_messenger.logging_config import get_logger
from fb_messenger.models.thread import DateRange, ThreadData
from fb_messenger.processing.normalizer import MessageNormalizer
from fb_messenger.validators import PathValidationError, safe_resolve, validate_zip_file

if TYPE_CHECKING:
    from pathlib import Path

    from fb_messenger.settings import Settings

logger = get_logger(__name__)


class BackupParser:
    """Parse Facebook backup ZIP files into unified message data.

    Handles two backup formats:
    1. DYI (Download Your Information): Pre-E2E encryption backups
       containing message_*.json files within thread directories.
    2. E2E Secure Storage: Post-E2E encryption backups with a
       different JSON schema (camelCase keys, different field names).

    Usage::

        parser = BackupParser(settings)
        result = parser.parse()
        # result.data.messages contains all parsed messages
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._backup_dir: Path = settings.backup.dir
        self._bomi_thread: str = settings.backup.bomi_thread
        self._e2e_zip_name: str = settings.backup.e2e_zip_name
        self._bomi_id: str = settings.messenger.bomi_user_id
        self._normalizer = MessageNormalizer()

    def parse(self) -> ExtractResult:
        """Parse all backup ZIPs and return unified result.

        Discovers DYI ZIP files (all ZIPs except the E2E ZIP) and
        the E2E ZIP in the backup directory, parses both, merges
        the results, and returns a single ExtractResult.

        Returns:
            ExtractResult containing all parsed messages sorted by
            timestamp, with source counts and media statistics.
        """
        self._settings.ensure_directories()

        if not self._backup_dir.exists():
            logger.warning("backup_dir_not_found", path=str(self._backup_dir))
            return ExtractResult(
                data=ThreadData(source="facebook_backup_merged"),
                source="backup",
                message_count=0,
                metadata={"error": f"Backup directory not found: {self._backup_dir}"},
            )

        # Discover DYI ZIPs (exclude E2E ZIP) with path validation
        dyi_zips: list[Path] = []
        for p in sorted(self._backup_dir.iterdir()):
            if p.suffix == ".zip" and p.name != self._e2e_zip_name:
                try:
                    safe_resolve(p, self._backup_dir)
                    validate_zip_file(p)
                    dyi_zips.append(p)
                except (PathValidationError, FileNotFoundError) as exc:
                    logger.warning("dyi_zip_skipped", path=str(p), reason=str(exc))

        e2e_zip: Path = self._backup_dir / self._e2e_zip_name
        has_e2e: bool = e2e_zip.exists()
        if has_e2e:
            try:
                safe_resolve(e2e_zip, self._backup_dir)
                validate_zip_file(e2e_zip)
            except (PathValidationError, FileNotFoundError) as exc:
                logger.error("e2e_zip_invalid", path=str(e2e_zip), reason=str(exc))
                has_e2e = False

        logger.info(
            "backup_parse_start",
            dyi_zip_count=len(dyi_zips),
            has_e2e=has_e2e,
        )

        # Parse DYI ZIPs
        dyi_messages: list[dict[str, Any]] = self.parse_dyi_zips(dyi_zips)
        logger.info("dyi_parse_complete", count=len(dyi_messages))

        # Parse E2E ZIP
        e2e_messages: list[dict[str, Any]] = []
        if has_e2e:
            e2e_messages = self.parse_e2e_zip(e2e_zip)
            logger.info("e2e_parse_complete", count=len(e2e_messages))

        # Collect media paths
        all_media: dict[str, list[str]] = {
            "photos": [],
            "videos": [],
            "audio": [],
            "gifs": [],
            "files": [],
        }
        for zip_path in dyi_zips:
            media = self.collect_media_paths(zip_path)
            for k in all_media:
                all_media[k].extend(media.get(k, []))

        e2e_media: list[str] = []
        if has_e2e:
            e2e_media = self._collect_e2e_media_paths(e2e_zip)

        return self._build_extract_result(
            dyi_messages=dyi_messages,
            e2e_messages=e2e_messages,
            dyi_media=all_media,
            e2e_media=e2e_media,
        )

    def parse_zip(self, zip_path: Path) -> ExtractResult:
        """Parse a single specified ZIP file instead of scanning backup_dir."""
        safe_resolve(zip_path, zip_path.parent)
        validate_zip_file(zip_path)

        dyi_messages: list[dict[str, Any]] = []
        e2e_messages: list[dict[str, Any]] = []
        dyi_media: dict[str, list[str]] = {
            "photos": [],
            "videos": [],
            "audio": [],
            "gifs": [],
            "files": [],
        }
        e2e_media: list[str] = []

        msg_files = self.find_message_files(zip_path)
        if msg_files:
            logger.info(
                "specific_dyi_zip_processing",
                zip_name=zip_path.name,
                file_count=len(msg_files),
            )
            dyi_messages = self.parse_dyi_zips([zip_path])
            dyi_media = self.collect_media_paths(zip_path)
        else:
            with zipfile.ZipFile(zip_path, "r") as zf:
                json_files = sorted(f for f in zf.namelist() if f.endswith(".json"))
            has_root_messages = any("/" not in f for f in json_files)
            if has_root_messages:
                logger.info(
                    "specific_e2e_zip_processing",
                    zip_name=zip_path.name,
                    json_file_count=len(json_files),
                )
                e2e_messages = self.parse_e2e_zip(zip_path)
                e2e_media = self._collect_e2e_media_paths(zip_path)
            else:
                logger.warning("specific_zip_no_messages", path=str(zip_path))

        return self._build_extract_result(
            dyi_messages=dyi_messages,
            e2e_messages=e2e_messages,
            dyi_media=dyi_media,
            e2e_media=e2e_media,
        )

    def _build_extract_result(
        self,
        *,
        dyi_messages: list[dict[str, Any]],
        e2e_messages: list[dict[str, Any]],
        dyi_media: dict[str, list[str]],
        e2e_media: list[str],
    ) -> ExtractResult:
        all_messages: list[dict[str, Any]] = []
        all_messages.extend(dyi_messages)
        all_messages.extend(e2e_messages)

        # Sort by timestamp (DYI uses timestamp_ms, E2E uses timestamp)
        all_messages.sort(key=lambda m: m.get("timestamp_ms", m.get("timestamp", 0)))

        # Compute statistics
        sender_counts: dict[str, int] = {}
        source_counts: dict[str, int] = {"dyi": 0, "e2e": 0}
        media_msg_counts: dict[str, int] = {
            "photos": 0,
            "videos": 0,
            "audio_files": 0,
            "sticker": 0,
            "share": 0,
            "gifs": 0,
            "media": 0,
        }

        for m in all_messages:
            s = m.get("sender", "unknown")
            sender_counts[s] = sender_counts.get(s, 0) + 1
            src = m.get("source", "unknown")
            source_counts[src] = source_counts.get(src, 0) + 1
            for k in ("photos", "videos", "audio_files", "gifs"):
                if m.get(k):
                    media_msg_counts[k] += len(m[k])
            if m.get("sticker"):
                media_msg_counts["sticker"] += 1
            if m.get("share"):
                media_msg_counts["share"] += 1
            if m.get("media"):
                media_msg_counts["media"] += len(m["media"])

        first_date = all_messages[0]["datetime"][:10] if all_messages and all_messages[0].get("datetime") else ""
        last_date = all_messages[-1]["datetime"][:10] if all_messages and all_messages[-1].get("datetime") else ""

        now = datetime.now(tz=UTC).isoformat()

        # Normalize messages into Message models
        normalized_messages = []
        for m in all_messages:
            src = m.get("source", "dyi")
            if src == "dyi":
                normalized_messages.append(self._normalizer.normalize_dyi_message(m))
            elif src == "e2e":
                normalized_messages.append(self._normalizer.normalize_e2e_message(m))
            else:
                normalized_messages.append(self._normalizer.normalize_dom_message(m, source=src))

        thread_data = ThreadData(
            source="facebook_backup_merged",
            thread_id=self._bomi_id,
            thread_name="\ub9c8\ub20c (\ubc15\ubcf4\ubbf8)",
            participants=["\ud6a8\uc12d (Hyo-Seop Kim)", "\ub9c8\ub20c (\ubc15\ubcf4\ubbf8)"],
            date_range=DateRange(from_date=first_date, to_date=last_date),
            total_messages=len(all_messages),
            sender_counts=sender_counts,
            source_counts=source_counts,
            media_counts=media_msg_counts,
            messages=normalized_messages,
            parsed_at=now,
        )

        logger.info(
            "backup_parse_complete",
            total=len(all_messages),
            dyi=len(dyi_messages),
            e2e=len(e2e_messages),
        )

        return ExtractResult(
            data=thread_data,
            source="backup",
            message_count=len(all_messages),
            metadata={
                "dyi_count": len(dyi_messages),
                "e2e_count": len(e2e_messages),
                "dyi_media": dyi_media,
                "e2e_media_count": len(e2e_media),
                "parsed_at": now,
            },
        )

    def parse_dyi_zips(self, zip_files: list[Path]) -> list[dict[str, Any]]:
        """Parse DYI backup ZIP files for messages.

        Reads message_*.json files from within thread directories
        that match the Bomi thread identifier.

        Args:
            zip_files: List of DYI backup ZIP file paths.

        Returns:
            List of raw message dicts in DYI format with sender_name,
            timestamp_ms, content, photos, videos, etc.
        """
        messages: list[dict[str, Any]] = []
        for zip_path in zip_files:
            basename = zip_path.name
            msg_files = self.find_message_files(zip_path)

            if msg_files:
                logger.info(
                    "dyi_zip_processing",
                    zip_name=basename,
                    file_count=len(msg_files),
                )
                with zipfile.ZipFile(zip_path, "r") as zf:
                    for mf in msg_files:
                        raw: bytes = zf.read(mf)
                        data: dict[str, Any] = json.loads(raw)
                        msgs: list[dict[str, Any]] = data.get("messages", [])
                        # Preserve raw dicts with source marker for later normalization
                        for m in msgs:
                            m["source"] = "dyi"
                        messages.extend(msgs)

                        if msgs:
                            logger.debug(
                                "dyi_file_parsed",
                                file=mf.split("/")[-1] if "/" in mf else mf,
                                count=len(msgs),
                            )

        return messages

    def parse_e2e_zip(self, zip_path: Path) -> list[dict[str, Any]]:
        """Parse an E2E Secure Storage ZIP file for messages.

        E2E ZIPs contain JSON files at the root level with messages
        in camelCase format (senderName, timestamp, isUnsent, etc.).

        Args:
            zip_path: Path to the E2E backup ZIP file.

        Returns:
            List of raw message dicts in E2E format with senderName,
            timestamp, text, media, etc.
        """
        messages: list[dict[str, Any]] = []
        with zipfile.ZipFile(zip_path, "r") as zf:
            json_files = sorted(f for f in zf.namelist() if f.endswith(".json"))
            logger.info(
                "e2e_zip_processing",
                zip_name=zip_path.name,
                json_file_count=len(json_files),
            )

            for jf in json_files:
                raw: bytes = zf.read(jf)
                data: dict[str, Any] = json.loads(raw)
                msgs: list[dict[str, Any]] = data.get("messages", [])
                # Preserve raw dicts with source marker for later normalization
                for m in msgs:
                    m["source"] = "e2e"
                messages.extend(msgs)

                if msgs:
                    sorted_msgs = sorted(msgs, key=lambda x: x.get("timestamp", 0))
                    first_dt = (
                        datetime.fromtimestamp(sorted_msgs[0]["timestamp"] / 1000).isoformat()[:10]
                        if sorted_msgs[0].get("timestamp")
                        else "?"
                    )
                    last_dt = (
                        datetime.fromtimestamp(sorted_msgs[-1]["timestamp"] / 1000).isoformat()[:10]
                        if sorted_msgs[-1].get("timestamp")
                        else "?"
                    )
                    logger.debug(
                        "e2e_file_parsed",
                        file=jf,
                        count=len(msgs),
                        date_range=f"{first_dt} ~ {last_dt}",
                    )

        return messages

    def find_message_files(self, zip_path: Path) -> list[str]:
        """Find Bomi conversation message files within a ZIP archive.

        Searches for files matching the Bomi thread path and ending
        with .json that contain '/message_' in their path.

        Args:
            zip_path: Path to the ZIP file to search.

        Returns:
            Sorted list of internal ZIP paths for message JSON files.
        """
        paths: list[str] = []
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                for name in zf.namelist():
                    if self._bomi_thread in name and name.endswith(".json") and "/message_" in name:
                        paths.append(name)
        except zipfile.BadZipFile:
            logger.error("bad_zip_file", path=str(zip_path))
        return sorted(paths)

    def collect_media_paths(self, zip_path: Path) -> dict[str, list[str]]:
        """Collect media file paths for the Bomi thread within a DYI ZIP.

        Categorizes media files by type (photos, videos, audio, gifs,
        files) based on their directory paths within the ZIP archive.

        Args:
            zip_path: Path to the DYI backup ZIP file.

        Returns:
            Dict mapping media type names to lists of internal ZIP paths.
        """
        media: dict[str, list[str]] = {
            "photos": [],
            "videos": [],
            "audio": [],
            "gifs": [],
            "files": [],
        }
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                for name in zf.namelist():
                    if self._bomi_thread not in name:
                        continue
                    if "/photos/" in name:
                        media["photos"].append(name)
                    elif "/videos/" in name:
                        media["videos"].append(name)
                    elif "/audio/" in name:
                        media["audio"].append(name)
                    elif "/gifs/" in name:
                        media["gifs"].append(name)
                    elif "/files/" in name:
                        media["files"].append(name)
        except zipfile.BadZipFile:
            logger.error("bad_zip_file_media", path=str(zip_path))
        return media

    def _collect_e2e_media_paths(self, zip_path: Path) -> list[str]:
        """Collect media file paths from an E2E ZIP archive.

        E2E media files are stored under the 'media/' directory
        at the root level of the ZIP.

        Args:
            zip_path: Path to the E2E backup ZIP file.

        Returns:
            List of media file paths within the ZIP.
        """
        media_files: list[str] = []
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                for name in zf.namelist():
                    if name.startswith("media/") and not name.endswith("/"):
                        media_files.append(name)
        except zipfile.BadZipFile:
            logger.error("bad_zip_file_e2e_media", path=str(zip_path))
        return media_files
