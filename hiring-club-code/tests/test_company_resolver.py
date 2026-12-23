"""Tests for company-to-source resolution with verified mappings and redirect safety.

This test suite covers:
1. Explicit company-to-source mappings
2. Source hint resolution
3. Safe discovery with redirect validation
4. Domain boundary checks (eTLD+1)
5. Company identity preservation in redirects
6. Unresolved handling (no guessing)
"""

import pytest
from dataclasses import dataclass
from typing import Protocol
from unittest.mock import Mock

from job_aggregator.application.company_resolver import (
    CompanyResolver,
    CompanyResolution,
    CompanyResolutionStatus,
)
from job_aggregator.domain import (
    CompanyEntry,
    SourceDefinition,
    CollectionMode,
    AdapterDescriptor,
    AdapterKind,
    UnsafeRedirectError,
    OperatingLimits,
    ResponseClassification,
)
from job_aggregator.ports.transport import HttpResponse


# ============================================================================
# Test Fixtures and Mocks
# ============================================================================

@dataclass(frozen=True)
class MockMappingRegistry:
    """Mock company mapping registry for testing."""
    
    mappings: dict[str, str]
    permitted_sources: set[str]
    
    def get_mapping(self, company_name: str) -> str | None:
        return self.mappings.get(company_name)
    
    def is_permitted_destination(self, source_id: str) -> bool:
        return source_id in self.permitted_sources


@dataclass(frozen=True)
class MockSourceRegistry:
    """Mock source registry for testing."""
    
    sources: dict[str, SourceDefinition]
    
    def get_source(self, source_id: str) -> SourceDefinition | None:
        return self.sources.get(source_id)


def create_test_source(source_id: str, adapter_id: str = "test_adapter") -> SourceDefinition:
    """Create a test source definition."""
    return SourceDefinition(
        source_id=source_id,
        adapter_id=adapter_id,
        modes=(CollectionMode.COMPANY_ATS,),
        enabled=True,
        extraction_profile=None,
        metadata={},
    )


def create_test_company(
    name: str,
    careers_url: str | None = None,
    source_hint: str | None = None,
    line: int = 1,
) -> CompanyEntry:
    """Create a test company entry."""
    return CompanyEntry(
        company_name=name,
        careers_url=careers_url,
        source_hint=source_hint,
        source_line_number=line,
        metadata={},
    )


def create_mock_http_response(
    final_url: str,
    status_code: int = 200,
) -> HttpResponse:
    """Create a mock HTTP response."""
    return HttpResponse(
        status_code=status_code,
        headers={},
        body=b"<html><body>Test</body></html>",
        url=final_url,
        classification=ResponseClassification(
            is_success=True,
            is_retryable=False,
            is_terminal=False,
            is_blocked=False,
            is_empty_candidate=False,
            reason_code="success",
        ),
    )


class MockHttpClient:
    """Mock HTTP client for testing redirect behavior."""
    
    def __init__(self, response_url: str, raise_error: Exception | None = None):
        self.response_url = response_url
        self.raise_error = raise_error
        self.requests_made: list[str] = []
        self.limits = OperatingLimits(
            requests_per_minute=30,
            max_pages=20,
            concurrency=1,
            retry_count=3,
            backoff_initial_seconds=2,
            backoff_max_seconds=30,
        )
    
    def get(self, url: str, **kwargs) -> HttpResponse:
        self.requests_made.append(url)
        if self.raise_error:
            raise self.raise_error
        return create_mock_http_response(self.response_url)
    
    def request(self, req) -> HttpResponse:
        return self.get(req.url)
    
    def post(self, url: str, **kwargs) -> HttpResponse:
        return self.get(url)


# ============================================================================
# Tests: Explicit Mappings
# ============================================================================

def test_resolve_with_explicit_mapping():
    """Test that explicit company-to-source mappings are resolved first."""
    # Setup
    source = create_test_source("greenhouse_ats")
    mapping_registry = MockMappingRegistry(
        mappings={"Acme Corp": "greenhouse_ats"},
        permitted_sources={"greenhouse_ats"},
    )
    source_registry = MockSourceRegistry(sources={"greenhouse_ats": source})
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    company = create_test_company("Acme Corp")
    
    # Execute
    result = resolver.resolve(company)
    
    # Verify
    assert result.status == CompanyResolutionStatus.RESOLVED
    assert result.source == source
    assert "Explicit mapping" in result.reason
    assert result.company == company


