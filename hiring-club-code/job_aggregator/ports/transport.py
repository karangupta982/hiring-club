"""Transport ports for policy-aware HTTP and browser clients.

These ports define contracts for HTTP and browser automation that enforce
operating limits, rate limits, retry behavior, and host boundaries.
Adapters receive constrained transports and cannot construct unrestricted clients.
"""

from dataclasses import dataclass
from typing import Any, Protocol

from job_aggregator.domain import OperatingLimits, ResponseClassification


@dataclass(frozen=True)
class HttpRequest:
    """An HTTP request with policy-constrained parameters."""

    url: str
    method: str = "GET"
    headers: dict[str, str] | None = None
    params: dict[str, str] | None = None
    body: bytes | None = None
    timeout_seconds: int | None = None


@dataclass(frozen=True)
class HttpResponse:
    """An HTTP response with classification metadata."""

    status_code: int
    headers: dict[str, str]
    body: bytes
    url: str
    classification: ResponseClassification
    retry_after_seconds: int | None = None


class PolicyAwareHttpClient(Protocol):
    """Port for HTTP transport with policy enforcement.

    Enforces request rate, concurrency, timeout, allowed host boundary,
    and retry policy from operating limits. Classifies responses as
    retryable, terminal, blocked, or empty_candidate.

    Adapters receive this constrained client and cannot bypass limits
    or construct unrestricted transports.
    """

    @property
    def limits(self) -> OperatingLimits:
        """Operating limits enforced by this client."""
        ...

    def request(self, req: HttpRequest) -> HttpResponse:
        """Execute an HTTP request with policy enforcement.

        Applies rate limiting, timeout, host boundary checks, and automatic
        retry for classified transient failures. Honors Retry-After headers
        within configured maximum backoff.

        Args:
            req: The HTTP request to execute

        Returns:
            HttpResponse with classification metadata

        Raises:
            AutomationBlockedError: For login/CAPTCHA/bot challenges
            CollectionError: For non-retryable failures after retry exhaustion
            PolicyViolation: For requests outside allowed host boundary
        """
        ...

    def get(self, url: str, **kwargs: Any) -> HttpResponse:
        """Execute a GET request.

        Args:
            url: The URL to request
            **kwargs: Additional request parameters (headers, params, etc.)

        Returns:
            HttpResponse with classification metadata

        Raises:
            Same as request()
        """
        ...

    def post(self, url: str, **kwargs: Any) -> HttpResponse:
        """Execute a POST request.

        Args:
            url: The URL to request
            **kwargs: Additional request parameters (headers, body, etc.)

        Returns:
            HttpResponse with classification metadata

        Raises:
            Same as request()
        """
        ...


@dataclass(frozen=True)
class BrowserRequest:
    """A browser navigation request with policy constraints."""

    url: str
    wait_condition: str | None = None
    timeout_seconds: int | None = None
    wait_for_selector: str | None = None


@dataclass(frozen=True)
class BrowserResponse:
    """A browser response with page content and metadata."""

    url: str
    html: str
    status_code: int | None
    classification: ResponseClassification
    detected_automation_block: bool = False
    block_reason: str | None = None


class PermittedBrowserClient(Protocol):
    """Port for browser automation with strict policy enforcement.

    Only provided to adapters whose policy evidence explicitly allows
    browser automation. Stops on login, CAPTCHA, bot challenges, or
    automation prohibitions. Does not use stealth, challenge solving,
    credential harvesting, or control circumvention.

    Browser work defaults to serial execution; per-source policy may
    require stricter concurrency limits.
    """

    @property
    def limits(self) -> OperatingLimits:
        """Operating limits enforced by this client."""
        ...

    def navigate(self, req: BrowserRequest) -> BrowserResponse:
        """Navigate to a URL and retrieve page content.

        Detects login requirements, CAPTCHA, bot-protection challenges,
        and explicit automation prohibitions. Stops immediately if detected.

        Args:
            req: The browser navigation request

        Returns:
            BrowserResponse with page content and classification

        Raises:
            AutomationBlockedError: For login/CAPTCHA/bot challenge
            CollectionError: For non-retryable navigation failures
            PolicyViolation: For navigation outside allowed host boundary
        """
        ...

    def extract_text(self, selector: str) -> list[str]:
        """Extract text content matching a CSS selector.

        Args:
            selector: CSS selector for elements to extract

        Returns:
            List of text content from matching elements
        """
        ...

    def extract_attribute(self, selector: str, attribute: str) -> list[str]:
        """Extract an attribute from elements matching a CSS selector.

        Args:
            selector: CSS selector for elements
            attribute: The attribute name to extract

        Returns:
            List of attribute values from matching elements
        """
        ...

    def close(self) -> None:
        """Close the browser session and release resources."""
        ...
