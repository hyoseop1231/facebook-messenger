"""Unit tests for BackupParser."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from fb_messenger.extractors.backup_parser import BackupParser


@pytest.fixture
def parser(mock_settings: MagicMock) -> BackupParser:
    return BackupParser(mock_settings)


@pytest.fixture
def _create_dyi_zip(mock_settings: MagicMock):
    """Helper to create a DYI-format ZIP in the backup dir."""

    def _make(
        filename: str = "backup1.zip",
        messages: list[dict[str, Any]] | None = None,
        thread: str | None = None,
    ) -> Path:
        backup_dir: Path = mock_settings.backup.dir
        thread = thread or mock_settings.backup.bomi_thread
        if messages is None:
            messages = [
                {
                    "sender_name": "Alice",
                    "timestamp_ms": 1700000000000,
                    "content": "hello",
                },
                {
                    "sender_name": "Bob",
                    "timestamp_ms": 1700000001000,
                    "content": "hi",
                },
            ]
        zip_path = backup_dir / filename
        with zipfile.ZipFile(zip_path, "w") as zf:
            data = json.dumps({"messages": messages}).encode()
            zf.writestr(f"{thread}/message_1.json", data)
            # Add a photo entry
            zf.writestr(f"{thread}/photos/img.jpg", b"fake")
            zf.writestr(f"{thread}/videos/vid.mp4", b"fake")
        return zip_path

    return _make


@pytest.fixture
def _create_e2e_zip(mock_settings: MagicMock):
    """Helper to create an E2E-format ZIP."""

    def _make(messages: list[dict[str, Any]] | None = None) -> Path:
        backup_dir: Path = mock_settings.backup.dir
        if messages is None:
            messages = [
                {
                    "senderName": "Alice",
                    "timestamp": 1700000003000,
                    "text": "e2e msg",
                    "type": "text",
                },
            ]
        zip_path = backup_dir / mock_settings.backup.e2e_zip_name
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("chat.json", json.dumps({"messages": messages}).encode())
            zf.writestr("media/photo.jpg", b"fake")
        return zip_path

    return _make


class TestBackupParserParse:
    """Tests for the main parse() method."""

    def test_missing_backup_dir(self, mock_settings: MagicMock) -> None:
        mock_settings.backup.dir = Path("/nonexistent/dir")
        parser = BackupParser(mock_settings)
        result = parser.parse()
        assert result.message_count == 0
        assert "error" in result.metadata

    def test_empty_backup_dir(self, parser: BackupParser) -> None:
        result = parser.parse()
        assert result.message_count == 0
        assert result.source == "backup"

    def test_parse_dyi_only(self, parser: BackupParser, _create_dyi_zip: Any) -> None:
        _create_dyi_zip()
        result = parser.parse()
        assert result.message_count == 2
        assert result.metadata["dyi_count"] == 2
        assert result.metadata["e2e_count"] == 0

    def test_parse_e2e_only(self, parser: BackupParser, _create_e2e_zip: Any) -> None:
        _create_e2e_zip()
        result = parser.parse()
        assert result.message_count == 1
        assert result.metadata["e2e_count"] == 1

    def test_parse_both_sources(
        self, parser: BackupParser, _create_dyi_zip: Any, _create_e2e_zip: Any
    ) -> None:
        _create_dyi_zip()
        _create_e2e_zip()
        result = parser.parse()
        assert result.message_count == 3
        assert result.metadata["dyi_count"] == 2
        assert result.metadata["e2e_count"] == 1

    def test_messages_sorted_by_timestamp(
        self, parser: BackupParser, _create_dyi_zip: Any, _create_e2e_zip: Any
    ) -> None:
        _create_dyi_zip()
        _create_e2e_zip()
        result = parser.parse()
        timestamps = [m.timestamp_ms for m in result.data.messages]
        assert timestamps == sorted(timestamps)


class TestFindMessageFiles:
    def test_finds_matching_files(self, parser: BackupParser, _create_dyi_zip: Any) -> None:
        zip_path = _create_dyi_zip()
        files = parser.find_message_files(zip_path)
        assert len(files) == 1
        assert "message_1.json" in files[0]

    def test_no_match_returns_empty(self, parser: BackupParser, _create_dyi_zip: Any) -> None:
        zip_path = _create_dyi_zip(thread="other/thread")
        files = parser.find_message_files(zip_path)
        assert files == []

    def test_bad_zip_returns_empty(self, parser: BackupParser, mock_settings: MagicMock) -> None:
        bad_zip = mock_settings.backup.dir / "bad.zip"
        bad_zip.write_bytes(b"not a zip")
        files = parser.find_message_files(bad_zip)
        assert files == []


class TestCollectMediaPaths:
    def test_collects_media(self, parser: BackupParser, _create_dyi_zip: Any) -> None:
        zip_path = _create_dyi_zip()
        media = parser.collect_media_paths(zip_path)
        assert len(media["photos"]) == 1
        assert len(media["videos"]) == 1
        assert len(media["audio"]) == 0

    def test_bad_zip_returns_empty(self, parser: BackupParser, mock_settings: MagicMock) -> None:
        bad_zip = mock_settings.backup.dir / "bad.zip"
        bad_zip.write_bytes(b"not a zip")
        media = parser.collect_media_paths(bad_zip)
        assert all(len(v) == 0 for v in media.values())


class TestParseDyiZips:
    def test_returns_messages_with_source(self, parser: BackupParser, _create_dyi_zip: Any) -> None:
        zip_path = _create_dyi_zip()
        msgs = parser.parse_dyi_zips([zip_path])
        assert len(msgs) == 2
        assert all(m["source"] == "dyi" for m in msgs)

    def test_empty_list(self, parser: BackupParser) -> None:
        assert parser.parse_dyi_zips([]) == []


class TestParseE2eZip:
    def test_returns_messages_with_source(self, parser: BackupParser, _create_e2e_zip: Any) -> None:
        zip_path = _create_e2e_zip()
        msgs = parser.parse_e2e_zip(zip_path)
        assert len(msgs) == 1
        assert msgs[0]["source"] == "e2e"
