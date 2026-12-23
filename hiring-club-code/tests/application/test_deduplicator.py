"""Tests for within-source deduplication state management.

Validates:
- Requirement 7.4: Within-source duplicate detection and relationship tracking
- Property 16: One canonical record per identity with traceable relationships
"""

from datetime import datetime, timezone

import pytest

from job_aggregator.application.deduplicator import (
    DeduplicationState,
    MultiSourceDeduplicator,
    SourceDeduplicator,
)
from job_aggregator.application.record_normalizer import DeduplicationIdentifier
from job_aggregator.domain import DuplicateRelationship, JobRecord, Provenance
from tests.fakes import FakeClock


class FakeStateStore:
    """Test double for state store."""
    
    def __init__(self):
        self.recorded_duplicates: list[DuplicateRelationship] = []
    
    def record_duplicate(self, relationship: DuplicateRelationship) -> None:
        self.recorded_duplicates.append(relationship)


def create_test_job(
    source_record_id: str | None = None,
    title: str | None = None,
    organization: str | None = None,
    location: str | None = None,
    canonical_url: str | None = None,
) -> JobRecord:
    """Create a test job record."""
    return JobRecord(
        source_record_id=source_record_id,
        title=title,
        organization=organization,
        location=location,
        canonical_url=canonical_url,
        description=None,
        publication_timestamp=None,
        collection_timestamp="2026-01-01T00:00:00Z",
        employment_type=None,
        compensation=None,
        experience=None,
        provenance=Provenance(
            source_id="test_source",
            source_record_url=canonical_url,
            collected_via="public_api",
            policy_version="v1",
            attribution={"text": "Test"},
            redistribution={"status": "allowed"},
        ),
        source_data={},
    )


class TestDeduplicationState:
    """Tests for DeduplicationState tracking."""
    
    def test_initial_state_empty(self):
        """Empty state has no identities."""
        state = DeduplicationState(
            source_id="test_source",
            run_id="run-0001",
        )
        
        assert len(state.canonical_map) == 0
        assert len(state.seen_identities) == 0
        assert not state.is_duplicate("any-identity")
    
    def test_register_canonical_marks_seen(self):
        """Registering canonical marks identity as seen."""
        state = DeduplicationState(
            source_id="test_source",
            run_id="run-0001",
        )
        record = create_test_job(source_record_id="job-1")
        
        state.register_canonical("identity-1", record)
        
        assert state.is_duplicate("identity-1")
        assert state.get_canonical("identity-1") == record
        assert len(state.canonical_map) == 1
        assert len(state.seen_identities) == 1
    
    def test_multiple_identities_tracked_independently(self):
        """Multiple identities are tracked independently."""
        state = DeduplicationState(
            source_id="test_source",
            run_id="run-0001",
        )
        record1 = create_test_job(source_record_id="job-1")
        record2 = create_test_job(source_record_id="job-2")
        
        state.register_canonical("identity-1", record1)
        state.register_canonical("identity-2", record2)
        
        assert state.get_canonical("identity-1") == record1
        assert state.get_canonical("identity-2") == record2
        assert len(state.canonical_map) == 2
        assert len(state.seen_identities) == 2


