"""Deduplication state management for within-source job records.

This module implements identity-based deduplication that:
- Uses stable identities from DeduplicationIdentifier
- Tracks canonical records per identity
- Persists duplicate relationships to state store
- Ensures idempotent writes (same input → same canonical choice)

Cross-source records are never collapsed - deduplication is strictly within-source.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from job_aggregator.domain import DuplicateRelationship, JobRecord


class Clock(Protocol):
    """Clock port for timestamp generation."""
    
    def now(self) -> datetime:
        """Get current timestamp."""
        ...


class RunStateStore(Protocol):
    """Storage port for persisting duplicate relationships."""
    
    def record_duplicate(self, relationship: DuplicateRelationship) -> None:
        """Record a duplicate record relationship."""
        ...


class DeduplicationIdentifier(Protocol):
    """Port for computing stable record identities."""
    
    def compute_identity(self, source_id: str, job_record: JobRecord) -> str:
        """Compute stable identity for a job record within its source."""
        ...


@dataclass
class DeduplicationResult:
    """Result of deduplication processing.
    
    Attributes:
        canonical_records: Jobs to include in findings (one per identity)
        duplicate_count: Number of duplicates detected
        identity_basis: Description of identity strategy used
    """
    
    canonical_records: list[JobRecord]
    duplicate_count: int
    identity_basis: str


@dataclass
class DeduplicationState:
    """In-memory deduplication state for a source during collection.
    
    Tracks which identity is canonical to ensure first-seen wins
    across multiple processing batches within the same run.
    
    Attributes:
        source_id: Source these records belong to
        run_id: Collection run identifier
        canonical_map: Maps identity -> canonical record
        seen_identities: Set of all identities encountered
    """
    
    source_id: str
    run_id: str
    canonical_map: dict[str, JobRecord] = field(default_factory=dict)
    seen_identities: set[str] = field(default_factory=set)
    
    def is_duplicate(self, identity: str) -> bool:
        """Check if identity has been seen before."""
        return identity in self.seen_identities
    
    def register_canonical(self, identity: str, record: JobRecord) -> None:
        """Register a new canonical record for an identity."""
        self.canonical_map[identity] = record
        self.seen_identities.add(identity)
    
    def get_canonical(self, identity: str) -> JobRecord | None:
        """Get the canonical record for an identity."""
        return self.canonical_map.get(identity)


class SourceDeduplicator:
    """Manages deduplication state for a single source during collection.
    
    Key behaviors:
    - First-seen record becomes canonical (stable across runs when replayed)
    - Subsequent records with same identity are marked as duplicates
    - Duplicate relationships are persisted to state store
    - Idempotent: replaying same records produces same canonical choices
    
    Usage:
        deduplicator = SourceDeduplicator(
            source_id="example_source",
            run_id="run-0001",
            identity_computer=DeduplicationIdentifier(),
            state_store=state_store,
            clock=clock,
        )
        
        # Process a batch of records
        result = deduplicator.process_batch(raw_records)
        
        # Result contains only canonical records for this batch
        # Duplicates are persisted as relationships in state store
    """
    
    def __init__(
        self,
        source_id: str,
        run_id: str,
        identity_computer: DeduplicationIdentifier,
        state_store: RunStateStore,
        clock: Clock,
    ):
        """Initialize deduplicator for a source.
        
        Args:
            source_id: Source identifier
            run_id: Collection run identifier
            identity_computer: Identity computation strategy
            state_store: State persistence port
            clock: Clock for timestamps
        """
        self._source_id = source_id
        self._run_id = run_id
        self._identity_computer = identity_computer
        self._state_store = state_store
        self._clock = clock
        
        # In-memory state for this collection
        self._state = DeduplicationState(
            source_id=source_id,
            run_id=run_id,
        )
    
    def process_batch(self, records: list[JobRecord]) -> DeduplicationResult:
        """Process a batch of records and identify duplicates.
        
        First-seen records become canonical. Subsequent duplicates are
        recorded as relationships in the state store but not returned.
        
        Args:
            records: Normalized job records from adapter
        
        Returns:
            DeduplicationResult with canonical records only
        """
        canonical_records = []
        duplicate_count = 0
        
        for record in records:
            # Compute stable identity
            identity = self._identity_computer.compute_identity(
                self._source_id, record
            )
            
            # Check if we've seen this identity before
            if self._state.is_duplicate(identity):
                # This is a duplicate - record relationship and skip
                canonical_record = self._state.get_canonical(identity)
                if canonical_record:
                    self._persist_duplicate(
                        canonical_record=canonical_record,
                        duplicate_record=record,
                        identity=identity,
                    )
                duplicate_count += 1
            else:
                # First occurrence - this becomes canonical
                self._state.register_canonical(identity, record)
                canonical_records.append(record)
        
        return DeduplicationResult(
            canonical_records=canonical_records,
            duplicate_count=duplicate_count,
            identity_basis=self._describe_identity_basis(),
        )
    
    def _persist_duplicate(
        self,
        canonical_record: JobRecord,
        duplicate_record: JobRecord,
        identity: str,
    ) -> None:
        """Persist duplicate relationship to state store.
        
        Args:
            canonical_record: The first-seen canonical record
            duplicate_record: The duplicate record being skipped
            identity: The computed identity string
        """
        # Build canonical and duplicate identifiers
        canonical_id = self._build_record_identifier(canonical_record)
        duplicate_id = self._build_record_identifier(duplicate_record)
        
        relationship = DuplicateRelationship(
            source_id=self._source_id,
            canonical_record_id=canonical_id,
            duplicate_record_id=duplicate_id,
            detected_at=self._clock.now(),
            identity_basis=identity,
        )
        
        self._state_store.record_duplicate(relationship)
    
    def _build_record_identifier(self, record: JobRecord) -> str:
        """Build a human-readable identifier for a record.
        
        Uses source_record_id if available, otherwise canonical_url,
        otherwise a composite description.
        
        Args:
            record: Job record
        
        Returns:
            Human-readable identifier string
        """
        if record.source_record_id:
            return record.source_record_id
        
        if record.canonical_url:
            return record.canonical_url
        
        # Composite identifier
        parts = []
        if record.title:
            parts.append(record.title[:50])
        if record.organization:
            parts.append(record.organization[:30])
        if record.location:
            parts.append(record.location[:30])
        
        return " | ".join(parts) if parts else "unknown"
    
    def _describe_identity_basis(self) -> str:
        """Describe the identity strategy used.
        
        Returns:
            Human-readable description of identity computation
        """
        return (
            "Identity computed using (source_id, source_record_id) when available, "
            "canonical_url as first fallback, or deterministic hash of "
            "title+organization+location as final fallback"
        )
    
    def get_statistics(self) -> dict[str, int]:
        """Get deduplication statistics for this source.
        
        Returns:
            Dictionary with canonical count and total identities seen
        """
        return {
            "canonical_count": len(self._state.canonical_map),
            "total_identities": len(self._state.seen_identities),
            "duplicate_count": len(self._state.seen_identities) - len(self._state.canonical_map),
        }


class MultiSourceDeduplicator:
    """Manages deduplication across multiple sources in a collection run.
    
    Creates and manages SourceDeduplicator instances per source.
    Ensures source isolation - duplicates are detected only within each source.
    
    Usage:
        multi_dedup = MultiSourceDeduplicator(
            run_id="run-0001",
            identity_computer=DeduplicationIdentifier(),
            state_store=state_store,
            clock=clock,
        )
        
        # Get deduplicator for a specific source
        dedup = multi_dedup.for_source("example_source")
        result = dedup.process_batch(records)
    """
    
    def __init__(
        self,
        run_id: str,
        identity_computer: DeduplicationIdentifier,
        state_store: RunStateStore,
        clock: Clock,
    ):
        """Initialize multi-source deduplicator.
        
        Args:
            run_id: Collection run identifier
            identity_computer: Identity computation strategy
            state_store: State persistence port
            clock: Clock for timestamps
        """
        self._run_id = run_id
        self._identity_computer = identity_computer
        self._state_store = state_store
        self._clock = clock
        self._source_deduplicators: dict[str, SourceDeduplicator] = {}
    
    def for_source(self, source_id: str) -> SourceDeduplicator:
        """Get or create deduplicator for a specific source.
        
        Args:
            source_id: Source identifier
        
        Returns:
            SourceDeduplicator for the source
        """
        if source_id not in self._source_deduplicators:
            self._source_deduplicators[source_id] = SourceDeduplicator(
                source_id=source_id,
                run_id=self._run_id,
                identity_computer=self._identity_computer,
                state_store=self._state_store,
                clock=self._clock,
            )
        
        return self._source_deduplicators[source_id]
    
    def get_all_statistics(self) -> dict[str, dict[str, int]]:
        """Get deduplication statistics for all sources.
        
        Returns:
            Dictionary mapping source_id to statistics
        """
        return {
            source_id: dedup.get_statistics()
            for source_id, dedup in self._source_deduplicators.items()
        }
