"""Tests for the Example On-Demand Opportunities Adapter.

These tests verify:
- Full listing collection mode
- URL-only collection mode
- Pagination and checkpoint handling
- Record normalization for opportunities
- Policy-aware HTTP client integration
- Empty result handling
- Error handling and warnings
"""

import json
from datetime import datetime, timezone
from typing import Any
from unittest.mock import Mock

import pytest

from job_aggregator.domain import (
    AccessMethod,
    AdapterKind,
    Checkpoint,
    CollectionMode,
    OperatingLimits,
    PolicyEvidence,
    RedistributionPolicy,
    RedistributionStatus,
    ReasonCode,
    SourceDefinition,
)
from job_aggregator.domain.constants import CheckpointType
from job_aggregator.domain.value_objects import PolicySnapshot, ResponseClassification
from job_aggregator.ports import (
    CheckpointCompleted,
    CollectionContext,
    EmptyObserved,
    JobCollected,
    SourceWarning,
)
from job_aggregator.ports.policy_snapshot import PolicySnapshot
from job_aggregator.ports.transport import HttpRequest, HttpResponse

from .example_ondemand_opportunities import ExampleOnDemandOpportunitiesAdapter


def create_mock_response(data: dict[str, Any], url: str = "https://api.opportunities.example.com/opportunities") -> HttpResponse:
    """Create a mock HTTP response with proper structure."""
    body = json.dumps(data)
    return HttpResponse(
        status_code=200,
        headers={"Content-Type": "application/json"},
        body=body if isinstance(body, bytes) else body.encode("utf-8"),
        url=url,
        classification=ResponseClassification(
            is_success=True,
            is_retryable=False,
            is_terminal=True,
            is_blocked=False,
            is_empty_candidate=len(data.get("opportunities", [])) == 0,
            reason_code=ReasonCode.SUCCESS,
            message=None,
        ),
        retry_after_seconds=None,
    )


@pytest.fixture
def mock_clock():
    """Create a mock clock that returns a fixed timestamp."""
    clock = Mock()
    clock.now.return_value = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    return clock


@pytest.fixture
def mock_http_client():
    """Create a mock HTTP client."""
    return Mock()


@pytest.fixture
def source_definition():
    """Create a source definition for testing."""
    return SourceDefinition(
        source_id="example_ondemand_opportunities",
        adapter_id="example_opportunity_adapter",
        modes=(CollectionMode.ON_DEMAND,),
        enabled=True,
        extraction_profile=None,
        metadata={
            "api_base_url": "https://api.opportunities.example.com",
            "url_only_mode": False,
        },
    )


@pytest.fixture
def url_only_source_definition():
    """Create a source definition for URL-only testing."""
    return SourceDefinition(
        source_id="example_ondemand_urls",
        adapter_id="example_opportunity_adapter",
        modes=(CollectionMode.ON_DEMAND,),
        enabled=True,
        extraction_profile=None,
        metadata={
            "api_base_url": "https://api.opportunities.example.com",
            "url_only_mode": True,
        },
    )


@pytest.fixture
def policy_snapshot():
    """Create a policy snapshot for testing."""
    return PolicySnapshot(
        source_id="example_ondemand_opportunities",
        policy_version="v1.0",
        access_method=AccessMethod.PUBLIC_API,
        automation_permitted=True,
        redistribution=RedistributionPolicy(
            status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
            allowed_fields=("source_record_id", "title", "organization", "canonical_url"),
            attribution_text="Opportunities from Example Network",
            attribution_url="https://opportunities.example.com",
            license="proprietary",
            obligations=("retain_attribution", "non_commercial_only"),
        ),
        evidence=PolicyEvidence(
            url="https://opportunities.example.com/api-terms",
            verified_at="2024-01-01",
            verified_by="test",
            expiry_date="2024-12-31",
            notes="Test fixture evidence",
        ),
        limits=OperatingLimits(
            requests_per_minute=15,
            max_pages=5,
            max_records=50,
            concurrency=1,
            retry_count=2,
            backoff_initial_seconds=2.0,
            backoff_max_seconds=20.0,
            timeout_seconds=30.0,
        ),
        snapshot_timestamp="2026-01-01T12:00:00Z",
    )


