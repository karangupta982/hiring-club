"""Storage ports for run state and findings persistence.

These ports define contracts for persisting collection state, checkpoints,
progress, and findings documents. Infrastructure adapters implement these protocols.
"""

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Protocol

from job_aggregator.domain import (
    Checkpoint,
    CollectionRun,
    DuplicateRelationship,
    FindingsDocument,
    RunPath,
    SourceProgress,
)

if TYPE_CHECKING:
    from .policy_snapshot import PolicySnapshot


@dataclass(frozen=True)
class ResumableRun:
    """State required to resume an interrupted collection run."""

    run: CollectionRun
    completed_sources: set[str]
    latest_checkpoints: dict[str, Checkpoint]
    policy_snapshots: dict[str, "PolicySnapshot"]  # type: ignore[misc]


class RunStateStore(Protocol):
    """Port for persisting collection run state, progress, and checkpoints.

    Implementations should provide transactional guarantees for state updates
    and support idempotent checkpoint writes for safe resume behavior.
    """

    def create_run(self, run: CollectionRun) -> None:
        """Create a new collection run.

        Args:
            run: The collection run to persist

        Raises:
            StorageError: If run creation fails
        """
        ...

    def save_source_progress(self, progress: SourceProgress) -> None:
        """Save source collection progress.

        Records source status, metrics, errors, and current state for
        monitoring and resume purposes.

        Args:
            progress: Source progress to persist

        Raises:
            StorageError: If progress save fails
        """
        ...

    def save_checkpoint(self, checkpoint: Checkpoint) -> None:
        """Save a completed checkpoint for resume capability.

        Checkpoints are marked complete only after the page/batch has been
        normalized, deduplicated, and durably recorded. Resume begins after
        the latest completed checkpoint.

        Args:
            checkpoint: The completed checkpoint to persist

        Raises:
            StorageError: If checkpoint save fails
        """
        ...

    def record_duplicate(self, relationship: DuplicateRelationship) -> None:
        """Record a duplicate record relationship.

        Within a source, duplicate identities produce one canonical record
        and a relationship entry for each additional record in that group.

        Args:
            relationship: The duplicate relationship to record

        Raises:
            StorageError: If duplicate recording fails
        """
        ...

    def load_resumable(self, run_id: str) -> ResumableRun | None:
        """Load state required to resume an interrupted run.

        Returns completed source set, latest checkpoints per source,
        and policy snapshots used in the original run.

        Args:
            run_id: The run identifier to resume

        Returns:
            ResumableRun if the run exists and is resumable, None otherwise

        Raises:
            StorageError: If state loading fails
            CheckpointIncompatibleError: If checkpoint schema is incompatible
        """
        ...

    def get_run(self, run_id: str) -> CollectionRun | None:
        """Load a collection run by ID.

        Args:
            run_id: The run identifier

        Returns:
            CollectionRun if found, None otherwise

        Raises:
            StorageError: If run loading fails
        """
        ...

    def update_run_status(self, run_id: str, status: "RunStatus") -> None:
        """Update the overall run status.

        Args:
            run_id: The run identifier
            status: The new run status

        Raises:
            StorageError: If status update fails
        """
        ...


class FindingsStore(Protocol):
    """Port for persisting findings documents.

    Findings are written atomically to ensure partial writes are not visible.
    The store allocates paths under findings/<date>/run-<number>/.
    """

    def allocate_run_path(self, run_date: date) -> RunPath:
        """Allocate a unique path for a new collection run.

        Paths follow the pattern: findings/<date>/run-<number>/

        Args:
            run_date: The date of the collection run

        Returns:
            RunPath with allocated directory and findings file path

        Raises:
            StorageError: If path allocation fails
        """
        ...

    def write_atomic(self, path: RunPath, document: FindingsDocument) -> None:
        """Write findings document atomically.

        Writes to a temporary file, validates JSON structure, flushes,
        and atomically renames to the target path. Partial writes are
        not visible to readers.

        Args:
            path: The allocated run path
            document: The findings document to persist

        Raises:
            StorageError: If atomic write fails
        """
        ...

    def read_findings(self, path: RunPath) -> FindingsDocument | None:
        """Read a findings document.

        Args:
            path: The run path to read

        Returns:
            FindingsDocument if found and valid, None otherwise

        Raises:
            StorageError: If reading fails
        """
        ...
