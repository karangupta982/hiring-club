# Task 2.4 Implementation Summary

## Task Description
Implement response classification and sanitized source errors - normalize transient, terminal, blocked, authentication, schema, and empty-candidate outcomes. Prevent non-retryable outcomes from entering ordinary retry paths and redact sensitive headers, credentials, and payloads from persisted errors.

## Requirements Addressed
- **3.5**: Automation blocking detection and response
- **6.7**: Error recording without exposing sensitive data
- **8.2**: Retry behavior and classification
- **8.6**: Empty result validation

## Implementation Details

### 1. Response Classification (Already Complete in Task 2.3)
The `ResponseClassifier` in `job_aggregator/adapters/http_client.py` already implements HTTP response classification with:
- Success detection (2xx codes)
- Empty response detection
- Rate limit detection (429)
- Authentication/authorization failures (401, 403) - marked as blocked
- Retryable server errors (500-504, except 501, 505)
- Non-retryable client errors (4xx)
- Proper `ResponseClassification` objects with retry/terminal/blocked flags

### 2. Error Handling and Sanitization Module
Created `job_aggregator/domain/error_handling.py` with comprehensive error handling utilities:

#### Sanitization Functions
1. **`sanitize_text(text, max_length=500)`**
   - Removes API keys, tokens, passwords, AWS credentials, JWT tokens
   - Redacts Bearer and Basic auth tokens
   - Strips credentials from URLs
   - Truncates long text with boundary marking
   - Preserves Unicode text safely

2. **`sanitize_headers(headers)`**
   - Redacts sensitive headers: Authorization, X-API-Key, Cookie, etc.
   - Case-insensitive matching
   - Returns new dictionary with sanitized values

3. **`sanitize_url(url)`**
   - Removes username:password from URLs
   - Preserves rest of URL structure

4. **`sanitize_dict(data, max_depth=3)`**
   - Recursively sanitizes nested dictionaries
   - Redacts keys containing: password, secret, token, key, auth, credential, session, cookie, csrf
   - Handles None, numeric, boolean values correctly
   - Truncates long lists (>10 items)
   - Prevents infinite recursion with depth limit

#### Exception Classification
1. **`classify_exception(exception)`**
   - Returns `ErrorClassification` with:
     - `category`: ErrorCategory constant
     - `reason_code`: ReasonCode constant
     - `is_retryable`: Whether to retry
     - `is_terminal`: Whether to stop immediately
     - `is_blocked`: Whether automation is blocked
     - `message`: Original message
     - `sanitized_message`: Cleaned message

2. **Classification Logic**
   - **PolicyViolation** → Not retryable, terminal, policy_rejected
   - **ExcludedSourceError** → Not retryable, terminal, excluded_source
   - **AutomationBlockedError** → Not retryable, terminal, blocked
   - **SchemaVersionError/CheckpointIncompatibleError** → Not retryable, terminal, schema_changed
   - **InvalidCompanyEntryError/UnsafeRedirectError** → Not retryable, terminal, company issues
   - **CollectionError** → Classification based on category
     - Transient errors (network, rate limit) → Retryable
     - Auth/blocking → Terminal and blocked
     - Others → Terminal, not retryable
   - **Unknown exceptions** → Not retryable, terminal, unknown_error

#### Sanitized Error Creation
1. **`create_sanitized_error(exception, timestamp, context)`**
   - Creates `SanitizedError` dataclass for persistence
   - Includes: category, reason_code, sanitized message, timestamp, sanitized context
   - Ready to store in `FindingsDocument.errors[]`

#### Helper Functions
- `is_retryable_error(exception)` - Quick check for retryability
- `is_terminal_error(exception)` - Quick check for terminal state
- `is_blocked_error(exception)` - Quick check for automation blocking

### 3. Integration Points

#### With HTTP Transport (Task 2.3)
- `ResponseClassifier` already classifies HTTP responses
- Error handling module provides sanitization for error persistence
- Both work together: classification determines retry, sanitization prepares for storage

#### With Adapters (Future Tasks)
Adapters will use these utilities to:
```python
try:
    response = http.get(url)
    # Process response
except Exception as exc:
    classification = classify_exception(exc)
    if not classification.is_retryable:
        error = create_sanitized_error(exc, timestamp, context)
        # Store error in findings
        raise
```

#### With Findings Assembly (Task 3.4)
- `SanitizedError` objects go into `FindingsDocument.errors[]`
- No sensitive data leaked into persisted findings

### 4. Security Features

#### Sensitive Pattern Coverage
- API keys: `api_key`, `apikey`, `access_token`, `auth_token`
- Authorization: Bearer tokens, Basic auth, custom auth headers
- AWS credentials: `aws_access_key_id`, `aws_secret_access_key`
- Passwords: `password`, `passwd`, `secret`, `credential`
- Session tokens: `session_id`, `sessionid`, JWTs
- URL credentials: `https://user:pass@host`

#### Protection Mechanisms
1. **Regex patterns** - Multiple patterns for various formats
2. **Header redaction** - Case-insensitive sensitive header detection
3. **Dictionary traversal** - Recursive sanitization with depth limits
4. **Text truncation** - Prevents unbounded error messages
5. **List truncation** - Limits context size

