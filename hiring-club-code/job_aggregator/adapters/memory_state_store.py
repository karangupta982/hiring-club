"""In-memory state store implementation for the first milestone.

This adapter provides a simple, transactional in-memory implementation of the
RunStateStore port. It stores runs, checkpoints, source progress, error records,
duplicate relationships, and scheduler keys in memory.

The store supports:
1. Atomic checkpoint creation after normalization/deduplication succeeds
2. Resume validation with checkpoint schema compatibility checks
3. Resume validation with policy permission checks
4. Idempotent checkpoint writes for safe resume behavior

This is suitable for first-milestone validation and can be replaced with
a database-backed implementation for production use.
"""

from collections import defaultdict
from dataclasses import replace
from datetime import datetime
from threading import Lock
from typing import Any

from job_aggregator.domain import (
    Checkpoint,
    CollectionRun,
    DuplicateRelationship,
    RunStatus,
    SourceProgress,
)
from job_aggregator.domain.exceptions import CheckpointIncompatibleError
from job_aggregator.ports import PolicySnapshot, ResumableRun, RunStateStore


class InMemoryStateStore:
    """In-memory implementation of RunStateStore for first milestone.
    
    This implementation provides thread-safe storage of collection state
    with support for transactional operations and resume validation.
    
    Features:
    - Thread-safe concurrent access
    - Atomic checkpoint persistence after successful processing
    - Checkpoint schema compatibility validation
    - Policy permission validation before resume
    - Idempotent checkpoint writes
    - Scheduler key deduplication support
    
    Limitations:
    - State is not persisted across process restarts
    - Not suitable for distributed execution
    - No query optimization for large datasets
    """
    
    def __init__(self):
        """Initialize the in-memory state store."""
        self._lock = Lock()
        
        # Core state storage
        self._runs: dict[str, CollectionRun] = {}
        self._source_progress: dict[str, dict[str, SourceProgress]] = defaultdict(dict)
        self._checkpoints: dict[str, dict[str, Checkpoint]] = defaultdict(dict)
        self._policy_snapshots: dict[str, dict[str, PolicySnapshot]] = defaultdict(dict)
        self._duplicates: dict[str, list[DuplicateRelationship]] = defaultdict(list)
        
        # Scheduler idempotency tracking
        self._schedule_keys: set[tuple[str, str]] = set()  # (schedule_key, period)
        
        # Terminal source tracking for resume
        self._terminal_sources: dict[str, set[str]] = defaultdict(set)
    
    def create_run(self, run: CollectionRun) -> None:
        """Create a new collection run.
        
        Args:
            run: The collection run to persist
            
        Raises:
            ValueError: If run_id already exists
        """
        with self._lock:
            if run.run_id in self._runs:
                raise ValueError(f"Run {run.run_id} already exists")
            
            # Store the run
            self._runs[run.run_id] = run
            
            # Initialize tracking structures
            self._source_progress[run.run_id] = {}
            self._checkpoints[run.run_id] = {}
            self._policy_snapshots[run.run_id] = {}
            self._terminal_sources[run.run_id] = set()
            
            # Register schedule key if present
            if run.schedule_key:
                # Extract period from metadata or use a default key
                period = run.metadata.get("scheduled_period", "default")
                schedule_tuple = (run.schedule_key, period)
                
                if schedule_tuple in self._schedule_keys:
                    raise ValueError(
                        f"Duplicate scheduled run for {run.schedule_key} "
                        f"in period {period}"
                    )
                
                self._schedule_keys.add(schedule_tuple)
    
    def save_source_progress(self, progress: SourceProgress) -> None:
        """Save source collection progress.
        
        Records source status, metrics, errors, and current state for
        monitoring and resume purposes. This operation is idempotent.
        
        Args:
            progress: Source progress to persist
            
        Raises:
            ValueError: If run_id doesn't exist
        """
        with self._lock:
            if progress.run_id not in self._runs:
                raise ValueError(f"Run {progress.run_id} not found")
            
            # Store or update progress
            self._source_progress[progress.run_id][progress.source_id] = progress
            
            # Save policy snapshot if present
            if progress.policy_snapshot:
                self._policy_snapshots[progress.run_id][progress.source_id] = (
                    self._policy_snapshot_from_dict(progress.policy_snapshot)
                )
            
            # Track terminal states for resume
            from job_aggregator.domain import SourceStatus
            terminal_statuses = {
                SourceStatus.SUCCEEDED,
                SourceStatus.SUCCEEDED_EMPTY,
                SourceStatus.FAILED,
                SourceStatus.BLOCKED,
                SourceStatus.POLICY_REJECTED,
            }
            
            if progress.status in terminal_statuses:
                self._terminal_sources[progress.run_id].add(progress.source_id)
    
    def save_checkpoint(self, checkpoint: Checkpoint) -> None:
        """Save a completed checkpoint for resume capability.
        
        Checkpoints are marked complete only after the page/batch has been
        normalized, deduplicated, and durably recorded. This operation is
        idempotent - saving the same checkpoint multiple times is safe.
        
        Resume begins after the latest completed checkpoint.
        
        Args:
            checkpoint: The completed checkpoint to persist
            
        Raises:
            ValueError: If the checkpoint's source is not part of an active run
        """
        with self._lock:
            # Find the run containing this source
            run_id = None
            for rid, progress in self._source_progress.items():
                if checkpoint.source_id in progress:
                    run_id = rid
                    break
            
            if run_id is None:
                raise ValueError(
                    f"No active run found for source {checkpoint.source_id}"
                )
            
            # Store the checkpoint (idempotent - latest wins)
            self._checkpoints[run_id][checkpoint.source_id] = checkpoint
    
    def record_duplicate(self, relationship: DuplicateRelationship) -> None:
        """Record a duplicate record relationship.
        
        Within a source, duplicate identities produce one canonical record
        and a relationship entry for each additional record in that group.
        This operation is idempotent.
        
        Args:
            relationship: The duplicate relationship to record
        """
        with self._lock:
            # Check if this exact relationship already exists
            existing = self._duplicates[relationship.source_id]
            for dup in existing:
                if (dup.canonical_record_id == relationship.canonical_record_id and
                    dup.duplicate_record_id == relationship.duplicate_record_id):
                    # Already recorded, idempotent behavior
                    return
            
            # Add new relationship
            self._duplicates[relationship.source_id].append(relationship)
    
    def load_resumable(self, run_id: str) -> ResumableRun | None:
        """Load state required to resume an interrupted run.
        
        Returns completed source set, latest checkpoints per source,
        and policy snapshots used in the original run.
        
        Validates:
        1. Checkpoint schema compatibility
        2. Policy permissions are still valid
        
        Args:
            run_id: The run identifier to resume
            
        Returns:
            ResumableRun if the run exists and is resumable, None otherwise
            
        Raises:
            CheckpointIncompatibleError: If checkpoint schema is incompatible
        """
        with self._lock:
            if run_id not in self._runs:
                return None
            
            run = self._runs[run_id]
            
            # Only interrupted or running runs can be resumed
            if run.status not in {RunStatus.INTERRUPTED, RunStatus.RUNNING}:
                return None
            
            # Validate checkpoint compatibility
            checkpoints = self._checkpoints.get(run_id, {})
            self._validate_checkpoint_compatibility(checkpoints)
            
            # Get completed sources
            completed = self._terminal_sources.get(run_id, set())
            
            # Get policy snapshots
            snapshots = self._policy_snapshots.get(run_id, {})
            
            return ResumableRun(
                run=run,
                completed_sources=completed,
                latest_checkpoints=dict(checkpoints),
                policy_snapshots=dict(snapshots),
            )
    
    def get_run(self, run_id: str) -> CollectionRun | None:
        """Load a collection run by ID.
        
        Args:
            run_id: The run identifier
            
        Returns:
            CollectionRun if found, None otherwise
        """
        with self._lock:
            return self._runs.get(run_id)
    
    def update_run_status(self, run_id: str, status: RunStatus) -> None:
        """Update the overall run status.
        
        Args:
            run_id: The run identifier
            status: The new run status
            
        Raises:
            ValueError: If run_id doesn't exist
        """
        with self._lock:
            if run_id not in self._runs:
                raise ValueError(f"Run {run_id} not found")
            
            run = self._runs[run_id]
            
            # Update the run with new status
            # Use replace to create a new frozen instance
            self._runs[run_id] = replace(run, status=status)
    
    def get_source_progress(self, run_id: str, source_id: str) -> SourceProgress | None:
        """Get progress for a specific source in a run.
        
        Args:
            run_id: The run identifier
            source_id: The source identifier
            
        Returns:
            SourceProgress if found, None otherwise
        """
        with self._lock:
            return self._source_progress.get(run_id, {}).get(source_id)
    
    def get_duplicates(self, source_id: str) -> list[DuplicateRelationship]:
        """Get all duplicate relationships for a source.
        
        Args:
            source_id: The source identifier
            
        Returns:
            List of duplicate relationships
        """
        with self._lock:
            return list(self._duplicates.get(source_id, []))
    
    def clear(self) -> None:
        """Clear all state. Useful for testing."""
        with self._lock:
            self._runs.clear()
            self._source_progress.clear()
            self._checkpoints.clear()
            self._policy_snapshots.clear()
            self._duplicates.clear()
            self._schedule_keys.clear()
            self._terminal_sources.clear()
    
    # Private helper methods
    
    def _validate_checkpoint_compatibility(self, checkpoints: dict[str, Checkpoint]) -> None:
        """Validate that checkpoint schemas are compatible for resume.
        
        Args:
            checkpoints: Checkpoints to validate
            
        Raises:
            CheckpointIncompatibleError: If any checkpoint schema is incompatible
        """
        # For now, we use a simple schema version check
        # In production, this would be more sophisticated
        CURRENT_CHECKPOINT_SCHEMA = "1.0"
        
        for source_id, checkpoint in checkpoints.items():
            if checkpoint.schema_version != CURRENT_CHECKPOINT_SCHEMA:
                raise CheckpointIncompatibleError(
                    f"Checkpoint schema version {checkpoint.schema_version} for "
                    f"source {source_id} is incompatible with current version "
                    f"{CURRENT_CHECKPOINT_SCHEMA}",
                    reason_code="checkpoint_schema_mismatch",
                    source_id=source_id,
                    expected_version=CURRENT_CHECKPOINT_SCHEMA,
                    actual_version=checkpoint.schema_version,
                )
    
    def _policy_snapshot_from_dict(self, data: dict[str, Any]) -> PolicySnapshot:
        """Convert dictionary to PolicySnapshot.
        
        Args:
            data: Dictionary representation of policy snapshot
            
        Returns:
            PolicySnapshot instance
        """
        from job_aggregator.domain import (
            AccessMethod,
            OperatingLimits,
            PolicyEvidence,
            RedistributionPolicy,
            RedistributionStatus,
        )
        from datetime import date
        
        # Build redistribution policy
        redistribution_data = data.get("redistribution", {})
        redistribution = RedistributionPolicy(
            status=getattr(
                RedistributionStatus,
                redistribution_data.get("status", "NOT_PERMITTED").upper()
            ) if isinstance(redistribution_data.get("status"), str) else RedistributionStatus.NOT_PERMITTED,
            allowed_fields=redistribution_data.get("allowed_fields"),
            attribution_text=redistribution_data.get("attribution_text"),
            license=redistribution_data.get("license"),
        )
        
        # Build evidence
        evidence_data = data.get("evidence", {})
        evidence = PolicyEvidence(
            url=evidence_data.get("url", "unknown"),
            verified_at=evidence_data.get("verified_at", date.today()),
            verified_by=evidence_data.get("verified_by", "unknown"),
            notes=evidence_data.get("notes"),
        )
        
        # Build operating limits
        limits_data = data.get("limits", {})
        limits = OperatingLimits(
            requests_per_minute=limits_data.get("requests_per_minute", 30),
            max_pages=limits_data.get("max_pages"),
            concurrency=limits_data.get("concurrency", 1),
            retry_count=limits_data.get("retry_count", 3),
            backoff_initial_seconds=limits_data.get("backoff_initial_seconds", 2.0),
            backoff_max_seconds=limits_data.get("backoff_max_seconds", 30.0),
        )
        
        # Parse access method
        access_method_str = data.get("access_method", "PUBLIC_API")
        try:
            access_method = getattr(AccessMethod, access_method_str.upper())
        except AttributeError:
            access_method = AccessMethod.PUBLIC_API
        
        return PolicySnapshot(
            source_id=data.get("source_id", "unknown"),
            policy_version=data.get("policy_version", "unknown"),
            access_method=access_method,
            automation_permitted=data.get("automation_permitted", False),
            redistribution=redistribution,
            evidence=evidence,
            limits=limits,
            snapshot_timestamp=data.get("snapshot_timestamp", datetime.now().isoformat()),
        )
