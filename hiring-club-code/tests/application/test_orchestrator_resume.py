"""Tests for orchestrator resume, interruption, and empty-result handling.

Task 7.3 adds:
1. Resume from checkpoints - skip completed sources, reload checkpoints
2. Policy revalidation on resume - ensure policy still permits
3. Empty result handling - distinguish legitimate empty from errors
4. Interruption handling - support graceful interruption
"""

import asyncio
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from job_aggregator.application.deduplicator import DeduplicationResult, SourceDeduplicator
from job_aggregator.application.orchestrator import SourceOrchestrator
from job_aggregator.application.policy_enforcement import PolicyEnforcement
from job_aggregator.application.record_normalizer import RecordNormalizer
from job_aggregator.application.run_planner import PlanResult, SourceWorkItem
from job_aggregator.domain import (
    AdapterDescriptor,
    AdapterKind,
    Checkpoint,
    CheckpointIncompatibleError,
    CheckpointType,
    CollectionMode,
    CollectionRun,
    JobRecord,
    PolicyDecision,
    PolicyOutcome,
    PolicyViolation,
    Provenance,
    ReasonCode,
    RunStatus,
    SourceDefinition,
    SourceMetrics,
    SourceProgress,
    SourceStatus,
)
from job_aggregator.application.policy_enforcement import PolicySnapshot
from job_aggregator.ports import (
    AdapterEvent,
    CheckpointCompleted,
    CollectionContext,
    EmptyObserved,
    FindingsStore,
    JobCollected,
    ResumableRun,
    RunStateStore,
    SourceAdapter,
)
from job_aggregator.ports.registry import SourceRegistry


class FakeAdapter:
    """Fake adapter for testing."""

    def __init__(
        self,
        source_id: str,
        events: list[AdapterEvent] | None = None,
        should_raise: Exception | None = None,
        schema_version: str = "1.0",
    ):
        self.source_id = source_id
        self.events = events or []
        self.should_raise = should_raise
        self.descriptor = AdapterDescriptor(
            adapter_id=f"{source_id}_adapter",
            source_id=source_id,
            supported_modes=(CollectionMode.DAILY,),
            adapter_kind=AdapterKind.PUBLIC_API,
            schema_version=schema_version,
        )

    def collect(self, context: CollectionContext) -> Iterator[AdapterEvent]:
        if self.should_raise:
            raise self.should_raise
        return iter(self.events)


class FakeClock:
    """Fake clock that returns predictable timestamps."""

    def __init__(self, start_time: datetime | None = None):
        self._time = start_time or datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)

    def now(self) -> datetime:
        return self._time

    def advance(self, seconds: int) -> None:
        from datetime import timedelta

        self._time = self._time + timedelta(seconds=seconds)


def create_policy_snapshot(source_id: str, permit: bool = True) -> PolicySnapshot:
    """Create a test policy snapshot with proper structure."""
    
    return PolicySnapshot(
        source_id=source_id,
        policy_version="test-version",
        decision=PolicyDecision(
            source_id=source_id,
            outcome=PolicyOutcome.PERMIT if permit else PolicyOutcome.BLOCK,
            reason_code=ReasonCode.PERMITTED if permit else ReasonCode.POLICY_NOT_PERMITTED,
            policy_version="test-version",
            evidence_reference="test-evidence",
            limits=None,
            redistribution=None,
        ),
        policy=None,
    )


@pytest.fixture
def fake_clock():
    """Provide a fake clock."""
    return FakeClock()


@pytest.fixture
def mock_source_registry():
    """Provide a mock source registry."""
    registry = Mock(spec=SourceRegistry)
    # Base sources
    sources = {
        "source_a": SourceDefinition(
            source_id="source_a",
            adapter_id="api_adapter",
            modes=(CollectionMode.DAILY,),
            enabled=True,
        ),
        "source_b": SourceDefinition(
            source_id="source_b",
            adapter_id="api_adapter",
            modes=(CollectionMode.DAILY,),
            enabled=True,
        ),
    }
    registry.load_sources.return_value = sources
    return registry


@pytest.fixture
def mock_policy_enforcement():
    """Provide a mock policy enforcement service."""
    return Mock(spec=PolicyEnforcement)