@pytest.fixture
def collection_context(source_definition, policy_snapshot, mock_http_client, mock_clock):
    """Create a collection context for testing."""
    return CollectionContext(
        run_id="test-run-123",
        source=source_definition,
        policy=policy_snapshot,
        checkpoint=None,
        http=mock_http_client,
        browser=None,
        clock=mock_clock,
    )


@pytest.fixture
def url_only_collection_context(url_only_source_definition, policy_snapshot, mock_http_client, mock_clock):
    """Create a URL-only collection context for testing."""
    return CollectionContext(
        run_id="test-run-456",
        source=url_only_source_definition,
        policy=policy_snapshot,
        checkpoint=None,
        http=mock_http_client,
        browser=None,
        clock=mock_clock,
    )


def test_adapter_descriptor():
    """Test that the adapter descriptor is correctly configured."""
    adapter = ExampleOnDemandOpportunitiesAdapter()
    
    descriptor = adapter.descriptor
    assert descriptor.source_id == "example_ondemand_opportunities"
    assert descriptor.adapter_id == "example_opportunity_adapter"
    assert descriptor.supported_modes == (CollectionMode.ON_DEMAND,)
    assert descriptor.adapter_kind == AdapterKind.PUBLIC_API
    assert descriptor.schema_version == "1.0"
    assert descriptor.requires_company_context is False


def test_full_listing_collection(collection_context, mock_http_client):
    """Test full listing collection mode."""
    # Mock API response
    opportunities = [
        {
            "id": "opp-1",
            "title": "Senior AI Engineer",
            "client": "TechCorp",
            "location": "Remote",
            "url": "https://opportunities.example.com/jobs/opp-1",
            "description": "Build AI systems",
            "published_at": "2026-01-01T00:00:00Z",
            "engagement_type": "contract",
            "rate": 150,
            "rate_type": "hourly",
            "currency": "USD",
            "experience": "5+ years",
        },
        {
            "id": "opp-2",
            "title": "ML Research Engineer",
            "client": "Research Lab",
            "location": "San Francisco, CA",
            "description": "Research and develop ML models",
            "published_at": "2026-01-01T06:00:00Z",
            "type": "full_time",
        },
    ]
    
    mock_response = create_mock_response({"opportunities": opportunities})
    mock_http_client.request.return_value = mock_response
    
    # Collect records
    adapter = ExampleOnDemandOpportunitiesAdapter()
    events = list(adapter.collect(collection_context))
    
    # Verify HTTP request
    assert mock_http_client.request.call_count == 1
    request = mock_http_client.request.call_args[0][0]
    assert request.method == "GET"
    assert "opportunities.example.com/opportunities" in request.url
    assert request.params["page"] == 1
    
    # Verify events
    job_collected_events = [e for e in events if isinstance(e, JobCollected)]
    checkpoint_events = [e for e in events if isinstance(e, CheckpointCompleted)]
    
    assert len(job_collected_events) == 2
    assert len(checkpoint_events) == 1
    
    # Verify first record normalization
    record1 = job_collected_events[0].record
    assert record1.source_record_id == "opp-1"
    assert record1.title == "Senior AI Engineer"
    assert record1.organization == "TechCorp"
    assert record1.location == "Remote"
    assert record1.canonical_url == "https://opportunities.example.com/jobs/opp-1"
    assert record1.description == "Build AI systems"
    assert record1.employment_type == "contract"
    assert record1.experience == "5+ years"
    assert record1.compensation is not None
    assert record1.compensation["type"] == "hourly"
    assert record1.compensation["rate"] == 150
    
    # Verify second record normalization
    record2 = job_collected_events[1].record
    assert record2.source_record_id == "opp-2"
    assert record2.title == "ML Research Engineer"
    assert record2.organization == "Research Lab"
    
    # Verify checkpoint
    checkpoint = checkpoint_events[0].checkpoint
    assert checkpoint.source_id == "example_ondemand_opportunities"
    assert checkpoint.checkpoint_type == CheckpointType.PAGE
    assert checkpoint.checkpoint_value == 1
    assert checkpoint.items_processed == 2
    assert checkpoint.metadata["url_only_mode"] is False


