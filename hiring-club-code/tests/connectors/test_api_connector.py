"""Tests for API connector."""

import pytest
from datetime import datetime

from job_aggregator.connectors.api_connector import (
    APIConnector,
    PaginationState,
    APICollectionResult,
    RateLimiter,
)
from job_aggregator.domain.connector_profiles import APIConnectorProfile
from job_aggregator.domain.manifest import OperatingLimits


class MockHTTPClient:
    """Mock HTTP client for testing."""
    
    def __init__(self, responses: list[dict]):
        self.responses = responses
        self.call_count = 0
    
    async def get(self, url: str) -> dict:
        """Mock GET request."""
        if self.call_count < len(self.responses):
            response = self.responses[self.call_count]
            self.call_count += 1
            return response
        return {"jobs": []}


class TestPaginationState:
    """Test pagination state management."""
    
    def test_page_strategy_advance(self):
        """Page strategy advances current page."""
        state = PaginationState(strategy="page", current_page=1)
        
        response = {"jobs": [{"id": 1}, {"id": 2}]}
        has_more = state.advance(response)
        
        assert has_more is True
        assert state.current_page == 2
        assert state.pages_fetched == 1
    
    def test_page_strategy_completes_on_empty(self):
        """Page strategy completes when no jobs returned."""
        state = PaginationState(strategy="page", current_page=1)
        
        response = {"jobs": []}
        has_more = state.advance(response)
        
        assert has_more is False
        assert state.is_complete is True
    
    def test_page_strategy_respects_total_pages(self):
        """Page strategy stops at total_pages."""
        state = PaginationState(strategy="page", current_page=5, total_pages=5)
        
        response = {"jobs": [{"id": 1}]}
        has_more = state.advance(response)
        
        assert has_more is False
        assert state.is_complete is True
    
    def test_offset_strategy_advance(self):
        """Offset strategy advances offset by limit."""
        state = PaginationState(strategy="offset", current_offset=0, limit=20)
        
        response = {"jobs": [{"id": i} for i in range(20)]}
        has_more = state.advance(response)
        
        assert has_more is True
        assert state.current_offset == 20
        assert state.items_discovered == 20
    
    def test_offset_strategy_completes_on_partial_page(self):
        """Offset strategy completes when page not full."""
        state = PaginationState(strategy="offset", current_offset=0, limit=20)
        
        response = {"jobs": [{"id": i} for i in range(10)]}
        has_more = state.advance(response)
        
        assert has_more is False
        assert state.is_complete is True
    
    def test_offset_strategy_respects_total_count(self):
        """Offset strategy stops at total_count."""
        state = PaginationState(
            strategy="offset",
            current_offset=80,
            limit=20,
            total_count=100,
        )
        
        response = {"jobs": [{"id": i} for i in range(20)]}
        has_more = state.advance(response)
        
        assert has_more is False
        assert state.is_complete is True
    
    def test_cursor_strategy_advance(self):
        """Cursor strategy advances to next cursor."""
        state = PaginationState(strategy="cursor", current_cursor=None)
        
        response = {"jobs": [{"id": 1}], "next_cursor": "abc123"}
        has_more = state.advance(response)
        
        assert has_more is True
        assert state.current_cursor == "abc123"
        assert state.next_cursor == "abc123"
    
    def test_cursor_strategy_completes_on_no_cursor(self):
        """Cursor strategy completes when no next_cursor."""
        state = PaginationState(strategy="cursor", current_cursor="abc")
        
        response = {"jobs": [{"id": 1}]}
        has_more = state.advance(response)
        
        assert has_more is False
        assert state.is_complete is True
    
    def test_next_link_strategy_advance(self):
        """Next-link strategy advances to next URL."""
        state = PaginationState(strategy="next_link")
        
        response = {"jobs": [{"id": 1}], "next": "https://api.example.com/jobs?page=2"}
        has_more = state.advance(response)
        
        assert has_more is True
        assert state.next_url == "https://api.example.com/jobs?page=2"
    
    def test_next_link_strategy_completes_on_no_next(self):
        """Next-link strategy completes when no next URL."""
        state = PaginationState(strategy="next_link")
        
        response = {"jobs": [{"id": 1}]}
        has_more = state.advance(response)
        
        assert has_more is False
        assert state.is_complete is True
    
    def test_none_strategy_completes_immediately(self):
        """None strategy completes after first page."""
        state = PaginationState(strategy="none")
        
        response = {"jobs": [{"id": 1}]}
        has_more = state.advance(response)
        
        assert has_more is False
        assert state.is_complete is True


