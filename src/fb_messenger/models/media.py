"""Pydantic models for media attachments in Messenger messages.

Defines typed models for photos, videos, audio, GIFs, files, stickers,
shares, reactions, and links extracted from various data sources.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class MediaItem(BaseModel):
    """A media attachment (photo, video, audio, GIF, or sticker).

    Used across DYI backup, E2E storage, and DOM scraping sources.
    Not all fields are populated by every source; defaults ensure
    safe access regardless of origin.

    Attributes:
        uri: Resource URI within a backup ZIP or CDN URL.
        src: Direct source URL from DOM scraping (e.g. scontent CDN).
        width: Image or video width in pixels, if available.
        height: Image or video height in pixels, if available.
        creation_timestamp: Unix timestamp (seconds) from DYI metadata.
        label: Accessible label (e.g. sticker description, alt text).
        poster: Video poster image URL from DOM scraping.
    """

    uri: str = Field(default="", description="Resource URI from backup or CDN")
    src: str = Field(default="", description="Direct source URL from DOM scraping")
    width: int | None = Field(default=None, description="Width in pixels")
    height: int | None = Field(default=None, description="Height in pixels")
    creation_timestamp: int | None = Field(
        default=None,
        description="Unix timestamp in seconds from DYI metadata",
    )
    label: str = Field(default="", description="Accessible label or alt text")
    poster: str = Field(default="", description="Video poster image URL")


class FileItem(BaseModel):
    """A file attachment from DYI backup data.

    Attributes:
        uri: File resource URI within the backup ZIP.
        name: Original filename (encoding-corrected).
    """

    uri: str = Field(default="", description="File resource URI")
    name: str = Field(default="", description="Original filename")


class ShareItem(BaseModel):
    """A shared link from DYI backup data.

    Attributes:
        link: The shared URL.
        text: Share text or description (encoding-corrected).
    """

    link: str = Field(default="", description="Shared URL")
    text: str = Field(default="", description="Share text or description")


class ReactionItem(BaseModel):
    """A reaction on a message.

    Attributes:
        reaction: The reaction emoji or text.
        actor: The name of the person who reacted (encoding-corrected).
    """

    reaction: str = Field(default="", description="Reaction emoji or text")
    actor: str = Field(default="", description="Person who reacted")


class LinkItem(BaseModel):
    """A hyperlink extracted from a DOM-scraped message.

    Attributes:
        url: The link URL.
        text: The visible link text (truncated to 200 chars in extraction).
    """

    url: str = Field(default="", description="Link URL")
    text: str = Field(default="", description="Visible link text")
