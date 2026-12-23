"""Example usage of InMemoryStateStore.

This example demonstrates how to use the state store for:
1. Creating and tracking collection runs
2. Recording source progress and checkpoints
3. Recording duplicate relationships
4. Resuming interrupted runs
"""

from datetime import datetime, timezone
from job_aggregator.adapters import InMemoryStateStore
from job_aggregator.domain import (
    Checkpoint,
    CollectionMode,
    CollectionRun,
    DuplicateRelationship,
    RunStatus,
    SourceMetrics,
    SourceProgress,
    SourceStatus,
)


def example_basic_run():
    """Example: Create and track a basic collection run."""
    print("=== Example: Basic Run Creation ===\n")
    
    store = InMemoryStateStore()
    
    # 1. Create a new collection run
    run = CollectionRun(
        run_id="run-20260101-001",
        mode=CollectionMode.DAILY,
        status=RunStatus.QUEUED,
        created_at=datetime.now(timezone.utc),
        source_ids=("example_api", "example_feed"),
        requested_by="scheduler",
    )
    
    store.create_run(run)
    print(f"✓ Created run: {run.run_id}")
    
    # 2. Update run status
    store.update_run_status(run.run_id, RunStatus.RUNNING)
    print(f"✓ Updated status to: {RunStatus.RUNNING.value}")
    
    # 3. Retrieve the run
    retrieved = store.get_run(run.run_id)
    print(f"✓ Retrieved run with status: {retrieved.status.value}\n")


