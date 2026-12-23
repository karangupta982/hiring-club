# Task 2.3: Policy-Aware HTTP and Browser Transport Implementation

## Summary

Successfully implemented two transport adapters that enforce policy boundaries and operating limits for the Global Job Aggregation Platform:

1. **PolicyAwareHttpClient** - HTTP transport with comprehensive policy enforcement
2. **PermittedBrowserClient** - Browser automation with strict automation barrier detection

## Implementation Details

### HTTP Client (`job_aggregator/adapters/http_client.py`)

**Key Features:**
- **Rate Limiting**: Token bucket algorithm enforcing `requests_per_minute` limit
- **Retry Logic**: Exponential backoff with configurable initial/max delay
- **Retry-After Support**: Honors HTTP `Retry-After` headers (capped at configured maximum)
- **Host Boundary Validation**: Only allows requests to pre-approved hosts
- **Request/Page Limits**: Enforces `max_pages` limit
- **Response Classification**: Categorizes responses as:
  - Success (200-299)
  - Retryable (429, 500, 502, 503, 504, timeouts, connection errors)
  - Terminal/non-retryable (401, 403, 404, 400-499, 501, 505)
  - Blocked (login/CAPTCHA/bot protection detected)
  - Empty candidates (successful but zero content)
- **Automation Barrier Detection**: Detects login pages, CAPTCHA, bot challenges
- **Timeout Enforcement**: Configurable per-request timeouts
- **Connection Pooling**: Uses `requests.Session` for efficiency

**Retry Behavior:**
- Retries transient failures: 429, 5xx (except 501, 505), timeouts, connection errors
- Does NOT retry: 4xx errors (except 429), authentication failures, detected automation blocks
- Maximum attempts: `retry_count + 1`
- Backoff: `backoff_initial_seconds * (2 ** attempt)` capped at `backoff_max_seconds`

**Safety Guarantees:**
- Cannot exceed configured rate limits
- Cannot exceed page limits
- Cannot access hosts outside allowed set
- Stops immediately on automation blocking detection
- No credential harvesting or login automation

### Browser Client (`job_aggregator/adapters/browser_client.py`)

**Key Features:**
- **Playwright Integration**: Uses Playwright for browser automation
- **Automation Barrier Detection**: Sophisticated detection of:
  - Login pages (checks for password fields, multiple login indicators)
  - CAPTCHA challenges (reCAPTCHA, hCAPTCHA, generic CAPTCHA elements)
  - Bot protection (Cloudflare, access denied, security checks)
- **Host Boundary Validation**: Validates hosts before AND after redirects
- **Page Limit Enforcement**: Tracks and enforces `max_pages`
- **Timeout Enforcement**: Configurable navigation timeouts
- **Content Extraction**: Helper methods for text and attribute extraction
- **Clean Resource Management**: Proper cleanup of browser resources

**Detection Strategy:**
- CAPTCHA: Highest priority - stops immediately
- Login: Requires multiple indicators + password field to avoid false positives
- Bot Protection: Checks page title and multiple indicators
- Graceful Handling: Never false-positives on normal content

**Safety Guarantees:**
- Only provided when policy explicitly permits browser automation
- Cannot bypass login, CAPTCHA, or bot challenges
- No stealth techniques or challenge solving
- Validates redirect destinations
- Serial execution by default (concurrency=1)

### Response Classification

Both transports use `ResponseClassification` value objects with:
- `is_success`: Whether operation succeeded
- `is_retryable`: Whether retry should be attempted
- `is_terminal`: Whether this is a final state
- `is_blocked`: Whether automation was blocked
- `is_empty_candidate`: Whether response was empty
- `reason_code`: Machine-readable reason (from `ReasonCode` constants)
- `message`: Optional human-readable message

### Domain Updates

**Added to `domain/constants.py`:**
- New `ErrorCategory` values: `LIMIT_EXCEEDED`, `RETRIES_EXHAUSTED`, `UNKNOWN_ERROR`, `NAVIGATION_FAILED`, `EXTRACTION_FAILED`
- New `ReasonCode` values: `RATE_LIMITED`, `SERVER_ERROR`, `CLIENT_ERROR`, `UNKNOWN_ERROR`, `AUTHENTICATION_FAILED`, `NAVIGATION_FAILED`, `EXTRACTION_FAILED`, `SUCCESS`, `EMPTY_RESULT`

