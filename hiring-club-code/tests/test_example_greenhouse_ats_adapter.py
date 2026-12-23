"""Tests for the Example Greenhouse ATS adapter."""

import json
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from job_aggregator.adapters.sources.example_greenhouse_ats import (
    ExampleGreenhouseAtsAdapter,
)
from job_aggregator.domain import (
    AccessMethod,
    AdapterKind,
    Checkpoint,
    CollectionMode,
    CompanyEntry,
    OperatingLimits,
    PolicyEvidence,
    RedistributionPolicy,
    RedistributionStatus,
    SourceDefinition,
)
from job_aggregator.domain.constants import CheckpointType, ReasonCode
from job_aggregator.domain.value_objects import ResponseClassification
from job_aggregator.ports import (
    CheckpointCompleted,
    CollectionContext,
    EmptyObserved,
    JobCollected,
    PolicySnapshot,
    SourceWarning,
)
from job_aggregator.ports.transport import HttpRequest, HttpResponse

from tests.fakes import FakeClock


class MockHttpClient:
    """Mock HTTP client for testing Greenhouse API requests."""

    def __init__(self):
        self.requests = []
        self._responses = {}

    def add_response(self, url: str, response: HttpResponse) -> None:
        """Add a mock response for a URL."""
        self._responses[url] = response

    def request(self, req: HttpRequest) -> HttpResponse:
        """Mock request that returns configured responses."""
        self.requests.append(req)

        # Build the full URL with query params
        url = req.url
        if req.params:
            # Simple URL matching - just match the base URL
            base_url = url.split("?")[0]
            # Look for exact match first
            if url in self._responses:
                return self._responses[url]
            # Then look for base URL match
            elif base_url in self._responses:
                return self._responses[base_url]

        # Default empty response
        body = json.dumps({"jobs": []})
        return HttpResponse(
            status_code=200,
            headers={"content-type": "application/json"},
            body=body,
            url=req.url,
            classification=ResponseClassification(
                is_success=True,
                is_retryable=False,
                is_terminal=True,
                is_blocked=False,
                is_empty_candidate=True,
                reason_code=ReasonCode.SUCCESS,
                message=None,
            ),
            retry_after_seconds=None,
        )



def create_test_policy() -> PolicySnapshot:
    """Create a test policy snapshot for Greenhouse ATS."""
    return PolicySnapshot(
        source_id="example_greenhouse_ats",
        policy_version="v1.0",
        access_method=AccessMethod.PUBLIC_ATS,
        automation_permitted=True,
        redistribution=RedistributionPolicy(
            status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
            allowed_fields=None,
            attribution_text="From Greenhouse",
            attribution_url="https://www.greenhouse.io",
            license=None,
            obligations=["retain_attribution"],
        ),
        evidence=PolicyEvidence(
            url="https://developers.greenhouse.io/job-board.html",
            verified_at="2024-01-01",
            verified_by="test",
            expiry_date=None,
            notes=None,
        ),
        limits=OperatingLimits(
            requests_per_minute=20,
            max_pages=10,
            max_records=500,
            concurrency=1,
            retry_count=3,
            backoff_initial_seconds=3.0,
            backoff_max_seconds=45.0,
            timeout_seconds=30.0,
        ),
        snapshot_timestamp="2024-01-15T12:00:00Z",
    )


