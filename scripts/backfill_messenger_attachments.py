#!/usr/bin/env python3
"""Backfill Messenger attachment File nodes and HAS_ATTACHMENT edges."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from fb_messenger.settings import get_settings
from fb_messenger.sync.neo4j_sync import MessengerSync
from fb_messenger.sync.graph_store import OntologyObject


def main() -> int:
    settings = get_settings()
    syncer = MessengerSync(settings)
    store = syncer._init_store()
    if store is None:
        print(json.dumps({"error": "neo4j_not_configured"}, ensure_ascii=False))
        return 2

    stats = {
        "messages_seen": 0,
        "messages_with_attachments": 0,
        "message_nodes_upserted": 0,
        "attachment_nodes_upserted": 0,
        "attachment_edges_upserted": 0,
    }
    now = datetime.now(tz=UTC).isoformat()

    try:
        data = syncer._load_backup()
        messages = syncer._extract_messages(data)
        for msg in messages:
            refs = syncer._extract_attachment_refs(msg)
            stats["messages_seen"] += 1
            if not refs:
                continue

            stats["messages_with_attachments"] += 1
            msg_node = OntologyObject(
                id=msg["id"],
                type="MessengerMessage",
                properties={
                    "text": msg["text"][:500] if msg["text"] else "",
                    "timestamp_ms": str(msg["timestamp_ms"]),
                    "datetime": msg["datetime"],
                    "source": msg["source"],
                    "thread_id": msg["thread_id"],
                },
                created_at=now,
                updated_at=now,
            )
            store.add_node(msg_node)
            stats["message_nodes_upserted"] += 1

            attachment_nodes, attachment_edges = syncer._create_attachment_graph_objects(msg, now)
            for node in attachment_nodes:
                store.add_node(node)
                stats["attachment_nodes_upserted"] += 1
            for edge in attachment_edges:
                store.add_edge(edge)
                stats["attachment_edges_upserted"] += 1

        output = settings.output_dir / f"messenger_attachment_backfill_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        output.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"ok": True, "stats": stats, "summary_path": str(output)}, ensure_ascii=False, indent=2))
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
