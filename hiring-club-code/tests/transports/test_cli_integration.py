"""Integration tests for CLI transport.

These tests verify the CLI works end-to-end with realistic scenarios,
including command parsing, application calls, and output formatting.
"""

import io
import sys
from datetime import datetime
from unittest.mock import Mock

import pytest

from job_aggregator.domain import CollectionMode, RunStatus, SourceStatus, SourceStatusCounts
from job_aggregator.ports import (
    RunAccepted,
    RunStatusView,
    SourceListItem,
    SourceListView,
    SourceStatusView,
)
from job_aggregator.transports.cli import CLITransport


@pytest.fixture
def mock_application():
    """Create a mock application with realistic behavior."""
    app = Mock()
    
    # Default start behavior
    app.start.return_value = RunAccepted(
        run_id="run-20260101-120000-abc123",
        mode=CollectionMode.DAILY,
        source_count=2,
        status=RunStatus.QUEUED,
        status_url="/internal/v1/runs/run-20260101-120000-abc123",
    )
    
    # Default status behavior
    app.get_status.return_value = RunStatusView(
        run_id="run-20260101-120000-abc123",
        mode=CollectionMode.DAILY,
        status=RunStatus.COMPLETED,
        started_at=datetime(2026, 1, 1, 12, 0, 0),
        completed_at=datetime(2026, 1, 1, 12, 2, 30),
        source_status_counts=SourceStatusCounts(
            succeeded=2,
            failed=0,
            blocked=0,
            skipped=0,
        ),
        source_statuses=[
            SourceStatusView(
                source_id="example_daily_api",
                status=SourceStatus.SUCCEEDED,
                reason=None,
                jobs_collected=50,
                duplicates_found=5,
                duration_ms=30000,
                retries=0,
                errors=[],
            ),
            SourceStatusView(
                source_id="another_daily_api",
                status=SourceStatus.SUCCEEDED,
                reason=None,
                jobs_collected=25,
                duplicates_found=2,
                duration_ms=20000,
                retries=1,
                errors=[],
            ),
        ],
        findings_path="findings/2026-01-01/run-20260101-120000-abc123/findings.json",
    )
    
    # Default list sources behavior
    app.list_sources.return_value = SourceListView(
        sources=[
            SourceListItem(
                source_id="example_daily_api",
                adapter="example_daily_api",
                modes=(CollectionMode.DAILY,),
                enabled=True,
                policy_status="permitted",
                policy_reason=None,
            ),
            SourceListItem(
                source_id="example_monthly_opendata",
                adapter="example_monthly_opendata",
                modes=(CollectionMode.MONTHLY,),
                enabled=True,
                policy_status="permitted",
                policy_reason=None,
            ),
        ],
        total_count=2,
        filtered_by_mode=None,
        filtered_by_status=None,
    )
    
    return app


@pytest.fixture
def cli(mock_application):
    """Create CLI transport with mock application."""
    return CLITransport(mock_application)


