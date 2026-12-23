"""Policy-aware browser client implementation.

This module provides a browser automation client that enforces operating limits,
detects automation barriers, and respects policy boundaries. Browser automation
is only provided when policy evidence explicitly permits it.
"""

import time
from typing import Any
from urllib.parse import urlparse

try:
    from playwright.sync_api import Browser, Page, sync_playwright, TimeoutError as PlaywrightTimeout
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    # Create stub types for type checking
    Browser = Any  # type: ignore
    Page = Any  # type: ignore
    PlaywrightTimeout = Exception  # type: ignore

from job_aggregator.domain import (
    AutomationBlockedError,
    CollectionError,
    ErrorCategory,
    OperatingLimits,
    PolicyViolation,
    ReasonCode,
)
from job_aggregator.domain.value_objects import ResponseClassification
from job_aggregator.ports.transport import BrowserRequest, BrowserResponse, PermittedBrowserClient


class AutomationDetector:
    """Detects automation barriers like login pages, CAPTCHA, and bot challenges."""

    # Common indicators of login pages
    LOGIN_INDICATORS = [
        "sign in",
        "log in",
        "login",
        "authentication required",
        "enter your password",
        "enter password",
        "username",
        "email address",
    ]

    # Common indicators of CAPTCHA
    CAPTCHA_INDICATORS = [
        "captcha",
        "recaptcha",
        "hcaptcha",
        "verify you are human",
        "i'm not a robot",
        "solve this puzzle",
    ]

    # Common indicators of bot protection
    BOT_PROTECTION_INDICATORS = [
        "access denied",
        "bot detection",
        "automated access",
        "cloudflare",
        "please verify",
        "security check",
        "are you a robot",
        "unusual traffic",
        "suspicious activity",
    ]

    # Common selectors for login forms
    LOGIN_SELECTORS = [
        'input[type="password"]',
        'input[name*="password"]',
        'input[id*="password"]',
        'input[name*="username"]',
        'input[name*="email"]',
        'input[id*="login"]',
        'form[action*="login"]',
        'form[action*="signin"]',
    ]

    # Common selectors for CAPTCHA
    CAPTCHA_SELECTORS = [
        'iframe[src*="recaptcha"]',
        'iframe[src*="hcaptcha"]',
        'div[class*="captcha"]',
        'div[id*="captcha"]',
        ".g-recaptcha",
        ".h-captcha",
    ]

    @staticmethod
    def detect_barrier(page: Page, html: str) -> tuple[bool, str | None]:
        """Detect if page contains automation barriers.

        Args:
            page: Playwright page object
            html: Page HTML content (lowercased)

        Returns:
            Tuple of (is_blocked, reason)
        """
        html_lower = html.lower()

        # Check for CAPTCHA (highest priority)
        for indicator in AutomationDetector.CAPTCHA_INDICATORS:
            if indicator in html_lower:
                return True, "CAPTCHA challenge detected"

        # Check for CAPTCHA elements
        for selector in AutomationDetector.CAPTCHA_SELECTORS:
            try:
                if page.query_selector(selector):
                    return True, "CAPTCHA element detected"
            except Exception:
                pass

        # Check for login page
        login_indicator_count = 0
        for indicator in AutomationDetector.LOGIN_INDICATORS:
            if indicator in html_lower:
                login_indicator_count += 1

        if login_indicator_count >= 2:
            # Need at least 2 indicators to avoid false positives
            return True, "Login page detected"

        # Check for login form elements
        for selector in AutomationDetector.LOGIN_SELECTORS:
            try:
                if page.query_selector(selector):
                    # Verify it's actually a login form by checking for password field
                    if page.query_selector('input[type="password"]'):
                        return True, "Login form detected"
            except Exception:
                pass

        # Check for bot protection
        for indicator in AutomationDetector.BOT_PROTECTION_INDICATORS:
            if indicator in html_lower:
                # Check if page title or main content suggests blocking
                try:
                    title = page.title().lower()
                    if any(word in title for word in ["denied", "blocked", "forbidden", "security"]):
                        return True, "Bot protection challenge detected"
                except Exception:
                    pass

                # If we see multiple bot indicators, it's likely a block
                bot_count = sum(1 for ind in AutomationDetector.BOT_PROTECTION_INDICATORS if ind in html_lower)
                if bot_count >= 2:
                    return True, "Bot protection challenge detected"

        return False, None


