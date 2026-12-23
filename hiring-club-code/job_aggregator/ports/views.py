"""Application view models.

Views represent the application's response to queries. These are returned
by the application service and translated into transport-specific formats
(CLI output, REST JSON, etc.) by the transport layer.
"""

from dataclasses import dataclass
from datetime import datetime

from job_aggregator.domain import (
    CollectionMode,
    RunStatus,
    SourceStatus,
    SourceStatusCounts,
)


@dataclass(frozen=True)
class RunAccepted:
    """Response when a collection run is accepted."""

    run_id: str
    mode: CollectionMode
    source_count: int
    status: RunStatus
    status_url: str | None = None


@dataclass(frozen=True)
class SourceStatusView:
    """View of a single source's collection status."""

    source_id: str
    status: SourceStatus
    reason: str | None
    jobs_collected: int
    duplicates_found: int
    duration_ms: int
    retries: int
    errors: list[str]


@dataclass(frozen=True)
class RunStatusView:
    """View of a collection run's current status.

    Used by both CLI and REST status operations. Transports translate
    this view into their specific output format.
    """

    run_id: str
    mode: CollectionMode
    status: RunStatus
    started_at: datetime
    completed_at: datetime | None
    source_status_counts: SourceStatusCounts
    source_statuses: list[SourceStatusView]
    findings_path: str | None = None


@dataclass(frozen=True)
class SourceListItem:
    """View of a source in the sources list."""

    source_id: str
    adapter: str
    modes: tuple[CollectionMode, ...]
    enabled: bool
    policy_status: str  # permitted, disabled, excluded, blocked
    policy_reason: str | None


@dataclass(frozen=True)
class SourceListView:
    """View of available sources with optional filtering."""

    sources: list[SourceListItem]
    total_count: int
    filtered_by_mode: CollectionMode | None
    filtered_by_status: str | None
