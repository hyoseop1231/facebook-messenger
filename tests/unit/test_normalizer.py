"""Unit tests for message normalization."""

from __future__ import annotations

from datetime import datetime, timedelta

from fb_messenger.models.message import Message
from fb_messenger.processing.normalizer import (
    MessageNormalizer,
    fix_encoding,
    iso_to_timestamp_ms,
    parse_dom_timestamp,
    timestamp_ms_to_iso,
)


class TestFixEncoding:
    def test_latin1_to_utf8_korean(self) -> None:
        # "안녕" encoded as Latin-1 representation of UTF-8 bytes
        latin1 = "\xec\x95\x88\xeb\x85\x95"
        assert fix_encoding(latin1) == "안녕"

    def test_already_utf8(self) -> None:
        assert fix_encoding("hello world") == "hello world"

    def test_korean_passthrough(self) -> None:
        # Already correct Korean - cannot be encoded as Latin-1, returns as-is
        assert fix_encoding("안녕하세요") == "안녕하세요"

    def test_empty_string(self) -> None:
        assert fix_encoding("") == ""

    def test_emoji_encoding(self) -> None:
        # Emoji in Latin-1 encoding
        latin1 = "\xf0\x9f\x98\x80"  # U+1F600 in UTF-8 bytes as Latin-1
        assert fix_encoding(latin1) == "\U0001f600"

    def test_mixed_ascii_latin1(self) -> None:
        latin1 = "Hello \xec\x95\x88\xeb\x85\x95"
        assert fix_encoding(latin1) == "Hello 안녕"


class TestParseTimestamps:
    def test_parse_dom_timestamp_iso(self) -> None:
        msg = {"datetime": "2024-01-15T10:30:00+09:00"}
        ts = parse_dom_timestamp(msg)
        assert ts is not None
        assert isinstance(ts, int)

    def test_parse_dom_timestamp_utc(self) -> None:
        msg = {"datetime": "2024-01-15T01:30:00Z"}
        ts = parse_dom_timestamp(msg)
        assert ts is not None

    def test_parse_dom_timestamp_missing(self) -> None:
        assert parse_dom_timestamp({}) is None
        assert parse_dom_timestamp({"datetime": None}) is None

    def test_parse_dom_timestamp_invalid(self) -> None:
        assert parse_dom_timestamp({"datetime": "not-a-date"}) is None

    def test_parse_dom_timestamp_today_label(self) -> None:
        ts = parse_dom_timestamp({"timestampLabel": "오늘 오후 7:02"})
        assert ts is not None
        parsed = datetime.fromtimestamp(ts / 1000).astimezone()
        assert parsed.hour == 19
        assert parsed.minute == 2

    def test_parse_dom_timestamp_absolute_korean_label(self) -> None:
        ts = parse_dom_timestamp({"timestampLabel": "2024년 9월 28일 오후 2:37"})
        assert ts is not None
        parsed = datetime.fromtimestamp(ts / 1000).astimezone()
        assert parsed.year == 2024
        assert parsed.month == 9
        assert parsed.day == 28
        assert parsed.hour == 14
        assert parsed.minute == 37

    def test_parse_dom_timestamp_relative_minutes(self) -> None:
        ts = parse_dom_timestamp({"timestampLabel": "17분 전"})
        assert ts is not None
        parsed = datetime.fromtimestamp(ts / 1000).astimezone()
        delta = datetime.now().astimezone() - parsed
        assert timedelta(minutes=16) <= delta <= timedelta(minutes=18)

    def test_parse_dom_timestamp_month_day_label(self) -> None:
        ts = parse_dom_timestamp({"timestampLabel": "3월 4일 오후 6:15"})
        assert ts is not None
        parsed = datetime.fromtimestamp(ts / 1000).astimezone()
        assert parsed.month == 3
        assert parsed.day == 4
        assert parsed.hour == 18
        assert parsed.minute == 15

    def test_timestamp_ms_to_iso(self) -> None:
        result = timestamp_ms_to_iso(1700000000000)
        assert result is not None
        assert "2023-11-14" in result

    def test_timestamp_ms_to_iso_zero(self) -> None:
        assert timestamp_ms_to_iso(0) is None

    def test_timestamp_ms_to_iso_negative(self) -> None:
        assert timestamp_ms_to_iso(-1) is None

    def test_iso_to_timestamp_ms(self) -> None:
        result = iso_to_timestamp_ms("2023-11-14T22:13:20+00:00")
        assert result is not None
        assert result == 1700000000000

    def test_iso_to_timestamp_ms_empty(self) -> None:
        assert iso_to_timestamp_ms("") is None

    def test_iso_to_timestamp_ms_invalid(self) -> None:
        assert iso_to_timestamp_ms("not-valid") is None