def test_url_only_collection(url_only_collection_context, mock_http_client):
    """Test URL-only collection mode."""
    # Mock API response for URL-only mode
    url_records = [
        {
            "id": "url-1",
            "url": "https://opportunities.example.com/jobs/url-1",
            "title": "AI Engineer Position",
            "updated_at": "2026-01-01T00:00:00Z",
        },
        {
            "id": "url-2",
            "url": "https://opportunities.example.com/jobs/url-2",
            "updated_at": "2026-01-01T06:00:00Z",
        },
    ]
    
    mock_response = create_mock_response({"opportunities": url_records}, url="https://api.opportunities.example.com/opportunities/urls")
    mock_http_client.request.return_value = mock_response
    
    # Collect records
    adapter = ExampleOnDemandOpportunitiesAdapter()
    events = list(adapter.collect(url_only_collection_context))
    
    # Verify HTTP request includes URL-only parameters
    assert mock_http_client.request.call_count == 1
    request = mock_http_client.request.call_args[0][0]
    assert "opportunities.example.com/opportunities/urls" in request.url
    assert request.params["fields"] == "id,url,title,updated_at"
    
    # Verify events
    warning_events = [e for e in events if isinstance(e, SourceWarning)]
    job_collected_events = [e for e in events if isinstance(e, JobCollected)]
    checkpoint_events = [e for e in events if isinstance(e, CheckpointCompleted)]
    
    # Should have URL-only mode warning
    assert len(warning_events) == 1
    assert warning_events[0].category == "url_only_mode"
    
    assert len(job_collected_events) == 2
    assert len(checkpoint_events) == 1
    
    # Verify URL-only record normalization
    record1 = job_collected_events[0].record
    assert record1.source_record_id == "url-1"
    assert record1.canonical_url == "https://opportunities.example.com/jobs/url-1"
    assert record1.title == "AI Engineer Position"
    assert record1.organization is None  # Not available in URL-only mode
    assert record1.description is None  # Not available in URL-only mode
    assert record1.location is None
    assert record1.employment_type is None
    assert record1.compensation is None
    assert record1.experience is None
    assert record1.source_data["url_only_mode"] is True
    
    # Verify checkpoint
    checkpoint = checkpoint_events[0].checkpoint
    assert checkpoint.metadata["url_only_mode"] is True


def test_empty_result_handling(collection_context, mock_http_client):
    """Test handling of empty results."""
    mock_response = create_mock_response({"opportunities": []})
    mock_http_client.request.return_value = mock_response
    
    adapter = ExampleOnDemandOpportunitiesAdapter()
    events = list(adapter.collect(collection_context))
    
    # Verify empty observed event
    empty_events = [e for e in events if isinstance(e, EmptyObserved)]
    assert len(empty_events) == 1
    assert "zero opportunities" in empty_events[0].message.lower()
    
    # Should not have any job collected events
    job_events = [e for e in events if isinstance(e, JobCollected)]
    assert len(job_events) == 0


def test_max_records_limit(collection_context, mock_http_client):
    """Test that max_records limit is enforced."""
    # Create many opportunities
    opportunities = [
        {"id": f"opp-{i}", "title": f"Job {i}", "url": f"https://example.com/jobs/{i}"}
        for i in range(100)
    ]
    
    mock_response = create_mock_response({"opportunities": opportunities})
    mock_http_client.request.return_value = mock_response
    
    adapter = ExampleOnDemandOpportunitiesAdapter()
    events = list(adapter.collect(collection_context))
    
    # Should collect exactly max_records (50 from policy)
    job_events = [e for e in events if isinstance(e, JobCollected)]
    assert len(job_events) == 50
    
    # Should have warning about record limit
    warning_events = [e for e in events if isinstance(e, SourceWarning)]
    record_limit_warnings = [w for w in warning_events if w.category == "record_limit"]
    assert len(record_limit_warnings) == 1


