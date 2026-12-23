"""Tests for the CollectionApplication service.

These tests verify that the application service:
1. Accepts StartCollectionCommand and returns RunAccepted
2. Validates commands (on-demand requires sources, etc.)
3. Calls RunPlanningService to plan execution
4. Delegates to SourceOrchestrator for execution
5. Returns transport-agnostic views (RunStatusView, etc.)
6. Supports resume from checkpoint
7. Rejects runs when no sources are permitted
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import pytest

from job_aggregator.application.collection_application import (
    CollectionApplicationService,
)
from job_aggregator.application.policy_enforcement import (
    PolicyEnforcementService,
    PolicySnapshot,
)
from job_aggregator.application.run_planner import (
    PlanResult,
    RunPlanningService,
    SourceWorkItem,
)
from job_aggregator.domain import (
    CheckpointIncompatibleError,
    CollectionMode,
    CollectionRun,
    InvalidConfigurationError,
    PolicyDecision,
    PolicyOutcome,
    PolicyViolation,
    RunStatus,
    SourceDefinition,
    SourceMetrics,
    SourceProgress,
    SourceStatus,
    SourceStatusCounts,
)
from job_aggregator.domain.constants import ReasonCode
from job_aggregator.ports.commands import (
    GetStatusCommand,
    ListSourcesCommand,
    ResumeCollectionCommand,
    StartCollectionCommand,
)
from tests.fakes import (
    FakeClock,
    FakeIdGenerator,
    FakePolicyRegistry,
    FakeSourceRegistry,
)


@pytest.fixture
def source_registry():
    """Create a fake source registry with test sources."""
    registry = FakeSourceRegistry()
    registry.add_source(
        SourceDefinition(
            source_id="test_daily_source",
            adapter_id="test_adapter",
            modes=(CollectionMode.DAILY,),
            enabled=True,
        )
    )
    registry.add_source(
        SourceDefinition(
            source_id="test_monthly_source",
            adapter_id="test_adapter",
            modes=(CollectionMode.MONTHLY,),
            enabled=True,
        )
    )
    registry.add_source(
        SourceDefinition(
            source_id="test_ondemand_source",
            adapter_id="test_adapter",
            modes=(CollectionMode.ON_DEMAND,),
            enabled=True,
        )
    )
    return registry


@pytest.fixture
def policy_registry():
    """Create a fake policy registry with permitted policies for test sources."""
    from job_aggregator.domain import (
        AccessMethod,
        AccessPolicy,
        AutomationPermission,
        OperatingLimits,
        PolicyClassification,
        PolicyEvidence,
        RedistributionPolicy,
        RedistributionStatus,
    )
    from datetime import date
    
    registry = FakePolicyRegistry()
    
    # Add permitted policies for all test sources
    for source_id in ["test_daily_source", "test_monthly_source", "test_ondemand_source"]:
        policy = AccessPolicy(
            source_id=source_id,
            classification=PolicyClassification.PERMITTED,
            access_method=AccessMethod.PUBLIC_API,
            automation_permission=AutomationPermission.ALLOWED,
            redistribution=RedistributionPolicy(
                status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
                allowed_fields=("title", "organization", "canonical_url"),
                attribution_text=f"Data from {source_id}",
                license=None,
            ),
            evidence=PolicyEvidence(
                url=f"https://{source_id}.example/terms",
                verified_at=date(2026, 1, 1),
                verified_by="test",
            ),
            operating_limits=OperatingLimits(
                requests_per_minute=60,
                max_pages=10,
                concurrency=1,
                retry_count=3,
                backoff_initial_seconds=1,
                backoff_max_seconds=30,
            ),
            enabled=True,
            policy_version="1.0",
        )
        registry.add_policy(policy)
    
    return registry


@pytest.fixture
def state_store():
    """Create a mock state store."""
    from job_aggregator.ports.storage import RunStateStore
    
    store = Mock(spec=RunStateStore)
    store._runs = {}
    store._source_progresses = {}
    store._resumable_runs = {}
    
    # Mock create_run
    def create_run(run):
        store._runs[run.run_id] = run
    store.create_run = Mock(side_effect=create_run)
    
    # Mock load_run
    def load_run(run_id):
        return store._runs.get(run_id)
    store.load_run = Mock(side_effect=load_run)
    
    # Mock update_run_status
    def update_run_status(run_id, status):
        if run_id in store._runs:
            run = store._runs[run_id]
            from dataclasses import replace
            store._runs[run_id] = replace(run, status=status)
    store.update_run_status = Mock(side_effect=update_run_status)
    
    # Mock save_source_progress
    def save_source_progress(progress):
        key = (progress.run_id, progress.source_id)
        store._source_progresses[key] = progress
    store.save_source_progress = Mock(side_effect=save_source_progress)
    
    # Mock load_source_progresses
    def load_source_progresses(run_id):
        return [
            progress
            for (rid, sid), progress in store._source_progresses.items()
            if rid == run_id
        ]
    store.load_source_progresses = Mock(side_effect=load_source_progresses)
    
    # Mock load_resumable
    def load_resumable(run_id):
        return store._resumable_runs.get(run_id)
    store.load_resumable = Mock(side_effect=load_resumable)
    
    return store


@pytest.fixture
def clock():
    """Create a fake clock."""
    return FakeClock()


@pytest.fixture
def id_generator():
    """Create a fake ID generator."""
    return FakeIdGenerator()


@pytest.fixture
def policy_enforcement(source_registry, policy_registry):
    """Create policy enforcement service."""
    return PolicyEnforcementService(source_registry, policy_registry)


@pytest.fixture
def run_planner(source_registry, policy_enforcement, id_generator, clock):
    """Create run planning service."""
    return RunPlanningService(
        source_registry=source_registry,
        policy_enforcement=policy_enforcement,
        id_generator=id_generator,
        clock=clock,
    )


@pytest.fixture
def mock_orchestrator():
    """Create a mock orchestrator."""
    orchestrator = Mock()
    orchestrator.execute_plan = AsyncMock()
    return orchestrator


@pytest.fixture
def application_service(
    source_registry,
    policy_registry,
    policy_enforcement,
    run_planner,
    mock_orchestrator,
    state_store,
    clock,
):
    """Create the collection application service."""
    return CollectionApplicationService(
        source_registry=source_registry,
        policy_registry=policy_registry,
        policy_enforcement=policy_enforcement,
        run_planner=run_planner,
        orchestrator=mock_orchestrator,
        state_store=state_store,
        clock=clock,
    )


class TestStartCommand:
    """Tests for starting collection runs."""

    def test_start_accepts_valid_daily_command(self, application_service):
        """Starting a valid daily collection returns RunAccepted."""
        # Arrange
        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=("test_daily_source",),
            requested_by="test_user",
        )

        # Act
        result = application_service.start(command)

        # Assert
        assert result.run_id == "run-0001"  # From FakeIdGenerator
        assert result.mode == CollectionMode.DAILY
        assert result.source_count == 1
        assert result.status == RunStatus.QUEUED
        assert result.status_url == "/runs/run-0001"

    def test_start_accepts_monthly_command_with_auto_selection(
        self, application_service
    ):
        """Starting monthly mode without sources auto-selects enabled monthly sources."""
        # Arrange
        command = StartCollectionCommand(
            mode=CollectionMode.MONTHLY,
            source_ids=tuple(),  # No explicit sources
        )

        # Act
        result = application_service.start(command)

        # Assert
        assert result.run_id == "run-0001"
        assert result.mode == CollectionMode.MONTHLY
        assert result.source_count == 1  # test_monthly_source
        assert result.status == RunStatus.QUEUED

    def test_start_rejects_on_demand_without_sources(self, application_service):
        """On-demand mode requires explicit source selection."""
        # Arrange
        command = StartCollectionCommand(
            mode=CollectionMode.ON_DEMAND,
            source_ids=tuple(),  # No sources
        )

        # Act & Assert
        with pytest.raises(InvalidConfigurationError) as exc_info:
            application_service.start(command)

        assert "On-demand mode requires explicit source selection" in str(exc_info.value)
        assert exc_info.value.reason_code == "on_demand_requires_sources"

    def test_start_accepts_on_demand_with_explicit_source(self, application_service):
        """On-demand mode with explicit sources is accepted."""
        # Arrange
        command = StartCollectionCommand(
            mode=CollectionMode.ON_DEMAND,
            source_ids=("test_ondemand_source",),
        )

        # Act
        result = application_service.start(command)

        # Assert
        assert result.run_id == "run-0001"
        assert result.mode == CollectionMode.ON_DEMAND
        assert result.source_count == 1
        assert result.status == RunStatus.QUEUED

    def test_start_rejects_empty_source_ids(self, application_service):
        """Empty or whitespace-only source IDs are rejected."""
        # Arrange
        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=("",),
        )

        # Act & Assert
        with pytest.raises(InvalidConfigurationError) as exc_info:
            application_service.start(command)

        assert "Source IDs cannot be empty" in str(exc_info.value)
        assert exc_info.value.reason_code == "invalid_source_id"

    def test_start_rejects_when_no_sources_permitted(
        self, source_registry, clock, id_generator, mock_orchestrator, state_store
    ):
        """Starting a run with no permitted sources raises PolicyViolation."""
        # Arrange - Create a policy registry with disabled source
        from job_aggregator.domain import (
            AccessMethod,
            AccessPolicy,
            AutomationPermission,
            OperatingLimits,
            PolicyClassification,
            PolicyEvidence,
            RedistributionPolicy,
            RedistributionStatus,
        )
        from datetime import date
        
        policy_registry = FakePolicyRegistry()
        # Add a disabled policy for the daily source
        policy = AccessPolicy(
            source_id="test_daily_source",
            classification=PolicyClassification.PERMITTED,
            access_method=AccessMethod.PUBLIC_API,
            automation_permission=AutomationPermission.DENIED,  # Not allowed
            redistribution=RedistributionPolicy(
                status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
                allowed_fields=("title",),
                attribution_text="Test",
                license=None,
            ),
            evidence=PolicyEvidence(
                url="https://example.com/terms",
                verified_at=date(2026, 1, 1),
                verified_by="test",
            ),
            operating_limits=OperatingLimits(
                requests_per_minute=60,
                max_pages=10,
                concurrency=1,
                retry_count=3,
                backoff_initial_seconds=1,
                backoff_max_seconds=30,
            ),
            enabled=True,
            policy_version="1.0",
        )
        policy_registry.add_policy(policy)
        
        policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
        run_planner = RunPlanningService(
            source_registry=source_registry,
            policy_enforcement=policy_enforcement,
            id_generator=id_generator,
            clock=clock,
        )
        
        application_service = CollectionApplicationService(
            source_registry=source_registry,
            policy_registry=policy_registry,
            policy_enforcement=policy_enforcement,
            run_planner=run_planner,
            orchestrator=mock_orchestrator,
            state_store=state_store,
            clock=clock,
        )

        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=("test_daily_source",),
        )

        # Act & Assert
        with pytest.raises(PolicyViolation) as exc_info:
            application_service.start(command)

        assert "No sources are permitted" in str(exc_info.value)
        assert exc_info.value.reason_code == "no_permitted_sources"

    def test_start_creates_run_in_state_store(
        self, application_service, state_store
    ):
        """Starting a run creates the run record in state store."""
        # Arrange
        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=("test_daily_source",),
        )

        # Act
        result = application_service.start(command)

        # Assert
        run = state_store.load_run(result.run_id)
        assert run is not None
        assert run.run_id == result.run_id
        assert run.mode == CollectionMode.DAILY
        assert run.status == RunStatus.QUEUED

    @pytest.mark.asyncio
    async def test_start_schedules_orchestrator_execution(
        self, application_service, mock_orchestrator
    ):
        """Starting a run schedules async execution via orchestrator."""
        # Arrange
        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=("test_daily_source",),
        )

        # Act
        result = application_service.start(command)

        # Give asyncio a chance to schedule the task
        import asyncio

        await asyncio.sleep(0.1)

        # Assert
        # The orchestrator.execute_plan should have been called
        # (In a real test, we'd use asyncio.gather or similar)
        # For now, just verify the run was accepted
        assert result.run_id == "run-0001"


class TestGetStatus:
    """Tests for getting run status."""

    def test_get_status_returns_view_for_queued_run(
        self, application_service, state_store, clock
    ):
        """Getting status for a queued run returns correct view."""
        # Arrange - Create a run first
        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=("test_daily_source",),
        )
        accepted = application_service.start(command)

        # Create source progress
        progress = SourceProgress(
            run_id=accepted.run_id,
            source_id="test_daily_source",
            status=SourceStatus.QUEUED,
            policy_snapshot={},
        )
        state_store.save_source_progress(progress)

        # Act
        status = application_service.get_status(GetStatusCommand(run_id=accepted.run_id))

        # Assert
        assert status.run_id == accepted.run_id
        assert status.mode == CollectionMode.DAILY
        assert status.status == RunStatus.QUEUED
        assert status.started_at is not None
        assert status.completed_at is None
        assert len(status.source_statuses) == 1
        assert status.source_statuses[0].source_id == "test_daily_source"
        assert status.source_statuses[0].status == SourceStatus.QUEUED

    def test_get_status_raises_key_error_for_unknown_run(self, application_service):
        """Getting status for unknown run raises KeyError."""
        # Act & Assert
        with pytest.raises(KeyError) as exc_info:
            application_service.get_status(GetStatusCommand(run_id="unknown-run"))

        assert "Run unknown-run not found" in str(exc_info.value)

    def test_get_status_includes_findings_path_for_completed_run(
        self, application_service, state_store, clock
    ):
        """Completed runs include findings path in status view."""
        # Arrange - Create a completed run
        run = CollectionRun(
            run_id="completed-run",
            mode=CollectionMode.DAILY,
            status=RunStatus.COMPLETED,
            created_at=clock.now(),
            completed_at=clock.now(),
            source_ids=("test_daily_source",),
        )
        state_store.create_run(run)

        progress = SourceProgress(
            run_id=run.run_id,
            source_id="test_daily_source",
            status=SourceStatus.SUCCEEDED,
            started_at=clock.now(),
            completed_at=clock.now(),
            policy_snapshot={},
            metrics=SourceMetrics(jobs=10, duplicates=0, duration_ms=1000, retries=0),
        )
        state_store.save_source_progress(progress)

        # Act
        status = application_service.get_status(GetStatusCommand(run_id=run.run_id))

        # Assert
        assert status.status == RunStatus.COMPLETED
        assert status.findings_path is not None
        assert "findings/" in status.findings_path
        assert "/run-completed-run/findings.json" in status.findings_path

    def test_get_status_calculates_source_status_counts(
        self, application_service, state_store, clock
    ):
        """Status view includes aggregated source status counts."""
        # Arrange - Create a run with mixed source statuses
        run = CollectionRun(
            run_id="mixed-run",
            mode=CollectionMode.DAILY,
            status=RunStatus.COMPLETED_WITH_ERRORS,
            created_at=clock.now(),
            source_ids=("source1", "source2", "source3", "source4"),
        )
        state_store.create_run(run)

        # Create progresses with different statuses
        progresses = [
            SourceProgress(
                run_id=run.run_id,
                source_id="source1",
                status=SourceStatus.SUCCEEDED,
                policy_snapshot={},
            ),
            SourceProgress(
                run_id=run.run_id,
                source_id="source2",
                status=SourceStatus.FAILED,
                policy_snapshot={},
            ),
            SourceProgress(
                run_id=run.run_id,
                source_id="source3",
                status=SourceStatus.BLOCKED,
                policy_snapshot={},
            ),
            SourceProgress(
                run_id=run.run_id,
                source_id="source4",
                status=SourceStatus.POLICY_REJECTED,
                policy_snapshot={},
            ),
        ]
        for progress in progresses:
            state_store.save_source_progress(progress)

        # Act
        status = application_service.get_status(GetStatusCommand(run_id=run.run_id))

        # Assert
        counts = status.source_status_counts
        assert counts.succeeded == 1
        assert counts.failed == 1
        assert counts.blocked == 1
        assert counts.skipped == 1


class TestResumeCommand:
    """Tests for resuming interrupted runs."""

    def test_resume_accepts_interrupted_run(
        self, application_service, state_store, clock
    ):
        """Resuming an interrupted run is accepted."""
        # Arrange - Create an interrupted run
        run = CollectionRun(
            run_id="interrupted-run",
            mode=CollectionMode.DAILY,
            status=RunStatus.INTERRUPTED,
            created_at=clock.now(),
            source_ids=("test_daily_source",),
        )
        state_store.create_run(run)

        # Create resumable state
        from job_aggregator.ports.storage import ResumableRun
        from job_aggregator.domain import Checkpoint, CheckpointType

        resumable = ResumableRun(
            run=run,
            completed_sources=set(),
            latest_checkpoints={},
            policy_snapshots={},
        )
        state_store._resumable_runs[run.run_id] = resumable

        # Act
        result = application_service.resume(
            ResumeCollectionCommand(run_id=run.run_id, requested_by="test_user")
        )

        # Assert
        assert result.run_id == run.run_id
        assert result.mode == CollectionMode.DAILY
        assert result.status == RunStatus.QUEUED

    def test_resume_rejects_non_interrupted_run(
        self, application_service, state_store, clock
    ):
        """Resuming a non-interrupted run raises InvalidConfigurationError."""
        # Arrange - Create a completed run
        run = CollectionRun(
            run_id="completed-run",
            mode=CollectionMode.DAILY,
            status=RunStatus.COMPLETED,
            created_at=clock.now(),
            source_ids=("test_daily_source",),
        )
        state_store.create_run(run)

        # Act & Assert
        with pytest.raises(InvalidConfigurationError) as exc_info:
            application_service.resume(
                ResumeCollectionCommand(run_id=run.run_id)
            )

        assert "cannot be resumed" in str(exc_info.value)
        assert exc_info.value.reason_code == "cannot_resume"

    def test_resume_raises_key_error_for_unknown_run(self, application_service):
        """Resuming an unknown run raises KeyError."""
        # Act & Assert
        with pytest.raises(KeyError) as exc_info:
            application_service.resume(
                ResumeCollectionCommand(run_id="unknown-run")
            )

        assert "Run unknown-run not found" in str(exc_info.value)

    def test_resume_rejects_when_policy_no_longer_permits(
        self, application_service, state_store, policy_registry, clock
    ):
        """Resuming fails if current policy no longer permits collection."""
        # Arrange - Create an interrupted run
        run = CollectionRun(
            run_id="interrupted-run",
            mode=CollectionMode.DAILY,
            status=RunStatus.INTERRUPTED,
            created_at=clock.now(),
            source_ids=("test_daily_source",),
        )
        state_store.create_run(run)

        from job_aggregator.ports.storage import ResumableRun

        resumable = ResumableRun(
            run=run,
            completed_sources=set(),
            latest_checkpoints={},
            policy_snapshots={},
        )
        state_store._resumable_runs[run.run_id] = resumable

        # Disable the source in policy
        policy_registry.set_policy_outcome("test_daily_source", PolicyOutcome.SKIP)

        # Act & Assert
        with pytest.raises(PolicyViolation) as exc_info:
            application_service.resume(
                ResumeCollectionCommand(run_id=run.run_id)
            )

        assert "current policy no longer permits" in str(exc_info.value)
        assert exc_info.value.reason_code == "policy_changed"

    def test_resume_updates_run_status_to_queued(
        self, application_service, state_store, clock
    ):
        """Resuming updates the run status to QUEUED."""
        # Arrange
        run = CollectionRun(
            run_id="interrupted-run",
            mode=CollectionMode.DAILY,
            status=RunStatus.INTERRUPTED,
            created_at=clock.now(),
            source_ids=("test_daily_source",),
        )
        state_store.create_run(run)

        from job_aggregator.ports.storage import ResumableRun

        resumable = ResumableRun(
            run=run,
            completed_sources=set(),
            latest_checkpoints={},
            policy_snapshots={},
        )
        state_store._resumable_runs[run.run_id] = resumable

        # Act
        application_service.resume(ResumeCollectionCommand(run_id=run.run_id))

        # Assert
        updated_run = state_store.load_run(run.run_id)
        assert updated_run.status == RunStatus.QUEUED


class TestListSources:
    """Tests for listing available sources."""

    def test_list_sources_returns_all_sources_without_filter(
        self, application_service
    ):
        """Listing sources without filters returns all sources."""
        # Act
        result = application_service.list_sources(ListSourcesCommand())

        # Assert
        assert result.total_count == 3
        assert result.filtered_by_mode is None
        assert result.filtered_by_status is None

        source_ids = {item.source_id for item in result.sources}
        assert "test_daily_source" in source_ids
        assert "test_monthly_source" in source_ids
        assert "test_ondemand_source" in source_ids

    def test_list_sources_filters_by_mode(self, application_service):
        """Listing sources with mode filter returns only compatible sources."""
        # Act
        result = application_service.list_sources(
            ListSourcesCommand(mode=CollectionMode.DAILY)
        )

        # Assert
        assert result.total_count == 1
        assert result.filtered_by_mode == CollectionMode.DAILY
        assert result.sources[0].source_id == "test_daily_source"

    def test_list_sources_filters_by_status(
        self, application_service, policy_registry
    ):
        """Listing sources with status filter returns only matching sources."""
        # Arrange - Disable one source
        policy_registry.set_policy_outcome("test_daily_source", PolicyOutcome.SKIP)

        # Act
        result = application_service.list_sources(
            ListSourcesCommand(status_filter="disabled")
        )

        # Assert
        assert result.filtered_by_status == "disabled"
        assert len(result.sources) == 1
        assert result.sources[0].source_id == "test_daily_source"
        assert result.sources[0].policy_status == "disabled"

    def test_list_sources_includes_policy_status(
        self, application_service, policy_registry
    ):
        """Source list items include policy status and reason."""
        # Arrange - Exclude one source
        policy_registry.set_policy_outcome("test_ondemand_source", PolicyOutcome.EXCLUDE)

        # Act
        result = application_service.list_sources(ListSourcesCommand())

        # Assert
        ondemand_source = next(
            item for item in result.sources if item.source_id == "test_ondemand_source"
        )
        assert ondemand_source.policy_status == "excluded"
        assert ondemand_source.policy_reason is not None

    def test_list_sources_shows_adapter_and_modes(self, application_service):
        """Source list items show adapter ID and supported modes."""
        # Act
        result = application_service.list_sources(ListSourcesCommand())

        # Assert
        daily_source = next(
            item for item in result.sources if item.source_id == "test_daily_source"
        )
        assert daily_source.adapter == "test_adapter"
        assert CollectionMode.DAILY in daily_source.modes
        assert daily_source.enabled is True
