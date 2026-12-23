"""Tests for CLI transport.

Tests that the CLI:
1. Parses commands correctly
2. Creates correct application commands
3. Calls CollectionApplication appropriately
4. Formats output correctly
5. Handles errors gracefully
"""

import io
from datetime import datetime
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
from job_aggregator.ports import (
    GetStatusCommand,
    ListSourcesCommand,
    ResumeCollectionCommand,
    RunAccepted,
    RunStatusView,
    SourceListItem,
    SourceListView,
    SourceStatusView,
    StartCollectionCommand,
)
from job_aggregator.transports.cli import CLITransport


@pytest.fixture
def mock_application():
    """Create a mock CollectionApplication."""
    return Mock()


@pytest.fixture
def cli_transport(mock_application):
    """Create CLI transport with mock application."""
    return CLITransport(mock_application)


class TestStartCommand:
    """Tests for start command."""

    def test_start_daily_all_sources(self, cli_transport, mock_application):
        """Test starting daily collection for all sources."""
        # Setup
        mock_application.start.return_value = RunAccepted(
            run_id="run-123",
            mode=CollectionMode.DAILY,
            source_count=3,
            status=RunStatus.QUEUED,
        )

        # Execute
        exit_code = cli_transport.run(["start", "--mode", "daily"])

        # Verify
        assert exit_code == 0
        mock_application.start.assert_called_once()
        command = mock_application.start.call_args[0][0]
        assert isinstance(command, StartCollectionCommand)
        assert command.mode == CollectionMode.DAILY
        assert command.source_ids == ()

    def test_start_daily_specific_sources(self, cli_transport, mock_application):
        """Test starting daily collection for specific sources."""
        # Setup
        mock_application.start.return_value = RunAccepted(
            run_id="run-123",
            mode=CollectionMode.DAILY,
            source_count=2,
            status=RunStatus.QUEUED,
        )

        # Execute
        exit_code = cli_transport.run([
            "start",
            "--mode", "daily",
            "--source", "source1",
            "--source", "source2",
        ])

        # Verify
        assert exit_code == 0
        command = mock_application.start.call_args[0][0]
        assert command.source_ids == ("source1", "source2")

    def test_start_monthly(self, cli_transport, mock_application):
        """Test starting monthly collection."""
        # Setup
        mock_application.start.return_value = RunAccepted(
            run_id="run-123",
            mode=CollectionMode.MONTHLY,
            source_count=1,
            status=RunStatus.QUEUED,
        )

        # Execute
        exit_code = cli_transport.run(["start", "--mode", "monthly"])

        # Verify
        assert exit_code == 0
        command = mock_application.start.call_args[0][0]
        assert command.mode == CollectionMode.MONTHLY

    def test_start_company_ats(self, cli_transport, mock_application):
        """Test starting company ATS collection."""
        # Setup
        mock_application.start.return_value = RunAccepted(
            run_id="run-123",
            mode=CollectionMode.COMPANY_ATS,
            source_count=5,
            status=RunStatus.QUEUED,
        )

        # Execute
        exit_code = cli_transport.run([
            "start",
            "--mode", "company-ats",
            "--companies-file", "companies.md",
        ])

        # Verify
        assert exit_code == 0
        command = mock_application.start.call_args[0][0]
        assert command.mode == CollectionMode.COMPANY_ATS
        assert command.companies_file_path == "companies.md"

    def test_start_ondemand_requires_sources(self, cli_transport, mock_application):
        """Test on-demand mode requires explicit sources."""
        # Execute
        exit_code = cli_transport.run(["start", "--mode", "on-demand"])

        # Verify
        assert exit_code == 1
        mock_application.start.assert_not_called()

    def test_start_ondemand_with_sources(self, cli_transport, mock_application):
        """Test starting on-demand collection with explicit sources."""
        # Setup
        mock_application.start.return_value = RunAccepted(
            run_id="run-123",
            mode=CollectionMode.ON_DEMAND,
            source_count=1,
            status=RunStatus.QUEUED,
        )

        # Execute
        exit_code = cli_transport.run([
            "start",
            "--mode", "on-demand",
            "--source", "opportunity_source",
        ])

        # Verify
        assert exit_code == 0
        command = mock_application.start.call_args[0][0]
        assert command.mode == CollectionMode.ON_DEMAND
        assert command.source_ids == ("opportunity_source",)

    def test_start_alias_collect(self, cli_transport, mock_application):
        """Test 'collect' alias works."""
        # Setup
        mock_application.start.return_value = RunAccepted(
            run_id="run-123",
            mode=CollectionMode.DAILY,
            source_count=3,
            status=RunStatus.QUEUED,
        )

        # Execute
        exit_code = cli_transport.run(["collect", "--mode", "daily"])

        # Verify
        assert exit_code == 0
        mock_application.start.assert_called_once()

    def test_start_policy_violation(self, cli_transport, mock_application):
        """Test policy violation is handled gracefully."""
        # Setup
        mock_application.start.side_effect = PolicyViolation(
            "No sources permitted for daily collection"
        )

        # Execute
        exit_code = cli_transport.run(["start", "--mode", "daily"])

        # Verify
        assert exit_code == 1

    def test_start_invalid_configuration(self, cli_transport, mock_application):
        """Test invalid configuration is handled gracefully."""
        # Setup
        mock_application.start.side_effect = InvalidConfigurationError(
            "Invalid source: unknown_source"
        )

        # Execute
        exit_code = cli_transport.run([
            "start",
            "--mode", "daily",
            "--source", "unknown_source",
        ])

        # Verify
        assert exit_code == 1


