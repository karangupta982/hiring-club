"""Tests for framework-neutral REST handler.

This module tests the REST transport logic without framework dependencies.
It verifies request parsing, command construction, view-to-response mapping,
error handling, and HTTP status codes.
"""

from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from job_aggregator.domain import (
    CollectionMode,
    InvalidConfigurationError,
    PolicyViolation,
    RunStatus,
    SourceStatus,
    SourceStatusCounts,
)
from job_aggregator.ports.commands import (
    GetStatusCommand,
    ListSourcesCommand,
    ResumeCollectionCommand,
    StartCollectionCommand,
)
from job_aggregator.ports.views import (
    RunAccepted,
    RunStatusView,
    SourceListItem,
    SourceListView,
    SourceStatusView,
)
from job_aggregator.transports.rest_handler import (
    RestHandler,
    RestResumeRequest,
    RestSourceItem,
    RestStartRequest,
)


# ============================================================================
# Fixtures
# ============================================================================


@pytest.fixture
def mock_application():
    """Mock CollectionApplication service."""
    return Mock()


@pytest.fixture
def handler(mock_application):
    """REST handler with mock application."""
    return RestHandler(application=mock_application, base_url="/internal/v1")


# ============================================================================
# POST /internal/v1/runs - Start Collection
# ============================================================================


def test_start_collection_on_demand_success(handler, mock_application):
    """Test starting on-demand collection returns 202 with run details."""
    # Arrange
    request = RestStartRequest(
        mode="on_demand",
        source_ids=["example_source"],
        requested_by="test-user",
    )

    mock_application.start.return_value = RunAccepted(
        run_id="run-001",
        mode=CollectionMode.ON_DEMAND,
        source_count=1,
        status=RunStatus.QUEUED,
    )

    # Act
    response, status_code = handler.start_collection(request)

    # Assert
    assert status_code == 202
    assert response.run_id == "run-001"
    assert response.mode == "on_demand"
    assert response.source_count == 1
    assert response.status == "queued"
    assert response.status_url == "/internal/v1/runs/run-001"

    # Verify command construction
    call_args = mock_application.start.call_args[0][0]
    assert isinstance(call_args, StartCollectionCommand)
    assert call_args.mode == CollectionMode.ON_DEMAND
    assert call_args.source_ids == ("example_source",)
    assert call_args.requested_by == "test-user"


def test_start_collection_daily_mode_success(handler, mock_application):
    """Test starting daily collection with multiple sources."""
    # Arrange
    request = RestStartRequest(
        mode="daily",
        source_ids=["source_a", "source_b"],
        requested_by="scheduler",
    )

    mock_application.start.return_value = RunAccepted(
        run_id="run-002",
        mode=CollectionMode.DAILY,
        source_count=2,
        status=RunStatus.RUNNING,
    )

    # Act
    response, status_code = handler.start_collection(request)

    # Assert
    assert status_code == 202
    assert response.mode == "daily"
    assert response.source_count == 2
    assert response.status == "running"


def test_start_collection_invalid_mode(handler, mock_application):
    """Test starting collection with invalid mode raises ValueError."""
    # Arrange
    request = RestStartRequest(
        mode="invalid_mode",
        source_ids=["source_a"],
    )

    # Act & Assert
    with pytest.raises(ValueError, match="Invalid collection mode"):
        handler.start_collection(request)

    mock_application.start.assert_not_called()


def test_start_collection_on_demand_requires_sources(handler, mock_application):
    """Test on-demand mode without sources raises ValueError."""
    # Arrange
    request = RestStartRequest(
        mode="on_demand",
        source_ids=[],
    )

    # Act & Assert
    with pytest.raises(ValueError, match="requires explicit source selection"):
        handler.start_collection(request)

    mock_application.start.assert_not_called()