def test_resolve_explicit_mapping_source_not_found():
    """Test when explicit mapping exists but source definition is missing."""
    # Setup
    mapping_registry = MockMappingRegistry(
        mappings={"Acme Corp": "missing_source"},
        permitted_sources=set(),
    )
    source_registry = MockSourceRegistry(sources={})
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    company = create_test_company("Acme Corp")
    
    # Execute
    result = resolver.resolve(company)
    
    # Verify
    assert result.status == CompanyResolutionStatus.UNRESOLVED
    assert result.source is None
    assert "not found" in result.reason


# ============================================================================
# Tests: Source Hint Resolution
# ============================================================================

def test_resolve_with_source_hint():
    """Test that source hints from companies.md are resolved."""
    # Setup
    source = create_test_source("lever_ats")
    mapping_registry = MockMappingRegistry(mappings={}, permitted_sources=set())
    source_registry = MockSourceRegistry(sources={"lever_ats": source})
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    company = create_test_company("Beta Inc", source_hint="lever_ats")
    
    # Execute
    result = resolver.resolve(company)
    
    # Verify
    assert result.status == CompanyResolutionStatus.RESOLVED
    assert result.source == source
    assert "Source hint" in result.reason


def test_resolve_source_hint_not_found():
    """Test when source hint doesn't match any registered source."""
    # Setup
    mapping_registry = MockMappingRegistry(mappings={}, permitted_sources=set())
    source_registry = MockSourceRegistry(sources={})
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    company = create_test_company("Beta Inc", source_hint="unknown_ats")
    
    # Execute
    result = resolver.resolve(company)
    
    # Verify
    assert result.status == CompanyResolutionStatus.UNRESOLVED
    assert result.source is None
    assert "not found" in result.reason


# ============================================================================
# Tests: Safe Discovery - Same Domain
# ============================================================================

def test_resolve_safe_discovery_same_domain():
    """Test safe discovery when redirect stays within same domain."""
    # Setup
    source = create_test_source("custom_ats")
    mapping_registry = MockMappingRegistry(
        mappings={},
        permitted_sources={"custom_ats"},
    )
    source_registry = MockSourceRegistry(sources={"custom_ats": source})
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    company = create_test_company(
        "Acme Corp",
        careers_url="https://acme.com/careers",
    )
    
    # Mock HTTP client that redirects within same domain
    http_client = MockHttpClient(response_url="https://jobs.acme.com/listings")
    
    # Execute
    result = resolver.resolve(company, http_client)
    
    # Verify - same domain but unrecognized source pattern
    assert result.status == CompanyResolutionStatus.UNRESOLVED
    assert result.source is None
    assert "Same-domain" in result.reason
    assert "no source identified" in result.reason


def test_resolve_safe_discovery_cross_domain_to_known_ats():
    """Test safe discovery when redirect goes to a known ATS with company identity preserved."""
    # Setup
    source = create_test_source("greenhouse_ats")
    mapping_registry = MockMappingRegistry(
        mappings={},
        permitted_sources={"greenhouse_ats"},
    )
    source_registry = MockSourceRegistry(sources={"greenhouse_ats": source})
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    company = create_test_company(
        "Acme Corp",
        careers_url="https://acme.com/careers",
    )
    
    # Mock HTTP client that redirects cross-domain to greenhouse with identity preserved
    http_client = MockHttpClient(response_url="https://boards.greenhouse.io/acme")
    
    # Execute
    result = resolver.resolve(company, http_client)
    
    # Verify - should be resolved because:
    # 1. Company identity "acme" is preserved in the URL
    # 2. greenhouse_ats is in permitted_sources
    assert result.status == CompanyResolutionStatus.RESOLVED
    assert result.source == source
    assert "greenhouse_ats" in result.reason
    assert len(http_client.requests_made) == 1


