"""Unit tests for message merging and deduplication."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from fb_messenger.processing.merger import MessageMerger


@pytest.fixture
def merger(mock_settings: Any) -> MessageMerger:
    return MessageMerger(mock_settings)


class TestDeduplicate:
    def test_remove_exact_duplicates(self, merger: MessageMerger) -> None:
        messages = [
            {"text": "hello", "timestamp_ms": 1000, "sender": "A"},
            {"text": "hello", "timestamp_ms": 1000, "sender": "A"},
        ]
        result = merger.deduplicate(messages)
        assert len(result) == 1

    def test_keep_different_messages(self, merger: MessageMerger) -> None:
        messages = [
            {"text": "hello", "timestamp_ms": 1000, "sender": "A"},
            {"text": "world", "timestamp_ms": 1001, "sender": "A"},
        ]
        result = merger.deduplicate(messages)
        assert len(result) == 2

    def test_different_text_same_timestamp(self, merger: MessageMerger) -> None:
        messages = [
            {"text": "hello", "timestamp_ms": 1000, "sender": "A"},
            {"text": "world", "timestamp_ms": 1000, "sender": "B"},
        ]
        result = merger.deduplicate(messages)
        assert len(result) == 2

    def test_same_text_different_timestamp(self, merger: MessageMerger) -> None:
        messages = [
            {"text": "hello", "timestamp_ms": 1000, "sender": "A"},
            {"text": "hello", "timestamp_ms": 2000, "sender": "A"},
        ]
        result = merger.deduplicate(messages)
        assert len(result) == 2

    def test_empty_text_messages(self, merger: MessageMerger) -> None:
        messages = [
            {"text": "", "timestamp_ms": 1000},
            {"text": "", "timestamp_ms": 1000},
        ]
        result = merger.deduplicate(messages)
        assert len(result) == 1

    def test_none_text(self, merger: MessageMerger) -> None:
        messages = [
            {"text": None, "timestamp_ms": 1000},
            {"text": None, "timestamp_ms": 1000},
        ]
        result = merger.deduplicate(messages)
        assert len(result) == 1

    def test_long_text_truncation(self, merger: MessageMerger) -> None:
        # Dedup uses first 200 chars
        long_text = "a" * 300
        messages = [
            {"text": long_text, "timestamp_ms": 1000},
            {"text": long_text[:200] + "b" * 100, "timestamp_ms": 1000},
        ]
        result = merger.deduplicate(messages)
        assert len(result) == 1  # First 200 chars match


class TestMergeMessages:
    def test_merge_two_sources(self, merger: MessageMerger) -> None:
        src1 = [
            {"text": "A", "timestamp_ms": 2000, "sender": "X"},
        ]
        src2 = [
            {"text": "B", "timestamp_ms": 1000, "sender": "Y"},
        ]
        result = merger.merge_messages([src1, src2])
        assert len(result) == 2
        assert result[0]["timestamp_ms"] == 1000  # Sorted chronologically

    def test_merge_with_dedup(self, merger: MessageMerger) -> None:
        src1 = [{"text": "same", "timestamp_ms": 1000}]
        src2 = [{"text": "same", "timestamp_ms": 1000}]
        result = merger.merge_messages([src1, src2])
        assert len(result) == 1

    def test_merge_empty_sources(self, merger: MessageMerger) -> None:
        result = merger.merge_messages([[], []])
        assert len(result) == 0


class TestBuildExistingKeys:
    def test_basic_keys(self, merger: MessageMerger) -> None:
        messages = [
            {"text": "hello", "timestamp_ms": 1000},
            {"text": "world", "timestamp_ms": 2000},
        ]
        keys = merger.build_existing_keys(messages)
        assert len(keys) == 2
        assert "1000:hello" in keys
        assert "2000:world" in keys

    def test_truncation_at_100(self, merger: MessageMerger) -> None:
        messages = [{"text": "x" * 200, "timestamp_ms": 1000}]
        keys = merger.build_existing_keys(messages)
        expected_key = f"1000:{'x' * 100}"
        assert expected_key in keys


class TestIncrementalMerge:
    def test_add_new_messages(self, merger: MessageMerger) -> None:
        master = {
            "messages": [
                {
                    "text": "old",
                    "timestamp_ms": 1000,
                    "sender": "A",
                    "source": "dyi",
                    "datetime": "2023-01-01T00:00:00",
                },
            ],
        }
        new_msgs = [
            {
                "text": "new",
                "timestamp_ms": 2000,
                "sender": "B",
                "source": "dom_scraping",
                "datetime": "2023-01-02T00:00:00",
            },
        ]
        result = merger.incremental_merge(master, new_msgs)
        assert result["total_messages"] == 2
        assert len(result["messages"]) == 2

    def test_skip_duplicates(self, merger: MessageMerger) -> None:
        master = {
            "messages": [
                {
                    "text": "existing",
                    "timestamp_ms": 1000,
                    "sender": "A",
                    "source": "dyi",
                    "datetime": "2023-01-01T00:00:00",
                },
            ],
        }
        new_msgs = [
            {"text": "existing", "timestamp_ms": 1000, "sender": "A"},
        ]
        result = merger.incremental_merge(master, new_msgs)
        # When no messages are added, master_data is returned as-is
        assert len(result["messages"]) == 1

    def test_skip_zero_timestamp(self, merger: MessageMerger) -> None:
        master = {"messages": []}
        new_msgs = [{"text": "no ts", "timestamp_ms": 0}]
        result = merger.incremental_merge(master, new_msgs)
        assert len(result.get("messages", [])) == 0

    def test_preserves_order(self, merger: MessageMerger) -> None:
        master = {
            "messages": [
                {
                    "text": "mid",
                    "timestamp_ms": 2000,
                    "sender": "A",
                    "source": "dyi",
                    "datetime": "2023-01-02T00:00:00",
                },
            ],
        }
        new_msgs = [
            {"text": "early", "timestamp_ms": 1000, "sender": "B", "source": "dom", "datetime": "2023-01-01T00:00:00"},
            {"text": "late", "timestamp_ms": 3000, "sender": "A", "source": "dom", "datetime": "2023-01-03T00:00:00"},
        ]
        result = merger.incremental_merge(master, new_msgs)
        timestamps = [m["timestamp_ms"] for m in result["messages"]]
        assert timestamps == [1000, 2000, 3000]

    def test_no_changes_returns_original(self, merger: MessageMerger) -> None:
        master = {
            "messages": [
                {
                    "text": "only",
                    "timestamp_ms": 1000,
                    "sender": "A",
                    "source": "dyi",
                    "datetime": "2023-01-01T00:00:00",
                },
            ],
        }
        new_msgs = [{"text": "only", "timestamp_ms": 1000}]
        result = merger.incremental_merge(master, new_msgs)
        assert result is master  # Same object returned when no changes


class TestSaveMasterAndBackup:
    def test_save_master(self, merger: MessageMerger, tmp_output_dir: Path) -> None:
        data = {"messages": [], "total_messages": 0}
        path = merger.save_master(data)
        assert path.exists()
        loaded = json.loads(path.read_text())
        assert loaded["total_messages"] == 0

    def test_save_master_creates_backup(self, merger: MessageMerger, tmp_output_dir: Path) -> None:
        filepath = tmp_output_dir / "backup_bomi_all.json"
        filepath.write_text('{"messages": []}')
        merger.save_master({"messages": [], "total_messages": 1}, filepath)
        # Original file should be backed up
        bak_files = list(tmp_output_dir.glob("*.bak.json"))
        assert len(bak_files) == 1

    def test_create_backup_nonexistent(self, merger: MessageMerger) -> None:
        result = merger.create_backup(Path("/nonexistent/file.json"))
        assert result is None

    def test_load_master_not_found(self, merger: MessageMerger) -> None:
        data, ts = merger.load_master()
        assert data is None
        assert ts == 0

    def test_load_master_with_data(self, merger: MessageMerger, tmp_output_dir: Path) -> None:
        filepath = tmp_output_dir / "backup_bomi_all.json"
        test_data = {
            "messages": [
                {"text": "msg", "timestamp_ms": 5000},
                {"text": "msg2", "timestamp_ms": 3000},
            ]
        }
        filepath.write_text(json.dumps(test_data))
        data, ts = merger.load_master()
        assert data is not None
        assert ts == 5000

    def test_large_dataset_merge(self, merger: MessageMerger) -> None:
        """Test merging a large number of messages (10K+)."""
        src1 = [{"text": f"msg_{i}", "timestamp_ms": i * 1000, "sender": "A"} for i in range(5000)]
        src2 = [{"text": f"msg_{i}", "timestamp_ms": (i + 5000) * 1000, "sender": "B"} for i in range(5000)]
        result = merger.merge_messages([src1, src2])
        assert len(result) == 10000
        # Verify sorted
        for i in range(len(result) - 1):
            assert result[i]["timestamp_ms"] <= result[i + 1]["timestamp_ms"]


class TestMergeFullPipeline:
    """Tests for the full merge() method with file loading."""

    def test_merge_with_both_files(self, merger: MessageMerger, tmp_output_dir: Path) -> None:
        backup_path = tmp_output_dir / "backup_bomi_all.json"
        recent_path = tmp_output_dir / "recent_bomi_latest.json"

        backup_data = {
            "messages": [
                {"text": "backup msg", "timestamp_ms": 1000, "sender": "A", "datetime": "2023-01-01T00:00:01"},
            ]
        }
        recent_data = {
            "messages": [
                {"text": "recent msg", "timestamp_ms": 2000, "sender": "B", "datetime": "2023-01-01T00:00:02"},
            ]
        }
        backup_path.write_text(json.dumps(backup_data))
        recent_path.write_text(json.dumps(recent_data))

        result = merger.merge(backup_path, recent_path)
        assert result.total_messages == 2
        assert len(result.messages) == 2

    def test_merge_with_default_paths(self, merger: MessageMerger, tmp_output_dir: Path) -> None:
        # Create files at default locations
        backup_path = tmp_output_dir / "backup_bomi_all.json"
        recent_path = tmp_output_dir / "recent_bomi_latest.json"
        backup_path.write_text(
            json.dumps(
                {
                    "messages": [
                        {"text": "msg", "timestamp_ms": 1000, "sender": "A", "datetime": "2023-01-01T00:00:01"},
                    ]
                }
            )
        )
        recent_path.write_text(json.dumps({"messages": []}))

        result = merger.merge()
        assert result.total_messages == 1

    def test_merge_missing_files(self, merger: MessageMerger) -> None:
        result = merger.merge(Path("/nonexistent/backup.json"), Path("/nonexistent/recent.json"))
        assert result.total_messages == 0

    def test_merge_no_data(self, merger: MessageMerger, tmp_output_dir: Path) -> None:
        backup_path = tmp_output_dir / "empty_backup.json"
        recent_path = tmp_output_dir / "empty_recent.json"
        backup_path.write_text(json.dumps({"messages": []}))
        recent_path.write_text(json.dumps({"messages": []}))

        result = merger.merge(backup_path, recent_path)
        assert result.total_messages == 0


class TestNormalizeMessage:
    """Tests for the static _normalize_message method."""

    def test_basic_normalization(self) -> None:
        msg = {"text": "hello", "timestamp_ms": 1000, "sender": "A"}
        result = MessageMerger._normalize_message(msg, "dyi_backup")
        assert result["text"] == "hello"
        assert result["source"] == "dyi_backup"
        assert result["timestamp_ms"] == 1000
        assert result["datetime"] is not None

    def test_content_fallback(self) -> None:
        msg = {"content": "fallback text", "timestamp_ms": 1000, "sender": "A"}
        result = MessageMerger._normalize_message(msg, "dyi")
        assert result["text"] == "fallback text"

    def test_datetime_only(self) -> None:
        msg = {"text": "msg", "datetime": "2023-01-01T00:00:00", "sender": "A"}
        result = MessageMerger._normalize_message(msg, "dom")
        assert result["datetime"] == "2023-01-01T00:00:00"
        assert "timestamp_ms" not in result

    def test_no_timestamp(self) -> None:
        msg = {"text": "msg", "sender": "A"}
        result = MessageMerger._normalize_message(msg, "dom")
        assert result["datetime"] is None

    def test_media_fields(self) -> None:
        msg = {
            "text": "media msg",
            "timestamp_ms": 1000,
            "sender": "A",
            "photos": [{"uri": "photo.jpg"}],
            "videos": [{"uri": "video.mp4"}],
            "sticker": {"uri": "sticker.png"},
            "share": {"link": "https://example.com"},
            "reactions": [{"reaction": "like"}],
        }
        result = MessageMerger._normalize_message(msg, "dyi")
        assert "photos" in result
        assert "videos" in result
        assert "sticker" in result
        assert "share" in result
        assert "reactions" in result

    def test_additional_fields(self) -> None:
        msg = {
            "text": "msg",
            "timestamp_ms": 1000,
            "sender": "A",
            "sender_name": "User A",
            "call_duration": 120,
            "is_unsent": True,
            "timeText": "10:30 AM",
        }
        result = MessageMerger._normalize_message(msg, "dyi")
        assert result["sender_name"] == "User A"
        assert result["call_duration"] == 120
        assert result["is_unsent"] is True
        assert result["timeText"] == "10:30 AM"


class TestSortKey:
    """Tests for the _sort_key static method."""

    def test_sort_by_timestamp_ms(self) -> None:
        key = MessageMerger._sort_key({"timestamp_ms": 5000})
        assert key == 5000.0

    def test_sort_by_datetime_string(self) -> None:
        key = MessageMerger._sort_key({"datetime": "2023-11-14T12:00:00"})
        assert key > 0

    def test_sort_fallback_no_time(self) -> None:
        key = MessageMerger._sort_key({"text": "no time"})
        assert key == 0.0

    def test_sort_invalid_datetime(self) -> None:
        key = MessageMerger._sort_key({"datetime": "not-a-date"})
        assert key == 0.0


class TestLoadJson:
    """Tests for _load_json error handling."""

    def test_load_invalid_json(self, tmp_path: Path) -> None:
        bad_file = tmp_path / "bad.json"
        bad_file.write_text("not valid json{{{")
        result = MessageMerger._load_json(bad_file)
        assert result is None

    def test_load_valid_json(self, tmp_path: Path) -> None:
        good_file = tmp_path / "good.json"
        good_file.write_text('{"key": "value"}')
        result = MessageMerger._load_json(good_file)
        assert result == {"key": "value"}

    def test_load_master_with_empty_messages(self, merger: MessageMerger, tmp_output_dir: Path) -> None:
        filepath = tmp_output_dir / "backup_bomi_all.json"
        filepath.write_text(json.dumps({"messages": []}))
        data, ts = merger.load_master()
        assert data is not None
        assert ts == 0

    def test_load_master_corrupt(self, merger: MessageMerger, tmp_output_dir: Path) -> None:
        filepath = tmp_output_dir / "backup_bomi_all.json"
        filepath.write_text("corrupt data!!!")
        data, ts = merger.load_master()
        assert data is None
        assert ts == 0
