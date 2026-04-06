"""Integration tests for backup ZIP parsing."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any

import pytest

from fb_messenger.extractors.backup_parser import BackupParser


@pytest.fixture
def dyi_zip(tmp_path: Path) -> Path:
    """Create a mock DYI backup ZIP with message data."""
    zip_path = tmp_path / "backup" / "facebook-backup.zip"
    zip_path.parent.mkdir(parents=True, exist_ok=True)

    messages = {
        "messages": [
            {
                "sender_name": "Test User",
                "timestamp_ms": 1700000000000,
                "content": "Hello from DYI",
            },
            {
                "sender_name": "Another User",
                "timestamp_ms": 1700000001000,
                "content": "Reply",
                "photos": [{"uri": "photos/img.jpg", "creation_timestamp": 1700000001}],
            },
        ],
        "participants": [
            {"name": "Test User"},
            {"name": "Another User"},
        ],
    }

    with zipfile.ZipFile(zip_path, "w") as zf:
        msg_path = "your_facebook_activity/messages/inbox/e2ee_cutover/test_thread/message_1.json"
        zf.writestr(msg_path, json.dumps(messages))

    return zip_path


@pytest.fixture
def e2e_zip(tmp_path: Path) -> Path:
    """Create a mock E2E backup ZIP."""
    zip_path = tmp_path / "backup" / "messages.zip"
    zip_path.parent.mkdir(parents=True, exist_ok=True)

    messages = {
        "messages": [
            {
                "senderName": "E2E User",
                "timestamp": 1700000002000,
                "text": "E2E message",
                "type": "text",
            },
        ],
    }

    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("chat_data.json", json.dumps(messages))

    return zip_path


@pytest.fixture
def parser(mock_settings: Any, dyi_zip: Path, e2e_zip: Path) -> BackupParser:
    mock_settings.backup.dir = dyi_zip.parent
    return BackupParser(mock_settings)


class TestBackupParser:
    def test_parse_returns_extract_result(self, parser: BackupParser) -> None:
        result = parser.parse()
        assert result.source == "backup"

    def test_parse_finds_dyi_messages(self, parser: BackupParser) -> None:
        result = parser.parse()
        assert result.message_count >= 2  # At least DYI messages

    def test_parse_finds_e2e_messages(self, parser: BackupParser) -> None:
        result = parser.parse()
        # Should include E2E messages
        assert result.message_count >= 3

    def test_parse_messages_sorted_by_timestamp(self, parser: BackupParser) -> None:
        result = parser.parse()
        messages = result.data.messages
        timestamps = [m.timestamp_ms for m in messages]
        assert timestamps == sorted(timestamps)

    def test_parse_missing_backup_dir(self, mock_settings: Any) -> None:
        mock_settings.backup.dir = Path("/nonexistent/path")
        parser = BackupParser(mock_settings)
        result = parser.parse()
        assert result.message_count == 0

    def test_find_message_files(self, parser: BackupParser, dyi_zip: Path) -> None:
        files = parser.find_message_files(dyi_zip)
        assert len(files) == 1
        assert "message_1.json" in files[0]


class TestDyiParsing:
    def test_parse_dyi_zips(self, parser: BackupParser, dyi_zip: Path) -> None:
        messages = parser.parse_dyi_zips([dyi_zip])
        assert len(messages) == 2
        assert messages[0]["source"] == "dyi"

    def test_parse_dyi_empty_list(self, parser: BackupParser) -> None:
        messages = parser.parse_dyi_zips([])
        assert len(messages) == 0


class TestE2eParsing:
    def test_parse_e2e_zip(self, parser: BackupParser, e2e_zip: Path) -> None:
        messages = parser.parse_e2e_zip(e2e_zip)
        assert len(messages) == 1
        assert messages[0]["source"] == "e2e"
        assert messages[0]["text"] == "E2E message"


class TestMediaCollection:
    def test_collect_media_paths(self, tmp_path: Path, mock_settings: Any) -> None:
        zip_path = tmp_path / "backup" / "media_test.zip"
        zip_path.parent.mkdir(parents=True, exist_ok=True)

        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("inbox/e2ee_cutover/test_thread/photos/img.jpg", b"fake_image")
            zf.writestr("inbox/e2ee_cutover/test_thread/videos/vid.mp4", b"fake_video")
            zf.writestr("inbox/e2ee_cutover/test_thread/audio/audio.m4a", b"fake_audio")

        parser = BackupParser(mock_settings)
        media = parser.collect_media_paths(zip_path)
        assert len(media["photos"]) == 1
        assert len(media["videos"]) == 1
        assert len(media["audio"]) == 1

    def test_bad_zip_handling(self, tmp_path: Path, mock_settings: Any) -> None:
        bad_zip = tmp_path / "backup" / "bad.zip"
        bad_zip.parent.mkdir(parents=True, exist_ok=True)
        bad_zip.write_text("not a zip file")

        parser = BackupParser(mock_settings)
        result = parser.find_message_files(bad_zip)
        assert result == []