def test_resolve_safe_discovery_no_redirect():
    """Test safe discovery when no redirect occurs and source is recognized."""
    # Setup
    source = create_test_source("lever_ats")
    mapping_registry = MockMappingRegistry(
        mappings={},
        permitted_sources={"lever_ats"},
    )
    source_registry = MockSourceRegistry(sources={"lever_ats": source})
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    company = create_test_company(
        "Beta Inc",
        careers_url="https://jobs.lever.co/beta",
    )
    
    # Mock HTTP client with no redirect (same URL returned)
    http_client = MockHttpClient(response_url="https://jobs.lever.co/beta")
    
    # Execute
    result = resolver.resolve(company, http_client)
    
    # Verify - lever.co domain, identified as lever_ats
    assert result.status == CompanyResolutionStatus.RESOLVED
    assert result.source == source
    assert result.redirect_destination is None


def test_resolve_safe_discovery_same_domain_unidentified():
    """Test when same-domain redirect occurs but source can't be identified."""
    # Setup
    mapping_registry = MockMappingRegistry(mappings={}, permitted_sources=set())
    source_registry = MockSourceRegistry(sources={})
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    company = create_test_company(
        "Custom Corp",
        careers_url="https://custom.com/jobs",
    )
    
    # Mock HTTP client - same domain but unrecognized pattern
    http_client = MockHttpClient(response_url="https://custom.com/jobs/list")
    
    # Execute
    result = resolver.resolve(company, http_client)
    
    # Verify
    assert result.status == CompanyResolutionStatus.UNRESOLVED
    assert result.source is None
    assert "Same-domain" in result.reason
    assert "no source identified" in result.reason


# ============================================================================
# Tests: Safe Discovery - Cross-Domain with Identity Preserved
# ============================================================================

def test_resolve_cross_domain_identity_preserved_permitted():
    """Test cross-domain redirect with company identity preserved and permitted destination."""
    # Setup
    source = create_test_source("workday_ats")
    mapping_registry = MockMappingRegistry(
        mappings={},
        permitted_sources={"workday_ats"},
    )
    source_registry = MockSourceRegistry(sources={"workday_ats": source})
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    company = create_test_company(
        "GlobalTech",
        careers_url="https://globaltech.com/careers",
    )
    
    # Mock HTTP client - cross-domain but identity preserved in URL
    http_client = MockHttpClient(
        response_url="https://globaltech.wd1.myworkdayjobs.com/careers"
    )
    
    # Execute
    result = resolver.resolve(company, http_client)
    
    # Verify
    assert result.status == CompanyResolutionStatus.RESOLVED
    assert result.source == source
    assert "Cross-domain" in result.reason
    assert "preserved identity" in result.reason
    assert result.redirect_destination is not None


def test_resolve_cross_domain_identity_lost():
    """Test that cross-domain redirect without identity preservation is unsafe."""
    # Setup
    mapping_registry = MockMappingRegistry(mappings={}, permitted_sources=set())
    source_registry = MockSourceRegistry(sources={})
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    company = create_test_company(
        "SecureCorp",
        careers_url="https://securecorp.com/jobs",
    )
    
    # Mock HTTP client - cross-domain, identity NOT preserved
    http_client = MockHttpClient(response_url="https://genericats.com/jobs/12345")
    
    # Execute
    result = resolver.resolve(company, http_client)
    
    # Verify
    assert result.status == CompanyResolutionStatus.UNSAFE_REDIRECT
    assert result.source is None
    assert "Unsafe redirect" in result.reason or "identity not preserved" in result.reason


def test_resolve_cross_domain_identity_preserved_not_permitted():
    """Test cross-domain redirect with identity but destination not permitted."""
    # Setup
    mapping_registry = MockMappingRegistry(
        mappings={},
        permitted_sources=set(),  # No permitted destinations
    )
    source_registry = MockSourceRegistry(sources={})
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    company = create_test_company(
        "DataCorp",
        careers_url="https://datacorp.com/careers",
    )
    
    # Mock HTTP client - identity preserved but source not permitted
    http_client = MockHttpClient(
        response_url="https://datacorp.greenhouse.io/jobs"
    )
    
    # Execute
    result = resolver.resolve(company, http_client)
    
    # Verify
    assert result.status == CompanyResolutionStatus.UNSAFE_REDIRECT
    assert result.source is None


