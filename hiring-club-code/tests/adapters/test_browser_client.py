"""Tests for policy-aware browser client.

These tests verify that the browser client correctly enforces operating limits,
detects automation barriers, validates host boundaries, and respects policy constraints.
"""

from unittest.mock import Mock, patch

import pytest

from job_aggregator.adapters.browser_client import (
    AutomationDetector,
    PolicyAwareBrowserClientImpl,
    create_browser_client,
)
from job_aggregator.domain import (
    AutomationBlockedError,
    CollectionError,
    OperatingLimits,
    PolicyViolation,
    ReasonCode,
)
from job_aggregator.ports.transport import BrowserRequest


class TestAutomationDetector:
    """Tests for the AutomationDetector class."""

    def test_detect_login_page_with_password_field(self):
        """Detector identifies login pages with password fields."""
        mock_page = Mock()
        mock_page.query_selector.side_effect = lambda sel: sel == 'input[type="password"]'
        
        html = "Please log in with your username and password"
        is_blocked, reason = AutomationDetector.detect_barrier(mock_page, html)
        
        assert is_blocked
        assert "Login" in reason

    def test_detect_captcha_in_content(self):
        """Detector identifies CAPTCHA challenges in content."""
        mock_page = Mock()
        mock_page.query_selector.return_value = None
        
        html = "Please solve this reCAPTCHA to continue"
        is_blocked, reason = AutomationDetector.detect_barrier(mock_page, html)
        
        assert is_blocked
        assert "CAPTCHA" in reason

    def test_detect_captcha_element(self):
        """Detector identifies CAPTCHA elements in DOM."""
        mock_page = Mock()
        mock_page.query_selector.side_effect = lambda sel: sel == ".g-recaptcha"
        
        html = "Welcome to our site"
        is_blocked, reason = AutomationDetector.detect_barrier(mock_page, html)
        
        assert is_blocked
        assert "CAPTCHA" in reason

    def test_detect_bot_protection_with_denied_title(self):
        """Detector identifies bot protection with denied title."""
        mock_page = Mock()
        mock_page.query_selector.return_value = None
        mock_page.title.return_value = "Access Denied"
        
        html = "bot detection system has blocked your request"
        is_blocked, reason = AutomationDetector.detect_barrier(mock_page, html)
        
        assert is_blocked
        assert "Bot protection" in reason

    def test_no_barrier_on_normal_page(self):
        """Detector does not flag normal pages."""
        mock_page = Mock()
        mock_page.query_selector.return_value = None
        mock_page.title.return_value = "Welcome"
        
        html = "Welcome to our jobs page. Apply now!"
        is_blocked, reason = AutomationDetector.detect_barrier(mock_page, html)
        
        assert not is_blocked
        assert reason is None

    def test_login_requires_multiple_indicators(self):
        """Login detection requires multiple indicators to avoid false positives."""
        mock_page = Mock()
        mock_page.query_selector.return_value = None
        
        # Single "login" mention shouldn't trigger
        html = "To apply, you can login or continue as guest"
        is_blocked, reason = AutomationDetector.detect_barrier(mock_page, html)
        
        # With current implementation, single indicator won't trigger
        # unless password field is present
        assert not is_blocked