def create_policy_decision(
    source_id: str, outcome: PolicyOutcome = PolicyOutcome.PERMIT
) -> PolicyDecision:
    """Create a test policy decision."""
    return PolicyDecision(
        source_id=source_id,
        outcome=outcome,
        reason_code=(
            ReasonCode.PERMITTED
            if outcome == PolicyOutcome.PERMIT
            else ReasonCode.POLICY_NOT_PERMITTED
        ),
        policy_version="test-version",
        evidence_reference="test-evidence",
        limits=None,
        redistribution=None,
    )


def create_job_record(source_id: str, record_id: str) -> JobRecord:
    """Create a test job record."""
    return JobRecord(
        source_record_id=record_id,
        collection_timestamp=datetime.now(timezone.utc).isoformat(),
        provenance=Provenance(
            source_id=source_id,
            source_record_url=f"https://example.com/{record_id}",
            collected_via="public_api",
            policy_version="test-version",
            attribution={"required": False},
            redistribution={"status": "allowed"},
        ),
        title="Test Job",
        organization="Test Org",
        location=None,
        canonical_url=f"https://example.com/{record_id}",
        description=None,
        publication_timestamp=None,
        employment_type=None,
        compensation=None,
        experience=None,
        source_data={},
    )


@pytest.fixture
def fake_clock():
    """Provide a fake clock."""
    return FakeClock()


@pytest.fixture
def mock_source_registry():
    """Provide a mock source registry."""
    registry = Mock(spec=SourceRegistry)
    registry.load_sources.return_value = {
        "source_a": SourceDefinition(
            source_id="source_a",
            adapter_id="api_adapter",
            modes=(CollectionMode.DAILY,),
            enabled=True,
        ),
        "source_b": SourceDefinition(
            source_id="source_b",
            adapter_id="api_adapter",
            modes=(CollectionMode.DAILY,),
            enabled=True,
        ),
        "source_empty": SourceDefinition(
            source_id="source_empty",
            adapter_id="api_adapter",
            modes=(CollectionMode.DAILY,),
            enabled=True,
        ),
    }
    return registry


@pytest.fixture
def mock_policy_enforcement():
    """Provide a mock policy enforcement service."""
    return Mock(spec=PolicyEnforcement)


@pytest.fixture
def mock_state_store():
    """Provide a mock state store."""
    store = Mock(spec=RunStateStore)
    # Mock load_resumable to return None by default
    store.load_resumable.return_value = None
    return store


@pytest.fixture
def mock_findings_store():
    """Provide a mock findings store."""
    store = Mock(spec=FindingsStore)
    store.allocate_run_path.return_value = Mock(findings_path="/tmp/findings.json")
    return store


@pytest.fixture
def mock_normalizer():
    """Provide a mock normalizer."""
    return Mock(spec=RecordNormalizer)


@pytest.fixture
def mock_deduplicator():
    """Provide a mock deduplicator."""
    dedup = Mock(spec=SourceDeduplicator)

    # Mock process_batch to return all records as canonical with no duplicates
    def process_batch(records):
        return DeduplicationResult(
            canonical_records=records,
            duplicate_count=0,
            identity_basis="test",
        )

    dedup.process_batch.side_effect = process_batch
    return dedup


@pytest.fixture
def mock_http_factory():
    """Provide a mock HTTP client factory."""
    return Mock(return_value=Mock())


@pytest.fixture
def orchestrator(
    mock_source_registry,
    mock_policy_enforcement,
    mock_state_store,
    mock_findings_store,
    mock_normalizer,
    mock_deduplicator,
    mock_http_factory,
    fake_clock,
):
    """Provide an orchestrator instance."""
    orch = SourceOrchestrator(
        source_registry=mock_source_registry,
        policy_enforcement=mock_policy_enforcement,
        state_store=mock_state_store,
        findings_store=mock_findings_store,
        normalizer=mock_normalizer,
        deduplicator=mock_deduplicator,
        http_client_factory=mock_http_factory,
        browser_client_factory=None,
        clock=fake_clock,
        max_concurrent_sources=5,
    )
    return orch