# ============================================================================
# Tests: Domain Boundary Extraction
# ============================================================================

def test_extract_registered_domain_basic():
    """Test registered domain extraction for common cases."""
    resolver = CompanyResolver(
        MockMappingRegistry(mappings={}, permitted_sources=set()),
        MockSourceRegistry(sources={}),
    )
    
    # Test cases
    assert resolver._extract_registered_domain("https://www.example.com/path") == "example.com"
    assert resolver._extract_registered_domain("https://careers.example.com") == "example.com"
    assert resolver._extract_registered_domain("https://example.com") == "example.com"
    assert resolver._extract_registered_domain("https://sub.domain.example.com") == "example.com"


def test_company_identity_preserved():
    """Test company identity preservation detection."""
    resolver = CompanyResolver(
        MockMappingRegistry(mappings={}, permitted_sources=set()),
        MockSourceRegistry(sources={}),
    )
    
    # Identity preserved cases
    assert resolver._company_identity_preserved(
        "Acme Corp",
        "https://acmecorp.greenhouse.io/jobs",
    )
    assert resolver._company_identity_preserved(
        "Global Tech",
        "https://jobs.lever.co/globaltech",
    )
    assert resolver._company_identity_preserved(
        "DataSystems Inc",
        "https://datasystemsinc.wd1.myworkdayjobs.com/careers",
    )
    
    # Identity NOT preserved
    assert not resolver._company_identity_preserved(
        "SecureSoft",
        "https://genericats.com/jobs/12345",
    )
    assert not resolver._company_identity_preserved(
        "TechVentures",
        "https://careers.example.com/apply",
    )


# ============================================================================
# Tests: Source Identification
# ============================================================================

def test_identify_source_from_url():
    """Test source identification from URL patterns."""
    resolver = CompanyResolver(
        MockMappingRegistry(mappings={}, permitted_sources=set()),
        MockSourceRegistry(sources={}),
    )
    
    # Known ATS patterns
    assert resolver._identify_source_from_url("https://boards.greenhouse.io/company") == "greenhouse_ats"
    assert resolver._identify_source_from_url("https://jobs.lever.co/company") == "lever_ats"
    assert resolver._identify_source_from_url("https://company.wd1.myworkdayjobs.com/careers") == "workday_ats"
    assert resolver._identify_source_from_url("https://jobs.smartrecruiters.com/Company") == "smartrecruiters_ats"
    
    # Unknown pattern
    assert resolver._identify_source_from_url("https://unknown-ats.com/jobs") is None


# ============================================================================
# Tests: Unresolved Cases
# ============================================================================

def test_resolve_unresolved_no_mapping_no_url():
    """Test that companies without mapping or URL are unresolved."""
    # Setup
    mapping_registry = MockMappingRegistry(mappings={}, permitted_sources=set())
    source_registry = MockSourceRegistry(sources={})
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    company = create_test_company("Unknown Corp")  # No URL, no hint
    
    # Execute
    result = resolver.resolve(company)
    
    # Verify
    assert result.status == CompanyResolutionStatus.UNRESOLVED
    assert result.source is None
    assert "No explicit mapping" in result.reason
    assert "no careers URL" in result.reason


def test_resolve_unresolved_url_but_no_http_client():
    """Test that companies with URL but no HTTP client are unresolved."""
    # Setup
    mapping_registry = MockMappingRegistry(mappings={}, permitted_sources=set())
    source_registry = MockSourceRegistry(sources={})
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    company = create_test_company("Beta Corp", careers_url="https://beta.com/jobs")
    
    # Execute without HTTP client
    result = resolver.resolve(company, http_client=None)
    
    # Verify
    assert result.status == CompanyResolutionStatus.UNRESOLVED
    assert result.source is None
    assert "discovery not available" in result.reason