@pytest.mark.skipif(
    not hasattr(pytest, "playwright_available"),
    reason="Playwright not available - skipping browser tests",
)
class TestPolicyAwareBrowserClient:
    """Tests for the PolicyAwareBrowserClient implementation.
    
    Note: These tests require Playwright to be installed.
    Many tests use mocking to avoid actual browser automation.
    """

    @pytest.fixture
    def limits(self):
        """Default operating limits for tests."""
        return OperatingLimits(
            max_pages=10,
            concurrency=1,
            retry_count=0,  # No retries for browser
            timeout_seconds=30.0,
        )

    @pytest.fixture
    def allowed_hosts(self):
        """Allowed hosts for tests."""
        return {"example.com", "www.example.com"}

    def test_host_validation_allowed(self, limits, allowed_hosts):
        """Requests to allowed hosts are permitted."""
        with patch("job_aggregator.adapters.browser_client.sync_playwright"):
            client = PolicyAwareBrowserClientImpl(limits, allowed_hosts, headless=True)
            
            # Should not raise
            client._validate_host("https://example.com/path")
            client._validate_host("https://www.example.com/path")
            
            client.close()

    def test_host_validation_denied(self, limits, allowed_hosts):
        """Requests to disallowed hosts are rejected."""
        with patch("job_aggregator.adapters.browser_client.sync_playwright"):
            client = PolicyAwareBrowserClientImpl(limits, allowed_hosts, headless=True)
            
            with pytest.raises(PolicyViolation) as exc_info:
                client._validate_host("https://unauthorized.com/path")
            
            assert "not in allowed hosts" in str(exc_info.value)
            client.close()

    def test_page_limit_enforcement(self, limits, allowed_hosts):
        """Client enforces maximum page limit."""
        with patch("job_aggregator.adapters.browser_client.sync_playwright"):
            client = PolicyAwareBrowserClientImpl(limits, allowed_hosts, headless=True)
            client._page_count = 10
            
            with pytest.raises(CollectionError) as exc_info:
                client._check_limits()
            
            assert "Maximum page limit" in str(exc_info.value)
            client.close()

    def test_client_creation_without_playwright(self, limits, allowed_hosts):
        """Client creation fails gracefully without Playwright."""
        with patch("job_aggregator.adapters.browser_client.PLAYWRIGHT_AVAILABLE", False):
            with pytest.raises(CollectionError) as exc_info:
                PolicyAwareBrowserClientImpl(limits, allowed_hosts)
            
            assert "Playwright is not installed" in str(exc_info.value)

    def test_response_classification_success(self, limits, allowed_hosts):
        """Successful navigation classified correctly."""
        with patch("job_aggregator.adapters.browser_client.sync_playwright"):
            client = PolicyAwareBrowserClientImpl(limits, allowed_hosts, headless=True)
            
            classification = client._classify_response(
                is_success=True,
                is_blocked=False,
            )
            
            assert classification.is_success
            assert not classification.is_blocked
            assert classification.reason_code == ReasonCode.SUCCESS
            
            client.close()

    def test_response_classification_blocked(self, limits, allowed_hosts):
        """Blocked navigation classified correctly."""
        with patch("job_aggregator.adapters.browser_client.sync_playwright"):
            client = PolicyAwareBrowserClientImpl(limits, allowed_hosts, headless=True)
            
            classification = client._classify_response(
                is_success=False,
                is_blocked=True,
                reason="CAPTCHA detected",
            )
            
            assert not classification.is_success
            assert classification.is_blocked
            assert classification.reason_code == ReasonCode.AUTOMATION_BLOCKED
            assert classification.message == "CAPTCHA detected"
            
            client.close()

    def test_navigate_success(self, limits, allowed_hosts):
        """Successful navigation returns response."""
        mock_playwright = Mock()
        mock_browser = Mock()
        mock_context = Mock()
        mock_page = Mock()
        
        mock_playwright.chromium.launch.return_value = mock_browser
        mock_browser.new_context.return_value = mock_context
        mock_context.new_page.return_value = mock_page
        
        # Mock successful navigation
        mock_response = Mock()
        mock_response.status = 200
        mock_page.goto.return_value = mock_response
        mock_page.content.return_value = "<html><body>Jobs listing</body></html>"
        mock_page.url = "https://example.com/jobs"
        mock_page.query_selector.return_value = None  # No barriers
        
        with patch("job_aggregator.adapters.browser_client.sync_playwright") as mock_sync:
            mock_sync.return_value.start.return_value = mock_playwright
            
            client = PolicyAwareBrowserClientImpl(limits, allowed_hosts, headless=True)
            req = BrowserRequest(url="https://example.com/jobs")
            
            response = client.navigate(req)
            
            assert response.url == "https://example.com/jobs"
            assert response.status_code == 200
            assert "<body>Jobs listing</body>" in response.html
            assert response.classification.is_success
            assert not response.detected_automation_block
            assert client._page_count == 1
            
            client.close()

    def test_navigate_detects_captcha(self, limits, allowed_hosts):
        """Navigation detects CAPTCHA and raises error."""
        mock_playwright = Mock()
        mock_browser = Mock()
        mock_context = Mock()
        mock_page = Mock()
        
        mock_playwright.chromium.launch.return_value = mock_browser
        mock_browser.new_context.return_value = mock_context
        mock_context.new_page.return_value = mock_page
        
        # Mock response with CAPTCHA
        mock_response = Mock()
        mock_response.status = 403
        mock_page.goto.return_value = mock_response
        mock_page.content.return_value = "<html><body>Please solve the CAPTCHA</body></html>"
        mock_page.url = "https://example.com/jobs"
        mock_page.query_selector.return_value = None
        
        with patch("job_aggregator.adapters.browser_client.sync_playwright") as mock_sync:
            mock_sync.return_value.start.return_value = mock_playwright
            
            client = PolicyAwareBrowserClientImpl(limits, allowed_hosts, headless=True)
            req = BrowserRequest(url="https://example.com/jobs")
            
            with pytest.raises(AutomationBlockedError) as exc_info:
                client.navigate(req)
            
            assert "CAPTCHA" in str(exc_info.value)
            client.close()

    def test_navigate_validates_redirect_host(self, limits, allowed_hosts):
        """Navigation validates host after redirects."""
        mock_playwright = Mock()
        mock_browser = Mock()
        mock_context = Mock()
        mock_page = Mock()
        
        mock_playwright.chromium.launch.return_value = mock_browser
        mock_browser.new_context.return_value = mock_context
        mock_context.new_page.return_value = mock_page
        
        # Mock redirect to unauthorized host
        mock_response = Mock()
        mock_response.status = 200
        mock_page.goto.return_value = mock_response
        mock_page.url = "https://unauthorized.com/jobs"  # Redirected
        mock_page.content.return_value = "<html><body>Jobs</body></html>"
        
        with patch("job_aggregator.adapters.browser_client.sync_playwright") as mock_sync:
            mock_sync.return_value.start.return_value = mock_playwright
            
            client = PolicyAwareBrowserClientImpl(limits, allowed_hosts, headless=True)
            req = BrowserRequest(url="https://example.com/jobs")
            
            with pytest.raises(PolicyViolation) as exc_info:
                client.navigate(req)
            
            assert "not in allowed hosts" in str(exc_info.value)
            client.close()

    def test_navigate_timeout(self, limits, allowed_hosts):
        """Navigation timeout raises error."""
        from job_aggregator.adapters.browser_client import PlaywrightTimeout
        
        mock_playwright = Mock()
        mock_browser = Mock()
        mock_context = Mock()
        mock_page = Mock()
        
        mock_playwright.chromium.launch.return_value = mock_browser
        mock_browser.new_context.return_value = mock_context
        mock_context.new_page.return_value = mock_page
        
        # Mock timeout
        mock_page.goto.side_effect = PlaywrightTimeout("Navigation timeout")
        
        with patch("job_aggregator.adapters.browser_client.sync_playwright") as mock_sync:
            mock_sync.return_value.start.return_value = mock_playwright
            
            client = PolicyAwareBrowserClientImpl(limits, allowed_hosts, headless=True)
            req = BrowserRequest(url="https://example.com/jobs")
            
            with pytest.raises(CollectionError) as exc_info:
                client.navigate(req)
            
            assert "timeout" in str(exc_info.value).lower()
            client.close()

    def test_extract_text(self, limits, allowed_hosts):
        """Text extraction works correctly."""
        mock_playwright = Mock()
        mock_browser = Mock()
        mock_context = Mock()
        mock_page = Mock()
        
        mock_playwright.chromium.launch.return_value = mock_browser
        mock_browser.new_context.return_value = mock_context
        mock_context.new_page.return_value = mock_page
        
        # Mock elements with text
        mock_elem1 = Mock()
        mock_elem1.text_content.return_value = "Job Title 1"
        mock_elem2 = Mock()
        mock_elem2.text_content.return_value = "Job Title 2"
        
        mock_page.query_selector_all.return_value = [mock_elem1, mock_elem2]
        
        with patch("job_aggregator.adapters.browser_client.sync_playwright") as mock_sync:
            mock_sync.return_value.start.return_value = mock_playwright
            
            client = PolicyAwareBrowserClientImpl(limits, allowed_hosts, headless=True)
            
            results = client.extract_text(".job-title")
            
            assert results == ["Job Title 1", "Job Title 2"]
            client.close()

    def test_extract_attribute(self, limits, allowed_hosts):
        """Attribute extraction works correctly."""
        mock_playwright = Mock()
        mock_browser = Mock()
        mock_context = Mock()
        mock_page = Mock()
        
        mock_playwright.chromium.launch.return_value = mock_browser
        mock_browser.new_context.return_value = mock_context
        mock_context.new_page.return_value = mock_page
        
        # Mock elements with attributes
        mock_elem1 = Mock()
        mock_elem1.get_attribute.return_value = "https://example.com/job/1"
        mock_elem2 = Mock()
        mock_elem2.get_attribute.return_value = "https://example.com/job/2"
        
        mock_page.query_selector_all.return_value = [mock_elem1, mock_elem2]
        
        with patch("job_aggregator.adapters.browser_client.sync_playwright") as mock_sync:
            mock_sync.return_value.start.return_value = mock_playwright
            
            client = PolicyAwareBrowserClientImpl(limits, allowed_hosts, headless=True)
            
            results = client.extract_attribute(".job-link", "href")
            
            assert results == ["https://example.com/job/1", "https://example.com/job/2"]
            client.close()

    def test_factory_function(self, limits, allowed_hosts):
        """Factory function creates client correctly."""
        with patch("job_aggregator.adapters.browser_client.sync_playwright"):
            client = create_browser_client(limits, allowed_hosts, headless=True)
            
            assert client.limits == limits
            client.close()


# Mark module as having Playwright available if import succeeds
try:
    from playwright.sync_api import sync_playwright
    pytest.playwright_available = True
except ImportError:
    pytest.playwright_available = False