class PolicyAwareBrowserClientImpl:
    """Browser client with policy enforcement.

    Implements the PermittedBrowserClient port with:
    - Automation barrier detection
    - Host boundary validation
    - Page limit enforcement
    - Timeout enforcement
    - No stealth or challenge bypass
    """

    def __init__(
        self,
        limits: OperatingLimits,
        allowed_hosts: set[str],
        headless: bool = True,
        user_agent: str | None = None,
    ):
        """Initialize the policy-aware browser client.

        Args:
            limits: Operating limits to enforce
            allowed_hosts: Set of allowed host domains
            headless: Whether to run browser in headless mode
            user_agent: Optional User-Agent override

        Raises:
            CollectionError: If Playwright is not available
        """
        if not PLAYWRIGHT_AVAILABLE:
            raise CollectionError(
                "Playwright is not installed. Install with: pip install playwright && playwright install",
                ErrorCategory.CONFIGURATION_ERROR,
            )

        self._limits = limits
        self._allowed_hosts = allowed_hosts
        self._headless = headless
        self._user_agent = user_agent
        self._page_count = 0

        # Initialize Playwright
        self._playwright = sync_playwright().start()
        self._browser: Browser = self._playwright.chromium.launch(headless=headless)

        # Create a new page
        context_options: dict[str, Any] = {}
        if user_agent:
            context_options["user_agent"] = user_agent

        self._context = self._browser.new_context(**context_options)
        self._page: Page = self._context.new_page()

    @property
    def limits(self) -> OperatingLimits:
        """Operating limits enforced by this client."""
        return self._limits

    def _validate_host(self, url: str) -> None:
        """Validate that URL host is in allowed set.

        Args:
            url: URL to validate

        Raises:
            PolicyViolation: If host is not allowed
        """
        parsed = urlparse(url)
        host = parsed.netloc.lower()

        # Remove port if present
        if ":" in host:
            host = host.split(":")[0]

        if host not in self._allowed_hosts:
            raise PolicyViolation(
                f"Host '{host}' is not in allowed hosts for this source",
                ErrorCategory.POLICY_REJECTED,
            )

    def _check_limits(self) -> None:
        """Check if page limits have been reached.

        Raises:
            CollectionError: If limits have been exceeded
        """
        if self._limits.max_pages and self._page_count >= self._limits.max_pages:
            raise CollectionError(
                f"Maximum page limit ({self._limits.max_pages}) reached",
                ErrorCategory.LIMIT_EXCEEDED,
            )

    def _classify_response(
        self,
        is_success: bool,
        is_blocked: bool,
        reason: str | None = None,
    ) -> ResponseClassification:
        """Create a response classification.

        Args:
            is_success: Whether navigation succeeded
            is_blocked: Whether automation was blocked
            reason: Optional reason message

        Returns:
            ResponseClassification
        """
        if is_blocked:
            return ResponseClassification(
                is_success=False,
                is_retryable=False,
                is_terminal=True,
                is_blocked=True,
                is_empty_candidate=False,
                reason_code=ReasonCode.AUTOMATION_BLOCKED,
                message=reason,
            )

        if is_success:
            return ResponseClassification(
                is_success=True,
                is_retryable=False,
                is_terminal=True,
                is_blocked=False,
                is_empty_candidate=False,
                reason_code=ReasonCode.SUCCESS,
            )

        return ResponseClassification(
            is_success=False,
            is_retryable=False,
            is_terminal=True,
            is_blocked=False,
            is_empty_candidate=False,
            reason_code=ReasonCode.NAVIGATION_FAILED,
            message=reason,
        )

    def navigate(self, req: BrowserRequest) -> BrowserResponse:
        """Navigate to a URL and retrieve page content.

        Args:
            req: The browser navigation request

        Returns:
            BrowserResponse with page content and classification

        Raises:
            AutomationBlockedError: For login/CAPTCHA/bot challenge
            CollectionError: For non-retryable navigation failures
            PolicyViolation: For navigation outside allowed host boundary
        """
        self._validate_host(req.url)
        self._check_limits()

        timeout = (req.timeout_seconds or self._limits.timeout_seconds) * 1000  # Convert to ms

        try:
            # Navigate to the URL
            response = self._page.goto(req.url, timeout=timeout, wait_until="domcontentloaded")

            if response is None:
                raise CollectionError(
                    f"Navigation to {req.url} returned no response",
                    ErrorCategory.NAVIGATION_FAILED,
                )

            # Wait for additional condition if specified
            if req.wait_for_selector:
                try:
                    self._page.wait_for_selector(req.wait_for_selector, timeout=timeout)
                except PlaywrightTimeout:
                    # Selector not found, but continue - might still have content
                    pass

            # Get page content
            html = self._page.content()
            current_url = self._page.url

            # Revalidate host after any redirects
            self._validate_host(current_url)

            # Detect automation barriers
            is_blocked, block_reason = AutomationDetector.detect_barrier(self._page, html)

            if is_blocked:
                raise AutomationBlockedError(
                    block_reason or "Automation barrier detected",
                    ErrorCategory.AUTOMATION_BLOCKED,
                )

            # Get status code if available
            status_code = response.status if response else None

            # Success - increment page count
            self._page_count += 1

            classification = self._classify_response(is_success=True, is_blocked=False)

            return BrowserResponse(
                url=current_url,
                html=html,
                status_code=status_code,
                classification=classification,
                detected_automation_block=False,
            )

        except AutomationBlockedError:
            # Re-raise automation blocking errors
            raise

        except PlaywrightTimeout as e:
            raise CollectionError(
                f"Navigation timeout: {str(e)}",
                ErrorCategory.TRANSIENT_NETWORK,
            ) from e

        except Exception as e:
            # Check if error message suggests automation blocking
            error_str = str(e).lower()
            if any(
                indicator in error_str
                for indicator in ["captcha", "bot", "denied", "blocked", "forbidden"]
            ):
                raise AutomationBlockedError(
                    f"Possible automation block: {str(e)}",
                    ErrorCategory.AUTOMATION_BLOCKED,
                ) from e

            raise CollectionError(
                f"Navigation failed: {str(e)}",
                ErrorCategory.NAVIGATION_FAILED,
            ) from e

    def extract_text(self, selector: str) -> list[str]:
        """Extract text content matching a CSS selector.

        Args:
            selector: CSS selector for elements to extract

        Returns:
            List of text content from matching elements
        """
        try:
            elements = self._page.query_selector_all(selector)
            return [el.text_content() or "" for el in elements]
        except Exception as e:
            raise CollectionError(
                f"Failed to extract text with selector '{selector}': {str(e)}",
                ErrorCategory.EXTRACTION_FAILED,
            ) from e

    def extract_attribute(self, selector: str, attribute: str) -> list[str]:
        """Extract an attribute from elements matching a CSS selector.

        Args:
            selector: CSS selector for elements
            attribute: The attribute name to extract

        Returns:
            List of attribute values from matching elements
        """
        try:
            elements = self._page.query_selector_all(selector)
            results = []
            for el in elements:
                attr_value = el.get_attribute(attribute)
                if attr_value is not None:
                    results.append(attr_value)
            return results
        except Exception as e:
            raise CollectionError(
                f"Failed to extract attribute '{attribute}' with selector '{selector}': {str(e)}",
                ErrorCategory.EXTRACTION_FAILED,
            ) from e

    def close(self) -> None:
        """Close the browser session and release resources."""
        try:
            if hasattr(self, "_page") and self._page:
                self._page.close()
            if hasattr(self, "_context") and self._context:
                self._context.close()
            if hasattr(self, "_browser") and self._browser:
                self._browser.close()
            if hasattr(self, "_playwright") and self._playwright:
                self._playwright.stop()
        except Exception:
            # Ignore errors during cleanup
            pass


def create_browser_client(
    limits: OperatingLimits,
    allowed_hosts: set[str],
    headless: bool = True,
    user_agent: str | None = None,
) -> PermittedBrowserClient:
    """Factory function to create a policy-aware browser client.

    Args:
        limits: Operating limits to enforce
        allowed_hosts: Set of allowed host domains
        headless: Whether to run browser in headless mode
        user_agent: Optional User-Agent override

    Returns:
        PermittedBrowserClient implementation

    Raises:
        CollectionError: If Playwright is not available
    """
    return PolicyAwareBrowserClientImpl(limits, allowed_hosts, headless, user_agent)
