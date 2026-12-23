"""Policy-aware HTTP client implementation.

This module provides an HTTP client that enforces operating limits, rate limits,
retry behavior, and host boundaries as specified in the access policy.
"""

import time
from dataclasses import replace
from typing import Any
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry as Urllib3Retry

from job_aggregator.domain import (
    AutomationBlockedError,
    CollectionError,
    ErrorCategory,
    OperatingLimits,
    PolicyViolation,
    ReasonCode,
)
from job_aggregator.domain.value_objects import ResponseClassification
from job_aggregator.ports.transport import HttpRequest, HttpResponse, PolicyAwareHttpClient


class RateLimiter:
    """Simple rate limiter using token bucket algorithm."""

    def __init__(self, requests_per_minute: int | None):
        """Initialize the rate limiter.

        Args:
            requests_per_minute: Maximum requests allowed per minute (None = unlimited)
        """
        self.requests_per_minute = requests_per_minute
        self.tokens = requests_per_minute or 0
        self.last_refill = time.monotonic()
        self.min_interval = 60.0 / requests_per_minute if requests_per_minute else 0

    def acquire(self) -> None:
        """Wait until a request token is available."""
        if self.requests_per_minute is None:
            return

        now = time.monotonic()
        elapsed = now - self.last_refill

        # Refill tokens based on elapsed time
        if elapsed >= 60.0:
            self.tokens = self.requests_per_minute
            self.last_refill = now
        else:
            tokens_to_add = int(elapsed * self.requests_per_minute / 60.0)
            if tokens_to_add > 0:
                self.tokens = min(self.requests_per_minute, self.tokens + tokens_to_add)
                self.last_refill = now

        # Wait if no tokens available
        if self.tokens <= 0:
            wait_time = 60.0 - elapsed
            if wait_time > 0:
                time.sleep(wait_time)
            self.tokens = 1
            self.last_refill = time.monotonic()

        self.tokens -= 1


class ResponseClassifier:
    """Classifies HTTP responses for retry and error handling logic."""

    @staticmethod
    def classify(status_code: int, response_body: bytes | None = None) -> ResponseClassification:
        """Classify an HTTP response.

        Args:
            status_code: HTTP status code
            response_body: Optional response body for content inspection

        Returns:
            ResponseClassification with retry and error handling metadata
        """
        # Success responses
        if 200 <= status_code < 300:
            is_empty = response_body is not None and len(response_body) == 0
            return ResponseClassification(
                is_success=True,
                is_retryable=False,
                is_terminal=True,
                is_blocked=False,
                is_empty_candidate=is_empty,
                reason_code=ReasonCode.SUCCESS if not is_empty else ReasonCode.EMPTY_RESULT,
            )

        # Rate limiting - retryable
        if status_code == 429:
            return ResponseClassification(
                is_success=False,
                is_retryable=True,
                is_terminal=False,
                is_blocked=False,
                is_empty_candidate=False,
                reason_code=ReasonCode.RATE_LIMITED,
                message="Rate limit exceeded",
            )

        # Authentication/authorization failures - not retryable
        if status_code in (401, 403):
            return ResponseClassification(
                is_success=False,
                is_retryable=False,
                is_terminal=True,
                is_blocked=True,
                is_empty_candidate=False,
                reason_code=ReasonCode.AUTHENTICATION_FAILED,
                message=f"Authentication/authorization failed (HTTP {status_code})",
            )

        # Client errors (except rate limit/auth) - not retryable
        if 400 <= status_code < 500:
            return ResponseClassification(
                is_success=False,
                is_retryable=False,
                is_terminal=True,
                is_blocked=False,
                is_empty_candidate=False,
                reason_code=ReasonCode.CLIENT_ERROR,
                message=f"Client error (HTTP {status_code})",
            )

        # Server errors - retryable
        if 500 <= status_code < 600:
            # 501 Not Implemented and 505 HTTP Version Not Supported are not retryable
            if status_code in (501, 505):
                return ResponseClassification(
                    is_success=False,
                    is_retryable=False,
                    is_terminal=True,
                    is_blocked=False,
                    is_empty_candidate=False,
                    reason_code=ReasonCode.SERVER_ERROR,
                    message=f"Non-retryable server error (HTTP {status_code})",
                )

            return ResponseClassification(
                is_success=False,
                is_retryable=True,
                is_terminal=False,
                is_blocked=False,
                is_empty_candidate=False,
                reason_code=ReasonCode.SERVER_ERROR,
                message=f"Server error (HTTP {status_code})",
            )

        # Unexpected status codes - not retryable
        return ResponseClassification(
            is_success=False,
            is_retryable=False,
            is_terminal=True,
            is_blocked=False,
            is_empty_candidate=False,
            reason_code=ReasonCode.UNKNOWN_ERROR,
            message=f"Unexpected status code: {status_code}",
        )