def test_start_collection_company_ats_with_file(handler, mock_application):
    """Test starting company ATS collection with companies file."""
    # Arrange
    request = RestStartRequest(
        mode="company_ats",
        source_ids=[],
        companies_file_path="/path/to/companies.md",
    )

    mock_application.start.return_value = RunAccepted(
        run_id="run-003",
        mode=CollectionMode.COMPANY_ATS,
        source_count=5,
        status=RunStatus.QUEUED,
    )

    # Act
    response, status_code = handler.start_collection(request)

    # Assert
    assert status_code == 202
    call_args = mock_application.start.call_args[0][0]
    assert call_args.companies_file_path == "/path/to/companies.md"


def test_start_collection_policy_violation_propagates(handler, mock_application):
    """Test policy violation from application propagates to caller."""
    # Arrange
    request = RestStartRequest(
        mode="daily",
        source_ids=["excluded_source"],
    )

    mock_application.start.side_effect = PolicyViolation(
        "Source is excluded from collection"
    )

    # Act & Assert
    with pytest.raises(PolicyViolation):
        handler.start_collection(request)


# ============================================================================
# GET /internal/v1/runs/{run_id} - Get Run Status
# ============================================================================


def test_get_run_status_success(handler, mock_application):
    """Test getting run status returns 200 with full details."""
    # Arrange
    run_id = "run-001"
    started = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    completed = datetime(2026, 1, 1, 0, 2, 0, tzinfo=timezone.utc)

    mock_application.get_status.return_value = RunStatusView(
        run_id=run_id,
        mode=CollectionMode.DAILY,
        status=RunStatus.COMPLETED,
        started_at=started,
        completed_at=completed,
        source_status_counts=SourceStatusCounts(
            succeeded=2,
            failed=1,
            blocked=0,
            skipped=0,
        ),
        source_statuses=[
            SourceStatusView(
                source_id="source_a",
                status=SourceStatus.SUCCEEDED,
                reason=None,
                jobs_collected=10,
                duplicates_found=2,
                duration_ms=1200,
                retries=0,
                errors=[],
            ),
            SourceStatusView(
                source_id="source_b",
                status=SourceStatus.FAILED,
                reason="Connection timeout",
                jobs_collected=0,
                duplicates_found=0,
                duration_ms=5000,
                retries=3,
                errors=["timeout_error"],
            ),
        ],
        findings_path="findings/2026-01-01/run-001/findings.json",
    )

    # Act
    response, status_code = handler.get_run_status(run_id)

    # Assert
    assert status_code == 200
    assert response.run_id == run_id
    assert response.mode == "daily"
    assert response.status == "completed"
    assert response.started_at == "2026-01-01T00:00:00Z"
    assert response.completed_at == "2026-01-01T00:02:00Z"
    assert response.source_status_counts == {
        "succeeded": 2,
        "succeeded_empty": 0,
        "failed": 1,
        "blocked": 0,
        "skipped": 0,
    }
    assert len(response.source_statuses) == 2
    assert response.source_statuses[0].source_id == "source_a"
    assert response.source_statuses[0].jobs_collected == 10
    assert response.source_statuses[1].status == "failed"
    assert response.findings_path == "findings/2026-01-01/run-001/findings.json"

    # Verify command construction
    call_args = mock_application.get_status.call_args[0][0]
    assert isinstance(call_args, GetStatusCommand)
    assert call_args.run_id == run_id


def test_get_run_status_running_no_completion(handler, mock_application):
    """Test getting status of running collection with no completed_at."""
    # Arrange
    run_id = "run-002"
    started = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)

    mock_application.get_status.return_value = RunStatusView(
        run_id=run_id,
        mode=CollectionMode.ON_DEMAND,
        status=RunStatus.RUNNING,
        started_at=started,
        completed_at=None,
        source_status_counts=SourceStatusCounts(
            succeeded=0,
            failed=0,
            blocked=0,
            skipped=0,
        ),
        source_statuses=[],
        findings_path=None,
    )

    # Act
    response, status_code = handler.get_run_status(run_id)

    # Assert
    assert status_code == 200
    assert response.status == "running"
    assert response.completed_at is None
    assert response.findings_path is None