class TestExampleGreenhouseAtsAdapter:
    """Tests for ExampleGreenhouseAtsAdapter."""

    def test_adapter_descriptor(self):
        """Test that adapter reports correct metadata."""
        adapter = ExampleGreenhouseAtsAdapter()
        descriptor = adapter.descriptor

        assert descriptor.source_id == "example_greenhouse_ats"
        assert descriptor.adapter_id == "greenhouse_ats_adapter"
        assert CollectionMode.COMPANY_ATS in descriptor.supported_modes
        assert descriptor.adapter_kind == AdapterKind.ATS
        assert descriptor.schema_version == "1.0"
        assert descriptor.requires_company_context is True  # Company context required

    def test_collect_with_company_context(self):
        """Test basic collection with company context."""
        adapter = ExampleGreenhouseAtsAdapter()
        clock = FakeClock(datetime(2024, 1, 15, 12, 0, 0, tzinfo=timezone.utc))

        # Mock Greenhouse API response
        greenhouse_response = {
            "jobs": [
                {
                    "id": "123",
                    "title": "Software Engineer",
                    "location": {"name": "San Francisco, CA"},
                    "content": "Job description here",
                    "updated_at": "2024-01-15T10:00:00Z",
                    "absolute_url": "https://boards.greenhouse.io/acme/jobs/123",
                }
            ]
        }

        http_client = MockHttpClient()
        http_client.add_response(
            "https://boards-api.greenhouse.io/v1/boards/acme/jobs",
            HttpResponse(
                status_code=200,
                body=json.dumps(greenhouse_response),
                headers={"content-type": "application/json"},
                url="https://boards-api.greenhouse.io/v1/boards/acme/jobs",
                classification=ResponseClassification(
                    is_success=True,
                    is_retryable=False,
                    is_terminal=True,
                    is_blocked=False,
                    is_empty_candidate=False,
                    reason_code=ReasonCode.SUCCESS,
                    message=None,
                ),
                retry_after_seconds=None,
            ),
        )

        source = SourceDefinition(
            source_id="example_greenhouse_ats",
            adapter_id="greenhouse_ats_adapter",
            modes=(CollectionMode.COMPANY_ATS,),
            enabled=True,
            extraction_profile=None,
            metadata={
                "company_entry": {
                    "company_name": "Acme Corp",
                    "careers_url": "https://acme.com/careers",
                    "source_hint": None,
                    "source_line_number": 42,
                },
                "org_token": "acme",
                "api_base_url": "https://boards-api.greenhouse.io/v1/boards",
            },
        )

        context = CollectionContext(
            run_id="run-123",
            source=source,
            policy=create_test_policy(),
            checkpoint=None,
            http=http_client,
            browser=None,
            clock=clock,
        )

        # Collect events
        events = list(adapter.collect(context))

        # Should have: JobCollected, CheckpointCompleted
        assert len(events) >= 2

        # Find JobCollected event
        job_events = [e for e in events if isinstance(e, JobCollected)]
        assert len(job_events) == 1

        job = job_events[0].record
        assert job.source_record_id == "123"
        assert job.title == "Software Engineer"
        assert job.organization == "Acme Corp"  # From company context
        assert job.location == "San Francisco, CA"
        assert "https://boards.greenhouse.io/acme/jobs/123" in str(job.canonical_url)

        # Verify company context in source_data
        assert "_company_context" in job.source_data
        assert job.source_data["_company_context"]["company_name"] == "Acme Corp"
        assert job.source_data["_company_context"]["org_token"] == "acme"

        # Find CheckpointCompleted event
        checkpoint_events = [e for e in events if isinstance(e, CheckpointCompleted)]
        assert len(checkpoint_events) >= 1

        checkpoint = checkpoint_events[0].checkpoint
        assert checkpoint.checkpoint_type == CheckpointType.PAGE
        assert checkpoint.metadata["company_name"] == "Acme Corp"
        assert checkpoint.metadata["org_token"] == "acme"

    def test_collect_without_org_token(self):
        """Test that adapter emits warning when no org token configured."""
        adapter = ExampleGreenhouseAtsAdapter()
        clock = FakeClock(datetime(2024, 1, 15, 12, 0, 0, tzinfo=timezone.utc))

        http_client = MockHttpClient()

        source = SourceDefinition(
            source_id="example_greenhouse_ats",
            adapter_id="greenhouse_ats_adapter",
            modes=(CollectionMode.COMPANY_ATS,),
            enabled=True,
            extraction_profile=None,
            metadata={
                "company_entry": {
                    "company_name": "Unknown Corp",
                    "careers_url": None,
                    "source_hint": None,
                    "source_line_number": 10,
                },
                # No org_token - company unresolved
            },
        )

        context = CollectionContext(
            run_id="run-123",
            source=source,
            policy=create_test_policy(),
            checkpoint=None,
            http=http_client,
            browser=None,
            clock=clock,
        )

        # Collect events
        events = list(adapter.collect(context))

        # Should have warning and empty observed
        warning_events = [e for e in events if isinstance(e, SourceWarning)]
        assert len(warning_events) >= 1
        # Check that the warning mentions the company or token configuration
        assert any("token" in e.message.lower() or "unknown corp" in e.message.lower() for e in warning_events)

        empty_events = [e for e in events if isinstance(e, EmptyObserved)]
        assert len(empty_events) >= 1

    def test_collect_empty_company_board(self):
        """Test handling of company with no open positions."""
        adapter = ExampleGreenhouseAtsAdapter()
        clock = FakeClock(datetime(2024, 1, 15, 12, 0, 0, tzinfo=timezone.utc))

        # Empty jobs array
        http_client = MockHttpClient()
        http_client.add_response(
            "https://boards-api.greenhouse.io/v1/boards/emptycorp/jobs",
            HttpResponse(
                status_code=200,
                body=json.dumps({"jobs": []}),
                headers={"content-type": "application/json"},
                url="https://boards-api.greenhouse.io/v1/boards/emptycorp/jobs",
                classification=ResponseClassification(
                    is_success=True,
                    is_retryable=False,
                    is_terminal=True,
                    is_blocked=False,
                    is_empty_candidate=True,
                    reason_code=ReasonCode.SUCCESS,
                    message=None,
                ),
                retry_after_seconds=None,
            ),
        )

        source = SourceDefinition(
            source_id="example_greenhouse_ats",
            adapter_id="greenhouse_ats_adapter",
            modes=(CollectionMode.COMPANY_ATS,),
            enabled=True,
            extraction_profile=None,
            metadata={
                "company_entry": {
                    "company_name": "Empty Corp",
                    "careers_url": "https://emptycorp.com/careers",
                    "source_hint": None,
                    "source_line_number": 20,
                },
                "org_token": "emptycorp",
                "api_base_url": "https://boards-api.greenhouse.io/v1/boards",
            },
        )

        context = CollectionContext(
            run_id="run-125",
            source=source,
            policy=create_test_policy(),
            checkpoint=None,
            http=http_client,
            browser=None,
            clock=clock,
        )

        # Collect events
        events = list(adapter.collect(context))

        # Should emit EmptyObserved
        empty_events = [e for e in events if isinstance(e, EmptyObserved)]
        assert len(empty_events) >= 1
        assert "Empty Corp" in empty_events[0].message

        # Should have no jobs
        job_events = [e for e in events if isinstance(e, JobCollected)]
        assert len(job_events) == 0