class TestNormalizeDyi:
    def test_basic_dyi_message(self, normalizer: MessageNormalizer) -> None:
        msg = {
            "sender_name": "\xed\x9a\xa8\xec\x84\xad",
            "timestamp_ms": 1700000000000,
            "content": "hello",
        }
        result = normalizer.normalize_dyi_message(msg)
        assert isinstance(result, Message)
        assert result.sender == "효섭"
        assert result.text == "hello"
        assert result.timestamp_ms == 1700000000000
        assert result.source == "dyi"

    def test_dyi_with_photos(self, normalizer: MessageNormalizer) -> None:
        msg = {
            "sender_name": "test",
            "timestamp_ms": 1700000000000,
            "content": "",
            "photos": [{"uri": "photos/img.jpg", "creation_timestamp": 1700000000}],
        }
        result = normalizer.normalize_dyi_message(msg)
        assert result.photos is not None
        assert len(result.photos) == 1
        assert result.photos[0].uri == "photos/img.jpg"

    def test_dyi_with_sticker(self, normalizer: MessageNormalizer) -> None:
        msg = {
            "sender_name": "test",
            "timestamp_ms": 1700000000000,
            "content": "",
            "sticker": {"uri": "stickers/sticker.png"},
        }
        result = normalizer.normalize_dyi_message(msg)
        assert result.sticker is not None
        assert result.sticker.uri == "stickers/sticker.png"

    def test_dyi_with_share(self, normalizer: MessageNormalizer) -> None:
        msg = {
            "sender_name": "test",
            "timestamp_ms": 1700000000000,
            "content": "",
            "share": {"link": "https://example.com", "share_text": "Check this"},
        }
        result = normalizer.normalize_dyi_message(msg)
        assert result.share is not None
        assert result.share.link == "https://example.com"

    def test_dyi_unsent(self, normalizer: MessageNormalizer) -> None:
        msg = {
            "sender_name": "test",
            "timestamp_ms": 1700000000000,
            "content": "",
            "is_unsent": True,
        }
        result = normalizer.normalize_dyi_message(msg)
        assert result.is_unsent is True

    def test_dyi_call_duration(self, normalizer: MessageNormalizer) -> None:
        msg = {
            "sender_name": "test",
            "timestamp_ms": 1700000000000,
            "content": "",
            "call_duration": 120,
        }
        result = normalizer.normalize_dyi_message(msg)
        assert result.call_duration == 120

    def test_dyi_with_reactions(self, normalizer: MessageNormalizer) -> None:
        msg = {
            "sender_name": "test",
            "timestamp_ms": 1700000000000,
            "content": "msg",
            "reactions": [{"reaction": "\xf0\x9f\x98\x80", "actor": "test"}],
        }
        result = normalizer.normalize_dyi_message(msg)
        assert result.reactions is not None
        assert len(result.reactions) == 1


