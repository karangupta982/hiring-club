"""Tests for HTTP connector service."""

import json
import pytest
from unittest.mock import Mock, patch, MagicMock

from job_aggregator.domain.connector_profiles import APIConnectorProfile
from job_aggregator.services.http_connector import (
    HTTPConnector,
    create_http_connector,
    CollectionResult,
)


@pytest.fixture
def mock_profile():
    """Create a mock API connector profile."""
    return APIConnectorProfile(
        profile_id="test-profile",
        source_id="test-source",
        schema_version="1.0",
        access_method="api",
        pagination_strategy="page",
        base_url="https://api.example.com",
        listing_endpoint="/jobs",
        results_path="$.data[*]",
        page_param="page",
        page_size_param="limit",
        field_mapping={
            "id": "id",
            "title": "title",
            "company": "organization",
            "location": "location",
            "url": "url",
        },
        detail_strategy="listing_complete",
        http_method="GET",
        headers={"User-Agent": "Test"},
        query_params={"limit": "10"},
    )


class TestHTTPConnector:
    """Tests for HTTPConnector class."""
    
    def test_connector_initialization(self, mock_profile):
        """Connector should initialize with profile."""
        connector = HTTPConnector(mock_profile)
        
        assert connector.profile == mock_profile
        assert connector.credentials == {}
        assert connector.max_pages is None
    
    def test_connector_with_credentials(self, mock_profile):
        """Connector should accept credentials."""
        creds = {"api_key": "test-key-123"}
        connector = HTTPConnector(mock_profile, credentials=creds)
        
        assert connector.credentials == creds
    
    def test_connector_with_max_pages(self, mock_profile):
        """Connector should accept max_pages limit."""
        connector = HTTPConnector(mock_profile, max_pages=5)
        
        assert connector.max_pages == 5
    
    @patch('job_aggregator.services.http_connector.requests.Session')
    def test_build_url_with_pagination(self, mock_session, mock_profile):
        """URL building should include pagination parameters."""
        connector = HTTPConnector(mock_profile)
        
        url = connector._build_url(page=2, offset=0)
        
        assert "api.example.com/jobs" in url
        assert "page=2" in url
        assert "limit=10" in url
    
    @patch('job_aggregator.services.http_connector.requests.Session')
    def test_build_headers(self, mock_session, mock_profile):
        """Headers should be built from profile."""
        connector = HTTPConnector(mock_profile)
        
        headers = connector._build_headers()
        
        assert headers["User-Agent"] == "Test"
    
    @patch('job_aggregator.services.http_connector.requests.Session')
    def test_build_headers_with_credentials(self, mock_session):
        """Headers should substitute credentials."""
        profile = APIConnectorProfile(
            profile_id="test",
            source_id="test",
            schema_version="1.0",
            access_method="api",
            pagination_strategy="none",
            base_url="https://api.example.com",
            listing_endpoint="/jobs",  # Required field
            results_path="$",
            field_mapping={},
            detail_strategy="listing_complete",
            http_method="GET",
            headers={"Authorization": "${API_KEY}"},
            query_params={},
            credential_bindings={"api_key": "API_KEY"},
        )
        
        connector = HTTPConnector(profile, credentials={"API_KEY": "secret-123"})
        headers = connector._build_headers()
        
        assert headers["Authorization"] == "secret-123"
    
    @patch('job_aggregator.services.http_connector.requests.Session')
    def test_extract_results_from_array(self, mock_session, mock_profile):
        """Should extract results using JSONPath."""
        connector = HTTPConnector(mock_profile)
        
        data = {
            "data": [
                {"id": "1", "title": "Job 1"},
                {"id": "2", "title": "Job 2"},
            ]
        }
        
        results = connector._extract_results(data)
        
        assert len(results) == 2
        assert results[0]["id"] == "1"
        assert results[1]["id"] == "2"
    
    @patch('job_aggregator.services.http_connector.requests.Session')
    def test_convert_to_job_record(self, mock_session, mock_profile):
        """Should convert API result to JobRecord."""
        connector = HTTPConnector(mock_profile)
        
        result = {
            "id": "job-123",
            "title": "Software Engineer",
            "company": "TechCo",
            "location": "Remote",
            "url": "https://example.com/job/123",
        }
        
        record = connector._convert_to_job_record(result)
        
        assert record is not None
        assert record.source_record_id == "job-123"
        assert record.title == "Software Engineer"
        assert record.organization == "TechCo"
        assert record.location == "Remote"
        assert record.canonical_url == "https://example.com/job/123"
    
    @patch('job_aggregator.services.http_connector.requests.Session')
    def test_extract_field_simple(self, mock_session, mock_profile):
        """Should extract simple field."""
        connector = HTTPConnector(mock_profile)
        
        result = {"id": "123", "title": "Test Job"}
        value = connector._extract_field(result, "id")
        
        assert value == "123"
    
    @patch('job_aggregator.services.http_connector.requests.Session')
    def test_extract_field_nested(self, mock_session):
        """Should extract nested field."""
        profile = APIConnectorProfile(
            profile_id="test",
            source_id="test",
            schema_version="1.0",
            access_method="api",
            pagination_strategy="none",
            base_url="https://api.example.com",
            listing_endpoint="/jobs",  # Required field
            results_path="$",
            field_mapping={"fields.title": "title"},
            detail_strategy="listing_complete",
            http_method="GET",
            headers={},
            query_params={},
        )
        
        connector = HTTPConnector(profile)
        result = {"fields": {"title": "Nested Job"}}
        value = connector._extract_field(result, "title")
        
        assert value == "Nested Job"
    
    @patch('job_aggregator.services.http_connector.requests.Session')
    def test_extract_field_list_takes_first(self, mock_session):
        """Should take first element from list field."""
        profile = APIConnectorProfile(
            profile_id="test",
            source_id="test",
            schema_version="1.0",
            access_method="api",
            pagination_strategy="none",
            base_url="https://api.example.com",
            listing_endpoint="/jobs",  # Required field
            results_path="$",
            field_mapping={"tags": "tags"},
            detail_strategy="listing_complete",
            http_method="GET",
            headers={},
            query_params={},
        )
        
        connector = HTTPConnector(profile)
        result = {"tags": ["python", "remote", "senior"]}
        value = connector._extract_field(result, "tags")
        
        assert value == "python"
    
    @patch('job_aggregator.services.http_connector.requests.Session')
    def test_should_fetch_next_page_with_results(self, mock_session, mock_profile):
        """Should continue when results present."""
        connector = HTTPConnector(mock_profile)
        
        should_continue = connector._should_fetch_next_page({"data": []}, 10)
        
        assert should_continue is True
    
    @patch('job_aggregator.services.http_connector.requests.Session')
    def test_should_fetch_next_page_empty(self, mock_session, mock_profile):
        """Should stop when no results."""
        connector = HTTPConnector(mock_profile)
        
        should_continue = connector._should_fetch_next_page({"data": []}, 0)
        
        assert should_continue is False