class TestAPIConnector:
    """Test API connector collection."""
    
    def create_profile(self, strategy: str = "page") -> APIConnectorProfile:
        """Helper to create API connector profile."""
        return APIConnectorProfile(
            profile_id="test-api-v1",
            source_id="test-source",
            schema_version="1.0",
            access_method="api_public",
            base_url="https://api.example.com",
            listing_endpoint="/jobs",
            pagination_strategy=strategy,
            results_path="$.jobs",
            page_param="page" if strategy == "page" else None,
            page_size_param="limit",
            offset_param="offset" if strategy == "offset" else None,
            cursor_param="cursor" if strategy == "cursor" else None,
        )
    
    def create_limits(self, max_requests: int = 100) -> OperatingLimits:
        """Helper to create operating limits."""
        return OperatingLimits(
            max_requests_per_day=max_requests,
            # Don't set per-minute limit in tests to avoid rate limiting delays
        )
    
    @pytest.mark.asyncio
    async def test_collect_single_page(self):
        """Collect from single-page API."""
        profile = self.create_profile("none")
        limits = self.create_limits()
        
        responses = [
            {"jobs": [
                {"id": "1", "title": "Job 1", "company": "Company A", "url": "https://example.com/1"},
                {"id": "2", "title": "Job 2", "company": "Company B", "url": "https://example.com/2"},
            ]}
        ]
        
        client = MockHTTPClient(responses)
        connector = APIConnector(profile, limits, client)
        
        result = await connector.collect("test-source", "run-001", "https://api.example.com/jobs")
        
        assert result.status == "complete"
        assert result.pages_fetched == 1
        assert result.jobs_discovered == 2
        assert result.jobs_accepted == 2
        assert len(result.jobs) == 2
    
    @pytest.mark.asyncio
    async def test_collect_multiple_pages(self):
        """Collect from multi-page API."""
        profile = self.create_profile("page")
        limits = self.create_limits()
        
        responses = [
            {"jobs": [{"id": "1", "title": "Job 1", "url": "https://example.com/1"}]},
            {"jobs": [{"id": "2", "title": "Job 2", "url": "https://example.com/2"}]},
            {"jobs": []},  # Empty page signals end
        ]
        
        client = MockHTTPClient(responses)
        connector = APIConnector(profile, limits, client)
        
        result = await connector.collect("test-source", "run-001", "https://api.example.com/jobs")
        
        assert result.status == "complete"
        assert result.pages_fetched == 2  # Stops before empty page
        assert result.jobs_discovered == 2
    
    @pytest.mark.asyncio
    async def test_collect_respects_request_limit(self):
        """Collection stops at request limit."""
        profile = self.create_profile("page")
        limits = self.create_limits(max_requests=2)
        
        responses = [
            {"jobs": [{"id": "1", "title": "Job 1", "url": "https://example.com/1"}]},
            {"jobs": [{"id": "2", "title": "Job 2", "url": "https://example.com/2"}]},
            {"jobs": [{"id": "3", "title": "Job 3", "url": "https://example.com/3"}]},
        ]
        
        client = MockHTTPClient(responses)
        connector = APIConnector(profile, limits, client)
        
        result = await connector.collect("test-source", "run-001", "https://api.example.com/jobs")
        
        assert result.status == "limited"
        assert result.pages_fetched == 2
        assert "request limit" in result.errors[0].lower()
    
    @pytest.mark.asyncio
    async def test_collect_offset_pagination(self):
        """Collect using offset pagination."""
        profile = self.create_profile("offset")
        limits = self.create_limits()
        
        responses = [
            {"jobs": [{"id": f"{i}", "title": f"Job {i}", "url": f"https://example.com/{i}"} for i in range(1, 21)]},
            {"jobs": [{"id": "21", "title": "Job 21", "url": "https://example.com/21"}]},  # Partial page
        ]
        
        client = MockHTTPClient(responses)
        connector = APIConnector(profile, limits, client)
        
        result = await connector.collect("test-source", "run-001", "https://api.example.com/jobs")
        
        assert result.status == "complete"
        assert result.pages_fetched == 2
        assert result.jobs_discovered == 21
    
    @pytest.mark.asyncio
    async def test_collect_cursor_pagination(self):
        """Collect using cursor pagination."""
        profile = self.create_profile("cursor")
        limits = self.create_limits()
        
        responses = [
            {"jobs": [{"id": "1", "title": "Job 1", "url": "https://example.com/1"}], "next_cursor": "cursor1"},
            {"jobs": [{"id": "2", "title": "Job 2", "url": "https://example.com/2"}], "next_cursor": "cursor2"},
            {"jobs": [{"id": "3", "title": "Job 3", "url": "https://example.com/3"}]},  # No next_cursor
        ]
        
        client = MockHTTPClient(responses)
        connector = APIConnector(profile, limits, client)
        
        result = await connector.collect("test-source", "run-001", "https://api.example.com/jobs")
        
        assert result.status == "complete"
        assert result.pages_fetched == 3
        assert result.jobs_discovered == 3
    
    @pytest.mark.asyncio
    async def test_build_request_url_page(self):
        """Build URL with page parameter."""
        profile = self.create_profile("page")
        limits = self.create_limits()
        client = MockHTTPClient([])
        
        connector = APIConnector(profile, limits, client)
        pagination = PaginationState(strategy="page", current_page=3)
        
        url = connector._build_request_url("https://api.example.com/jobs", pagination)
        
        assert url == "https://api.example.com/jobs?page=3"
    
    @pytest.mark.asyncio
    async def test_build_request_url_offset(self):
        """Build URL with offset parameters."""
        profile = self.create_profile("offset")
        limits = self.create_limits()
        client = MockHTTPClient([])
        
        connector = APIConnector(profile, limits, client)
        pagination = PaginationState(strategy="offset", current_offset=40, limit=20)
        
        url = connector._build_request_url("https://api.example.com/jobs", pagination)
        
        assert url == "https://api.example.com/jobs?offset=40&limit=20"
    
    @pytest.mark.asyncio
    async def test_extract_jobs_from_response(self):
        """Extract jobs from API response."""
        profile = self.create_profile()
        limits = self.create_limits()
        client = MockHTTPClient([])
        
        connector = APIConnector(profile, limits, client)
        
        response = {
            "jobs": [
                {"id": "1", "title": "Software Engineer", "company": "TechCo", "url": "https://techco.com/1"},
                {"id": "2", "title": "Product Manager", "company": "StartupXYZ", "url": "https://startupxyz.com/2"},
            ]
        }
        
        jobs = connector._extract_jobs(response, "test-source", "run-001")
        
        assert len(jobs) == 2
        assert jobs[0].title == "Software Engineer"
        assert jobs[0].organization == "TechCo"
        assert jobs[1].title == "Product Manager"
    
    @pytest.mark.asyncio
    async def test_extract_jobs_skips_invalid(self):
        """Skip jobs missing required fields."""
        profile = self.create_profile()
        limits = self.create_limits()
        client = MockHTTPClient([])
        
        connector = APIConnector(profile, limits, client)
        
        response = {
            "jobs": [
                {"id": "1", "title": "Valid Job", "url": "https://example.com/1"},
                {"id": "2"},  # Missing title
                {"title": "Missing ID"},  # Missing id
            ]
        }
        
        jobs = connector._extract_jobs(response, "test-source", "run-001")
        
        assert len(jobs) == 1
        assert jobs[0].title == "Valid Job"


class TestRateLimiter:
    """Test rate limiter."""
    
    @pytest.mark.asyncio
    async def test_acquire_allows_burst(self):
        """Rate limiter allows burst requests."""
        limiter = RateLimiter(requests_per_second=10.0, burst=5)
        
        # Should allow burst of 5 without waiting
        for _ in range(5):
            await limiter.acquire()
        
        assert limiter.tokens < 1.0
    
    @pytest.mark.asyncio
    async def test_acquire_refills_tokens(self):
        """Rate limiter refills tokens over time."""
        limiter = RateLimiter(requests_per_second=10.0, burst=1)
        
        # Use up token
        await limiter.acquire()
        assert limiter.tokens < 1.0
        
        # Wait for refill
        import asyncio
        await asyncio.sleep(0.2)
        
        # Should have refilled (0.2s * 10/s = 2 tokens, capped at burst=1)
        await limiter.acquire()
