"""Test helper functions and fixtures.

Provides mock objects and utilities for testing adapters and other components.
"""

from datetime import date, datetime, timezone
from typing import Any

from job_aggregator.domain import (
    AccessMethod,
    CollectionMode,
    OperatingLimits,
    PolicyEvidence,
    RedistributionPolicy,
    RedistributionStatus,
    SourceDefinition,
)
from job_aggregator.ports import (
    Clock,
    CollectionContext,
    HttpRequest,
    HttpResponse,
    PermittedBrowserClient,
    PolicyAwareHttpClient,
    PolicySnapshot,
)


class MockClock:
    """Mock clock for testing."""
    
    def __init__(self, timestamp: str | None = None):
        self._timestamp = timestamp or "2024-01-15T10:00:00Z"
    
    def utc_timestamp(self) -> str:
        """Return fixed UTC timestamp."""
        return self._timestamp
    
    def utc_now(self) -> datetime:
        """Return fixed datetime."""
        return datetime.fromisoformat(self._timestamp.replace("Z", "+00:00"))


class MockPolicyAwareHttpClient:
    """Mock HTTP client for testing."""
    
    def __init__(self, responses: dict[str, dict[str, Any]] | None = None):
        self._responses = responses or {}
        self._requests: list[HttpRequest] = []
    
    def get(self, url: str, **kwargs: Any) -> HttpResponse:
        """Mock GET request."""
        request = HttpRequest(
            method="GET",
            url=url,
            headers=kwargs.get("headers", {}),
            params=kwargs.get("params"),
            body=None,
        )
        self._requests.append(request)
        
        response_data = self._responses.get(url, {"status": 200, "body": {}})
        return HttpResponse(
            status=response_data.get("status", 200),
            headers=response_data.get("headers", {}),
            body=response_data.get("body"),
            url=url,
        )
    
    def post(self, url: str, **kwargs: Any) -> HttpResponse:
        """Mock POST request."""
        request = HttpRequest(
            method="POST",
            url=url,
            headers=kwargs.get("headers", {}),
            params=kwargs.get("params"),
            body=kwargs.get("json") or kwargs.get("data"),
        )
        self._requests.append(request)
        
        response_data = self._responses.get(url, {"status": 200, "body": {}})
        return HttpResponse(
            status=response_data.get("status", 200),
            headers=response_data.get("headers", {}),
            body=response_data.get("body"),
            url=url,
        )


def create_mock_clock(timestamp: str = "2024-01-15T10:00:00Z") -> Clock:
    """Create a mock clock with fixed timestamp.
    
    Args:
        timestamp: ISO format timestamp string
        
    Returns:
        Mock clock instance
    """
    return MockClock(timestamp)


def create_mock_policy_snapshot(
    source_id: str = "test_source",
    policy_version: str = "v1.0.0",
    access_method: AccessMethod = AccessMethod.OPEN_DATA,
    automation_permitted: bool = True,
    redistribution_status: RedistributionStatus = RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
    attribution_text: str = "Test Source",
    evidence_url: str = "https://example.com/terms",
    license_id: str = "test-license",
    allowed_fields: tuple[str, ...] | None = None,
    verified_at: date | None = None,
    verified_by: str = "test-reviewer",
) -> PolicySnapshot:
    """Create a mock policy snapshot for testing.
    
    Args:
        source_id: Source identifier
        policy_version: Policy version identifier
        access_method: Access method enum value
        automation_permitted: Whether automation is allowed
        redistribution_status: Redistribution status enum value
        attribution_text: Attribution text
        evidence_url: Evidence URL
        license_id: License identifier
        allowed_fields: Tuple of allowed fields for redistribution
        verified_at: Verification date
        verified_by: Verifier identifier
        
    Returns:
        Mock PolicySnapshot instance
    """
    redistribution = RedistributionPolicy(
        status=redistribution_status,
        allowed_fields=allowed_fields,
        attribution_text=attribution_text,
        attribution_url=evidence_url,
        license=license_id,
        obligations=("retain_attribution",),
    )
    
    evidence = PolicyEvidence(
        url=evidence_url,
        verified_at=verified_at or date.today(),
        verified_by=verified_by,
        expiry_date=None,
        notes=None,
    )
    
    limits = OperatingLimits(
        requests_per_minute=None,
        max_pages=None,
        concurrency=1,
        retry_count=3,
        backoff_initial_seconds=2.0,
        backoff_max_seconds=30.0,
    )
    
    return PolicySnapshot(
        source_id=source_id,
        policy_version=policy_version,
        access_method=access_method,
        automation_permitted=automation_permitted,
        redistribution=redistribution,
        evidence=evidence,
        limits=limits,
        snapshot_timestamp="2024-01-15T10:00:00Z",
    )


def create_mock_source_definition(
    source_id: str = "test_source",
    adapter_id: str = "monthly_opendata",
    modes: tuple[CollectionMode, ...] | None = None,
    enabled: bool = True,
    adapter_config: dict[str, Any] | None = None,
) -> SourceDefinition:
    """Create a mock source definition for testing.
    
    Args:
        source_id: Source identifier
        adapter_id: Adapter type identifier
        modes: Collection modes tuple
        enabled: Whether source is enabled
        adapter_config: Adapter-specific configuration
        
    Returns:
        Mock SourceDefinition instance
    """
    return SourceDefinition(
        source_id=source_id,
        adapter_id=adapter_id,
        modes=modes or (CollectionMode.MONTHLY,),
        enabled=enabled,
        extraction_profile=None,
        metadata=adapter_config or {},
    )


def create_mock_collection_context(
    run_id: str = "test-run-123",
    source: SourceDefinition | None = None,
    policy: PolicySnapshot | None = None,
    checkpoint: dict[str, Any] | None = None,
    http_client: PolicyAwareHttpClient | None = None,
    browser_client: PermittedBrowserClient | None = None,
    clock: Clock | None = None,
) -> CollectionContext:
    """Create a mock collection context for testing.
    
    Args:
        run_id: Run identifier
        source: Source definition
        policy: Policy snapshot
        checkpoint: Checkpoint data
        http_client: HTTP client
        browser_client: Browser client
        clock: Clock instance
        
    Returns:
        Mock CollectionContext instance
    """
    return CollectionContext(
        run_id=run_id,
        source=source or create_mock_source_definition(),
        policy=policy or create_mock_policy_snapshot(),
        checkpoint=checkpoint,
        http=http_client or MockPolicyAwareHttpClient(),
        browser=browser_client,
        clock=clock or create_mock_clock(),
    )
