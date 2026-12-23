"""Unit tests for InMemoryStateStore.

Tests cover:
1. Run creation and retrieval
2. Source progress tracking
3. Checkpoint persistence with idempotency
4. Duplicate relationship recording
5. Resume capability with validation
6. Checkpoint schema compatibility checks
7. Terminal source tracking
8. Scheduler key deduplication
9. Thread safety guarantees
"""

import pytest
from datetime import datetime, timezone
from job_aggregator.adapters.memory_state_store import InMemoryStateStore
from job_aggregator.domain import (
    Checkpoint,
    CollectionMode,
    CollectionRun,
    DuplicateRelationship,
    ErrorRecord,
    RunStatus,
    SourceMetrics,
    SourceProgress,
    SourceStatus,
)
from job_aggregator.domain.exceptions import CheckpointIncompatibleError
from job_aggregator.ports import PolicySnapshot


@pytest.fixture
def store():
    """Create a fresh state store for each test."""
    return InMemoryStateStore()


@pytest.fixture
def sample_run():
    """Create a sample collection run."""
    return CollectionRun(
        run_id="run-001",
        mode=CollectionMode.DAILY,
        status=RunStatus.QUEUED,
        created_at=datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
        source_ids=("source_a", "source_b"),
        requested_by="test-user",
    )


@pytest.fixture
def sample_checkpoint():
    """Create a sample checkpoint."""
    return Checkpoint(
        source_id="source_a",
        checkpoint_type="page",
        checkpoint_value=5,
        schema_version="1.0",
        created_at=datetime(2026, 1, 1, 0, 1, 0, tzinfo=timezone.utc),
        items_processed=50,
    )


@pytest.fixture
def sample_progress():
    """Create sample source progress."""
    return SourceProgress(
        run_id="run-001",
        source_id="source_a",
        status=SourceStatus.RUNNING,
        started_at=datetime(2026, 1, 1, 0, 0, 5, tzinfo=timezone.utc),
        metrics=SourceMetrics(jobs=10, duplicates=2),
        policy_snapshot={
            "source_id": "source_a",
            "policy_version": "v1",
            "access_method": "public_api",
            "automation_permitted": True,
            "redistribution": {
                "status": "allowed_with_attribution",
                "allowed_fields": None,
                "attribution_text": "Test attribution",
                "license": "test-license",
            },
            "evidence": {
                "url": "https://example.com/terms",
                "verified_at": "2026-01-01",
                "verified_by": "test-reviewer",
                "notes": None,
            },
            "limits": {
                "requests_per_minute": 30,
                "max_pages": 10,
                "concurrency": 1,
                "retry_count": 3,
                "backoff_initial_seconds": 2.0,
                "backoff_max_seconds": 30.0,
            },
            "snapshot_timestamp": "2026-01-01T00:00:00Z",
        },
    )


class TestRunCreation:
    """Test run creation and retrieval."""
    
    def test_create_run_stores_successfully(self, store, sample_run):
        """Creating a run stores it and makes it retrievable."""
        store.create_run(sample_run)
        
        retrieved = store.get_run("run-001")
        assert retrieved is not None
        assert retrieved.run_id == "run-001"
        assert retrieved.mode == CollectionMode.DAILY
        assert retrieved.status == RunStatus.QUEUED
        assert retrieved.source_ids == ("source_a", "source_b")
    
    def test_create_duplicate_run_id_raises_error(self, store, sample_run):
        """Creating a run with duplicate ID raises ValueError."""
        store.create_run(sample_run)
        
        with pytest.raises(ValueError, match="already exists"):
            store.create_run(sample_run)
    
    def test_get_nonexistent_run_returns_none(self, store):
        """Getting a nonexistent run returns None."""
        result = store.get_run("nonexistent")
        assert result is None
    
    def test_create_run_with_schedule_key(self, store):
        """Creating a run with schedule key registers it for deduplication."""
        run = CollectionRun(
            run_id="run-001",
            mode=CollectionMode.DAILY,
            status=RunStatus.QUEUED,
            created_at=datetime.now(timezone.utc),
            source_ids=("source_a",),
            schedule_key="daily-collection",
            metadata={"scheduled_period": "2026-01-01"},
        )
        
        store.create_run(run)
        
        # Same schedule key and period should raise error
        duplicate_run = CollectionRun(
            run_id="run-002",
            mode=CollectionMode.DAILY,
            status=RunStatus.QUEUED,
            created_at=datetime.now(timezone.utc),
            source_ids=("source_a",),
            schedule_key="daily-collection",
            metadata={"scheduled_period": "2026-01-01"},
        )
        
        with pytest.raises(ValueError, match="Duplicate scheduled run"):
            store.create_run(duplicate_run)
    
    def test_create_run_different_periods_allowed(self, store):
        """Runs with same schedule key but different periods are allowed."""
        run1 = CollectionRun(
            run_id="run-001",
            mode=CollectionMode.DAILY,
            status=RunStatus.QUEUED,
            created_at=datetime.now(timezone.utc),
            source_ids=("source_a",),
            schedule_key="daily-collection",
            metadata={"scheduled_period": "2026-01-01"},
        )
        
        run2 = CollectionRun(
            run_id="run-002",
            mode=CollectionMode.DAILY,
            status=RunStatus.QUEUED,
            created_at=datetime.now(timezone.utc),
            source_ids=("source_a",),
            schedule_key="daily-collection",
            metadata={"scheduled_period": "2026-01-02"},
        )
        
        store.create_run(run1)
        store.create_run(run2)  # Should not raise
        
        assert store.get_run("run-001") is not None
        assert store.get_run("run-002") is not None


