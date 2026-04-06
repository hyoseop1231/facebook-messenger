"""Entry point for the fb-messenger CLI.

Invoked via:
    python -m fb_messenger
    fb-messenger  (after pip install)
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import click

from fb_messenger import __version__
from fb_messenger.logging_config import configure_logging, get_logger
from fb_messenger.settings import get_settings


@click.group()
@click.version_option(version=__version__, prog_name="fb-messenger")
@click.pass_context
def main(ctx: click.Context) -> None:
    """Facebook Messenger data extraction and processing toolkit."""
    settings = get_settings()
    configure_logging(
        log_level=settings.logging.level,
        log_format=settings.logging.format,
    )
    ctx.ensure_object(dict)
    ctx.obj["settings"] = settings
    ctx.obj["logger"] = get_logger("fb_messenger.cli")


@main.command()
@click.pass_context
def info(ctx: click.Context) -> None:
    """Display current configuration and environment status."""
    settings: object = ctx.obj["settings"]
    logger = ctx.obj["logger"]
    logger.info("configuration_loaded", version=__version__)
    click.echo(f"fb-messenger v{__version__}")
    click.echo(f"Output directory: {getattr(settings, 'output_dir', 'N/A')}")
    click.echo(f"Chrome debug port: {getattr(getattr(settings, 'chrome', None), 'debug_port', 'N/A')}")
    click.echo(f"Log level: {getattr(getattr(settings, 'logging', None), 'level', 'N/A')}")
    click.echo(f"Neo4j configured: {getattr(getattr(settings, 'neo4j', None), 'is_configured', False)}")


@main.command()
@click.option(
    "--mode",
    type=click.Choice(["full", "incremental", "recent"]),
    default="incremental",
    help="Extraction mode: full, incremental, or recent (default: incremental).",
)
@click.option(
    "--since",
    type=int,
    default=None,
    help="Timestamp in milliseconds for incremental mode. Overrides auto-detection.",
)
@click.pass_context
def extract(ctx: click.Context, mode: str, since: int | None) -> None:
    """Extract messages from Messenger via Chrome CDP."""
    from fb_messenger.extractors.base import ExtractionMode
    from fb_messenger.extractors.cdp_extractor import CDPExtractor
    from fb_messenger.settings import Settings

    settings: Settings = ctx.obj["settings"]
    logger = ctx.obj["logger"]

    extraction_mode = ExtractionMode(mode)
    logger.info("cli_extract_start", mode=mode, since=since)

    async def _run() -> None:
        extractor = CDPExtractor(settings)
        result = await extractor.extract(
            mode=extraction_mode,
            since_timestamp_ms=since,
        )
        logger.info(
            "cli_extract_complete",
            source=result.source,
            message_count=result.message_count,
        )

        # Save the extraction result to a JSON file
        settings.ensure_directories()
        output_path = settings.output_dir / f"extract_{mode}_latest.json"
        data: dict[str, Any] = result.data.model_dump(exclude_none=True)
        with output_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info("cli_extract_saved", path=str(output_path))

    asyncio.run(_run())


@main.command()
@click.option(
    "--zip-path",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="Path to a specific backup ZIP file. If omitted, parses all ZIPs in the backup directory.",
)
@click.pass_context
def parse(ctx: click.Context, zip_path: Path | None) -> None:
    """Parse Facebook DYI backup ZIP files."""
    from fb_messenger.extractors.backup_parser import BackupParser
    from fb_messenger.settings import Settings

    settings: Settings = ctx.obj["settings"]
    logger = ctx.obj["logger"]

    logger.info("cli_parse_start", zip_path=str(zip_path) if zip_path else "all")

    parser = BackupParser(settings)
    result = parser.parse_zip(zip_path) if zip_path else parser.parse()

    logger.info(
        "cli_parse_complete",
        source=result.source,
        message_count=result.message_count,
    )

    # Save the parse result
    settings.ensure_directories()
    if zip_path:
        safe_stem = zip_path.stem.replace(" ", "_")
        output_path = settings.output_dir / f"parse_{safe_stem}.json"
    else:
        output_path = settings.output_dir / "backup_bomi_all.json"
    data: dict[str, Any] = result.data.model_dump(exclude_none=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    logger.info("cli_parse_saved", path=str(output_path))


@main.command()
@click.option(
    "--backup-path",
    type=click.Path(path_type=Path),
    default=None,
    help="Path to the backup JSON file. Defaults to output_dir/backup_bomi_all.json.",
)
@click.option(
    "--recent-path",
    type=click.Path(path_type=Path),
    default=None,
    help="Path to the recent scraping JSON file. Defaults to output_dir/recent_bomi_latest.json.",
)
@click.pass_context
def merge(ctx: click.Context, backup_path: Path | None, recent_path: Path | None) -> None:
    """Merge backup and scraped data into a unified dataset."""
    from fb_messenger.processing.merger import MessageMerger
    from fb_messenger.settings import Settings

    settings: Settings = ctx.obj["settings"]
    logger = ctx.obj["logger"]

    logger.info("cli_merge_start")

    merger = MessageMerger(settings)
    thread_data = merger.merge(
        backup_path=backup_path,
        recent_path=recent_path,
    )

    # Save the merged result
    settings.ensure_directories()
    data: dict[str, Any] = thread_data.model_dump(exclude_none=True)
    with settings.master_file.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    logger.info(
        "cli_merge_complete",
        total_messages=thread_data.total_messages,
        path=str(settings.master_file),
    )


@main.command()
@click.option(
    "--incremental",
    is_flag=True,
    default=False,
    help="Only sync messages newer than the last sync timestamp.",
)
@click.option(
    "--since",
    type=int,
    default=None,
    help="Timestamp in milliseconds. Only sync messages after this time.",
)
@click.pass_context
def sync(ctx: click.Context, incremental: bool, since: int | None) -> None:
    """Sync messages to Neo4j graph database."""
    from fb_messenger.settings import Settings
    from fb_messenger.sync.neo4j_sync import MessengerSync

    settings: Settings = ctx.obj["settings"]
    logger = ctx.obj["logger"]

    logger.info("cli_sync_start", incremental=incremental, since=since)

    # Auto-detect since_ts from last sync file if incremental and no explicit since
    if incremental and since is None:
        sync_meta_path = settings.output_dir / "last_sync_timestamp.json"
        if sync_meta_path.exists():
            try:
                with sync_meta_path.open("r", encoding="utf-8") as f:
                    meta = json.load(f)
                since = meta.get("last_sync_ms")
                logger.info("cli_sync_auto_since", since=since)
            except (json.JSONDecodeError, OSError) as exc:
                logger.warning("cli_sync_meta_read_failed", error=str(exc))

    async def _run() -> dict[str, int]:
        syncer = MessengerSync(settings)
        return await syncer.sync(incremental=incremental, since_ts=since)

    stats = asyncio.run(_run())
    logger.info("cli_sync_complete", **stats)


@main.command()
@click.option(
    "--mode",
    type=click.Choice(["full", "incremental", "recent"]),
    default="incremental",
    help="Extraction mode for the CDP scraping step.",
)
@click.option(
    "--skip-sync",
    is_flag=True,
    default=False,
    help="Skip the Neo4j sync step at the end.",
)
@click.pass_context
def update(ctx: click.Context, mode: str, skip_sync: bool) -> None:
    """Full update pipeline: extract -> merge -> sync."""
    from fb_messenger.extractors.base import ExtractionMode
    from fb_messenger.extractors.cdp_extractor import CDPExtractor
    from fb_messenger.processing.merger import MessageMerger
    from fb_messenger.settings import Settings
    from fb_messenger.sync.neo4j_sync import MessengerSync

    settings: Settings = ctx.obj["settings"]
    logger = ctx.obj["logger"]

    extraction_mode = ExtractionMode(mode)
    logger.info("cli_update_start", mode=mode, skip_sync=skip_sync)

    async def _run() -> None:
        # Step 1: Extract
        logger.info("cli_update_step", step="extract")
        extractor = CDPExtractor(settings)
        extract_result = await extractor.extract(mode=extraction_mode)
        logger.info(
            "cli_update_extract_done",
            message_count=extract_result.message_count,
        )

        # Save extraction result for merge
        settings.ensure_directories()
        extract_path = settings.output_dir / f"extract_{mode}_latest.json"
        extract_data: dict[str, Any] = extract_result.data.model_dump(exclude_none=True)
        with extract_path.open("w", encoding="utf-8") as f:
            json.dump(extract_data, f, ensure_ascii=False, indent=2)

        # Step 2: Merge
        logger.info("cli_update_step", step="merge")
        merger = MessageMerger(settings)

        # If master file exists, do incremental merge
        master_data, _last_ts = merger.load_master()
        if master_data is not None:
            new_messages = extract_data.get("messages", [])
            updated = merger.incremental_merge(master_data, new_messages)
            merger.save_master(updated)
            total_messages = updated.get("total_messages", len(updated.get("messages", [])))
        else:
            # First time: merge backup + extraction
            thread_data = merger.merge(recent_path=extract_path)
            merged_data: dict[str, Any] = thread_data.model_dump(exclude_none=True)
            merger.save_master(merged_data)
            total_messages = thread_data.total_messages

        logger.info("cli_update_merge_done", total_messages=total_messages)

        # Step 3: Sync (optional)
        if not skip_sync:
            logger.info("cli_update_step", step="sync")
            syncer = MessengerSync(settings)

            since_ts: int | None = None
            sync_meta_path = settings.output_dir / "last_sync_timestamp.json"
            if sync_meta_path.exists():
                try:
                    with sync_meta_path.open("r", encoding="utf-8") as f:
                        meta = json.load(f)
                    since_ts = meta.get("last_sync_ms")
                except (json.JSONDecodeError, OSError):
                    pass

            stats = await syncer.sync(incremental=True, since_ts=since_ts)
            logger.info("cli_update_sync_done", **stats)
        else:
            logger.info("cli_update_sync_skipped")

    asyncio.run(_run())
    logger.info("cli_update_complete")


@main.command()
@click.pass_context
def status(ctx: click.Context) -> None:
    """Show project status (message counts, last sync, etc.)."""
    from fb_messenger.settings import Settings

    settings: Settings = ctx.obj["settings"]

    click.echo(f"fb-messenger v{__version__}")
    click.echo(f"Output directory: {settings.output_dir}")
    click.echo("")

    # Master file status
    master_file = settings.master_file
    if master_file.exists():
        try:
            with master_file.open("r", encoding="utf-8") as f:
                data: dict[str, Any] = json.load(f)
            total = data.get("total_messages", len(data.get("messages", [])))
            click.echo(f"Master file: {master_file}")
            click.echo(f"  Total messages: {total:,}")
            date_range = data.get("date_range", {})
            if date_range:
                click.echo(
                    f"  Date range: {date_range.get('from', date_range.get('from_date', 'N/A'))} ~ {date_range.get('to', date_range.get('to_date', 'N/A'))}"
                )
            sender_counts = data.get("sender_counts", {})
            if sender_counts:
                click.echo("  Sender counts:")
                for sender, count in sender_counts.items():
                    click.echo(f"    {sender}: {count:,}")
            source_counts = data.get("source_counts", data.get("sources", {}))
            if source_counts:
                click.echo("  Source counts:")
                for source, count in source_counts.items():
                    if isinstance(count, int):
                        click.echo(f"    {source}: {count:,}")
                    else:
                        click.echo(f"    {source}: {count}")
            size_mb = master_file.stat().st_size / (1024 * 1024)
            click.echo(f"  File size: {size_mb:.1f} MB")
        except (json.JSONDecodeError, OSError) as exc:
            click.echo(f"Master file: {master_file} (error reading: {exc})")
    else:
        click.echo(f"Master file: {master_file} (not found)")

    click.echo("")

    # Last sync status
    sync_meta_path = settings.output_dir / "last_sync_timestamp.json"
    if sync_meta_path.exists():
        try:
            with sync_meta_path.open("r", encoding="utf-8") as f:
                meta: dict[str, Any] = json.load(f)
            click.echo(f"Last Neo4j sync: {meta.get('synced_at', 'N/A')}")
        except (json.JSONDecodeError, OSError):
            click.echo("Last Neo4j sync: (error reading metadata)")
    else:
        click.echo("Last Neo4j sync: never")

    click.echo("")

    # Neo4j configuration
    click.echo(f"Neo4j configured: {settings.neo4j.is_configured}")
    click.echo(f"Chrome debug port: {settings.chrome.debug_port}")
    click.echo(f"Backup directory: {settings.backup.dir}")

    # List output files
    click.echo("")
    click.echo("Output files:")
    if settings.output_dir.exists():
        output_files = sorted(settings.output_dir.iterdir())
        if output_files:
            for fp in output_files:
                if fp.is_file():
                    size_kb = fp.stat().st_size / 1024
                    click.echo(f"  {fp.name} ({size_kb:.1f} KB)")
        else:
            click.echo("  (none)")
    else:
        click.echo(f"  Output directory does not exist: {settings.output_dir}")


if __name__ == "__main__":
    main()