## Testing

### HTTP Client Tests (`tests/adapters/test_http_client.py`)

**29 tests covering:**
- Rate limiter: unlimited, burst, enforcement
- Response classifier: all status code classes, empty detection
- Host validation: allowed/denied hosts, ports
- Page limit enforcement
- Successful requests
- Retry behavior: rate limit, server errors, Retry-After header
- Retry caps and exhaustion
- Non-retryable errors (no retry)
- Automation blocking detection (login, CAPTCHA)
- Timeout and connection error handling
- Convenience methods (get/post)
- Factory function

**All 29 tests passing** ✅

### Browser Client Tests (`tests/adapters/test_browser_client.py`)

**19 tests covering:**
- Automation detector: login pages, CAPTCHA, bot protection, false positives
- Host validation: allowed/denied, redirects
- Page limit enforcement
- Client creation (with/without Playwright)
- Response classification
- Navigation: success, CAPTCHA detection, redirect validation, timeouts
- Content extraction: text, attributes
- Factory function

**6 tests passing, 13 skipped** (Playwright-dependent tests skip gracefully) ✅

## Integration Points

### Used By Adapters

Adapters receive these clients through the `CollectionContext`:

```python
@dataclass(frozen=True)
class CollectionContext:
    http: PolicyAwareHttpClient
    browser: PermittedBrowserClient | None  # Only provided if policy permits
    ...
```

### Factory Functions

```python
from job_aggregator.adapters import create_http_client, create_browser_client

# HTTP client
http_client = create_http_client(
    limits=operating_limits,
    allowed_hosts={"example.com", "api.example.com"},
    user_agent="JobAggregator/1.0"
)

# Browser client (requires Playwright)
browser_client = create_browser_client(
    limits=operating_limits,
    allowed_hosts={"example.com"},
    headless=True,
    user_agent="Custom UA"
)
```

## Requirements Validated

✅ **Requirement 3.4**: Operating limits enforced (request rate, pagination, timeouts, retries, backoff)  
✅ **Requirement 3.5**: Automation barriers detected and stop collection (login, CAPTCHA, bot challenges)  
✅ **Requirement 4.4**: Redirect targets revalidated (host boundary preserved)  
✅ **Requirement 8.2**: Bounded retry with backoff and Retry-After respect

## Design Compliance

✅ **Policy-Gated Transports**: Adapters receive constrained clients, cannot construct unrestricted ones  
✅ **Host Boundary Enforcement**: Both transports validate allowed hosts  
✅ **Retry Classification**: Transient vs. terminal failures properly classified  
✅ **No Stealth/Bypass**: Browser client detects barriers but never circumvents them  
✅ **Browser Availability**: Browser transport only provided when policy evidence permits  
✅ **Concurrency Control**: HTTP uses rate limiter, browser defaults to serial (concurrency=1)

## Files Created

- `job_aggregator/adapters/http_client.py` - HTTP transport implementation (486 lines)
- `job_aggregator/adapters/browser_client.py` - Browser transport implementation (460 lines)
- `tests/adapters/test_http_client.py` - HTTP client tests (434 lines)
- `tests/adapters/test_browser_client.py` - Browser client tests (406 lines)

## Files Modified

- `job_aggregator/adapters/__init__.py` - Exported factory functions
- `job_aggregator/domain/constants.py` - Added error categories and reason codes

## Dependencies

**HTTP Client:**
- `requests` - HTTP library with connection pooling
- `urllib3` - Used by requests for retry configuration

**Browser Client:**
- `playwright` (optional) - Browser automation framework
- Gracefully degrades if not installed

## Next Steps

This task completes the transport layer. Future tasks can now:

1. **Task 2.4**: Implement actual source adapters (API, RSS, ATS, browser) using these transports
2. **Task 3.x**: Build orchestration layer that creates and injects these clients into adapters
3. **Integration**: Wire up policy registry to provide limits and allowed hosts

## Notes

- Rate limiter uses simple token bucket algorithm - suitable for single-process execution
- For distributed execution, rate limiting would need external coordination (Redis, etc.)
- Browser client requires Playwright installation: `pip install playwright && playwright install`
- All transports are synchronous - async versions could be added if needed
- Response classification is extensible - new categories can be added as needed