@pytest.mark.asyncio
async def test_resume_skips_completed_sources(
    orchestrator, mock_state_store, fake_clock
):
    """Test that resume skips completed sources and only runs incomplete ones."""
    run = CollectionRun(
        run_id="test-run",
        mode=CollectionMode.DAILY,
        status=RunStatus.INTERRUPTED,
        created_at=fake_clock.now(),
        source_ids=("source_a", "source_b"),
    )

    # source_a completed, source_b needs to run
    policy_snap_a = create_policy_snapshot("source_a")
    policy_snap_b = create_policy_snapshot("source_b")

    work_items = {
        "source_a": SourceWorkItem(
            source_id="source_a",
            policy_snapshot=policy_snap_a,
        ),
        "source_b": SourceWorkItem(
            source_id="source_b",
            policy_snapshot=policy_snap_b,
        ),
    }

    plan = PlanResult(run=run, work_items=work_items)

    # Mock resumable state - source_a already completed
    resumable = ResumableRun(
        run=run,
        completed_sources={"source_a"},
        latest_checkpoints={},
        policy_snapshots={"source_a": policy_snap_a, "source_b": policy_snap_b},
    )
    mock_state_store.load_resumable.return_value = resumable

    # Create adapters
    record_b = create_job_record("source_b", "job-b")
    adapter_b = FakeAdapter("source_b", events=[JobCollected(record_b)])

    # Patch _get_adapter - source_a should not be called
    orchestrator._get_adapter = Mock(return_value=adapter_b)

    # Execute with resume
    result = await orchestrator.execute_plan(plan, resume_run_id="test-run")

    # Verify source_a was skipped (adapter not called for it)
    # Only source_b should have been executed
    assert orchestrator._get_adapter.call_count == 1
    orchestrator._get_adapter.assert_called_with("source_b")

    # Verify run completed
    assert result.status in (RunStatus.COMPLETED, RunStatus.COMPLETED_WITH_ERRORS)


@pytest.mark.asyncio
async def test_resume_validates_checkpoint_compatibility(
    orchestrator, mock_state_store, fake_clock
):
    """Test that resume rejects incompatible checkpoint schemas."""
    run = CollectionRun(
        run_id="test-run",
        mode=CollectionMode.DAILY,
        status=RunStatus.INTERRUPTED,
        created_at=fake_clock.now(),
        source_ids=("source_a",),
    )

    policy_snap = create_policy_snapshot("source_a")
    work_items = {
        "source_a": SourceWorkItem(
            source_id="source_a",
            policy_snapshot=policy_snap,
            
        ),
    }

    plan = PlanResult(run=run, work_items=work_items)

    # Create checkpoint with version 1.0, but adapter has version 2.0
    checkpoint = Checkpoint(
        source_id="source_a",
        checkpoint_type=CheckpointType.PAGE,
        checkpoint_value=5,
        schema_version="1.0",
        created_at=fake_clock.now(),
        items_processed=50,
    )

    resumable = ResumableRun(
        run=run,
        completed_sources=set(),
        latest_checkpoints={"source_a": checkpoint},
        policy_snapshots={"source_a": policy_snap},
    )
    mock_state_store.load_resumable.return_value = resumable

    # Adapter with incompatible schema version
    adapter = FakeAdapter("source_a", schema_version="2.0")
    orchestrator._get_adapter = Mock(return_value=adapter)

    # Execute with resume - should result in FAILED status due to checkpoint incompatibility
    result = await orchestrator.execute_plan(plan, resume_run_id="test-run")
    
    # Verify source failed with checkpoint incompatibility
    assert result.status == RunStatus.FAILED
    
    # Verify error was recorded
    progress_calls = [
        call[0][0] for call in mock_state_store.save_source_progress.call_args_list
    ]
    final_progress = progress_calls[-1]
    assert final_progress.status == SourceStatus.FAILED
    # The error message should mention checkpoint incompatibility
    assert any("checkpoint" in str(err.message).lower() or "schema" in str(err.message).lower() 
               for err in final_progress.errors)


@pytest.mark.asyncio
async def test_resume_revalidates_policy(
    orchestrator, mock_state_store, fake_clock
):
    """Test that resume revalidates policy and rejects if no longer permitted."""
    run = CollectionRun(
        run_id="test-run",
        mode=CollectionMode.DAILY,
        status=RunStatus.INTERRUPTED,
        created_at=fake_clock.now(),
        source_ids=("source_a",),
    )

    # Original policy permitted, but current policy does not
    original_snap = create_policy_snapshot("source_a", permit=True)
    current_snap = create_policy_snapshot("source_a", permit=False)

    work_items = {
        "source_a": SourceWorkItem(
            source_id="source_a",
            policy_snapshot=current_snap,  # Now not permitted
            
        ),
    }

    plan = PlanResult(run=run, work_items=work_items)

    resumable = ResumableRun(
        run=run,
        completed_sources=set(),
        latest_checkpoints={},
        policy_snapshots={"source_a": original_snap},
    )
    mock_state_store.load_resumable.return_value = resumable

    # Execute with resume - should raise PolicyViolation
    with pytest.raises(PolicyViolation):
        await orchestrator.execute_plan(plan, resume_run_id="test-run")


