"""Unit tests for Pydantic models."""

from __future__ import annotations

from fb_messenger.models.media import (
    FileItem,
    LinkItem,
    MediaItem,
    ReactionItem,
    ShareItem,
)
from fb_messenger.models.message import Message
from fb_messenger.models.thread import DateRange, ThreadData


class TestMessage:
    def test_default_values(self) -> None:
        msg = Message()
        assert msg.text == ""
        assert msg.sender == "unknown"
        assert msg.timestamp_ms == 0
        assert msg.source == ""
        assert msg.is_unsent is False
        assert msg.photos is None
        assert msg.videos is None

    def test_with_all_fields(self) -> None:
        msg = Message(
            text="hello",
            sender="\ub9c8\ub20c",
            sender_name="\ubc15\ubcf4\ubbf8",
            timestamp_ms=1700000000000,
            datetime="2023-11-14T22:13:20",
            source="dyi",
            photos=[MediaItem(uri="photo.jpg")],
            sticker=MediaItem(uri="sticker.png"),
            share=ShareItem(link="https://example.com"),
            reactions=[ReactionItem(reaction="\ud83d\udc4d", actor="\ud6a8\uc12d")],
            call_duration=60,
            is_unsent=False,
        )
        assert msg.text == "hello"
        assert msg.photos is not None
        assert len(msg.photos) == 1

    def test_model_dump_exclude_none(self) -> None:
        msg = Message(text="test", sender="A", timestamp_ms=1000)
        data = msg.model_dump(exclude_none=True)
        assert "photos" not in data
        assert "videos" not in data
        assert "text" in data


class TestThreadData:
    def test_default_values(self) -> None:
        td = ThreadData()
        assert td.source == ""
        assert td.total_messages == 0
        assert td.messages == []
        assert td.participants == []

    def test_with_messages(self) -> None:
        msgs = [Message(text="msg1"), Message(text="msg2")]
        td = ThreadData(
            source="test",
            total_messages=2,
            messages=msgs,
            date_range=DateRange(from_date="2024-01-01", to_date="2024-12-31"),
        )
        assert td.total_messages == 2
        assert len(td.messages) == 2
        assert td.date_range is not None
        assert td.date_range.from_date == "2024-01-01"


class TestMediaModels:
    def test_media_item(self) -> None:
        item = MediaItem(uri="photo.jpg", width=800, height=600)
        assert item.uri == "photo.jpg"
        assert item.width == 800

    def test_file_item(self) -> None:
        item = FileItem(uri="docs/file.pdf", name="report.pdf")
        assert item.name == "report.pdf"

    def test_share_item(self) -> None:
        item = ShareItem(link="https://example.com", text="Check this out")
        assert item.link == "https://example.com"

    def test_reaction_item(self) -> None:
        item = ReactionItem(reaction="\u2764\ufe0f", actor="Test User")
        assert item.reaction == "\u2764\ufe0f"

    def test_link_item(self) -> None:
        item = LinkItem(url="https://example.com", text="Example")
        assert item.url == "https://example.com"
