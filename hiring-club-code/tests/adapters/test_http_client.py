"""Tests for policy-aware HTTP client.

These tests verify that the HTTP client correctly enforces operating limits,
rate limits, retry behavior, host boundaries, and response classification.
"""

import time
from unittest.mock import Mock, patch

import pytest
import requests

from job_aggregator.adapters.http_client import (
    PolicyAwareHttpClientImpl,
    RateLimiter,
    ResponseClassifier,
    create_http_client,
)
from job_aggregator.domain import (
    AutomationBlockedError,
    CollectionError,
    OperatingLimits,
    PolicyViolation,
    ReasonCode,
)
from job_aggregator.ports.transport import HttpRequest


class TestRateLimiter:
    """Tests for the RateLimiter class."""

    def test_unlimited_rate_limiter(self):
        """Rate limiter with None allows unlimited requests."""
        limiter = RateLimiter(None)
        
        # Should not block
        for _ in range(10):
            limiter.acquire()  # Should complete immediately

    def test_rate_limiter_allows_burst(self):
        """Rate limiter allows initial burst up to limit."""
        limiter = RateLimiter(requests_per_minute=60)
        
        start = time.time()
        for _ in range(10):
            limiter.acquire()
        elapsed = time.time() - start
        
        # Should complete quickly (under 1 second for 10 requests)
        assert elapsed < 1.0

    def test_rate_limiter_enforces_limit(self):
        """Rate limiter enforces requests per minute limit."""
        limiter = RateLimiter(requests_per_minute=6)  # 1 request every 10 seconds
        
        # Consume initial tokens
        for _ in range(6):
            limiter.acquire()
        
        # Next request should wait
        start = time.time()
        limiter.acquire()
        elapsed = time.time() - start
        
        # Should have waited at least a few seconds
        # (exact timing depends on token bucket refill)
        assert elapsed > 1.0


class TestResponseClassifier:
    """Tests for the ResponseClassifier class."""

    def test_classify_success(self):
        """Successful responses are classified correctly."""
        classification = ResponseClassifier.classify(200, b"content")
        
        assert classification.is_success
        assert not classification.is_retryable
        assert classification.is_terminal
        assert not classification.is_blocked
        assert not classification.is_empty_candidate
        assert classification.reason_code == ReasonCode.SUCCESS

    def test_classify_empty_success(self):
        """Empty successful responses are marked as empty candidates."""
        classification = ResponseClassifier.classify(200, b"")
        
        assert classification.is_success
        assert not classification.is_retryable
        assert classification.is_terminal
        assert classification.is_empty_candidate
        assert classification.reason_code == ReasonCode.EMPTY_RESULT

    def test_classify_rate_limit(self):
        """Rate limit responses are retryable."""
        classification = ResponseClassifier.classify(429)
        
        assert not classification.is_success
        assert classification.is_retryable
        assert not classification.is_terminal
        assert not classification.is_blocked
        assert classification.reason_code == ReasonCode.RATE_LIMITED

    def test_classify_auth_failure(self):
        """Authentication failures are blocked and not retryable."""
        for status in [401, 403]:
            classification = ResponseClassifier.classify(status)
            
            assert not classification.is_success
            assert not classification.is_retryable
            assert classification.is_terminal
            assert classification.is_blocked
            assert classification.reason_code == ReasonCode.AUTHENTICATION_FAILED

    def test_classify_client_error(self):
        """Client errors are not retryable."""
        classification = ResponseClassifier.classify(404)
        
        assert not classification.is_success
        assert not classification.is_retryable
        assert classification.is_terminal
        assert not classification.is_blocked
        assert classification.reason_code == ReasonCode.CLIENT_ERROR

    def test_classify_server_error_retryable(self):
        """Server errors are retryable."""
        for status in [500, 502, 503, 504]:
            classification = ResponseClassifier.classify(status)
            
            assert not classification.is_success
            assert classification.is_retryable
            assert not classification.is_terminal
            assert classification.reason_code == ReasonCode.SERVER_ERROR

    def test_classify_server_error_non_retryable(self):
        """Some server errors are not retryable."""
        for status in [501, 505]:
            classification = ResponseClassifier.classify(status)
            
            assert not classification.is_success
            assert not classification.is_retryable
            assert classification.is_terminal
            assert classification.reason_code == ReasonCode.SERVER_ERROR