def test_resolve_discovery_failed_http_error():
    """Test that HTTP errors during discovery result in DISCOVERY_FAILED."""
    # Setup
    mapping_registry = MockMappingRegistry(mappings={}, permitted_sources=set())
    source_registry = MockSourceRegistry(sources={})
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    company = create_test_company("Error Corp", careers_url="https://error.com/jobs")
    
    # Mock HTTP client that raises an error
    http_client = MockHttpClient(
        response_url="",
        raise_error=Exception("Connection timeout"),
    )
    
    # Execute
    result = resolver.resolve(company, http_client)
    
    # Verify
    assert result.status == CompanyResolutionStatus.DISCOVERY_FAILED
    assert result.source is None
    assert "HTTP request failed" in result.reason or "Discovery failed" in result.reason


# ============================================================================
# Tests: Priority Order
# ============================================================================

def test_resolution_priority_explicit_mapping_wins():
    """Test that explicit mappings take priority over source hints."""
    # Setup
    mapped_source = create_test_source("greenhouse_ats")
    hint_source = create_test_source("lever_ats")
    
    mapping_registry = MockMappingRegistry(
        mappings={"Priority Corp": "greenhouse_ats"},
        permitted_sources={"greenhouse_ats", "lever_ats"},
    )
    source_registry = MockSourceRegistry(
        sources={
            "greenhouse_ats": mapped_source,
            "lever_ats": hint_source,
        }
    )
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    # Company has both explicit mapping and source hint
    company = create_test_company(
        "Priority Corp",
        source_hint="lever_ats",  # This should be ignored
    )
    
    # Execute
    result = resolver.resolve(company)
    
    # Verify - explicit mapping wins
    assert result.status == CompanyResolutionStatus.RESOLVED
    assert result.source == mapped_source
    assert "Explicit mapping" in result.reason


def test_resolution_priority_hint_before_discovery():
    """Test that source hints take priority over URL discovery."""
    # Setup
    hint_source = create_test_source("lever_ats")
    
    mapping_registry = MockMappingRegistry(
        mappings={},
        permitted_sources={"lever_ats"},
    )
    source_registry = MockSourceRegistry(sources={"lever_ats": hint_source})
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    # Company has hint and URL
    company = create_test_company(
        "Hint Corp",
        careers_url="https://hintcorp.com/jobs",
        source_hint="lever_ats",
    )
    
    # HTTP client should not be used
    http_client = MockHttpClient(response_url="https://somewhere-else.com")
    
    # Execute
    result = resolver.resolve(company, http_client)
    
    # Verify - hint wins, no HTTP request made
    assert result.status == CompanyResolutionStatus.RESOLVED
    assert result.source == hint_source
    assert "Source hint" in result.reason
    assert len(http_client.requests_made) == 0


# ============================================================================
# Tests: Edge Cases
# ============================================================================

def test_resolve_empty_company_name():
    """Test handling of edge case with empty company name."""
    # Setup
    mapping_registry = MockMappingRegistry(mappings={}, permitted_sources=set())
    source_registry = MockSourceRegistry(sources={})
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    company = create_test_company("", careers_url="https://test.com")
    
    # Execute
    result = resolver.resolve(company)
    
    # Verify - should be unresolved
    assert result.status == CompanyResolutionStatus.UNRESOLVED
    assert result.source is None


def test_resolve_url_with_special_characters():
    """Test handling of URLs with special characters."""
    # Setup
    source = create_test_source("greenhouse_ats")
    mapping_registry = MockMappingRegistry(
        mappings={},
        permitted_sources={"greenhouse_ats"},
    )
    source_registry = MockSourceRegistry(sources={"greenhouse_ats": source})
    resolver = CompanyResolver(mapping_registry, source_registry)
    
    company = create_test_company(
        "Special Corp",
        careers_url="https://boards.greenhouse.io/special?dept=eng&loc=sf",
    )
    
    http_client = MockHttpClient(
        response_url="https://boards.greenhouse.io/special?dept=eng&loc=sf"
    )
    
    # Execute
    result = resolver.resolve(company, http_client)
    
    # Verify
    assert result.status == CompanyResolutionStatus.RESOLVED
    assert result.source == source