class PolicyAwareHttpClientImpl:
    """HTTP client with policy enforcement.

    Implements the PolicyAwareHttpClient port with:
    - Request rate limiting
    - Concurrency control (via external coordination)
    - Timeout enforcement
    - Host boundary validation
    - Retry with exponential backoff
    - Retry-After header support
    """

    def __init__(
        self,
        limits: OperatingLimits,
        allowed_hosts: set[str],
        user_agent: str = "JobAggregator/1.0",
    ):
        """Initialize the policy-aware HTTP client.

        Args:
            limits: Operating limits to enforce
            allowed_hosts: Set of allowed host domains
            user_agent: User-Agent header value
        """
        self._limits = limits
        self._allowed_hosts = allowed_hosts
        self._user_agent = user_agent
        self._rate_limiter = RateLimiter(limits.requests_per_minute)
        self._session = self._create_session()
        self._request_count = 0
        self._page_count = 0

    @property
    def limits(self) -> OperatingLimits:
        """Operating limits enforced by this client."""
        return self._limits

    def _create_session(self) -> requests.Session:
        """Create a requests session with retry configuration."""
        session = requests.Session()

        # Configure retry adapter (for connection-level retries only)
        # We handle application-level retries separately
        retry_strategy = Urllib3Retry(
            total=0,  # We handle retries at application level
            connect=2,  # Retry connection errors
            read=2,  # Retry read errors
            status_forcelist=[],  # We handle status code retries separately
            backoff_factor=0.5,
        )

        adapter = HTTPAdapter(max_retries=retry_strategy)
        session.mount("http://", adapter)
        session.mount("https://", adapter)

        return session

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
        """Check if request or page limits have been reached.

        Raises:
            CollectionError: If limits have been exceeded
        """
        if self._limits.max_pages and self._page_count >= self._limits.max_pages:
            raise CollectionError(
                f"Maximum page limit ({self._limits.max_pages}) reached",
                ErrorCategory.LIMIT_EXCEEDED,
            )

    def _extract_retry_after(self, headers: dict[str, str]) -> int | None:
        """Extract Retry-After header value in seconds.

        Args:
            headers: Response headers

        Returns:
            Retry delay in seconds, or None if not present/invalid
        """
        retry_after = headers.get("Retry-After") or headers.get("retry-after")
        if not retry_after:
            return None

        try:
            # Try parsing as integer (seconds)
            return int(retry_after)
        except ValueError:
            # Could be HTTP date format, but we'll skip parsing for simplicity
            # and use configured backoff instead
            return None

    def _detect_automation_block(self, response: requests.Response) -> tuple[bool, str | None]:
        """Detect if response indicates automation is blocked.

        Args:
            response: HTTP response to check

        Returns:
            Tuple of (is_blocked, reason)
        """
        # Check for common automation blocking indicators
        try:
            content_lower = response.text.lower() if hasattr(response, 'text') and response.text else ""
        except Exception:
            # If we can't get text, assume no blocking
            return False, None

        # Login page indicators
        if any(
            indicator in content_lower
            for indicator in ["sign in", "log in", "login", "authentication required"]
        ):
            if "password" in content_lower or "username" in content_lower:
                return True, "Login page detected"

        # CAPTCHA indicators
        if any(indicator in content_lower for indicator in ["captcha", "recaptcha", "hcaptcha"]):
            return True, "CAPTCHA challenge detected"

        # Bot protection indicators
        if any(
            indicator in content_lower
            for indicator in [
                "bot detection",
                "access denied",
                "forbidden",
                "cloudflare",
                "please verify you are human",
                "automated access",
                "robot",
            ]
        ):
            # Only block if status indicates denial
            if response.status_code in (403, 503):
                return True, "Bot protection challenge detected"

        return False, None

    def request(self, req: HttpRequest) -> HttpResponse:
        """Execute an HTTP request with policy enforcement.

        Args:
            req: The HTTP request to execute

        Returns:
            HttpResponse with classification metadata

        Raises:
            AutomationBlockedError: For login/CAPTCHA/bot challenges
            CollectionError: For non-retryable failures after retry exhaustion
            PolicyViolation: For requests outside allowed host boundary
        """
        self._validate_host(req.url)
        self._check_limits()

        # Apply rate limiting
        self._rate_limiter.acquire()

        # Prepare request
        headers = dict(req.headers or {})
        headers.setdefault("User-Agent", self._user_agent)

        timeout = req.timeout_seconds or self._limits.timeout_seconds
        attempt = 0
        max_attempts = self._limits.retry_count + 1

        last_exception = None

        while attempt < max_attempts:
            attempt += 1
            self._request_count += 1

            try:
                response = self._session.request(
                    method=req.method,
                    url=req.url,
                    headers=headers,
                    params=req.params,
                    data=req.body,
                    timeout=timeout,
                    allow_redirects=True,
                )

                # Check for automation blocking
                is_blocked, block_reason = self._detect_automation_block(response)
                if is_blocked:
                    raise AutomationBlockedError(
                        block_reason or "Automation blocking detected",
                        ErrorCategory.AUTOMATION_BLOCKED,
                    )

                # Classify response
                classification = ResponseClassifier.classify(response.status_code, response.content)

                # Extract retry-after if present
                retry_after = None
                if classification.is_retryable:
                    retry_after = self._extract_retry_after(dict(response.headers))
                    if retry_after:
                        # Cap at configured maximum
                        retry_after = min(retry_after, int(self._limits.backoff_max_seconds))

                http_response = HttpResponse(
                    status_code=response.status_code,
                    headers=dict(response.headers),
                    body=response.content,
                    url=response.url,
                    classification=classification,
                    retry_after_seconds=retry_after,
                )

                # If successful or non-retryable, return
                if classification.is_success or not classification.is_retryable:
                    if classification.is_success:
                        self._page_count += 1
                    return http_response

                # Retryable error - apply backoff
                if attempt < max_attempts:
                    if retry_after:
                        time.sleep(retry_after)
                    else:
                        backoff = min(
                            self._limits.backoff_initial_seconds * (2 ** (attempt - 1)),
                            self._limits.backoff_max_seconds,
                        )
                        time.sleep(backoff)
                    continue
                else:
                    # Exhausted retries
                    raise CollectionError(
                        classification.message or f"Request failed: HTTP {response.status_code}",
                        ErrorCategory.RETRIES_EXHAUSTED,
                    )

            except requests.Timeout as e:
                last_exception = e
                if attempt < max_attempts:
                    backoff = min(
                        self._limits.backoff_initial_seconds * (2 ** (attempt - 1)),
                        self._limits.backoff_max_seconds,
                    )
                    time.sleep(backoff)
                    continue
                else:
                    raise CollectionError(
                        f"Request timeout after {max_attempts} attempts",
                        ErrorCategory.TRANSIENT_NETWORK,
                    ) from e

            except requests.ConnectionError as e:
                last_exception = e
                if attempt < max_attempts:
                    backoff = min(
                        self._limits.backoff_initial_seconds * (2 ** (attempt - 1)),
                        self._limits.backoff_max_seconds,
                    )
                    time.sleep(backoff)
                    continue
                else:
                    raise CollectionError(
                        f"Connection error after {max_attempts} attempts",
                        ErrorCategory.TRANSIENT_NETWORK,
                    ) from e

            except requests.RequestException as e:
                # Non-retryable request error
                raise CollectionError(
                    f"Request failed: {str(e)}",
                    ErrorCategory.UNKNOWN_ERROR,
                ) from e

        # Should not reach here, but handle anyway
        raise CollectionError(
            f"Request failed after {max_attempts} attempts",
            ErrorCategory.RETRIES_EXHAUSTED,
        ) from last_exception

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
        req = HttpRequest(url=url, method="GET", **kwargs)
        return self.request(req)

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
        req = HttpRequest(url=url, method="POST", **kwargs)
        return self.request(req)

    def close(self) -> None:
        """Close the HTTP session and release resources."""
        if self._session:
            self._session.close()


def create_http_client(
    limits: OperatingLimits,
    allowed_hosts: set[str],
    user_agent: str = "JobAggregator/1.0",
) -> PolicyAwareHttpClient:
    """Factory function to create a policy-aware HTTP client.

    Args:
        limits: Operating limits to enforce
        allowed_hosts: Set of allowed host domains
        user_agent: User-Agent header value

    Returns:
        PolicyAwareHttpClient implementation
    """
    return PolicyAwareHttpClientImpl(limits, allowed_hosts, user_agent)