def example_source_progress():
    """Example: Track source progress during collection."""
    print("=== Example: Source Progress Tracking ===\n")
    
    store = InMemoryStateStore()
    
    # Create run
    run = CollectionRun(
        run_id="run-20260101-002",
        mode=CollectionMode.DAILY,
        status=RunStatus.RUNNING,
        created_at=datetime.now(timezone.utc),
        source_ids=("example_api",),
    )
    store.create_run(run)
    
    # Record progress as source collects jobs
    progress = SourceProgress(
        run_id=run.run_id,
        source_id="example_api",
        status=SourceStatus.RUNNING,
        started_at=datetime.now(timezone.utc),
        metrics=SourceMetrics(
            jobs=25,
            duplicates=3,
            duration_ms=1500,
            retries=1,
            pages_processed=2,
        ),
        policy_snapshot={
            "source_id": "example_api",
            "policy_version": "v1",
            "access_method": "public_api",
            "automation_permitted": True,
            "redistribution": {
                "status": "allowed_with_attribution",
                "attribution_text": "Provided by Example API",
                "license": "example-license",
            },
            "evidence": {
                "url": "https://example.com/terms",
                "verified_at": "2026-01-01",
                "verified_by": "policy-reviewer",
            },
            "limits": {
                "requests_per_minute": 30,
                "max_pages": 10,
                "concurrency": 1,
                "retry_count": 3,
                "backoff_initial_seconds": 2.0,
                "backoff_max_seconds": 30.0,
            },
            "snapshot_timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    
    store.save_source_progress(progress)
    print(f"✓ Saved progress for {progress.source_id}")
    print(f"  - Status: {progress.status.value}")
    print(f"  - Jobs collected: {progress.metrics.jobs}")
    print(f"  - Duplicates: {progress.metrics.duplicates}")
    print(f"  - Pages processed: {progress.metrics.pages_processed}\n")


def example_checkpoint_persistence():
    """Example: Save checkpoints for resume capability."""
    print("=== Example: Checkpoint Persistence ===\n")
    
    store = InMemoryStateStore()
    
    # Create run and progress
    run = CollectionRun(
        run_id="run-20260101-003",
        mode=CollectionMode.DAILY,
        status=RunStatus.RUNNING,
        created_at=datetime.now(timezone.utc),
        source_ids=("paginated_api",),
    )
    store.create_run(run)
    
    progress = SourceProgress(
        run_id=run.run_id,
        source_id="paginated_api",
        status=SourceStatus.RUNNING,
        started_at=datetime.now(timezone.utc),
        policy_snapshot={
            "source_id": "paginated_api",
            "policy_version": "v1",
            "access_method": "public_api",
            "automation_permitted": True,
            "redistribution": {"status": "allowed_with_attribution"},
            "evidence": {
                "url": "https://example.com/terms",
                "verified_at": "2026-01-01",
                "verified_by": "reviewer",
            },
            "limits": {},
            "snapshot_timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    store.save_source_progress(progress)
    
    # Save checkpoints as pages are processed
    for page in range(1, 4):
        checkpoint = Checkpoint(
            source_id="paginated_api",
            checkpoint_type="page",
            checkpoint_value=page,
            schema_version="1.0",
            created_at=datetime.now(timezone.utc),
            items_processed=page * 10,
        )
        store.save_checkpoint(checkpoint)
        print(f"✓ Saved checkpoint: page {page} ({checkpoint.items_processed} items)")
    
    print()


def example_duplicate_tracking():
    """Example: Record duplicate job records."""
    print("=== Example: Duplicate Record Tracking ===\n")
    
    store = InMemoryStateStore()
    
    # Record duplicates within a source
    duplicates = [
        DuplicateRelationship(
            source_id="example_api",
            canonical_record_id="job-001",
            duplicate_record_id="job-001-dup-1",
            detected_at=datetime.now(timezone.utc),
            identity_basis="source_record_id",
        ),
        DuplicateRelationship(
            source_id="example_api",
            canonical_record_id="job-001",
            duplicate_record_id="job-001-dup-2",
            detected_at=datetime.now(timezone.utc),
            identity_basis="source_record_id",
        ),
    ]
    
    for dup in duplicates:
        store.record_duplicate(dup)
    
    # Retrieve duplicates
    recorded = store.get_duplicates("example_api")
    print(f"✓ Recorded {len(recorded)} duplicate relationships")
    for dup in recorded:
        print(f"  - {dup.canonical_record_id} ← {dup.duplicate_record_id}")
    
    print()


def example_resume_capability():
    """Example: Resume an interrupted collection run."""
    print("=== Example: Resume Interrupted Run ===\n")
    
    store = InMemoryStateStore()
    
    # Create run with multiple sources
    run = CollectionRun(
        run_id="run-20260101-004",
        mode=CollectionMode.DAILY,
        status=RunStatus.RUNNING,
        created_at=datetime.now(timezone.utc),
        source_ids=("source_a", "source_b", "source_c"),
    )
    store.create_run(run)
    
    # Source A completes successfully
    progress_a = SourceProgress(
        run_id=run.run_id,
        source_id="source_a",
        status=SourceStatus.SUCCEEDED,
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        metrics=SourceMetrics(jobs=50),
        policy_snapshot={
            "source_id": "source_a",
            "policy_version": "v1",
            "access_method": "public_api",
            "automation_permitted": True,
            "redistribution": {"status": "allowed_with_attribution"},
            "evidence": {
                "url": "https://example.com/terms",
                "verified_at": "2026-01-01",
                "verified_by": "reviewer",
            },
            "limits": {},
            "snapshot_timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    store.save_source_progress(progress_a)
    print("✓ Source A completed successfully")
    
    # Source B is in progress with checkpoint
    progress_b = SourceProgress(
        run_id=run.run_id,
        source_id="source_b",
        status=SourceStatus.RUNNING,
        started_at=datetime.now(timezone.utc),
        policy_snapshot={
            "source_id": "source_b",
            "policy_version": "v1",
            "access_method": "public_api",
            "automation_permitted": True,
            "redistribution": {"status": "allowed_with_attribution"},
            "evidence": {
                "url": "https://example.com/terms",
                "verified_at": "2026-01-01",
                "verified_by": "reviewer",
            },
            "limits": {},
            "snapshot_timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    store.save_source_progress(progress_b)
    
    checkpoint_b = Checkpoint(
        source_id="source_b",
        checkpoint_type="page",
        checkpoint_value=3,
        schema_version="1.0",
        created_at=datetime.now(timezone.utc),
        items_processed=30,
    )
    store.save_checkpoint(checkpoint_b)
    print("✓ Source B interrupted at page 3")
    
    # Source C hasn't started
    print("✓ Source C not started yet")
    
    # Mark run as interrupted
    store.update_run_status(run.run_id, RunStatus.INTERRUPTED)
    print(f"\n✗ Run interrupted!\n")
    
    # Resume the run
    resumable = store.load_resumable(run.run_id)
    
    if resumable:
        print("✓ Loaded resumable state:")
        print(f"  - Completed sources: {resumable.completed_sources}")
        print(f"  - Checkpoints available: {list(resumable.latest_checkpoints.keys())}")
        
        # Check what needs to be done
        for source_id in run.source_ids:
            if source_id in resumable.completed_sources:
                print(f"  ✓ {source_id}: skip (already completed)")
            elif source_id in resumable.latest_checkpoints:
                checkpoint = resumable.latest_checkpoints[source_id]
                print(f"  → {source_id}: resume from {checkpoint.checkpoint_type} "
                      f"{checkpoint.checkpoint_value}")
            else:
                print(f"  → {source_id}: start from beginning")
    
    print()


def example_checkpoint_validation():
    """Example: Checkpoint schema validation prevents incompatible resume."""
    print("=== Example: Checkpoint Schema Validation ===\n")
    
    store = InMemoryStateStore()
    
    # Create run
    run = CollectionRun(
        run_id="run-20260101-005",
        mode=CollectionMode.DAILY,
        status=RunStatus.RUNNING,
        created_at=datetime.now(timezone.utc),
        source_ids=("versioned_source",),
    )
    store.create_run(run)
    
    progress = SourceProgress(
        run_id=run.run_id,
        source_id="versioned_source",
        status=SourceStatus.RUNNING,
        started_at=datetime.now(timezone.utc),
        policy_snapshot={
            "source_id": "versioned_source",
            "policy_version": "v1",
            "access_method": "public_api",
            "automation_permitted": True,
            "redistribution": {"status": "allowed_with_attribution"},
            "evidence": {
                "url": "https://example.com/terms",
                "verified_at": "2026-01-01",
                "verified_by": "reviewer",
            },
            "limits": {},
            "snapshot_timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    store.save_source_progress(progress)
    
    # Save checkpoint with incompatible schema version
    checkpoint = Checkpoint(
        source_id="versioned_source",
        checkpoint_type="page",
        checkpoint_value=5,
        schema_version="2.0",  # Incompatible!
        created_at=datetime.now(timezone.utc),
    )
    store.save_checkpoint(checkpoint)
    print("✓ Saved checkpoint with schema version 2.0")
    
    # Try to resume
    store.update_run_status(run.run_id, RunStatus.INTERRUPTED)
    print("✓ Run interrupted\n")
    
    try:
        resumable = store.load_resumable(run.run_id)
        print("✗ Resume should have been rejected!")
    except Exception as e:
        print(f"✓ Resume correctly rejected: {e.__class__.__name__}")
        print(f"  Reason: {str(e)}")
    
    print()


def example_scheduled_run_deduplication():
    """Example: Prevent duplicate scheduled runs."""
    print("=== Example: Scheduled Run Deduplication ===\n")
    
    store = InMemoryStateStore()
    
    # First scheduled run for 2026-01-01
    run1 = CollectionRun(
        run_id="run-scheduled-001",
        mode=CollectionMode.DAILY,
        status=RunStatus.QUEUED,
        created_at=datetime.now(timezone.utc),
        source_ids=("example_api",),
        schedule_key="daily-collection",
        metadata={"scheduled_period": "2026-01-01"},
    )
    store.create_run(run1)
    print(f"✓ Created scheduled run for period: 2026-01-01")
    
    # Try to create duplicate for same period
    run2 = CollectionRun(
        run_id="run-scheduled-002",
        mode=CollectionMode.DAILY,
        status=RunStatus.QUEUED,
        created_at=datetime.now(timezone.utc),
        source_ids=("example_api",),
        schedule_key="daily-collection",
        metadata={"scheduled_period": "2026-01-01"},
    )
    
    try:
        store.create_run(run2)
        print("✗ Duplicate should have been rejected!")
    except ValueError as e:
        print(f"✓ Duplicate correctly rejected: {str(e)}")
    
    # Different period is allowed
    run3 = CollectionRun(
        run_id="run-scheduled-003",
        mode=CollectionMode.DAILY,
        status=RunStatus.QUEUED,
        created_at=datetime.now(timezone.utc),
        source_ids=("example_api",),
        schedule_key="daily-collection",
        metadata={"scheduled_period": "2026-01-02"},
    )
    store.create_run(run3)
    print(f"✓ Created scheduled run for period: 2026-01-02")
    
    print()


if __name__ == "__main__":
    # Run all examples
    example_basic_run()
    example_source_progress()
    example_checkpoint_persistence()
    example_duplicate_tracking()
    example_resume_capability()
    example_checkpoint_validation()
    example_scheduled_run_deduplication()
    
    print("=== All Examples Complete ===")