#### Non-Retryable Error Prevention
- Automation blocked errors marked as terminal and blocked
- Policy violations marked as terminal, never retried
- Schema incompatibility marked as terminal
- Authentication failures marked as blocked and terminal
- Only transient network/rate limit errors marked retryable

## Test Coverage

Created comprehensive test suite in `tests/domain/test_error_handling.py`:
- **53 tests total, all passing**
- Text sanitization (10 tests)
- Header sanitization (5 tests)
- URL sanitization (3 tests)
- Dictionary sanitization (6 tests)
- Exception classification (11 tests)
- Sanitized error creation (3 tests)
- Helper functions (6 tests)
- Sensitive pattern coverage (3 tests)
- Edge cases (6 tests)

### Test Categories
1. **Sanitization correctness** - Verifies sensitive data removal
2. **Classification accuracy** - Verifies exception → category mapping
3. **Retry behavior** - Verifies retryable vs terminal distinction
4. **Edge cases** - None values, Unicode, malformed data
5. **Integration** - Full flow from exception to SanitizedError

## Compliance with Requirements

### Requirement 3.5: Automation Blocking
✅ AutomationBlockedError classified as terminal and blocked
✅ No retries attempted for blocked errors
✅ Clear reason codes for login, CAPTCHA, bot challenges

### Requirement 6.7: Error Recording
✅ All errors sanitized before persistence
✅ Sensitive headers, credentials, payloads redacted
✅ Machine-readable categories and reason codes
✅ Context preserved without leaking secrets

### Requirement 8.2: Retry Behavior
✅ Transient errors marked retryable
✅ Terminal errors marked non-retryable
✅ Classification prevents non-retryable errors from retry paths
✅ Bounded retry with exponential backoff (in HTTP client)

### Requirement 8.6: Empty Result Handling
✅ Empty responses detected by ResponseClassifier
✅ `is_empty_candidate` flag in classification
✅ Distinct from failure states

## Architecture Notes

### Domain Layer Purity
- Error handling remains in domain layer
- No external dependencies (only stdlib `re`)
- Reusable across all adapters and transports

### Separation of Concerns
1. **Response classification** - HTTP transport responsibility
2. **Exception classification** - Domain error handling
3. **Sanitization** - Domain error handling
4. **Persistence** - Future findings assembly task

### Design Patterns
- **Strategy Pattern**: Different classification logic per exception type
- **Factory Pattern**: `create_sanitized_error()` factory
- **Value Objects**: `ErrorClassification`, `SanitizedError` are immutable

## Future Integration

### With Orchestrator (Task 7.2)
```python
try:
    result = adapter.collect(context)
except Exception as exc:
    classification = classify_exception(exc)
    
    if classification.is_blocked:
        # Record blocked status, no retry
        source_result = SourceResult(status=SourceStatus.BLOCKED, ...)
    elif classification.is_terminal:
        # Record failure, no retry
        source_result = SourceResult(status=SourceStatus.FAILED, ...)
    elif classification.is_retryable:
        # Attempt retry with backoff
        ...
    
    # Store sanitized error
    error = create_sanitized_error(exc, timestamp, adapter_context)
    findings.add_error(source_id, error)
```

### With Findings Document (Task 3.4)
```python
findings = FindingsDocument(
    sources={
        "source_id": SourceResult(
            status="failed",
            errors=[
                SanitizedError(
                    category="authentication_failed",
                    reason_code="authentication_failed",
                    message="Auth failed",  # Sanitized
                    timestamp="2026-01-01T00:00:00Z",
                    context={"status_code": 401}  # Sanitized
                )
            ]
        )
    }
)
```

## Files Created/Modified

### Created
1. `job_aggregator/domain/error_handling.py` - Core implementation (450+ lines)
2. `tests/domain/test_error_handling.py` - Comprehensive tests (550+ lines)
3. `TASK_2.4_SUMMARY.md` - This document

### Modified
1. `job_aggregator/domain/__init__.py` - Added exports for error handling utilities

## Verification

All tests pass:
```bash
pytest tests/domain/test_error_handling.py -v
# 53 passed in 0.22s
```

Key verifications:
- ✅ Sensitive patterns redacted correctly
- ✅ Exception classification accurate
- ✅ Retry/terminal/blocked flags correct
- ✅ Sanitization preserves structure
- ✅ No information leakage
- ✅ Edge cases handled

## Next Steps

Task 2.4 is complete. The error handling infrastructure is ready for use by:
- Task 3.1-3.4: Persistence and findings assembly
- Task 5.3, 6.1, 6.2, 7.1: Adapter implementations
- Task 7.2: Orchestrator error handling
- Task 10.3-10.5: Integration tests

## Notes

1. **ResponseClassification** (from Task 2.3) handles HTTP-level response classification
2. **Error handling module** (this task) handles adapter-level exception classification and sanitization
3. Both work together: HTTP client classifies responses → Adapter handles errors → Error module sanitizes for persistence
4. The separation allows HTTP transport to focus on retry logic while error handling focuses on safe persistence