class TestResumeCommand:
    """Tests for resume command."""

    def test_resume_run(self, cli_transport, mock_application):
        """Test resuming a run."""
        # Setup
        mock_application.resume.return_value = RunAccepted(
            run_id="run-123",
            mode=CollectionMode.DAILY,
            source_count=3,
            status=RunStatus.RUNNING,
        )

        # Execute
        exit_code = cli_transport.run(["resume", "run-123"])

        # Verify
        assert exit_code == 0
        mock_application.resume.assert_called_once()
        command = mock_application.resume.call_args[0][0]
        assert isinstance(command, ResumeCollectionCommand)
        assert command.run_id == "run-123"

    def test_resume_unknown_run(self, cli_transport, mock_application):
        """Test resuming unknown run is handled gracefully."""
        # Setup
        mock_application.resume.side_effect = KeyError("run-123")

        # Execute
        exit_code = cli_transport.run(["resume", "run-123"])

        # Verify
        assert exit_code == 1


class TestStatusCommand:
    """Tests for status command."""

    def test_status_queued(self, cli_transport, mock_application):
        """Test status for queued run."""
        # Setup
        mock_application.get_status.return_value = RunStatusView(
            run_id="run-123",
            mode=CollectionMode.DAILY,
            status=RunStatus.QUEUED,
            started_at=datetime(2026, 1, 1, 12, 0, 0),
            completed_at=None,
            source_status_counts=SourceStatusCounts(
                succeeded=0,
                failed=0,
                blocked=0,
                skipped=0,
            ),
            source_statuses=[],
        )

        # Execute
        exit_code = cli_transport.run(["status", "run-123"])

        # Verify
        assert exit_code == 0
        mock_application.get_status.assert_called_once()
        command = mock_application.get_status.call_args[0][0]
        assert isinstance(command, GetStatusCommand)
        assert command.run_id == "run-123"

    def test_status_completed(self, cli_transport, mock_application):
        """Test status for completed run."""
        # Setup
        mock_application.get_status.return_value = RunStatusView(
            run_id="run-123",
            mode=CollectionMode.DAILY,
            status=RunStatus.COMPLETED,
            started_at=datetime(2026, 1, 1, 12, 0, 0),
            completed_at=datetime(2026, 1, 1, 12, 5, 30),
            source_status_counts=SourceStatusCounts(
                succeeded=2,
                failed=1,
                blocked=0,
                skipped=1,
            ),
            source_statuses=[
                SourceStatusView(
                    source_id="source1",
                    status=SourceStatus.SUCCEEDED,
                    reason=None,
                    jobs_collected=50,
                    duplicates_found=5,
                    duration_ms=30000,
                    retries=0,
                    errors=[],
                ),
                SourceStatusView(
                    source_id="source2",
                    status=SourceStatus.FAILED,
                    reason="Network timeout",
                    jobs_collected=0,
                    duplicates_found=0,
                    duration_ms=5000,
                    retries=3,
                    errors=["Timeout after 30s", "Connection reset"],
                ),
            ],
            findings_path="findings/2026-01-01/run-123/findings.json",
        )

        # Execute
        exit_code = cli_transport.run(["status", "run-123"])

        # Verify
        assert exit_code == 0

    def test_status_unknown_run(self, cli_transport, mock_application):
        """Test status for unknown run is handled gracefully."""
        # Setup
        mock_application.get_status.side_effect = KeyError("run-999")

        # Execute
        exit_code = cli_transport.run(["status", "run-999"])

        # Verify
        assert exit_code == 1


