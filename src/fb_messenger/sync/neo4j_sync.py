"""Neo4j graph database synchronization for Messenger ontology.

Implements the GraphStore protocol using the neo4j Python driver and
provides the MessengerSync class for synchronizing extracted Messenger
data into a Neo4j knowledge graph.

Uses Settings for Neo4j credentials with graceful skip when not configured.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fb_messenger.logging_config import get_logger
from fb_messenger.sync.graph_store import GraphStore, OntologyEdge, OntologyObject

if TYPE_CHECKING:
    from pathlib import Path

    from fb_messenger.settings import Settings

logger = get_logger(__name__)

# Batch size for message node creation
_BATCH_SIZE: int = 500


class Neo4jGraphStore:
    """Graph store implementation using the neo4j Python driver.

    Provides node and edge upsert operations using Cypher MERGE queries
    to ensure idempotent writes. Implements the GraphStore protocol.

    Usage::

        store = Neo4jGraphStore(
            uri="bolt://localhost:7687",
            user="neo4j",
            password="password",
        )
        store.add_node(node)
        store.add_edge(edge)
        store.close()
    """

    def __init__(self, uri: str, user: str, password: str) -> None:
        try:
            import neo4j as neo4j_driver
        except ImportError as exc:
            msg = "neo4j package is not installed. Install it with: pip install neo4j"
            raise ImportError(msg) from exc

        self._driver = neo4j_driver.GraphDatabase.driver(uri, auth=(user, password))
        self._uri = uri
        logger.info("neo4j_connected", uri=uri)

    def add_node(self, node: OntologyObject) -> None:
        """Add or update a node in Neo4j using MERGE.

        Creates the node if it does not exist, or updates its properties
        if it already exists. Uses the node type as the label and the
        node ID as the unique identifier.

        Args:
            node: The ontology node to upsert.
        """
        props = dict(node.properties)
        props["created_at"] = node.created_at
        props["updated_at"] = node.updated_at

        query = f"MERGE (n:{node.type} {{id: $id}}) SET n += $props"

        with self._driver.session() as session:
            session.run(query, id=node.id, props=props)

    def add_edge(self, edge: OntologyEdge) -> None:
        """Add a relationship in Neo4j using MERGE.

        Creates a directed relationship between two nodes identified
        by their IDs. Uses MERGE to avoid duplicate edges.

        Args:
            edge: The ontology edge to create.
        """
        props = dict(edge.properties)
        props["created_at"] = edge.created_at

        query = (
            f"MATCH (a {{id: $source}}) MATCH (b {{id: $target}}) MERGE (a)-[r:{edge.relation}]->(b) SET r += $props"
        )

        with self._driver.session() as session:
            session.run(
                query,
                source=edge.source,
                target=edge.target,
                props=props,
            )

    def close(self) -> None:
        """Close the Neo4j driver connection."""
        if self._driver:
            self._driver.close()
            logger.info("neo4j_disconnected", uri=self._uri)


class MessengerSync:
    """Synchronize Messenger data to a Neo4j knowledge graph.

    Creates the following ontology:

    Nodes:
        - MessengerThread: Conversation thread metadata
        - MessengerUser: Participant user profiles
        - MessengerMessage: Individual messages (text, timestamp, source)

    Relationships:
        - PARTICIPANT_IN: User -> Thread
        - SENT: User -> Message
        - IN_THREAD: Message -> Thread

    Supports incremental synchronization by filtering messages based
    on a timestamp threshold.

    Usage::

        sync = MessengerSync(settings)
        stats = await sync.sync(incremental=True, since_ts=1727502081898)
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._output_dir: Path = settings.output_dir
        self._my_name: str = "\ud6a8\uc12d"
        self._thread_name: str = "\ub9c8\ub20c (\ubc15\ubcf4\ubbf8)"
        self._store: GraphStore | None = None

    def _init_store(self) -> GraphStore | None:
        """Initialize the graph store from settings.

        Checks whether Neo4j connection parameters are configured.
        If not configured, logs a warning and returns None to enable
        graceful degradation (REQ-R-008).

        Returns:
            A Neo4jGraphStore instance, or None if not configured.
        """
        neo4j_settings = self._settings.neo4j
        if not neo4j_settings.is_configured:
            logger.warning(
                "neo4j_not_configured",
                message="Neo4j credentials not set. Skipping graph sync.",
            )
            return None

        return Neo4jGraphStore(
            uri=neo4j_settings.uri,  # type: ignore[arg-type]
            user=neo4j_settings.user,  # type: ignore[arg-type]
            password=neo4j_settings.password,  # type: ignore[arg-type]
        )

    def _load_backup(self, filename: str = "backup_bomi_all.json") -> dict[str, Any]:
        """Load the backup data file.

        Args:
            filename: Name of the backup file within the output directory.

        Returns:
            Parsed JSON dict from the backup file.

        Raises:
            FileNotFoundError: If the backup file does not exist.
        """
        filepath = self._output_dir / filename
        if not filepath.exists():
            raise FileNotFoundError(f"Backup file not found: {filepath}")

        with filepath.open("r", encoding="utf-8") as f:
            result: dict[str, Any] = json.load(f)
            return result

    @staticmethod
    def _stable_numeric_id(raw_value: str, digits: int = 8) -> str:
        normalized = raw_value.strip().casefold()
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        numeric = int(digest[:16], 16) % (10**digits)
        return f"{numeric:0{digits}d}"

    @staticmethod
    def _message_canonical_key(message: dict[str, Any], thread_id: str) -> str:
        payload = {
            "thread_id": thread_id,
            "timestamp_ms": int(message.get("timestamp_ms", 0) or 0),
            "sender": str(message.get("sender", "") or ""),
            "sender_name": str(message.get("sender_name", "") or ""),
            "text": str(message.get("text", "") or ""),
            "datetime": str(message.get("datetime", "") or ""),
            "source": str(message.get("source", "messenger") or "messenger"),
        }
        return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    @staticmethod
    def _stable_message_fingerprint(canonical_key: str) -> str:
        return hashlib.sha256(canonical_key.encode("utf-8")).hexdigest()[:16]

    def _extract_users(self, data: dict[str, Any]) -> dict[str, dict[str, Any]]:
        """Extract user profiles from the backup data.

        Parses the participants list and creates user records with
        deterministic IDs based on name hashing.

        Args:
            data: The backup data dict with a "participants" key.

        Returns:
            Dict mapping participant names to user info dicts.
        """
        users: dict[str, dict[str, Any]] = {}

        for participant in data.get("participants", []):
            participant_name = str(participant)
            is_me: bool = self._my_name in participant_name or "Hyo-Seop" in participant_name
            user_id = f"fb_user_{self._stable_numeric_id(participant_name)}"

            users[participant_name] = {
                "id": user_id,
                "name": participant_name,
                "is_me": is_me,
                "source": "facebook_messenger",
            }

        return users

    def _extract_messages(
        self,
        data: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """Extract message records from the backup data.

        Assigns stable IDs using timestamp + fingerprint-derived slotting,
        with a duplicate suffix fallback for exact same-message collisions.

        Args:
            data: The backup data dict with a "messages" key.

        Returns:
            List of message info dicts with computed IDs.
        """
        messages: list[dict[str, Any]] = []
        thread_id: str = data.get("thread_id", "bomi_thread")
        raw_messages: list[dict[str, Any]] = data.get("messages", [])

        canonical_keys: list[str] = []
        fingerprints: list[str] = []
        ts_key_groups: dict[int, set[str]] = defaultdict(set)

        for msg in raw_messages:
            ts = int(msg.get("timestamp_ms", 0) or 0)
            canonical_key = self._message_canonical_key(msg, thread_id)
            fingerprint = self._stable_message_fingerprint(canonical_key)

            canonical_keys.append(canonical_key)
            fingerprints.append(fingerprint)
            ts_key_groups[ts].add(canonical_key)

        ts_key_slot_map: dict[int, dict[str, int]] = {
            ts: {key: slot for slot, key in enumerate(sorted(keys))}
            for ts, keys in ts_key_groups.items()
        }

        fp_occurrence: defaultdict[tuple[int, str], int] = defaultdict(int)

        for idx, msg in enumerate(raw_messages):
            ts = int(msg.get("timestamp_ms", 0) or 0)
            canonical_key = canonical_keys[idx]
            fingerprint = fingerprints[idx]
            slot = ts_key_slot_map.get(ts, {}).get(canonical_key, 0)
            msg_id_base = f"fb_msg_{ts}" if slot == 0 else f"fb_msg_{ts}_{slot}"

            duplicate_seq = fp_occurrence[(ts, fingerprint)]
            fp_occurrence[(ts, fingerprint)] += 1
            msg_id = msg_id_base if duplicate_seq == 0 else f"{msg_id_base}_{duplicate_seq}"

            msg_data: dict[str, Any] = {
                "id": msg_id,
                "fingerprint": fingerprint,
                "sender": msg.get("sender", "Unknown"),
                "sender_name": msg.get("sender_name", ""),
                "text": msg.get("text", ""),
                "timestamp_ms": ts,
                "datetime": msg.get("datetime", ""),
                "source": msg.get("source", "messenger"),
                "thread_id": thread_id,
                "original_idx": idx,
                "photos": msg.get("photos") or [],
                "videos": msg.get("videos") or [],
                "images": msg.get("images") or [],
                "audio_files": msg.get("audio_files") or [],
                "audios": msg.get("audios") or [],
                "gifs": msg.get("gifs") or [],
                "files": msg.get("files") or [],
                "media": msg.get("media") or [],
                "sticker": msg.get("sticker"),
                "stickers": msg.get("stickers") or [],
            }
            messages.append(msg_data)

        return messages

    def _extract_attachment_refs(self, message: dict[str, Any]) -> list[dict[str, str]]:
        refs: list[dict[str, str]] = []
        seen: set[str] = set()

        def _iter_items(kind: str, raw_items: Any) -> None:
            if not raw_items:
                return
            items = raw_items if isinstance(raw_items, list) else [raw_items]
            for item in items:
                if isinstance(item, dict):
                    uri = str(item.get("uri") or item.get("src") or item.get("url") or "").strip()
                    name = str(item.get("name") or Path(uri).name or kind).strip()
                    created_at = str(item.get("creation_timestamp") or "")
                else:
                    uri = str(getattr(item, "uri", "") or getattr(item, "src", "") or getattr(item, "url", "")).strip()
                    name = str(getattr(item, "name", "") or Path(uri).name or kind).strip()
                    created_at = str(getattr(item, "creation_timestamp", "") or "")

                if not uri or uri in seen:
                    continue
                seen.add(uri)
                refs.append(
                    {
                        "uri": uri,
                        "name": name,
                        "kind": kind,
                        "created_at": created_at,
                    }
                )

        _iter_items("photo", message.get("photos"))
        _iter_items("video", message.get("videos"))
        _iter_items("image", message.get("images"))
        _iter_items("audio", message.get("audio_files"))
        _iter_items("audio", message.get("audios"))
        _iter_items("gif", message.get("gifs"))
        _iter_items("file", message.get("files"))
        _iter_items("media", message.get("media"))
        _iter_items("sticker", message.get("sticker"))
        _iter_items("sticker", message.get("stickers"))

        return refs

    def _create_attachment_graph_objects(
        self,
        message: dict[str, Any],
        now: str,
    ) -> tuple[list[OntologyObject], list[OntologyEdge]]:
        nodes: list[OntologyObject] = []
        edges: list[OntologyEdge] = []

        for ref in self._extract_attachment_refs(message):
            resource_uri = ref["uri"]
            node_id = f"messenger_file:{hashlib.md5(resource_uri.encode('utf-8')).hexdigest()}"
            file_node = OntologyObject(
                id=node_id,
                type="File",
                properties={
                    "name": ref["name"],
                    "path": resource_uri,
                    "raw_path": resource_uri,
                    "source": "facebook_messenger",
                    "storage_origin": "messenger_attachment",
                    "media_kind": ref["kind"],
                    "thread_id": message["thread_id"],
                    "message_id": message["id"],
                    "creation_timestamp": ref["created_at"],
                },
                created_at=now,
                updated_at=now,
            )
            nodes.append(file_node)
            edges.append(
                OntologyEdge(
                    source=message["id"],
                    target=node_id,
                    relation="HAS_ATTACHMENT",
                    properties={
                        "source": "facebook_messenger",
                        "kind": ref["kind"],
                    },
                    created_at=now,
                )
            )
            edges.append(
                OntologyEdge(
                    source=node_id,
                    target=message["id"],
                    relation="ATTACHED_TO",
                    properties={
                        "source": "facebook_messenger",
                        "kind": ref["kind"],
                    },
                    created_at=now,
                )
            )

        return nodes, edges

    async def sync(
        self,
        incremental: bool = False,
        since_ts: int | None = None,
    ) -> dict[str, int]:
        """Synchronize Messenger data to the Neo4j graph.

        Creates thread, user, and message nodes with their
        relationships. Supports incremental mode to sync only
        messages after a given timestamp.

        Args:
            incremental: If True, only sync messages after since_ts.
            since_ts: Timestamp threshold in milliseconds for
                incremental mode.

        Returns:
            Statistics dict with counts: users, threads, messages, edges.
        """
        stats: dict[str, int] = {
            "users": 0,
            "threads": 0,
            "messages": 0,
            "edges": 0,
        }

        # Initialize graph store
        self._store = self._init_store()
        if self._store is None:
            logger.info("neo4j_sync_skipped", reason="Not configured")
            return stats

        try:
            # Load data
            logger.info("neo4j_sync_loading_data")
            data: dict[str, Any] = self._load_backup()

            users = self._extract_users(data)
            messages = self._extract_messages(data)

            # Incremental filtering
            if incremental and since_ts:
                messages = [m for m in messages if m["timestamp_ms"] > since_ts]
                logger.info(
                    "neo4j_incremental_filter",
                    since_ts=since_ts,
                    filtered_count=len(messages),
                )

            logger.info(
                "neo4j_sync_data_loaded",
                user_count=len(users),
                message_count=len(messages),
            )

            now = datetime.now(tz=UTC).isoformat()
            thread_id: str = data.get("thread_id", "messenger_bomi")

            # 1. Create thread node
            logger.info("neo4j_creating_thread_node")
            thread_node = OntologyObject(
                id=f"messenger_thread:{thread_id}",
                type="MessengerThread",
                properties={
                    "name": data.get("thread_name", self._thread_name),
                    "participants": ",".join(data.get("participants", [])),
                    "total_messages": str(data.get("total_messages", 0)),
                    "date_from": data.get("date_range", {}).get("from", ""),
                    "date_to": data.get("date_range", {}).get("to", ""),
                    "source": "facebook_messenger",
                },
                created_at=now,
                updated_at=now,
            )
            self._store.add_node(thread_node)
            stats["threads"] += 1

            # 2. Create user nodes + PARTICIPANT_IN edges
            logger.info("neo4j_creating_user_nodes")
            for _name, user in users.items():
                user_node = OntologyObject(
                    id=f"messenger_user:{user['id']}",
                    type="MessengerUser",
                    properties={
                        "name": user["name"],
                        "is_me": str(user["is_me"]),
                        "source": "facebook_messenger",
                    },
                    created_at=now,
                    updated_at=now,
                )
                self._store.add_node(user_node)
                stats["users"] += 1

                # PARTICIPANT_IN relationship
                edge = OntologyEdge(
                    source=f"messenger_user:{user['id']}",
                    target=f"messenger_thread:{thread_id}",
                    relation="PARTICIPANT_IN",
                    properties={},
                    created_at=now,
                )
                self._store.add_edge(edge)
                stats["edges"] += 1

            # 3. Create message nodes + SENT/IN_THREAD edges (batched)
            logger.info("neo4j_creating_message_nodes", total=len(messages))
            for i in range(0, len(messages), _BATCH_SIZE):
                batch = messages[i : i + _BATCH_SIZE]
                batch_num = i // _BATCH_SIZE + 1
                total_batches = (len(messages) - 1) // _BATCH_SIZE + 1 if messages else 0
                logger.debug(
                    "neo4j_message_batch",
                    batch=batch_num,
                    total_batches=total_batches,
                    size=len(batch),
                )

                for msg in batch:
                    # Message node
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
                    self._store.add_node(msg_node)
                    stats["messages"] += 1

                    # SENT relationship (User -> Message)
                    sender_user: dict[str, Any] | None = None
                    for name, user in users.items():
                        if user["name"] == msg["sender"] or name in msg["sender"]:
                            sender_user = user
                            break

                    if sender_user:
                        edge_sent = OntologyEdge(
                            source=f"messenger_user:{sender_user['id']}",
                            target=msg["id"],
                            relation="SENT",
                            properties={},
                            created_at=now,
                        )
                        self._store.add_edge(edge_sent)
                        stats["edges"] += 1

                    # IN_THREAD relationship (Message -> Thread)
                    edge_thread = OntologyEdge(
                        source=msg["id"],
                        target=f"messenger_thread:{thread_id}",
                        relation="IN_THREAD",
                        properties={},
                        created_at=now,
                    )
                    self._store.add_edge(edge_thread)
                    stats["edges"] += 1

                    attachment_nodes, attachment_edges = self._create_attachment_graph_objects(msg, now)
                    for attachment_node in attachment_nodes:
                        self._store.add_node(attachment_node)
                    for attachment_edge in attachment_edges:
                        self._store.add_edge(attachment_edge)
                        stats["edges"] += 1

            # Save last sync timestamp
            last_ts = int(datetime.now(tz=UTC).timestamp() * 1000)
            sync_meta_path = self._output_dir / "last_sync_timestamp.json"
            try:
                self._settings.ensure_directories()
                with sync_meta_path.open("w", encoding="utf-8") as f:
                    json.dump(
                        {
                            "last_sync_ms": last_ts,
                            "synced_at": datetime.now(tz=UTC).isoformat(),
                        },
                        f,
                    )
                logger.info("neo4j_sync_timestamp_saved", last_ts=last_ts)
            except OSError as exc:
                logger.warning("neo4j_sync_timestamp_save_failed", error=str(exc))

            logger.info("neo4j_sync_complete", **stats)
            return stats

        except FileNotFoundError as exc:
            logger.error("neo4j_sync_backup_not_found", error=str(exc))
            return stats
        except Exception as exc:
            logger.error("neo4j_sync_error", error=str(exc), error_type=type(exc).__name__)
            raise
        finally:
            if self._store is not None:
                self._store.close()
