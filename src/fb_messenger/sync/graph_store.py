"""Graph store protocol and ontology data models.

Defines the Protocol interface for graph database stores and the
Pydantic models for ontology nodes and edges. Any graph backend
(Neo4j, Neptune, etc.) can implement the GraphStore protocol to
support Messenger data synchronization.
"""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, Field


class OntologyObject(BaseModel):
    """A node in the knowledge graph representing a domain entity.

    Used for Messenger entities: threads, users, messages, and media.

    Attributes:
        id: Unique identifier for this node (e.g. "messenger_thread:12345").
        type: Node type label (e.g. "MessengerThread", "MessengerUser",
            "MessengerMessage", "MessengerMedia").
        properties: Key-value properties stored on the node. All values
            are strings to ensure compatibility across graph backends.
        created_at: ISO 8601 timestamp when this node was created.
        updated_at: ISO 8601 timestamp when this node was last updated.
    """

    id: str = Field(description="Unique node identifier")
    type: str = Field(description="Node type label")
    properties: dict[str, str] = Field(
        default_factory=dict,
        description="Key-value properties (string values only)",
    )
    created_at: str = Field(default="", description="ISO 8601 creation timestamp")
    updated_at: str = Field(default="", description="ISO 8601 last update timestamp")


class OntologyEdge(BaseModel):
    """An edge in the knowledge graph representing a relationship.

    Used for Messenger relationships: PARTICIPANT_IN, SENT, IN_THREAD,
    CONTAINS.

    Attributes:
        source: ID of the source node.
        target: ID of the target node.
        relation: Relationship type label (e.g. "SENT", "IN_THREAD").
        properties: Key-value properties on the edge.
        created_at: ISO 8601 timestamp when this edge was created.
    """

    source: str = Field(description="Source node ID")
    target: str = Field(description="Target node ID")
    relation: str = Field(description="Relationship type label")
    properties: dict[str, str] = Field(
        default_factory=dict,
        description="Key-value edge properties",
    )
    created_at: str = Field(default="", description="ISO 8601 creation timestamp")


class GraphStore(Protocol):
    """Protocol for graph database backends.

    Any graph store implementation must provide methods to add nodes
    and edges. Implementations should handle upsert semantics
    (create or update) based on the node/edge ID.

    Example::

        class MyGraphStore:
            def add_node(self, node: OntologyObject) -> None:
                # Store node in graph database
                ...

            def add_edge(self, edge: OntologyEdge) -> None:
                # Store edge in graph database
                ...

            def close(self) -> None:
                # Clean up connections
                ...
    """

    def add_node(self, node: OntologyObject) -> None:
        """Add or update a node in the graph store.

        Args:
            node: The ontology node to upsert.
        """
        ...

    def add_edge(self, edge: OntologyEdge) -> None:
        """Add an edge (relationship) in the graph store.

        Args:
            edge: The ontology edge to create.
        """
        ...

    def close(self) -> None:
        """Close the graph store connection and release resources."""
        ...