def test_checkpoint_resume(collection_context, mock_http_client):
    """Test resuming from a checkpoint."""
    # Create checkpoint for page 1
    from datetime import date
    checkpoint = Checkpoint(
        source_id="example_ondemand_opportunities",
        checkpoint_type=CheckpointType.PAGE,
        checkpoint_value=1,
        schema_version="1.0",
        created_at=datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc),
        items_processed=10,
        metadata={"last_page": 1},
    )
    
    # Update context with checkpoint
    context_with_checkpoint = CollectionContext(
        run_id=collection_context.run_id,
        source=collection_context.source,
        policy=collection_context.policy,
        checkpoint=checkpoint,
        http=mock_http_client,
        browser=None,
        clock=collection_context.clock,
    )
    
    # Mock response for page 2
    opportunities = [
        {"id": "opp-11", "title": "Job 11", "url": "https://example.com/jobs/11"},
    ]
    mock_response = create_mock_response({"opportunities": opportunities})
    mock_http_client.request.return_value = mock_response
    
    adapter = ExampleOnDemandOpportunitiesAdapter()
    events = list(adapter.collect(context_with_checkpoint))
    
    # Verify resumed from page 2
    request = mock_http_client.request.call_args[0][0]
    assert request.params["page"] == 2
    
    job_events = [e for e in events if isinstance(e, JobCollected)]
    assert len(job_events) == 1


def test_provenance_and_attribution(collection_context, mock_http_client):
    """Test that provenance and attribution metadata are correctly set."""
    opportunities = [
        {
            "id": "opp-1",
            "title": "Test Job",
            "url": "https://example.com/jobs/opp-1",
        },
    ]
    
    mock_response = create_mock_response({"opportunities": opportunities})
    mock_http_client.request.return_value = mock_response
    
    adapter = ExampleOnDemandOpportunitiesAdapter()
    events = list(adapter.collect(collection_context))
    
    job_events = [e for e in events if isinstance(e, JobCollected)]
    record = job_events[0].record
    
    # Verify provenance
    assert record.provenance.source_id == "example_ondemand_opportunities"
    assert record.provenance.collected_via == "public_api"
    assert record.provenance.policy_version == "v1.0"
    
    # Verify attribution
    assert record.provenance.attribution.required is True
    assert record.provenance.attribution.text == "Opportunities from Example Network"
    assert record.provenance.attribution.url == "https://opportunities.example.com"
    assert record.provenance.attribution.license == "proprietary"
    
    # Verify redistribution
    assert record.provenance.redistribution.status == "allowed_with_attribution"
    assert "retain_attribution" in record.provenance.redistribution.obligations
    assert "non_commercial_only" in record.provenance.redistribution.obligations


def test_normalization_error_handling(collection_context, mock_http_client):
    """Test that normalization errors are handled gracefully."""
    # Include one malformed record
    opportunities = [
        {"id": "opp-1", "title": "Good Job", "url": "https://example.com/jobs/1"},
        None,  # Malformed record
        {"id": "opp-2", "title": "Another Good Job", "url": "https://example.com/jobs/2"},
    ]
    
    mock_response = create_mock_response({"opportunities": opportunities})
    mock_http_client.request.return_value = mock_response
    
    adapter = ExampleOnDemandOpportunitiesAdapter()
    events = list(adapter.collect(collection_context))
    
    # Should have warning about normalization error
    warning_events = [e for e in events if isinstance(e, SourceWarning)]
    normalization_warnings = [w for w in warning_events if w.category == "normalization_error"]
    assert len(normalization_warnings) >= 1
    
    # Should still collect the good records
    job_events = [e for e in events if isinstance(e, JobCollected)]
    assert len(job_events) == 2


def test_url_only_mode_initialization():
    """Test that URL-only mode can be set at initialization."""
    adapter = ExampleOnDemandOpportunitiesAdapter(url_only_mode=True)
    assert adapter._url_only_mode is True
    
    adapter = ExampleOnDemandOpportunitiesAdapter(url_only_mode=False)
    assert adapter._url_only_mode is False