class TestNormalizeE2e:
    def test_basic_e2e_message(self, normalizer: MessageNormalizer) -> None:
        msg = {
            "senderName": "User A",
            "timestamp": 1700000000000,
            "text": "hello e2e",
            "type": "text",
        }
        result = normalizer.normalize_e2e_message(msg)
        assert isinstance(result, Message)
        assert result.text == "hello e2e"
        assert result.timestamp_ms == 1700000000000
        assert result.source == "e2e"

    def test_e2e_with_media(self, normalizer: MessageNormalizer) -> None:
        msg = {
            "senderName": "User A",
            "timestamp": 1700000000000,
            "text": "",
            "type": "media",
            "media": [{"uri": "media/video.mp4"}],
        }
        result = normalizer.normalize_e2e_message(msg)
        assert result.media is not None
        assert len(result.media) == 1
        assert result.msg_type == "media"

    def test_e2e_unsent(self, normalizer: MessageNormalizer) -> None:
        msg = {
            "senderName": "User A",
            "timestamp": 1700000000000,
            "text": "",
            "isUnsent": True,
        }
        result = normalizer.normalize_e2e_message(msg)
        assert result.is_unsent is True


class TestNormalizeDom:
    def test_basic_dom_message(self, normalizer: MessageNormalizer) -> None:
        msg = {
            "sender": "마눌",
            "text": "dom msg",
            "timestamp_ms": 1700000000000,
            "datetime": "2023-11-14T22:13:20",
        }
        result = normalizer.normalize_dom_message(msg)
        assert isinstance(result, Message)
        assert result.text == "dom msg"
        assert result.source == "dom_scraping"

    def test_dom_with_images(self, normalizer: MessageNormalizer) -> None:
        msg = {
            "sender": "test",
            "text": "",
            "timestamp_ms": 1700000000000,
            "images": [{"src": "https://example.com/img.jpg"}],
        }
        result = normalizer.normalize_dom_message(msg)
        assert result.images is not None

    def test_dom_datetime_only(self, normalizer: MessageNormalizer) -> None:
        msg = {
            "sender": "test",
            "text": "no timestamp_ms",
            "datetime": "2023-11-14T22:13:20",
        }
        result = normalizer.normalize_dom_message(msg)
        assert result.datetime == "2023-11-14T22:13:20"

    def test_dom_custom_source(self, normalizer: MessageNormalizer) -> None:
        msg = {"sender": "test", "text": "msg", "timestamp_ms": 1700000000000}
        result = normalizer.normalize_dom_message(msg, source="custom_source")
        assert result.source == "custom_source"


class TestNormalizeScraped:
    def test_scraped_message(self, normalizer: MessageNormalizer) -> None:
        msg = {
            "sender": "마눌",
            "text": "scraped",
            "datetime": "2024-01-15T10:30:00+09:00",
        }
        result = normalizer.normalize_scraped_message(msg)
        assert isinstance(result, Message)
        assert result.source == "dom_scraping"
        assert result.sender_name == "박보미"

    def test_scraped_with_images(self, normalizer: MessageNormalizer) -> None:
        msg = {
            "sender": "효섭",
            "text": "",
            "datetime": "2024-01-15T10:30:00+09:00",
            "images": [{"src": "https://example.com/img.jpg"}],
            "videos": [{"src": "https://example.com/vid.mp4"}],
        }
        result = normalizer.normalize_scraped_message(msg)
        assert result.media is not None
        assert len(result.media) == 2

    def test_scraped_preserves_links_files_and_stickers(self, normalizer: MessageNormalizer) -> None:
        msg = {
            "sender": "마눌",
            "text": "attachment",
            "datetime": "2024-01-15T10:30:00+09:00",
            "files": [{"url": "https://cdn.example.com/spec.pdf", "name": "spec.pdf"}],
            "links": [{"url": "https://example.com/doc", "text": "doc"}],
            "stickers": [{"src": "https://cdn.example.com/sticker.png", "label": "sticker"}],
        }
        result = normalizer.normalize_scraped_message(msg)
        assert result.files is not None
        assert result.files[0].name == "spec.pdf"
        assert result.links is not None
        assert result.links[0].url == "https://example.com/doc"
        assert result.stickers is not None
        assert result.stickers[0].label == "sticker"