def test_get_run_status_not_found(handler, mock_application):
    """Test getting status of unknown run raises KeyError."""
    # Arrange
    mock_application.get_status.side_effect = KeyError("Run not found")

    # Act & Assert
    with pytest.raises(KeyError):
        handler.get_run_status("unknown-run")


# ============================================================================
# POST /internal/v1/runs/{run_id}/resume - Resume Collection
# ============================================================================


def test_resume_collection_success(handler, mock_application):
    """Test resuming collection returns 202 with updated status."""
    # Arrange
    run_id = "run-001"
    request = RestResumeRequest(requested_by="operator")

    mock_application.resume.return_value = RunAccepted(
        run_id=run_id,
        mode=CollectionMode.MONTHLY,
        source_count=3,
        status=RunStatus.RUNNING,
    )

    # Act
    response, status_code = handler.resume_collection(run_id, request)

    # Assert
    assert status_code == 202
    assert response.run_id == run_id
    assert response.mode == "monthly"
    assert response.source_count == 3
    assert response.status == "running"
    assert response.status_url == "/internal/v1/runs/run-001"

    # Verify command construction
    call_args = mock_application.resume.call_args[0][0]
    assert isinstance(call_args, ResumeCollectionCommand)
    assert call_args.run_id == run_id
    assert call_args.requested_by == "operator"


def test_resume_collection_without_request_body(handler, mock_application):
    """Test resuming collection without request body."""
    # Arrange
    run_id = "run-002"

    mock_application.resume.return_value = RunAccepted(
        run_id=run_id,
        mode=CollectionMode.DAILY,
        source_count=1,
        status=RunStatus.RUNNING,
    )

    # Act
    response, status_code = handler.resume_collection(run_id, None)

    # Assert
    assert status_code == 202
    call_args = mock_application.resume.call_args[0][0]
    assert call_args.requested_by is None


def test_resume_collection_not_found(handler, mock_application):
    """Test resuming unknown run raises KeyError."""
    # Arrange
    mock_application.resume.side_effect = KeyError("Run not found")

    # Act & Assert
    with pytest.raises(KeyError):
        handler.resume_collection("unknown-run")


def test_resume_collection_checkpoint_incompatible(handler, mock_application):
    """Test resuming with incompatible checkpoint propagates error."""
    # Arrange
    from job_aggregator.domain import CheckpointIncompatibleError

    mock_application.resume.side_effect = CheckpointIncompatibleError(
        "Checkpoint schema mismatch"
    )

    # Act & Assert
    with pytest.raises(CheckpointIncompatibleError):
        handler.resume_collection("run-001")


# ============================================================================
# GET /internal/v1/sources - List Sources
# ============================================================================


def test_list_sources_no_filters(handler, mock_application):
    """Test listing all sources without filters."""
    # Arrange
    mock_application.list_sources.return_value = SourceListView(
        sources=[
            SourceListItem(
                source_id="source_a",
                adapter="api_adapter",
                modes=(CollectionMode.DAILY,),
                enabled=True,
                policy_status="permitted",
                policy_reason=None,
            ),
            SourceListItem(
                source_id="source_b",
                adapter="rss_adapter",
                modes=(CollectionMode.DAILY, CollectionMode.MONTHLY),
                enabled=False,
                policy_status="disabled",
                policy_reason="Missing verification evidence",
            ),
        ],
        total_count=2,
        filtered_by_mode=None,
        filtered_by_status=None,
    )

    # Act
    response, status_code = handler.list_sources()

    # Assert
    assert status_code == 200
    assert len(response.sources) == 2
    assert response.total_count == 2
    assert response.filtered_by_mode is None
    assert response.filtered_by_status is None

    # Check first source
    assert response.sources[0].source_id == "source_a"
    assert response.sources[0].modes == ["daily"]
    assert response.sources[0].enabled is True
    assert response.sources[0].policy_status == "permitted"

    # Check second source
    assert response.sources[1].source_id == "source_b"
    assert response.sources[1].modes == ["daily", "monthly"]
    assert response.sources[1].policy_reason == "Missing verification evidence"


