"""Pydantic model for Messenger conversation thread data.

Represents the complete data for a conversation thread, including
all messages, participants, statistics, and metadata. This is the
top-level data structure output by extraction and merge operations.

Migrated from: parse_backup.py, merge_messages.py, update.py output dicts
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from fb_messenger.models.message import Message  # noqa: TC001


class DateRange(BaseModel):
    """Date range for a conversation thread.

    Attributes:
        from_date: Start date string (ISO 8601 date, e.g. "2016-01-15").
        to_date: End date string (ISO 8601 date, e.g. "2026-02-09").
    """

    from_date: str = Field(default="", description="Start date (ISO 8601)")
    to_date: str = Field(default="", description="End date (ISO 8601)")


class ThreadData(BaseModel):
    """Complete data for a Messenger conversation thread.

    Serves as the canonical output format for all extraction and merge
    operations. Fields are populated based on the data source and
    operation type; not all fields are set for every operation.

    Attributes:
        source: Operation or source identifier
            (e.g. "facebook_backup_merged", "dom_scraping").
        thread_id: Facebook user/thread ID for the conversation.
        thread_name: Display name of the conversation thread.
        participants: List of participant display names.
        date_range: Time span covered by the messages.
        total_messages: Total count of messages in this thread.
        sender_counts: Message count per canonical sender label.
        source_counts: Message count per data source type.
        media_counts: Count of media items by type.
        messages: The complete list of messages in chronological order.
        parsed_at: ISO 8601 timestamp when backup parsing completed.
        merged_at: ISO 8601 timestamp when merge operation completed.
        updated_at: ISO 8601 timestamp when incremental update completed.
        extracted_at: ISO 8601 timestamp when DOM extraction completed.
    """

    source: str = Field(default="", description="Operation or source identifier")
    thread_id: str = Field(default="", description="Facebook thread/user ID")
    thread_name: str = Field(default="", description="Conversation display name")
    participants: list[str] = Field(
        default_factory=list,
        description="Participant display names",
    )
    date_range: DateRange | None = Field(
        default=None,
        description="Time span of messages",
    )
    total_messages: int = Field(default=0, description="Total message count")
    sender_counts: dict[str, int] = Field(
        default_factory=dict,
        description="Messages per sender label",
    )
    source_counts: dict[str, int] = Field(
        default_factory=dict,
        description="Messages per data source",
    )
    media_counts: dict[str, int] = Field(
        default_factory=dict,
        description="Media items per type",
    )
    messages: list[Message] = Field(
        default_factory=list,
        description="All messages in chronological order",
    )

    # Timestamps for when various operations were performed
    parsed_at: str | None = Field(default=None, description="When backup parsing completed")
    merged_at: str | None = Field(default=None, description="When merge completed")
    updated_at: str | None = Field(default=None, description="When incremental update completed")
    extracted_at: str | None = Field(default=None, description="When DOM extraction completed")