class TestRealisticScenarios:
    """Tests for realistic end-to-end scenarios."""

    def test_daily_collection_workflow(self, cli, mock_application, capsys):
        """Test a complete daily collection workflow."""
        # Start daily collection
        exit_code = cli.run(["start", "--mode", "daily"])
        assert exit_code == 0
        
        output = capsys.readouterr().out
        assert "Collection run started successfully" in output
        assert "run-20260101-120000-abc123" in output
        assert "daily" in output
        
        # Check status
        exit_code = cli.run(["status", "run-20260101-120000-abc123"])
        assert exit_code == 0
        
        output = capsys.readouterr().out
        assert "Run Status" in output
        assert "completed" in output
        assert "Succeeded: 2" in output
        assert "findings/2026-01-01" in output

    def test_ondemand_collection_workflow(self, cli, mock_application, capsys):
        """Test on-demand collection with explicit source."""
        # Setup
        mock_application.start.return_value = RunAccepted(
            run_id="run-ondemand-123",
            mode=CollectionMode.ON_DEMAND,
            source_count=1,
            status=RunStatus.QUEUED,
        )
        
        # Start on-demand collection
        exit_code = cli.run([
            "start",
            "--mode", "on-demand",
            "--source", "opportunity_source",
        ])
        assert exit_code == 0
        
        output = capsys.readouterr().out
        assert "Collection run started successfully" in output
        assert "run-ondemand-123" in output
        assert "on_demand" in output

    def test_source_discovery_workflow(self, cli, mock_application, capsys):
        """Test discovering available sources."""
        # List all sources
        exit_code = cli.run(["sources"])
        assert exit_code == 0
        
        output = capsys.readouterr().out
        assert "All Sources" in output
        assert "example_daily_api" in output
        assert "example_monthly_opendata" in output
        assert "Total: 2 source(s)" in output

    def test_filtered_source_list(self, cli, mock_application, capsys):
        """Test listing sources with filters."""
        # Setup
        mock_application.list_sources.return_value = SourceListView(
            sources=[
                SourceListItem(
                    source_id="example_daily_api",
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
        
        # List daily sources
        exit_code = cli.run(["sources", "--mode", "daily"])
        assert exit_code == 0
        
        output = capsys.readouterr().out
        assert "mode=daily" in output
        assert "example_daily_api" in output

    def test_resume_workflow(self, cli, mock_application, capsys):
        """Test resuming an interrupted run."""
        # Setup
        mock_application.resume.return_value = RunAccepted(
            run_id="run-interrupted-123",
            mode=CollectionMode.DAILY,
            source_count=3,
            status=RunStatus.RUNNING,
        )
        
        # Resume
        exit_code = cli.run(["resume", "run-interrupted-123"])
        assert exit_code == 0
        
        output = capsys.readouterr().out
        assert "Collection run started successfully" in output
        assert "run-interrupted-123" in output
        assert "running" in output

    def test_company_ats_workflow(self, cli, mock_application, capsys):
        """Test company ATS collection with companies file."""
        # Setup
        mock_application.start.return_value = RunAccepted(
            run_id="run-ats-123",
            mode=CollectionMode.COMPANY_ATS,
            source_count=10,
            status=RunStatus.QUEUED,
        )
        
        # Start company ATS
        exit_code = cli.run([
            "start",
            "--mode", "company-ats",
            "--companies-file", "companies.md",
        ])
        assert exit_code == 0
        
        output = capsys.readouterr().out
        assert "Collection run started successfully" in output
        assert "company_ats" in output
        assert "Sources: 10" in output

    def test_detailed_status_with_errors(self, cli, mock_application, capsys):
        """Test status display with source errors."""
        # Setup
        mock_application.get_status.return_value = RunStatusView(
            run_id="run-with-errors-123",
            mode=CollectionMode.DAILY,
            status=RunStatus.COMPLETED_WITH_ERRORS,
            started_at=datetime(2026, 1, 1, 12, 0, 0),
            completed_at=datetime(2026, 1, 1, 12, 5, 0),
            source_status_counts=SourceStatusCounts(
                succeeded=1,
                failed=2,
                blocked=0,
                skipped=0,
            ),
            source_statuses=[
                SourceStatusView(
                    source_id="good_source",
                    status=SourceStatus.SUCCEEDED,
                    reason=None,
                    jobs_collected=50,
                    duplicates_found=5,
                    duration_ms=30000,
                    retries=0,
                    errors=[],
                ),
                SourceStatusView(
                    source_id="failed_source",
                    status=SourceStatus.FAILED,
                    reason="Network timeout",
                    jobs_collected=0,
                    duplicates_found=0,
                    duration_ms=5000,
                    retries=3,
                    errors=[
                        "Timeout after 30s",
                        "Connection reset",
                        "Max retries exceeded",
                    ],
                ),
                SourceStatusView(
                    source_id="policy_rejected_source",
                    status=SourceStatus.POLICY_REJECTED,
                    reason="Policy not permitted",
                    jobs_collected=0,
                    duplicates_found=0,
                    duration_ms=0,
                    retries=0,
                    errors=[],
                ),
            ],
            findings_path="findings/2026-01-01/run-with-errors-123/findings.json",
        )
        
        # Get status
        exit_code = cli.run(["status", "run-with-errors-123"])
        assert exit_code == 0
        
        output = capsys.readouterr().out
        assert "completed_with_errors" in output
        assert "Succeeded: 1" in output
        assert "Failed: 2" in output
        assert "good_source" in output
        assert "failed_source" in output
        assert "Network timeout" in output
        assert "Timeout after 30s" in output
        assert "policy_rejected_source" in output
        assert "Policy not permitted" in output


class TestCommandAliases:
    """Tests for command aliases."""

    def test_collect_alias(self, cli, mock_application):
        """Test 'collect' alias for 'start'."""
        exit_code = cli.run(["collect", "--mode", "daily"])
        assert exit_code == 0
        mock_application.start.assert_called_once()

    def test_list_sources_alias(self, cli, mock_application):
        """Test 'list-sources' alias for 'sources'."""
        exit_code = cli.run(["list-sources"])
        assert exit_code == 0
        mock_application.list_sources.assert_called_once()
