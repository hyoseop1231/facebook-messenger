"""Pydantic model for a unified Messenger message.

The Message model is the canonical representation used across all
extraction sources (DYI backup, E2E storage, DOM scraping). It
normalizes the varying field names and structures from each source
into a single typed interface.

Migrated from: parse_backup.py, extract_recent.py, update.py, merge_messages.py
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from fb_messenger.models.media import (  # noqa: TC001
    FileItem,
    LinkItem,
    MediaItem,
    ReactionItem,
    ShareItem,
)


class Message(BaseModel):
    """A single Messenger message in unified format.

    All optional media/attachment fields default to None rather than
    empty lists, matching the original scripts' convention of only
    including fields when they have values.

    Attributes:
        text: Message text content (may be empty for media-only messages).
        sender: Canonical sender label ("마눌", "효섭", or "unknown").
        sender_name: Original sender display name before normalization.
        timestamp_ms: Message timestamp in milliseconds since epoch.
        datetime: ISO 8601 formatted timestamp string, or None.
        source: Data source identifier ("dyi", "e2e", "dom_scraping").
        photos: Photo attachments from DYI backup.
        videos: Video attachments from DYI or DOM scraping.
        images: Image elements from DOM scraping.
        audio_files: Audio file attachments from DYI backup.
        audios: Audio elements from DOM scraping.
        gifs: GIF attachments from DYI backup.
        files: File attachments from DYI backup.
        sticker: Single sticker from DYI backup.
        stickers: Sticker elements from DOM scraping.
        share: Shared link from DYI backup.
        reactions: Reaction list from DYI/E2E/DOM sources.
        links: Hyperlinks from DOM scraping.
        call_duration: Voice/video call duration in seconds.
        is_unsent: Whether the message was unsent/deleted.
        msg_type: E2E message type if not "text".
        media: Generic media list from E2E or normalized sources.
        timeText: Time display text from DOM scraping.
        dateHeader: Date header text from DOM scraping.
    """

    text: str = Field(default="", description="Message text content")
    sender: str = Field(default="unknown", description="Canonical sender label")
    sender_name: str = Field(default="", description="Original sender display name")
    timestamp_ms: int = Field(default=0, description="Timestamp in milliseconds since epoch")
    datetime: str | None = Field(default=None, description="ISO 8601 formatted timestamp")
    source: str = Field(default="", description="Data source: dyi, e2e, dom_scraping")

    # DYI backup media
    photos: list[MediaItem] | None = Field(default=None, description="Photo attachments from DYI")
    videos: list[MediaItem] | None = Field(default=None, description="Video attachments")
    images: list[MediaItem] | None = Field(default=None, description="Image elements from DOM")
    audio_files: list[MediaItem] | None = Field(default=None, description="Audio files from DYI")
    audios: list[MediaItem] | None = Field(default=None, description="Audio elements from DOM")
    gifs: list[MediaItem] | None = Field(default=None, description="GIF attachments from DYI")
    files: list[FileItem] | None = Field(default=None, description="File attachments from DYI")

    # Stickers
    sticker: MediaItem | None = Field(default=None, description="Single sticker from DYI")
    stickers: list[MediaItem] | None = Field(default=None, description="Sticker elements from DOM")

    # Shared content
    share: ShareItem | None = Field(default=None, description="Shared link from DYI")

    # Reactions and links
    reactions: list[ReactionItem] | None = Field(default=None, description="Reactions on the message")
    links: list[LinkItem] | None = Field(default=None, description="Hyperlinks from DOM")

    # Metadata
    call_duration: int | None = Field(default=None, description="Call duration in seconds")
    is_unsent: bool = Field(default=False, description="Whether the message was unsent")
    msg_type: str | None = Field(default=None, description="E2E message type if not text")
    media: list[MediaItem] | None = Field(default=None, description="Generic media from E2E/normalized")

    # DOM scraping display fields
    timeText: str | None = Field(default=None, description="Time display text from DOM")  # noqa: N815
    dateHeader: str | None = Field(default=None, description="Date header from DOM")  # noqa: N815