class TestRunStatusUpdates:
    """Test run status updates."""
    
    def test_update_run_status_succeeds(self, store, sample_run):
        """Updating run status succeeds and persists."""
        store.create_run(sample_run)
        
        store.update_run_status("run-001", RunStatus.RUNNING)
        
        updated = store.get_run("run-001")
        assert updated.status == RunStatus.RUNNING
    
    def test_update_nonexistent_run_raises_error(self, store):
        """Updating nonexistent run raises ValueError."""
        with pytest.raises(ValueError, match="not found"):
            store.update_run_status("nonexistent", RunStatus.RUNNING)


class TestSourceProgress:
    """Test source progress tracking."""
    
    def test_save_source_progress_stores_successfully(
        self, store, sample_run, sample_progress
    ):
        """Saving source progress stores it and makes it retrievable."""
        store.create_run(sample_run)
        store.save_source_progress(sample_progress)
        
        retrieved = store.get_source_progress("run-001", "source_a")
        assert retrieved is not None
        assert retrieved.source_id == "source_a"
        assert retrieved.status == SourceStatus.RUNNING
        assert retrieved.metrics.jobs == 10
        assert retrieved.metrics.duplicates == 2
    
    def test_save_progress_for_nonexistent_run_raises_error(
        self, store, sample_progress
    ):
        """Saving progress for nonexistent run raises ValueError."""
        with pytest.raises(ValueError, match="not found"):
            store.save_source_progress(sample_progress)
    
    def test_save_progress_updates_existing(self, store, sample_run, sample_progress):
        """Saving progress multiple times updates the existing record."""
        store.create_run(sample_run)
        store.save_source_progress(sample_progress)
        
        # Update with new metrics
        updated_progress = SourceProgress(
            run_id="run-001",
            source_id="source_a",
            status=SourceStatus.SUCCEEDED,
            started_at=sample_progress.started_at,
            completed_at=datetime(2026, 1, 1, 0, 2, 0, tzinfo=timezone.utc),
            metrics=SourceMetrics(jobs=20, duplicates=5),
            policy_snapshot=sample_progress.policy_snapshot,
        )
        
        store.save_source_progress(updated_progress)
        
        retrieved = store.get_source_progress("run-001", "source_a")
        assert retrieved.status == SourceStatus.SUCCEEDED
        assert retrieved.metrics.jobs == 20
        assert retrieved.metrics.duplicates == 5
    
    def test_save_progress_with_terminal_status_tracks_completion(
        self, store, sample_run
    ):
        """Saving progress with terminal status tracks source as completed."""
        store.create_run(sample_run)
        
        # Mark source_a as succeeded
        progress_a = SourceProgress(
            run_id="run-001",
            source_id="source_a",
            status=SourceStatus.SUCCEEDED,
            started_at=datetime.now(timezone.utc),
            completed_at=datetime.now(timezone.utc),
        )
        store.save_source_progress(progress_a)
        
        # Resume should show source_a as completed
        resumable = store.load_resumable("run-001")
        assert resumable is None  # Can't resume a queued run
        
        # Set run to interrupted first
        store.update_run_status("run-001", RunStatus.INTERRUPTED)
        resumable = store.load_resumable("run-001")
        assert resumable is not None
        assert "source_a" in resumable.completed_sources