class TestPolicyAwareHttpClient:
    """Tests for the PolicyAwareHttpClient implementation."""

    @pytest.fixture
    def limits(self):
        """Default operating limits for tests."""
        return OperatingLimits(
            requests_per_minute=60,
            max_pages=10,
            concurrency=1,
            retry_count=3,
            backoff_initial_seconds=0.1,
            backoff_max_seconds=1.0,
            timeout_seconds=30.0,
        )

    @pytest.fixture
    def allowed_hosts(self):
        """Allowed hosts for tests."""
        return {"example.com", "api.example.com"}

    @pytest.fixture
    def client(self, limits, allowed_hosts):
        """Create a client for tests."""
        return PolicyAwareHttpClientImpl(limits, allowed_hosts)

    def test_client_creation(self, client, limits):
        """Client is created with correct limits."""
        assert client.limits == limits

    def test_host_validation_allowed(self, client):
        """Requests to allowed hosts are permitted."""
        client._validate_host("https://example.com/path")
        client._validate_host("https://api.example.com/path")

    def test_host_validation_denied(self, client):
        """Requests to disallowed hosts are rejected."""
        with pytest.raises(PolicyViolation) as exc_info:
            client._validate_host("https://unauthorized.com/path")
        
        assert "not in allowed hosts" in str(exc_info.value)

    def test_host_validation_with_port(self, client):
        """Host validation handles URLs with ports."""
        client._validate_host("https://example.com:443/path")

    def test_page_limit_enforcement(self, client):
        """Client enforces maximum page limit."""
        # Set page count to limit
        client._page_count = 10
        
        with pytest.raises(CollectionError) as exc_info:
            client._check_limits()
        
        assert "Maximum page limit" in str(exc_info.value)

    @patch("job_aggregator.adapters.http_client.requests.Session.request")
    def test_successful_request(self, mock_request, client):
        """Successful request returns response with classification."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.headers = {"Content-Type": "application/json"}
        mock_response.content = b'{"jobs": []}'
        mock_response.text = '{"jobs": []}'
        mock_response.url = "https://example.com/api"
        mock_request.return_value = mock_response

        req = HttpRequest(url="https://example.com/api")
        response = client.request(req)

        assert response.status_code == 200
        assert response.body == b'{"jobs": []}'
        assert response.classification.is_success
        assert client._page_count == 1

    @patch("job_aggregator.adapters.http_client.requests.Session.request")
    def test_retry_on_rate_limit(self, mock_request, client):
        """Client retries on rate limit with backoff."""
        # First request returns 429, second succeeds
        mock_response_429 = Mock()
        mock_response_429.status_code = 429
        mock_response_429.headers = {}
        mock_response_429.content = b"Rate limited"
        mock_response_429.text = "Rate limited"
        mock_response_429.url = "https://example.com/api"

        mock_response_200 = Mock()
        mock_response_200.status_code = 200
        mock_response_200.headers = {}
        mock_response_200.content = b"Success"
        mock_response_200.text = "Success"
        mock_response_200.url = "https://example.com/api"

        mock_request.side_effect = [mock_response_429, mock_response_200]

        req = HttpRequest(url="https://example.com/api")
        start = time.time()
        response = client.request(req)
        elapsed = time.time() - start

        assert response.status_code == 200
        assert mock_request.call_count == 2
        # Should have waited for backoff
        assert elapsed >= 0.1

    @patch("job_aggregator.adapters.http_client.requests.Session.request")
    def test_retry_respects_retry_after_header(self, mock_request, client):
        """Client respects Retry-After header."""
        mock_response_429 = Mock()
        mock_response_429.status_code = 429
        mock_response_429.headers = {"Retry-After": "1"}
        mock_response_429.content = b"Rate limited"
        mock_response_429.text = "Rate limited"
        mock_response_429.url = "https://example.com/api"

        mock_response_200 = Mock()
        mock_response_200.status_code = 200
        mock_response_200.headers = {}
        mock_response_200.content = b"Success"
        mock_response_200.text = "Success"
        mock_response_200.url = "https://example.com/api"

        mock_request.side_effect = [mock_response_429, mock_response_200]

        req = HttpRequest(url="https://example.com/api")
        response = client.request(req)

        assert response.status_code == 200

    @patch("job_aggregator.adapters.http_client.requests.Session.request")
    def test_retry_caps_retry_after(self, mock_request, client):
        """Client caps Retry-After at configured maximum."""
        mock_response = Mock()
        mock_response.status_code = 429
        mock_response.headers = {"Retry-After": "9999"}  # Huge delay
        mock_response.content = b"Rate limited"
        mock_response.text = "Rate limited"
        mock_response.url = "https://example.com/api"

        mock_request.return_value = mock_response

        req = HttpRequest(url="https://example.com/api")
        
        with pytest.raises(CollectionError):
            client.request(req)

    @patch("job_aggregator.adapters.http_client.requests.Session.request")
    def test_exhausted_retries_raises_error(self, mock_request, client):
        """Client raises error after exhausting retries."""
        mock_response = Mock()
        mock_response.status_code = 500
        mock_response.headers = {}
        mock_response.content = b"Server error"
        mock_response.text = "Server error"
        mock_response.url = "https://example.com/api"

        mock_request.return_value = mock_response

        req = HttpRequest(url="https://example.com/api")
        
        with pytest.raises(CollectionError) as exc_info:
            client.request(req)
        
        # Should have attempted retry_count + 1 times
        assert mock_request.call_count == 4  # 1 initial + 3 retries

    @patch("job_aggregator.adapters.http_client.requests.Session.request")
    def test_non_retryable_error_no_retry(self, mock_request, client):
        """Client does not retry non-retryable errors."""
        mock_response = Mock()
        mock_response.status_code = 404
        mock_response.headers = {}
        mock_response.content = b"Not found"
        mock_response.text = "Not found"
        mock_response.url = "https://example.com/api"

        mock_request.return_value = mock_response

        req = HttpRequest(url="https://example.com/api")
        response = client.request(req)

        assert response.status_code == 404
        assert mock_request.call_count == 1  # No retries

    @patch("job_aggregator.adapters.http_client.requests.Session.request")
    def test_automation_blocked_detection(self, mock_request, client):
        """Client detects automation blocking indicators."""
        mock_response = Mock()
        mock_response.status_code = 403
        mock_response.headers = {}
        mock_response.content = b"<html><body>Please log in with your password</body></html>"
        mock_response.text = "Please log in with your password"
        mock_response.url = "https://example.com/api"

        mock_request.return_value = mock_response

        req = HttpRequest(url="https://example.com/api")
        
        with pytest.raises(AutomationBlockedError) as exc_info:
            client.request(req)
        
        assert "Login page detected" in str(exc_info.value)

    @patch("job_aggregator.adapters.http_client.requests.Session.request")
    def test_captcha_detection(self, mock_request, client):
        """Client detects CAPTCHA challenges."""
        mock_response = Mock()
        mock_response.status_code = 403
        mock_response.headers = {}
        mock_response.content = b"<html><body>Please solve this CAPTCHA</body></html>"
        mock_response.text = "Please solve this CAPTCHA"
        mock_response.url = "https://example.com/api"

        mock_request.return_value = mock_response

        req = HttpRequest(url="https://example.com/api")
        
        with pytest.raises(AutomationBlockedError) as exc_info:
            client.request(req)
        
        assert "CAPTCHA" in str(exc_info.value)

    @patch("job_aggregator.adapters.http_client.requests.Session.request")
    def test_timeout_retry(self, mock_request, client):
        """Client retries on timeout."""
        mock_request.side_effect = [
            requests.Timeout("Request timed out"),
            Mock(
                status_code=200,
                headers={},
                content=b"Success",
                text="Success",
                url="https://example.com/api",
            ),
        ]

        req = HttpRequest(url="https://example.com/api")
        response = client.request(req)

        assert response.status_code == 200
        assert mock_request.call_count == 2

    @patch("job_aggregator.adapters.http_client.requests.Session.request")
    def test_timeout_exhausted(self, mock_request, client):
        """Client raises error after timeout retries exhausted."""
        mock_request.side_effect = requests.Timeout("Request timed out")

        req = HttpRequest(url="https://example.com/api")
        
        with pytest.raises(CollectionError) as exc_info:
            client.request(req)
        
        assert "timeout" in str(exc_info.value).lower()

    @patch("job_aggregator.adapters.http_client.requests.Session.request")
    def test_connection_error_retry(self, mock_request, client):
        """Client retries on connection error."""
        mock_request.side_effect = [
            requests.ConnectionError("Connection refused"),
            Mock(
                status_code=200,
                headers={},
                content=b"Success",
                text="Success",
                url="https://example.com/api",
            ),
        ]

        req = HttpRequest(url="https://example.com/api")
        response = client.request(req)

        assert response.status_code == 200
        assert mock_request.call_count == 2

    def test_get_convenience_method(self, client):
        """get() method works as convenience wrapper."""
        with patch.object(client, "request") as mock_request:
            mock_request.return_value = Mock(status_code=200)
            
            client.get("https://example.com/api", headers={"X-Custom": "value"})
            
            assert mock_request.called
            req = mock_request.call_args[0][0]
            assert req.method == "GET"
            assert req.url == "https://example.com/api"

    def test_post_convenience_method(self, client):
        """post() method works as convenience wrapper."""
        with patch.object(client, "request") as mock_request:
            mock_request.return_value = Mock(status_code=200)
            
            client.post("https://example.com/api", body=b"data")
            
            assert mock_request.called
            req = mock_request.call_args[0][0]
            assert req.method == "POST"
            assert req.url == "https://example.com/api"

    def test_factory_function(self, limits, allowed_hosts):
        """Factory function creates client correctly."""
        client = create_http_client(limits, allowed_hosts)
        
        assert client.limits == limits
