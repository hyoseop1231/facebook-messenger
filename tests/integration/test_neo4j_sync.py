"""Integration tests for Neo4j synchronization with mock store."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import pytest

from fb_messenger.sync.neo4j_sync import MessengerSync

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def sync_instance(mock_settings: Any) -> MessengerSync:
    return MessengerSync(mock_settings)


@pytest.fixture
def backup_data(tmp_output_dir: Path) -> dict[str, Any]:
    """Create backup data file and return its contents."""
    data = {
        "thread_id": "test_thread",
        "thread_name": "Test Thread",
        "participants": ["User A", "User B"],
        "date_range": {"from": "2024-01-01", "to": "2024-12-31"},
        "total_messages": 3,
        "messages": [
            {
                "sender": "User A",
                "sender_name": "User A",
                "text": "Hello",
                "timestamp_ms": 1700000000000,
                "datetime": "2023-11-14T22:13:20",
                "source": "dyi",
            },
            {
                "sender": "User B",
                "sender_name": "User B",
                "text": "Hi there",
                "timestamp_ms": 1700000001000,
                "datetime": "2023-11-14T22:13:21",
                "source": "dyi",
            },
            {
                "sender": "User A",
                "sender_name": "User A",
                "text": "How are you?",
                "timestamp_ms": 1700000002000,
                "datetime": "2023-11-14T22:13:22",
                "source": "e2e",
            },
        ],
    }
    filepath = tmp_output_dir / "backup_bomi_all.json"
    filepath.write_text(json.dumps(data, ensure_ascii=False))
    return data


class TestMessengerSync:
    @pytest.mark.asyncio
    async def test_sync_without_neo4j(self, sync_instance: MessengerSync) -> None:
        """Sync should gracefully skip when Neo4j is not configured."""
        stats = await sync_instance.sync()
        assert stats["users"] == 0
        assert stats["messages"] == 0
        assert stats["threads"] == 0

    @pytest.mark.asyncio
    async def test_sync_with_mock_store(
        self,
        sync_instance: MessengerSync,
        mock_graph_store: MagicMock,
        backup_data: dict[str, Any],
    ) -> None:
        """Sync should create nodes and edges with mock store."""
        with patch.object(sync_instance, "_init_store", return_value=mock_graph_store):
            stats = await sync_instance.sync()

        assert stats["threads"] == 1
        assert stats["users"] == 2
        assert stats["messages"] == 3
        assert stats["edges"] > 0
        mock_graph_store.add_node.assert_called()
        mock_graph_store.add_edge.assert_called()
        mock_graph_store.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_incremental_sync(
        self,
        sync_instance: MessengerSync,
        mock_graph_store: MagicMock,
        backup_data: dict[str, Any],
    ) -> None:
        """Incremental sync should filter by timestamp."""
        with patch.object(sync_instance, "_init_store", return_value=mock_graph_store):
            stats = await sync_instance.sync(incremental=True, since_ts=1700000001500)

        # Only 1 message after the threshold (timestamp 1700000002000)
        assert stats["messages"] == 1

    @pytest.mark.asyncio
    async def test_sync_missing_backup(self, mock_settings: Any) -> None:
        """Sync should handle missing backup file gracefully."""
        mock_graph_store = MagicMock()
        mock_graph_store.close = MagicMock()

        syncer = MessengerSync(mock_settings)
        with patch.object(syncer, "_init_store", return_value=mock_graph_store):
            stats = await syncer.sync()

        assert stats["messages"] == 0
        mock_graph_store.close.assert_called_once()

    def test_extract_users(self, sync_instance: MessengerSync) -> None:
        data = {"participants": ["Alice", "Bob"]}
        users = sync_instance._extract_users(data)
        assert len(users) == 2
        assert "Alice" in users
        assert "Bob" in users
        assert users["Alice"]["name"] == "Alice"

    def test_extract_messages(self, sync_instance: MessengerSync) -> None:
        data = {
            "thread_id": "test",
            "messages": [
                {"sender": "A", "text": "msg1", "timestamp_ms": 1000, "datetime": "", "source": "dyi"},
                {"sender": "B", "text": "msg2", "timestamp_ms": 2000, "datetime": "", "source": "dyi"},
            ],
        }
        messages = sync_instance._extract_messages(data)
        assert len(messages) == 2
        assert messages[0]["id"].startswith("fb_msg_")

    def test_extract_messages_duplicate_timestamps(self, sync_instance: MessengerSync) -> None:
        data = {
            "thread_id": "test",
            "messages": [
                {"sender": "A", "text": "msg1", "timestamp_ms": 1000, "datetime": "", "source": "dyi"},
                {"sender": "B", "text": "msg2", "timestamp_ms": 1000, "datetime": "", "source": "dyi"},
            ],
        }
        messages = sync_instance._extract_messages(data)
        assert messages[0]["id"] == "fb_msg_1000"
        assert messages[1]["id"] == "fb_msg_1000_1"

    @pytest.mark.asyncio
    async def test_sync_saves_timestamp(
        self,
        sync_instance: MessengerSync,
        mock_graph_store: MagicMock,
        backup_data: dict[str, Any],
        tmp_output_dir: Path,
    ) -> None:
        """Sync should save last sync timestamp."""
        with patch.object(sync_instance, "_init_store", return_value=mock_graph_store):
            await sync_instance.sync()

        sync_meta = tmp_output_dir / "last_sync_timestamp.json"
        assert sync_meta.exists()
        meta = json.loads(sync_meta.read_text())
        assert "last_sync_ms" in meta
        assert "synced_at" in meta
