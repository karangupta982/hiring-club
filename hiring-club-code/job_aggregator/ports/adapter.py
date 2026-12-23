"""Source adapter contract and collection context.

This module defines the Protocol that all source adapters must implement.
Adapters receive policy-constrained capabilities and cannot enable themselves,
switch access methods, or construct unrestricted transports.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

from job_aggregator.domain import (
    AdapterDescriptor,
    Checkpoint,
    JobRecord,
    SourceDefinition,
)

from .clock import Clock
from .policy_snapshot import PolicySnapshot
from .transport import PermittedBrowserClient, PolicyAwareHttpClient


@dataclass(frozen=True)
class JobCollected:
    """Event: a job record was collected from the source."""

    record: JobRecord


@dataclass(frozen=True)
class CheckpointCompleted:
    """Event: a pagination checkpoint or batch was successfully completed.

    The orchestrator persists this checkpoint so resume can skip completed work.
    """

    checkpoint: Checkpoint


@dataclass(frozen=True)
class EmptyObserved:
    """Event: the source returned a successful response with zero records.

    The orchestrator applies the source's empty-result validation rule
    to determine if this is a verified empty result or requires investigation.
    """

    message: str


@dataclass(frozen=True)
class SourceWarning:
    """Event: a non-fatal issue occurred during collection.

    Examples: unexpected field format, missing optional data, rate limit approached.
    """

    category: str
    message: str


# Union type for all adapter events
AdapterEvent = JobCollected | CheckpointCompleted | EmptyObserved | SourceWarning


@dataclass(frozen=True)
class CollectionContext:
    """Context provided to an adapter during collection.

    Adapters receive policy-aware transports that enforce operating limits,
    rate limits, retry behavior, and host boundaries. Adapters cannot construct
    unrestricted clients through this contract.
    """

    run_id: str
    source: SourceDefinition
    policy: PolicySnapshot
    checkpoint: Checkpoint | None
    http: PolicyAwareHttpClient
    browser: PermittedBrowserClient | None
    clock: Clock


class SourceAdapter(Protocol):
    """Protocol for source-specific collection adapters.

    All adapters (API, RSS, open-data, ATS, browser, configuration-defined)
    implement this contract. The orchestrator supplies policy-constrained
    capabilities; adapters cannot enable themselves, bypass policy, choose
    alternate access methods, or suppress records based on candidate fit.
    """

    @property
    def descriptor(self) -> AdapterDescriptor:
        """Adapter metadata including source ID, modes, kind, and schema version."""
        ...

    def collect(self, context: CollectionContext) -> Iterator[AdapterEvent]:
        """Collect job records from the source.

        Yields JobCollected events for each record, CheckpointCompleted events
        after each pagination batch, EmptyObserved when a successful response
        contains zero records, and SourceWarning for non-fatal issues.

        The orchestrator catches exceptions at the source-worker boundary and
        converts them to terminal results. One source exception does not cancel
        other workers.

        Args:
            context: Collection context with policy-aware transports and limits

        Yields:
            AdapterEvent instances (JobCollected, CheckpointCompleted, etc.)

        Raises:
            AdapterError: For non-retryable adapter-specific failures
            AutomationBlockedError: When login/CAPTCHA/bot challenge detected
            CollectionError: For general collection failures
        """
        ...