def test_list_sources_with_mode_filter(handler, mock_application):
    """Test listing sources filtered by mode."""
    # Arrange
    mock_application.list_sources.return_value = SourceListView(
        sources=[
            SourceListItem(
                source_id="daily_source",
                adapter="daily_adapter",
                modes=(CollectionMode.DAILY,),
                enabled=True,
                policy_status="permitted",
                policy_reason=None,
            ),
        ],
        total_count=1,
        filtered_by_mode=CollectionMode.DAILY,
        filtered_by_status=None,
    )

    # Act
    response, status_code = handler.list_sources(mode="daily")

    # Assert
    assert status_code == 200
    assert len(response.sources) == 1
    assert response.filtered_by_mode == "daily"

    # Verify command construction
    call_args = mock_application.list_sources.call_args[0][0]
    assert isinstance(call_args, ListSourcesCommand)
    assert call_args.mode == CollectionMode.DAILY


def test_list_sources_with_status_filter(handler, mock_application):
    """Test listing sources filtered by policy status."""
    # Arrange
    mock_application.list_sources.return_value = SourceListView(
        sources=[
            SourceListItem(
                source_id="permitted_source",
                adapter="adapter",
                modes=(CollectionMode.ON_DEMAND,),
                enabled=True,
                policy_status="permitted",
                policy_reason=None,
            ),
        ],
        total_count=1,
        filtered_by_mode=None,
        filtered_by_status="permitted",
    )

    # Act
    response, status_code = handler.list_sources(status_filter="permitted")

    # Assert
    assert status_code == 200
    assert response.filtered_by_status == "permitted"

    call_args = mock_application.list_sources.call_args[0][0]
    assert call_args.status_filter == "permitted"


def test_list_sources_invalid_mode(handler, mock_application):
    """Test listing sources with invalid mode raises ValueError."""
    # Act & Assert
    with pytest.raises(ValueError, match="Invalid collection mode"):
        handler.list_sources(mode="invalid_mode")

    mock_application.list_sources.assert_not_called()


def test_list_sources_invalid_status_filter(handler, mock_application):
    """Test listing sources with invalid status filter raises ValueError."""
    # Act & Assert
    with pytest.raises(ValueError, match="Invalid status filter"):
        handler.list_sources(status_filter="invalid_status")

    mock_application.list_sources.assert_not_called()


# ============================================================================
# Datetime Formatting
# ============================================================================


def test_datetime_formatting():
    """Test ISO 8601 datetime formatting."""
    # Arrange
    dt = datetime(2026, 1, 15, 14, 30, 45, tzinfo=timezone.utc)

    # Act
    result = RestHandler._format_datetime(dt)

    # Assert
    assert result == "2026-01-15T14:30:45Z"


# ============================================================================
# Serialization Helpers
# ============================================================================


def test_to_dict_simple_dataclass():
    """Test converting simple dataclass to dictionary."""
    # Arrange
    from dataclasses import dataclass

    @dataclass(frozen=True)
    class SimpleResponse:
        value: str
        count: int

    response = SimpleResponse(value="test", count=42)

    # Act
    result = RestHandler.to_dict(response)

    # Assert
    assert result == {"value": "test", "count": 42}


def test_to_dict_nested_dataclass():
    """Test converting nested dataclass to dictionary."""
    # Arrange
    from dataclasses import dataclass

    @dataclass(frozen=True)
    class Inner:
        name: str

    @dataclass(frozen=True)
    class Outer:
        inner: Inner
        items: list[Inner]

    response = Outer(
        inner=Inner(name="single"),
        items=[Inner(name="first"), Inner(name="second")],
    )

    # Act
    result = RestHandler.to_dict(response)

    # Assert
    assert result == {
        "inner": {"name": "single"},
        "items": [{"name": "first"}, {"name": "second"}],
    }