class TestCheckpoints:
    """Test checkpoint persistence."""
    
    def test_save_checkpoint_stores_successfully(
        self, store, sample_run, sample_progress, sample_checkpoint
    ):
        """Saving a checkpoint stores it for resume."""
        store.create_run(sample_run)
        store.save_source_progress(sample_progress)
        store.save_checkpoint(sample_checkpoint)
        
        # Checkpoint should be retrievable via resume
        store.update_run_status("run-001", RunStatus.INTERRUPTED)
        resumable = store.load_resumable("run-001")
        
        assert resumable is not None
        assert "source_a" in resumable.latest_checkpoints
        checkpoint = resumable.latest_checkpoints["source_a"]
        assert checkpoint.checkpoint_type == "page"
        assert checkpoint.checkpoint_value == 5
        assert checkpoint.items_processed == 50
    
    def test_save_checkpoint_idempotent(
        self, store, sample_run, sample_progress, sample_checkpoint
    ):
        """Saving the same checkpoint multiple times is idempotent."""
        store.create_run(sample_run)
        store.save_source_progress(sample_progress)
        
        # Save checkpoint twice
        store.save_checkpoint(sample_checkpoint)
        store.save_checkpoint(sample_checkpoint)
        
        # Should have exactly one checkpoint
        store.update_run_status("run-001", RunStatus.INTERRUPTED)
        resumable = store.load_resumable("run-001")
        assert len(resumable.latest_checkpoints) == 1
    
    def test_save_checkpoint_latest_wins(
        self, store, sample_run, sample_progress, sample_checkpoint
    ):
        """Saving multiple checkpoints for same source keeps the latest."""
        store.create_run(sample_run)
        store.save_source_progress(sample_progress)
        
        # Save first checkpoint
        store.save_checkpoint(sample_checkpoint)
        
        # Save newer checkpoint
        newer_checkpoint = Checkpoint(
            source_id="source_a",
            checkpoint_type="page",
            checkpoint_value=10,
            schema_version="1.0",
            created_at=datetime(2026, 1, 1, 0, 2, 0, tzinfo=timezone.utc),
            items_processed=100,
        )
        store.save_checkpoint(newer_checkpoint)
        
        # Should have the newer checkpoint
        store.update_run_status("run-001", RunStatus.INTERRUPTED)
        resumable = store.load_resumable("run-001")
        checkpoint = resumable.latest_checkpoints["source_a"]
        assert checkpoint.checkpoint_value == 10
        assert checkpoint.items_processed == 100
    
    def test_save_checkpoint_without_progress_raises_error(
        self, store, sample_checkpoint
    ):
        """Saving checkpoint without source progress raises ValueError."""
        with pytest.raises(ValueError, match="No active run found"):
            store.save_checkpoint(sample_checkpoint)


class TestDuplicates:
    """Test duplicate relationship recording."""
    
    def test_record_duplicate_stores_successfully(self, store):
        """Recording a duplicate stores it and makes it retrievable."""
        relationship = DuplicateRelationship(
            source_id="source_a",
            canonical_record_id="job-001",
            duplicate_record_id="job-002",
            detected_at=datetime.now(timezone.utc),
            identity_basis="source_record_id",
        )
        
        store.record_duplicate(relationship)
        
        duplicates = store.get_duplicates("source_a")
        assert len(duplicates) == 1
        assert duplicates[0].canonical_record_id == "job-001"
        assert duplicates[0].duplicate_record_id == "job-002"
    
    def test_record_duplicate_idempotent(self, store):
        """Recording the same duplicate multiple times is idempotent."""
        relationship = DuplicateRelationship(
            source_id="source_a",
            canonical_record_id="job-001",
            duplicate_record_id="job-002",
            detected_at=datetime.now(timezone.utc),
            identity_basis="source_record_id",
        )
        
        # Record twice
        store.record_duplicate(relationship)
        store.record_duplicate(relationship)
        
        # Should have exactly one relationship
        duplicates = store.get_duplicates("source_a")
        assert len(duplicates) == 1
    
    def test_record_multiple_duplicates_for_same_canonical(self, store):
        """Recording multiple duplicates for same canonical record works."""
        relationship1 = DuplicateRelationship(
            source_id="source_a",
            canonical_record_id="job-001",
            duplicate_record_id="job-002",
            detected_at=datetime.now(timezone.utc),
            identity_basis="source_record_id",
        )
        
        relationship2 = DuplicateRelationship(
            source_id="source_a",
            canonical_record_id="job-001",
            duplicate_record_id="job-003",
            detected_at=datetime.now(timezone.utc),
            identity_basis="source_record_id",
        )
        
        store.record_duplicate(relationship1)
        store.record_duplicate(relationship2)
        
        duplicates = store.get_duplicates("source_a")
        assert len(duplicates) == 2
    
    def test_get_duplicates_nonexistent_source_returns_empty(self, store):
        """Getting duplicates for nonexistent source returns empty list."""
        duplicates = store.get_duplicates("nonexistent")
        assert duplicates == []


