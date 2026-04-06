"""Application settings with Pydantic BaseSettings.

Centralizes all configuration values previously hardcoded across the codebase.
Supports environment variable overrides and .env file loading.

Migrated from:
    - config.py: Chrome debug, user IDs, GraphQL endpoints, output paths
    - parse_backup.py: Backup directory, thread identifiers, ZIP names
    - extract_recent.py: Backup last timestamp
    - update.py: Master file path
    - messenger_ontology_sync.py: Neo4j connection (optional)
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ChromeSettings(BaseSettings):
    """Chrome DevTools Protocol connection settings."""

    model_config = SettingsConfigDict(
        env_prefix="CHROME_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    debug_port: int = Field(
        default=18800,
        description="Chrome remote debugging port",
    )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def debug_url(self) -> str:
        """HTTP endpoint for Chrome DevTools JSON API."""
        return f"http://localhost:{self.debug_port}"


class MessengerSettings(BaseSettings):
    """Messenger-specific identifiers and GraphQL configuration."""

    model_config = SettingsConfigDict(
        env_prefix="MESSENGER_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    user_id: str = Field(
        default="1837396014",
        description="Facebook user ID for the primary account holder",
    )
    bomi_user_id: str = Field(
        default="100001639370838",
        description="Facebook user ID for the conversation partner",
    )
    thread_url: str | None = Field(
        default=None,
        description="Preferred Messenger thread URL. Use the live e2ee thread URL when available.",
    )
    ls_graphql_doc_id: str = Field(
        default="8996647210435532",
        description="Lightspeed GraphQL document ID for message queries",
    )
    graphql_endpoint: str = Field(
        default="https://www.messenger.com/api/graphql/",
        description="Messenger GraphQL API endpoint URL",
    )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def preferred_thread_url(self) -> str:
        """Preferred thread URL for live DOM scraping."""
        return self.thread_url or f"https://www.messenger.com/t/{self.bomi_user_id}"


class BackupSettings(BaseSettings):
    """Backup parsing configuration for DYI and E2E data sources."""

    model_config = SettingsConfigDict(
        env_prefix="BACKUP_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    dir: Path = Field(
        default=Path("./messenger_backup"),
        description="Root directory containing Facebook backup ZIP files",
    )
    bomi_thread: str = Field(
        default="e2ee_cutover/bagbominim_10205198166633889",
        description="Thread path identifier within DYI backup ZIPs",
    )
    e2e_zip_name: str = Field(
        default="messages.zip",
        description="Filename of the E2E encrypted backup ZIP",
    )
    last_timestamp_ms: int = Field(
        default=1727502081898,
        description="Timestamp (ms) of the last message in the backup data (2024-09-28 14:41:21)",
    )


class Neo4jSettings(BaseSettings):
    """Neo4j graph database connection settings (optional)."""

    model_config = SettingsConfigDict(
        env_prefix="NEO4J_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    uri: str | None = Field(
        default=None,
        description="Neo4j connection URI (e.g., bolt://localhost:7687)",
    )
    user: str | None = Field(
        default=None,
        description="Neo4j authentication username",
    )
    password: str | None = Field(
        default=None,
        description="Neo4j authentication password",
    )

    @property
    def is_configured(self) -> bool:
        """Check whether all required Neo4j connection parameters are set."""
        return all([self.uri, self.user, self.password])


class LoggingSettings(BaseSettings):
    """Structured logging configuration."""

    model_config = SettingsConfigDict(
        env_prefix="LOG_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    level: str = Field(
        default="INFO",
        description="Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)",
    )
    format: Literal["console", "json"] = Field(
        default="console",
        description="Log output format: 'console' for development, 'json' for production",
    )


class Settings(BaseSettings):
    """Root application settings aggregating all configuration groups.

    Loads values from environment variables and an optional .env file.
    Environment variables take precedence over .env file values.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        case_sensitive=False,
        extra="ignore",
    )

    # Sub-settings groups
    chrome: ChromeSettings = Field(default_factory=ChromeSettings)
    messenger: MessengerSettings = Field(default_factory=MessengerSettings)
    backup: BackupSettings = Field(default_factory=BackupSettings)
    neo4j: Neo4jSettings = Field(default_factory=Neo4jSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)

    # Path settings
    output_dir: Path = Field(
        default=Path("./output"),
        description="Root directory for all output data files",
    )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def media_dir(self) -> Path:
        """Directory for downloaded media files within the output directory."""
        return self.output_dir / "media"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def master_file(self) -> Path:
        """Path to the master merged message data file."""
        return self.output_dir / "backup_bomi_all.json"

    def ensure_directories(self) -> None:
        """Create output and media directories if they do not exist."""
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.media_dir.mkdir(parents=True, exist_ok=True)


def get_settings() -> Settings:
    """Create and return a Settings instance.

    Each call creates a fresh instance, reading current environment
    variables and .env file. For caching, store the result at the
    call site.

    Returns:
        Fully resolved Settings object with all configuration values.
    """
    return Settings()
