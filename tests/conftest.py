"""Shared pytest fixtures for the fb-messenger test suite."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import pytest

from fb_messenger.processing.normalizer import MessageNormalizer
from fb_messenger.processing.sender import SenderDetector
from fb_messenger.sync.graph_store import GraphStore

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def sender_detector() -> SenderDetector:
    return SenderDetector()


@pytest.fixture
def normalizer() -> MessageNormalizer:
    return MessageNormalizer()


@pytest.fixture
def sample_dyi_messages() -> list[dict[str, Any]]:
    """Anonymized DYI backup format messages."""
    return [
        {
            "sender_name": "\xed\x9a\xa8\xec\x84\xad",  # "효섭" in Latin-1 encoded
            "timestamp_ms": 1700000000000,
            "content": "\xec\x95\x88\xeb\x85\x95",  # "안녕" in Latin-1 encoded
            "source": "dyi",
        },
        {
            "sender_name": "\xeb\xb0\x95\xeb\xb3\xb4\xeb\xaf\xb8",  # "박보미" in Latin-1 encoded
            "timestamp_ms": 1700000001000,
            "content": "hello!",
            "source": "dyi",
        },
        {
            "sender_name": "\xed\x9a\xa8\xec\x84\xad",
            "timestamp_ms": 1700000002000,
            "content": "",
            "photos": [{"uri": "photos/image_001.jpg", "creation_timestamp": 1700000002}],
            "source": "dyi",
        },
    ]


@pytest.fixture
def sample_e2e_messages() -> list[dict[str, Any]]:
    """Anonymized E2E format messages."""
    return [
        {
            "senderName": "User A",
            "timestamp": 1700000003000,
            "text": "E2E message 1",
            "type": "text",
            "source": "e2e",
        },
        {
            "senderName": "User B",
            "timestamp": 1700000004000,
            "text": "",
            "type": "media",
            "media": [{"uri": "media/video_001.mp4"}],
            "source": "e2e",
        },
        {
            "senderName": "User A",
            "timestamp": 1700000005000,
            "text": "E2E message 3",
            "isUnsent": True,
            "source": "e2e",
        },
    ]


@pytest.fixture
def sample_dom_messages() -> list[dict[str, Any]]:
    """Anonymized DOM scraping format messages."""
    return [
        {
            "sender": "\ub9c8\ub20c",  # "마눌"
            "text": "DOM scraped msg 1",
            "datetime": "2024-01-15T10:30:00+09:00",
            "timestamp_ms": 1705282200000,
            "source": "dom_scraping",
        },
        {
            "sender": "\ud6a8\uc12d",  # "효섭"
            "text": "DOM scraped msg 2",
            "datetime": "2024-01-15T10:31:00+09:00",
            "timestamp_ms": 1705282260000,
            "images": [{"src": "https://scontent.xx.fbcdn.net/v/t1.0/img.jpg"}],
            "source": "dom_scraping",
        },
    ]


@pytest.fixture
def sample_merged_data() -> dict[str, Any]:
    """Sample merged thread data dict."""
    return {
        "source": "facebook_backup_merged",
        "thread_id": "100001639370838",
        "thread_name": "Test Thread",
        "participants": ["User A", "User B"],
        "date_range": {"from": "2024-01-01", "to": "2024-12-31"},
        "total_messages": 3,
        "sender_counts": {"User A": 2, "User B": 1},
        "source_counts": {"dyi": 2, "dom_scraping": 1},
        "messages": [
            {
                "text": "msg 1",
                "sender": "User A",
                "timestamp_ms": 1700000000000,
                "datetime": "2023-11-14T00:00:00",
                "source": "dyi",
            },
            {
                "text": "msg 2",
                "sender": "User B",
                "timestamp_ms": 1700000001000,
                "datetime": "2023-11-14T00:00:01",
                "source": "dyi",
            },
            {
                "text": "msg 3",
                "sender": "User A",
                "timestamp_ms": 1705282200000,
                "datetime": "2024-01-15T10:30:00",
                "source": "dom_scraping",
            },
        ],
    }


@pytest.fixture
def tmp_output_dir(tmp_path: Path) -> Path:
    """Create a temporary output directory."""
    out = tmp_path / "output"
    out.mkdir()
    (out / "media").mkdir()
    return out


@pytest.fixture
def mock_settings(tmp_output_dir: Path, tmp_path: Path) -> Any:
    """Create a mock Settings object with temp directories."""
    settings = MagicMock()
    settings.output_dir = tmp_output_dir
    settings.master_file = tmp_output_dir / "backup_bomi_all.json"
    settings.media_dir = tmp_output_dir / "media"
    settings.backup = MagicMock()
    settings.backup.dir = tmp_path / "backup"
    settings.backup.dir.mkdir(exist_ok=True)
    settings.backup.bomi_thread = "e2ee_cutover/test_thread"
    settings.backup.e2e_zip_name = "messages.zip"
    settings.backup.last_timestamp_ms = 1700000000000
    settings.messenger = MagicMock()
    settings.messenger.bomi_user_id = "100001639370838"
    settings.chrome = MagicMock()
    settings.chrome.debug_port = 18792
    settings.neo4j = MagicMock()
    settings.neo4j.is_configured = False
    settings.neo4j.uri = None
    settings.neo4j.user = None
    settings.neo4j.password = None
    settings.logging = MagicMock()
    settings.logging.level = "INFO"
    settings.logging.format = "console"
    settings.ensure_directories = MagicMock()
    return settings


@pytest.fixture
def mock_graph_store() -> MagicMock:
    """Create a mock GraphStore implementation."""
    store = MagicMock(spec=GraphStore)
    store.add_node = MagicMock()
    store.add_edge = MagicMock()
    store.close = MagicMock()
    return store