@pytest.mark.asyncio
async def test_empty_result_marked_as_empty_unverified(
    orchestrator, mock_state_store, fake_clock
):
    """Test that sources returning no jobs are marked EMPTY_UNVERIFIED."""
    run = CollectionRun(
        run_id="test-run",
        mode=CollectionMode.DAILY,
        status=RunStatus.QUEUED,
        created_at=fake_clock.now(),
        source_ids=("source_empty",),
    )

    policy_snap = create_policy_snapshot("source_empty")
    work_items = {
        "source_empty": SourceWorkItem(
            source_id="source_empty",
            policy_snapshot=policy_snap,
            
        ),
    }

    plan = PlanResult(run=run, work_items=work_items)

    # Adapter emits EmptyObserved but no JobCollected events
    adapter = FakeAdapter(
        "source_empty", events=[EmptyObserved("No jobs available today")]
    )
    orchestrator._get_adapter = Mock(return_value=adapter)

    # Execute
    result = await orchestrator.execute_plan(plan)

    # Verify source is marked as EMPTY_UNVERIFIED
    progress_calls = [
        call[0][0] for call in mock_state_store.save_source_progress.call_args_list
    ]
    final_progress = progress_calls[-1]
    assert final_progress.status == SourceStatus.EMPTY_UNVERIFIED
    assert final_progress.metrics.jobs == 0


@pytest.mark.asyncio
async def test_checkpoint_persisted_and_passed_to_context(
    orchestrator, mock_state_store, fake_clock
):
    """Test that checkpoints are persisted and passed to adapter context on resume."""
    run = CollectionRun(
        run_id="test-run",
        mode=CollectionMode.DAILY,
        status=RunStatus.INTERRUPTED,
        created_at=fake_clock.now(),
        source_ids=("source_a",),
    )

    policy_snap = create_policy_snapshot("source_a")
    work_items = {
        "source_a": SourceWorkItem(
            source_id="source_a",
            policy_snapshot=policy_snap,
            
        ),
    }

    plan = PlanResult(run=run, work_items=work_items)

    # Create checkpoint from previous run
    previous_checkpoint = Checkpoint(
        source_id="source_a",
        checkpoint_type=CheckpointType.PAGE,
        checkpoint_value=3,
        schema_version="1.0",
        created_at=fake_clock.now(),
        items_processed=30,
    )

    resumable = ResumableRun(
        run=run,
        completed_sources=set(),
        latest_checkpoints={"source_a": previous_checkpoint},
        policy_snapshots={"source_a": policy_snap},
    )
    mock_state_store.load_resumable.return_value = resumable

    # Create adapter that will receive the checkpoint
    record = create_job_record("source_a", "job-1")
    new_checkpoint = Checkpoint(
        source_id="source_a",
        checkpoint_type=CheckpointType.PAGE,
        checkpoint_value=4,
        schema_version="1.0",
        created_at=fake_clock.now(),
        items_processed=40,
    )
    adapter = FakeAdapter(
        "source_a",
        events=[JobCollected(record), CheckpointCompleted(new_checkpoint)],
        schema_version="1.0",
    )
    orchestrator._get_adapter = Mock(return_value=adapter)

    # Capture the context passed to adapter
    collected_contexts = []
    original_collect = adapter.collect

    def capture_collect(context):
        collected_contexts.append(context)
        return original_collect(context)

    adapter.collect = capture_collect

    # Execute with resume
    result = await orchestrator.execute_plan(plan, resume_run_id="test-run")

    # Verify checkpoint was passed to adapter
    assert len(collected_contexts) == 1
    context = collected_contexts[0]
    assert context.checkpoint == previous_checkpoint
    assert context.checkpoint.checkpoint_value == 3

    # Verify new checkpoint was saved
    checkpoint_calls = mock_state_store.save_checkpoint.call_args_list
    assert len(checkpoint_calls) == 1
    saved_checkpoint = checkpoint_calls[0][0][0]
    assert saved_checkpoint.checkpoint_value == 4


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