class TestResume:
    """Test resume capability and validation."""
    
    def test_load_resumable_returns_none_for_nonexistent_run(self, store):
        """Loading resumable state for nonexistent run returns None."""
        result = store.load_resumable("nonexistent")
        assert result is None
    
    def test_load_resumable_returns_none_for_non_resumable_status(
        self, store, sample_run
    ):
        """Loading resumable state for completed run returns None."""
        store.create_run(sample_run)
        store.update_run_status("run-001", RunStatus.COMPLETED)
        
        result = store.load_resumable("run-001")
        assert result is None
    
    def test_load_resumable_succeeds_for_interrupted_run(
        self, store, sample_run, sample_progress, sample_checkpoint
    ):
        """Loading resumable state for interrupted run succeeds."""
        store.create_run(sample_run)
        store.save_source_progress(sample_progress)
        store.save_checkpoint(sample_checkpoint)
        store.update_run_status("run-001", RunStatus.INTERRUPTED)
        
        resumable = store.load_resumable("run-001")
        
        assert resumable is not None
        assert resumable.run.run_id == "run-001"
        assert "source_a" in resumable.latest_checkpoints
        assert len(resumable.policy_snapshots) > 0
    
    def test_load_resumable_validates_checkpoint_schema(
        self, store, sample_run, sample_progress
    ):
        """Loading resumable state validates checkpoint schema compatibility."""
        store.create_run(sample_run)
        store.save_source_progress(sample_progress)
        
        # Save checkpoint with incompatible schema
        incompatible_checkpoint = Checkpoint(
            source_id="source_a",
            checkpoint_type="page",
            checkpoint_value=5,
            schema_version="2.0",  # Incompatible version
            created_at=datetime.now(timezone.utc),
        )
        store.save_checkpoint(incompatible_checkpoint)
        store.update_run_status("run-001", RunStatus.INTERRUPTED)
        
        # Should raise checkpoint incompatibility error
        with pytest.raises(
            CheckpointIncompatibleError,
            match="schema version.*incompatible"
        ):
            store.load_resumable("run-001")
    
    def test_load_resumable_includes_policy_snapshots(
        self, store, sample_run, sample_progress
    ):
        """Loading resumable state includes policy snapshots."""
        store.create_run(sample_run)
        store.save_source_progress(sample_progress)
        store.update_run_status("run-001", RunStatus.INTERRUPTED)
        
        resumable = store.load_resumable("run-001")
        
        assert resumable is not None
        assert "source_a" in resumable.policy_snapshots
        snapshot = resumable.policy_snapshots["source_a"]
        assert snapshot.policy_version == "v1"
        assert snapshot.automation_permitted is True
    
    def test_load_resumable_includes_completed_sources(
        self, store, sample_run, sample_progress
    ):
        """Loading resumable state includes completed sources."""
        store.create_run(sample_run)
        
        # Mark source_a as succeeded
        completed_progress = SourceProgress(
            run_id="run-001",
            source_id="source_a",
            status=SourceStatus.SUCCEEDED,
            started_at=datetime.now(timezone.utc),
            completed_at=datetime.now(timezone.utc),
            policy_snapshot=sample_progress.policy_snapshot,
        )
        store.save_source_progress(completed_progress)
        
        # Mark source_b as running
        running_progress = SourceProgress(
            run_id="run-001",
            source_id="source_b",
            status=SourceStatus.RUNNING,
            started_at=datetime.now(timezone.utc),
            policy_snapshot=sample_progress.policy_snapshot,
        )
        store.save_source_progress(running_progress)
        
        store.update_run_status("run-001", RunStatus.INTERRUPTED)
        
        resumable = store.load_resumable("run-001")
        
        assert resumable is not None
        assert "source_a" in resumable.completed_sources
        assert "source_b" not in resumable.completed_sources


class TestConcurrency:
    """Test thread safety."""
    
    def test_concurrent_checkpoint_saves_are_safe(
        self, store, sample_run, sample_progress
    ):
        """Concurrent checkpoint saves are thread-safe."""
        import threading
        
        store.create_run(sample_run)
        store.save_source_progress(sample_progress)
        
        def save_checkpoint(value):
            checkpoint = Checkpoint(
                source_id="source_a",
                checkpoint_type="page",
                checkpoint_value=value,
                schema_version="1.0",
                created_at=datetime.now(timezone.utc),
            )
            store.save_checkpoint(checkpoint)
        
        threads = [
            threading.Thread(target=save_checkpoint, args=(i,))
            for i in range(10)
        ]
        
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        
        # Should have exactly one checkpoint (last one wins)
        store.update_run_status("run-001", RunStatus.INTERRUPTED)
        resumable = store.load_resumable("run-001")
        assert len(resumable.latest_checkpoints) == 1


class TestClear:
    """Test state clearing for testing."""
    
    def test_clear_removes_all_state(self, store, sample_run):
        """Clear removes all stored state."""
        store.create_run(sample_run)
        
        # Verify run exists
        assert store.get_run("run-001") is not None
        
        # Clear and verify
        store.clear()
        assert store.get_run("run-001") is None
