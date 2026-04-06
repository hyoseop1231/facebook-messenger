"""Unit tests for Neo4jGraphStore and MessengerSync."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from fb_messenger.sync.graph_store import OntologyEdge, OntologyObject
from fb_messenger.sync.neo4j_sync import MessengerSync, Neo4jGraphStore


# ---------------------------------------------------------------------------
# Neo4jGraphStore tests (mock the neo4j driver)
# ---------------------------------------------------------------------------


class TestNeo4jGraphStore:
    @patch("fb_messenger.sync.neo4j_sync.neo4j_driver", create=True)
    def test_add_node(self, mock_neo4j: MagicMock) -> None:
        # Patch the import inside __init__
        mock_driver = MagicMock()
        mock_session = MagicMock()
        mock_driver.session.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_driver.session.return_value.__exit__ = MagicMock(return_value=False)

        with patch.dict("sys.modules", {"neo4j": MagicMock()}):
            with patch("fb_messenger.sync.neo4j_sync.Neo4jGraphStore.__init__", return_value=None):
                store = Neo4jGraphStore.__new__(Neo4jGraphStore)
                store._driver = mock_driver
                store._uri = "bolt://localhost:7687"

        node = OntologyObject(
            id="test:1",
            type="TestNode",
            properties={"name": "test"},
            created_at="2024-01-01",
            updated_at="2024-01-01",
        )
        store.add_node(node)
        mock_session.run.assert_called_once()
        call_args = mock_session.run.call_args
        assert "MERGE" in call_args[0][0]
        assert call_args.kwargs["id"] == "test:1"

    @patch("fb_messenger.sync.neo4j_sync.Neo4jGraphStore.__init__", return_value=None)
    def test_add_edge(self, _: Any) -> None:
        mock_driver = MagicMock()
        mock_session = MagicMock()
        mock_driver.session.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_driver.session.return_value.__exit__ = MagicMock(return_value=False)

        store = Neo4jGraphStore.__new__(Neo4jGraphStore)
        store._driver = mock_driver
        store._uri = "bolt://localhost:7687"

        edge = OntologyEdge(
            source="a:1",
            target="b:2",
            relation="RELATED",
            properties={},
            created_at="2024-01-01",
        )
        store.add_edge(edge)
        mock_session.run.assert_called_once()
        assert "RELATED" in mock_session.run.call_args[0][0]

    @patch("fb_messenger.sync.neo4j_sync.Neo4jGraphStore.__init__", return_value=None)
    def test_close(self, _: Any) -> None:
        mock_driver = MagicMock()
        store = Neo4jGraphStore.__new__(Neo4jGraphStore)
        store._driver = mock_driver
        store._uri = "bolt://test"
        store.close()
        mock_driver.close.assert_called_once()


# ---------------------------------------------------------------------------
# MessengerSync tests
# ---------------------------------------------------------------------------


class TestMessengerSync:
    @pytest.fixture
    def sync(self, mock_settings: MagicMock) -> MessengerSync:
        return MessengerSync(mock_settings)

    def test_init_store_not_configured(self, sync: MessengerSync) -> None:
        store = sync._init_store()
        assert store is None

    def test_load_backup(self, sync: MessengerSync, mock_settings: MagicMock) -> None:
        data = {"thread_id": "test", "participants": ["A", "B"], "messages": []}
        backup_path = mock_settings.output_dir / "backup_bomi_all.json"
        backup_path.write_text(json.dumps(data), encoding="utf-8")
        loaded = sync._load_backup()
        assert loaded["thread_id"] == "test"

    def test_load_backup_not_found(self, sync: MessengerSync) -> None:
        with pytest.raises(FileNotFoundError):
            sync._load_backup()

    def test_extract_users(self, sync: MessengerSync) -> None:
        data = {"participants": ["효섭 (Hyo-Seop Kim)", "마눌 (박보미)"]}
        users = sync._extract_users(data)
        assert len(users) == 2
        me = users["효섭 (Hyo-Seop Kim)"]
        assert me["is_me"] is True
        other = users["마눌 (박보미)"]
        assert other["is_me"] is False

    def test_extract_messages(self, sync: MessengerSync) -> None:
        data = {
            "thread_id": "t1",
            "messages": [
                {"sender": "A", "text": "hi", "timestamp_ms": 1000, "datetime": "", "source": "dyi"},
                {"sender": "B", "text": "hey", "timestamp_ms": 1000, "datetime": "", "source": "dyi"},
                {"sender": "A", "text": "yo", "timestamp_ms": 2000, "datetime": "", "source": "dyi"},
            ],
        }
        msgs = sync._extract_messages(data)
        assert len(msgs) == 3
        # Duplicate timestamps get suffix
        assert msgs[0]["id"] == "fb_msg_1000"
        assert msgs[1]["id"] == "fb_msg_1000_1"
        assert msgs[2]["id"] == "fb_msg_2000"

    @pytest.mark.asyncio
    async def test_sync_not_configured(self, sync: MessengerSync) -> None:
        stats = await sync.sync()
        assert stats == {"users": 0, "threads": 0, "messages": 0, "edges": 0}

    @pytest.mark.asyncio
    async def test_sync_with_store(
        self, sync: MessengerSync, mock_settings: MagicMock, mock_graph_store: MagicMock
    ) -> None:
        # Write backup data
        data = {
            "thread_id": "t1",
            "thread_name": "Test",
            "participants": ["UserA", "UserB"],
            "total_messages": 2,
            "date_range": {"from": "2024-01-01", "to": "2024-12-31"},
            "messages": [
                {"sender": "UserA", "text": "hi", "timestamp_ms": 1000, "datetime": "2024-01-01", "source": "dyi"},
                {"sender": "UserB", "text": "hey", "timestamp_ms": 2000, "datetime": "2024-01-02", "source": "dyi"},
            ],
        }
        backup_path = mock_settings.output_dir / "backup_bomi_all.json"
        backup_path.write_text(json.dumps(data), encoding="utf-8")

        # Patch _init_store to return mock
        sync._init_store = lambda: mock_graph_store  # type: ignore[assignment]

        stats = await sync.sync()
        assert stats["threads"] == 1
        assert stats["users"] == 2
        assert stats["messages"] == 2
        assert stats["edges"] > 0
        mock_graph_store.add_node.assert_called()
        mock_graph_store.add_edge.assert_called()
        mock_graph_store.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_sync_with_media_creates_file_nodes(
        self, sync: MessengerSync, mock_settings: MagicMock, mock_graph_store: MagicMock
    ) -> None:
        data = {
            "thread_id": "t1",
            "thread_name": "Test",
            "participants": ["UserA"],
            "total_messages": 1,
            "date_range": {"from": "2024-01-01", "to": "2024-12-31"},
            "messages": [
                {
                    "sender": "UserA",
                    "text": "",
                    "timestamp_ms": 1000,
                    "datetime": "2024-01-01",
                    "source": "dyi",
                    "photos": [{"uri": "photos/image_001.jpg", "creation_timestamp": 1700000002}],
                    "files": [{"uri": "docs/spec.pdf", "name": "spec.pdf"}],
                }
            ],
        }
        backup_path = mock_settings.output_dir / "backup_bomi_all.json"
        backup_path.write_text(json.dumps(data), encoding="utf-8")
        sync._init_store = lambda: mock_graph_store  # type: ignore[assignment]

        await sync.sync()

        file_nodes = [
            call.args[0]
            for call in mock_graph_store.add_node.call_args_list
            if getattr(call.args[0], "type", "") == "File"
        ]
        assert len(file_nodes) == 2
        assert {node.properties["path"] for node in file_nodes} == {
            "photos/image_001.jpg",
            "docs/spec.pdf",
        }

        attachment_edges = [
            call.args[0]
            for call in mock_graph_store.add_edge.call_args_list
            if getattr(call.args[0], "relation", "") in {"HAS_ATTACHMENT", "ATTACHED_TO"}
        ]
        assert len(attachment_edges) == 4

    @pytest.mark.asyncio
    async def test_sync_incremental(
        self, sync: MessengerSync, mock_settings: MagicMock, mock_graph_store: MagicMock
    ) -> None:
        data = {
            "thread_id": "t1",
            "participants": ["A"],
            "messages": [
                {"sender": "A", "text": "old", "timestamp_ms": 1000, "datetime": "", "source": "dyi"},
                {"sender": "A", "text": "new", "timestamp_ms": 5000, "datetime": "", "source": "dyi"},
            ],
        }
        backup_path = mock_settings.output_dir / "backup_bomi_all.json"
        backup_path.write_text(json.dumps(data), encoding="utf-8")
        sync._init_store = lambda: mock_graph_store  # type: ignore[assignment]

        stats = await sync.sync(incremental=True, since_ts=3000)
        assert stats["messages"] == 1  # Only the new message