class TestListSourcesCommand:
    """Tests for list-sources command."""

    def test_list_all_sources(self, cli_transport, mock_application):
        """Test listing all sources."""
        # Setup
        mock_application.list_sources.return_value = SourceListView(
            sources=[
                SourceListItem(
                    source_id="daily_api",
                    adapter="example_daily_api",
                    modes=(CollectionMode.DAILY,),
                    enabled=True,
                    policy_status="permitted",
                    policy_reason=None,
                ),
                SourceListItem(
                    source_id="monthly_data",
                    adapter="example_monthly_opendata",
                    modes=(CollectionMode.MONTHLY,),
                    enabled=True,
                    policy_status="permitted",
                    policy_reason=None,
                ),
                SourceListItem(
                    source_id="disabled_source",
                    adapter="some_adapter",
                    modes=(CollectionMode.DAILY,),
                    enabled=False,
                    policy_status="disabled",
                    policy_reason="Missing verification evidence",
                ),
            ],
            total_count=3,
            filtered_by_mode=None,
            filtered_by_status=None,
        )

        # Execute
        exit_code = cli_transport.run(["sources"])

        # Verify
        assert exit_code == 0
        mock_application.list_sources.assert_called_once()
        command = mock_application.list_sources.call_args[0][0]
        assert isinstance(command, ListSourcesCommand)
        assert command.mode is None
        assert command.status_filter is None

    def test_list_sources_filter_by_mode(self, cli_transport, mock_application):
        """Test listing sources filtered by mode."""
        # Setup
        mock_application.list_sources.return_value = SourceListView(
            sources=[
                SourceListItem(
                    source_id="daily_api",
                    adapter="example_daily_api",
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

        # Execute
        exit_code = cli_transport.run(["sources", "--mode", "daily"])

        # Verify
        assert exit_code == 0
        command = mock_application.list_sources.call_args[0][0]
        assert command.mode == CollectionMode.DAILY

    def test_list_sources_filter_by_status(self, cli_transport, mock_application):
        """Test listing sources filtered by policy status."""
        # Setup
        mock_application.list_sources.return_value = SourceListView(
            sources=[
                SourceListItem(
                    source_id="daily_api",
                    adapter="example_daily_api",
                    modes=(CollectionMode.DAILY,),
                    enabled=True,
                    policy_status="permitted",
                    policy_reason=None,
                ),
            ],
            total_count=1,
            filtered_by_mode=None,
            filtered_by_status="permitted",
        )

        # Execute
        exit_code = cli_transport.run(["sources", "--status", "permitted"])

        # Verify
        assert exit_code == 0
        command = mock_application.list_sources.call_args[0][0]
        assert command.status_filter == "permitted"

    def test_list_sources_alias(self, cli_transport, mock_application):
        """Test 'list-sources' alias works."""
        # Setup
        mock_application.list_sources.return_value = SourceListView(
            sources=[],
            total_count=0,
            filtered_by_mode=None,
            filtered_by_status=None,
        )

        # Execute
        exit_code = cli_transport.run(["list-sources"])

        # Verify
        assert exit_code == 0
        mock_application.list_sources.assert_called_once()


class TestErrorHandling:
    """Tests for error handling."""

    def test_no_command(self, cli_transport, mock_application):
        """Test running without a command shows help."""
        # Execute
        exit_code = cli_transport.run([])

        # Verify
        assert exit_code == 1
        mock_application.start.assert_not_called()

    def test_unexpected_exception(self, cli_transport, mock_application):
        """Test unexpected exceptions are handled."""
        # Setup
        mock_application.start.side_effect = RuntimeError("Unexpected error")

        # Execute
        exit_code = cli_transport.run(["start", "--mode", "daily"])

        # Verify
        assert exit_code == 2