class TestHTTPConnectorCollection:
    """Tests for HTTP connector collection flow."""
    
    @patch('job_aggregator.services.http_connector.time.sleep')  # Mock sleep to avoid delays
    @patch('job_aggregator.services.http_connector.requests.Session')
    def test_collect_success(self, mock_session_class, mock_sleep, mock_profile):
        """Should collect jobs successfully."""
        # Mock HTTP response
        mock_response = Mock()
        mock_response.json.return_value = {
            "data": [
                {"id": "1", "title": "Job 1", "company": "Co1", "location": "Remote", "url": "http://test.com/1"},
                {"id": "2", "title": "Job 2", "company": "Co2", "location": "NYC", "url": "http://test.com/2"},
            ]
        }
        mock_response.raise_for_status = Mock()
        
        # Return empty on second call to stop pagination
        mock_response_empty = Mock()
        mock_response_empty.json.return_value = {"data": []}
        mock_response_empty.raise_for_status = Mock()
        
        mock_session = Mock()
        mock_session.get.side_effect = [mock_response, mock_response_empty]
        mock_session_class.return_value = mock_session
        
        connector = HTTPConnector(mock_profile)
        result = connector.collect()
        
        assert result.success
        assert result.source_id == "test-source"
        assert result.records_collected == 2
        assert result.duration_ms >= 0
    
    @patch('job_aggregator.services.http_connector.time.sleep')  # Mock sleep
    @patch('job_aggregator.services.http_connector.requests.Session')
    def test_collect_handles_http_error(self, mock_session_class, mock_sleep, mock_profile):
        """Should handle HTTP errors gracefully."""
        mock_session = Mock()
        mock_session.get.side_effect = Exception("Connection error")
        mock_session_class.return_value = mock_session
        
        connector = HTTPConnector(mock_profile)
        result = connector.collect()
        
        assert not result.success
        assert len(result.errors) > 0
        assert "Connection error" in result.errors[0]
    
    @patch('job_aggregator.services.http_connector.time.sleep')  # Mock sleep
    @patch('job_aggregator.services.http_connector.requests.Session')
    def test_collect_handles_invalid_json(self, mock_session_class, mock_sleep, mock_profile):
        """Should handle invalid JSON response."""
        mock_response = Mock()
        mock_response.json.side_effect = json.JSONDecodeError("Invalid", "", 0)
        mock_response.raise_for_status = Mock()
        
        mock_session = Mock()
        mock_session.get.return_value = mock_response
        mock_session_class.return_value = mock_session
        
        connector = HTTPConnector(mock_profile)
        result = connector.collect()
        
        assert not result.success
        assert len(result.errors) > 0


class TestCollectionResult:
    """Tests for CollectionResult."""
    
    def test_result_initialization(self):
        """Result should initialize with required fields."""
        result = CollectionResult(
            source_id="test",
            records_collected=10,
            pages_fetched=2,
            duration_ms=1500,
            success=True,
        )
        
        assert result.source_id == "test"
        assert result.records_collected == 10
        assert result.pages_fetched == 2
        assert result.duration_ms == 1500
        assert result.success is True
        assert len(result.errors) == 0
    
    def test_result_with_errors(self):
        """Result should track errors."""
        result = CollectionResult(
            source_id="test",
            records_collected=5,
            pages_fetched=1,
            duration_ms=500,
            success=False,
            errors=("Error 1", "Error 2"),
        )
        
        assert not result.success
        assert len(result.errors) == 2


class TestCreateHTTPConnector:
    """Tests for create_http_connector factory."""
    
    def test_factory_creates_connector(self, mock_profile):
        """Factory should create configured connector."""
        connector = create_http_connector(mock_profile)
        
        assert isinstance(connector, HTTPConnector)
        assert connector.profile == mock_profile
    
    def test_factory_with_credentials(self, mock_profile):
        """Factory should pass credentials."""
        creds = {"key": "value"}
        connector = create_http_connector(mock_profile, credentials=creds)
        
        assert connector.credentials == creds
    
    def test_factory_with_max_pages(self, mock_profile):
        """Factory should pass max_pages."""
        connector = create_http_connector(mock_profile, max_pages=10)
        
        assert connector.max_pages == 10