class TestSourceDeduplicator:
    """Tests for SourceDeduplicator logic."""
    
    def test_first_occurrence_becomes_canonical(self):
        """First record with an identity becomes canonical."""
        state_store = FakeStateStore()
        clock = FakeClock()
        identity_computer = DeduplicationIdentifier()
        
        deduplicator = SourceDeduplicator(
            source_id="test_source",
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        # Process first record
        record = create_test_job(source_record_id="job-123")
        result = deduplicator.process_batch([record])
        
        # First record is canonical
        assert len(result.canonical_records) == 1
        assert result.canonical_records[0] == record
        assert result.duplicate_count == 0
        assert len(state_store.recorded_duplicates) == 0
    
    def test_duplicate_identity_marked_as_duplicate(self):
        """Duplicate identity is not returned as canonical."""
        state_store = FakeStateStore()
        clock = FakeClock()
        identity_computer = DeduplicationIdentifier()
        
        deduplicator = SourceDeduplicator(
            source_id="test_source",
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        # Process two records with same source_record_id
        record1 = create_test_job(source_record_id="job-123", title="First")
        record2 = create_test_job(source_record_id="job-123", title="Second")
        
        result = deduplicator.process_batch([record1, record2])
        
        # Only first is canonical
        assert len(result.canonical_records) == 1
        assert result.canonical_records[0] == record1
        assert result.duplicate_count == 1
        
        # Duplicate relationship recorded
        assert len(state_store.recorded_duplicates) == 1
        rel = state_store.recorded_duplicates[0]
        assert rel.source_id == "test_source"
        assert rel.canonical_record_id == "job-123"
        assert rel.duplicate_record_id == "job-123"
    
    def test_different_identities_both_canonical(self):
        """Different identities produce multiple canonical records."""
        state_store = FakeStateStore()
        clock = FakeClock()
        identity_computer = DeduplicationIdentifier()
        
        deduplicator = SourceDeduplicator(
            source_id="test_source",
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        # Process records with different IDs
        record1 = create_test_job(source_record_id="job-1")
        record2 = create_test_job(source_record_id="job-2")
        
        result = deduplicator.process_batch([record1, record2])
        
        # Both are canonical
        assert len(result.canonical_records) == 2
        assert result.duplicate_count == 0
        assert len(state_store.recorded_duplicates) == 0
    
    def test_idempotent_across_batches(self):
        """First-seen wins across multiple process_batch calls."""
        state_store = FakeStateStore()
        clock = FakeClock()
        identity_computer = DeduplicationIdentifier()
        
        deduplicator = SourceDeduplicator(
            source_id="test_source",
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        # Process first batch
        record1 = create_test_job(source_record_id="job-123", title="First")
        result1 = deduplicator.process_batch([record1])
        assert len(result1.canonical_records) == 1
        
        # Process second batch with same identity
        record2 = create_test_job(source_record_id="job-123", title="Second")
        result2 = deduplicator.process_batch([record2])
        
        # Second batch finds duplicate
        assert len(result2.canonical_records) == 0
        assert result2.duplicate_count == 1
        assert len(state_store.recorded_duplicates) == 1
    
    def test_url_based_identity_deduplication(self):
        """Records with same canonical_url are deduplicated."""
        state_store = FakeStateStore()
        clock = FakeClock()
        identity_computer = DeduplicationIdentifier()
        
        deduplicator = SourceDeduplicator(
            source_id="test_source",
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        # Process records with same URL but no source_record_id
        url = "https://example.com/jobs/123"
        record1 = create_test_job(canonical_url=url, title="First")
        record2 = create_test_job(canonical_url=url, title="Second")
        
        result = deduplicator.process_batch([record1, record2])
        
        # Only first is canonical
        assert len(result.canonical_records) == 1
        assert result.canonical_records[0] == record1
        assert result.duplicate_count == 1
    
    def test_composite_identity_deduplication(self):
        """Records with same title+org+location are deduplicated."""
        state_store = FakeStateStore()
        clock = FakeClock()
        identity_computer = DeduplicationIdentifier()
        
        deduplicator = SourceDeduplicator(
            source_id="test_source",
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        # Records with same composite identity but no IDs
        record1 = create_test_job(
            title="Engineer",
            organization="Corp",
            location="SF",
        )
        record2 = create_test_job(
            title="Engineer",
            organization="Corp",
            location="SF",
        )
        
        result = deduplicator.process_batch([record1, record2])
        
        # Only first is canonical
        assert len(result.canonical_records) == 1
        assert result.duplicate_count == 1
    
    def test_duplicate_relationship_has_timestamp(self):
        """Duplicate relationships include detection timestamp."""
        state_store = FakeStateStore()
        fixed_time = datetime(2026, 1, 15, 10, 30, 0, tzinfo=timezone.utc)
        clock = FakeClock(fixed_time=fixed_time)
        identity_computer = DeduplicationIdentifier()
        
        deduplicator = SourceDeduplicator(
            source_id="test_source",
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        # Create duplicate
        record1 = create_test_job(source_record_id="job-123")
        record2 = create_test_job(source_record_id="job-123")
        deduplicator.process_batch([record1, record2])
        
        # Check timestamp
        rel = state_store.recorded_duplicates[0]
        assert rel.detected_at == fixed_time
    
    def test_duplicate_relationship_includes_identity_basis(self):
        """Duplicate relationships record the identity used."""
        state_store = FakeStateStore()
        clock = FakeClock()
        identity_computer = DeduplicationIdentifier()
        
        deduplicator = SourceDeduplicator(
            source_id="test_source",
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        # Create duplicate
        record1 = create_test_job(source_record_id="job-123")
        record2 = create_test_job(source_record_id="job-123")
        deduplicator.process_batch([record1, record2])
        
        # Check identity basis is recorded
        rel = state_store.recorded_duplicates[0]
        assert "test_source:job-123" in rel.identity_basis
    
    def test_statistics_track_counts(self):
        """Get statistics returns correct counts."""
        state_store = FakeStateStore()
        clock = FakeClock()
        identity_computer = DeduplicationIdentifier()
        
        deduplicator = SourceDeduplicator(
            source_id="test_source",
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        # Process mixed batch
        records = [
            create_test_job(source_record_id="job-1"),
            create_test_job(source_record_id="job-1"),  # duplicate
            create_test_job(source_record_id="job-2"),
            create_test_job(source_record_id="job-2"),  # duplicate
            create_test_job(source_record_id="job-2"),  # duplicate
            create_test_job(source_record_id="job-3"),
        ]
        deduplicator.process_batch(records)
        
        stats = deduplicator.get_statistics()
        assert stats["canonical_count"] == 3
        assert stats["total_identities"] == 3
        assert stats["duplicate_count"] == 0  # State tracks identities, not individual dupes
    
    def test_record_identifier_prefers_source_record_id(self):
        """Record identifier uses source_record_id when available."""
        state_store = FakeStateStore()
        clock = FakeClock()
        identity_computer = DeduplicationIdentifier()
        
        deduplicator = SourceDeduplicator(
            source_id="test_source",
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        # Create duplicate with source_record_id
        record1 = create_test_job(
            source_record_id="job-123",
            canonical_url="https://example.com/job/123",
        )
        record2 = create_test_job(
            source_record_id="job-123",
            canonical_url="https://example.com/job/123",
        )
        deduplicator.process_batch([record1, record2])
        
        # Check identifiers use source_record_id
        rel = state_store.recorded_duplicates[0]
        assert rel.canonical_record_id == "job-123"
        assert rel.duplicate_record_id == "job-123"
    
    def test_record_identifier_falls_back_to_url(self):
        """Record identifier uses canonical_url when source_record_id unavailable."""
        state_store = FakeStateStore()
        clock = FakeClock()
        identity_computer = DeduplicationIdentifier()
        
        deduplicator = SourceDeduplicator(
            source_id="test_source",
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        # Create duplicate without source_record_id
        url = "https://example.com/job/123"
        record1 = create_test_job(canonical_url=url)
        record2 = create_test_job(canonical_url=url)
        deduplicator.process_batch([record1, record2])
        
        # Check identifiers use URL
        rel = state_store.recorded_duplicates[0]
        assert rel.canonical_record_id == url
        assert rel.duplicate_record_id == url
    
    def test_record_identifier_composite_fallback(self):
        """Record identifier builds composite when IDs unavailable."""
        state_store = FakeStateStore()
        clock = FakeClock()
        identity_computer = DeduplicationIdentifier()
        
        deduplicator = SourceDeduplicator(
            source_id="test_source",
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        # Create duplicate with only title/org/location
        record1 = create_test_job(
            title="Software Engineer",
            organization="Example Corp",
            location="San Francisco",
        )
        record2 = create_test_job(
            title="Software Engineer",
            organization="Example Corp",
            location="San Francisco",
        )
        deduplicator.process_batch([record1, record2])
        
        # Check identifiers use composite
        rel = state_store.recorded_duplicates[0]
        assert "Software Engineer" in rel.canonical_record_id
        assert "Example Corp" in rel.canonical_record_id
        assert "San Francisco" in rel.canonical_record_id


class TestMultiSourceDeduplicator:
    """Tests for multi-source deduplication management."""
    
    def test_creates_source_deduplicators_on_demand(self):
        """MultiSourceDeduplicator creates deduplicators per source."""
        state_store = FakeStateStore()
        clock = FakeClock()
        identity_computer = DeduplicationIdentifier()
        
        multi_dedup = MultiSourceDeduplicator(
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        dedup1 = multi_dedup.for_source("source-1")
        dedup2 = multi_dedup.for_source("source-2")
        
        assert dedup1 is not dedup2
        assert isinstance(dedup1, SourceDeduplicator)
        assert isinstance(dedup2, SourceDeduplicator)
    
    def test_reuses_existing_source_deduplicator(self):
        """MultiSourceDeduplicator reuses deduplicator for same source."""
        state_store = FakeStateStore()
        clock = FakeClock()
        identity_computer = DeduplicationIdentifier()
        
        multi_dedup = MultiSourceDeduplicator(
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        dedup1 = multi_dedup.for_source("source-1")
        dedup2 = multi_dedup.for_source("source-1")
        
        assert dedup1 is dedup2
    
    def test_sources_isolated_from_each_other(self):
        """Deduplication is isolated per source."""
        state_store = FakeStateStore()
        clock = FakeClock()
        identity_computer = DeduplicationIdentifier()
        
        multi_dedup = MultiSourceDeduplicator(
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        # Same record in two different sources
        record = create_test_job(source_record_id="job-123")
        
        dedup1 = multi_dedup.for_source("source-1")
        dedup2 = multi_dedup.for_source("source-2")
        
        result1 = dedup1.process_batch([record])
        result2 = dedup2.process_batch([record])
        
        # Both are canonical in their respective sources
        assert len(result1.canonical_records) == 1
        assert len(result2.canonical_records) == 1
        assert result1.duplicate_count == 0
        assert result2.duplicate_count == 0
    
    def test_get_all_statistics(self):
        """Get statistics for all sources."""
        state_store = FakeStateStore()
        clock = FakeClock()
        identity_computer = DeduplicationIdentifier()
        
        multi_dedup = MultiSourceDeduplicator(
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        # Process records for multiple sources
        dedup1 = multi_dedup.for_source("source-1")
        dedup1.process_batch([
            create_test_job(source_record_id="job-1"),
            create_test_job(source_record_id="job-2"),
        ])
        
        dedup2 = multi_dedup.for_source("source-2")
        dedup2.process_batch([
            create_test_job(source_record_id="job-3"),
        ])
        
        all_stats = multi_dedup.get_all_statistics()
        
        assert len(all_stats) == 2
        assert all_stats["source-1"]["canonical_count"] == 2
        assert all_stats["source-2"]["canonical_count"] == 1


class TestDeduplicationRequirements:
    """Test coverage for Requirement 7.4 and Property 16."""
    
    def test_requirement_7_4_within_source_deduplication(self):
        """Requirement 7.4: Within-source duplicates create canonical + relationship."""
        state_store = FakeStateStore()
        clock = FakeClock()
        identity_computer = DeduplicationIdentifier()
        
        deduplicator = SourceDeduplicator(
            source_id="test_source",
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        # Process duplicates within source
        records = [
            create_test_job(source_record_id="job-1", title="First"),
            create_test_job(source_record_id="job-1", title="Duplicate 1"),
            create_test_job(source_record_id="job-1", title="Duplicate 2"),
            create_test_job(source_record_id="job-2", title="Unique"),
        ]
        
        result = deduplicator.process_batch(records)
        
        # One canonical per identity
        assert len(result.canonical_records) == 2
        assert result.canonical_records[0].title == "First"
        assert result.canonical_records[1].title == "Unique"
        
        # Duplicate relationships recorded
        assert len(state_store.recorded_duplicates) == 2
        assert all(rel.source_id == "test_source" for rel in state_store.recorded_duplicates)
    
    def test_property_16_canonical_and_traceable(self):
        """Property 16: One canonical per identity with traceable relationships."""
        state_store = FakeStateStore()
        clock = FakeClock()
        identity_computer = DeduplicationIdentifier()
        
        deduplicator = SourceDeduplicator(
            source_id="test_source",
            run_id="run-0001",
            identity_computer=identity_computer,
            state_store=state_store,
            clock=clock,
        )
        
        # Create multiple duplicates
        records = [
            create_test_job(source_record_id="job-123", title="V1"),
            create_test_job(source_record_id="job-123", title="V2"),
            create_test_job(source_record_id="job-123", title="V3"),
        ]
        
        result = deduplicator.process_batch(records)
        
        # Exactly one canonical
        assert len(result.canonical_records) == 1
        assert result.canonical_records[0].title == "V1"
        
        # Each duplicate has a relationship
        assert len(state_store.recorded_duplicates) == 2
        
        # All relationships point to same canonical
        canonical_ids = {rel.canonical_record_id for rel in state_store.recorded_duplicates}
        assert len(canonical_ids) == 1
        assert "job-123" in canonical_ids.pop()
        
        # All relationships have identity basis for traceability
        assert all(rel.identity_basis for rel in state_store.recorded_duplicates)
        assert all(rel.detected_at for rel in state_store.recorded_duplicates)
