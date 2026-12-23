"""Example usage of error handling and sanitization utilities.

This demonstrates how adapters and orchestrators will use the error handling
module to classify exceptions and create sanitized errors for persistence.
"""

from datetime import datetime

from job_aggregator.domain import (
    ErrorCategory,
    ReasonCode,
    AutomationBlockedError,
    CollectionError,
    PolicyViolation,
    classify_exception,
    create_sanitized_error,
    is_retryable_error,
    is_blocked_error,
    sanitize_text,
    sanitize_headers,
)


def example_1_classify_automation_blocked():
    """Example: Classify an automation blocked error."""
    print("=" * 60)
    print("Example 1: Automation Blocked Error")
    print("=" * 60)
    
    # Adapter encounters CAPTCHA
    exc = AutomationBlockedError(
        "CAPTCHA detected at https://api_key:secret123@example.com/jobs",
        ErrorCategory.AUTOMATION_BLOCKED
    )
    
    # Classify the exception
    classification = classify_exception(exc)
    
    print(f"Original message: {exc.message}")
    print(f"Sanitized message: {classification.sanitized_message}")
    print(f"Category: {classification.category}")
    print(f"Reason code: {classification.reason_code}")
    print(f"Is retryable: {classification.is_retryable}")
    print(f"Is terminal: {classification.is_terminal}")
    print(f"Is blocked: {classification.is_blocked}")
    print()


def example_2_collection_error_with_context():
    """Example: Create sanitized error with context for persistence."""
    print("=" * 60)
    print("Example 2: Collection Error with Context")
    print("=" * 60)
    
    # Adapter encounters authentication failure
    exc = CollectionError(
        "Authentication failed with status 401",
        ErrorCategory.AUTHENTICATION_FAILED
    )
    exc.context = {'category': ErrorCategory.AUTHENTICATION_FAILED}
    exc.reason_code = ReasonCode.AUTHENTICATION_FAILED
    
    # Create sanitized error for persistence
    context = {
        'url': 'https://example.com/api/jobs',
        'api_key': 'sk_live_abc123def456',
        'status_code': 401,
        'headers': {
            'Authorization': 'Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...',
            'X-API-Key': 'secret_key_789'
        }
    }
    
    timestamp = datetime.utcnow().isoformat() + 'Z'
    sanitized_error = create_sanitized_error(exc, timestamp, context)
    
    print(f"Category: {sanitized_error.category}")
    print(f"Reason code: {sanitized_error.reason_code}")
    print(f"Message: {sanitized_error.message}")
    print(f"Timestamp: {sanitized_error.timestamp}")
    print(f"Sanitized context: {sanitized_error.context}")
    print()


def example_3_adapter_error_handling():
    """Example: How an adapter would handle errors."""
    print("=" * 60)
    print("Example 3: Adapter Error Handling Pattern")
    print("=" * 60)
    
    def simulate_adapter_collection():
        """Simulates an adapter collecting from a source."""
        # Simulate various errors
        errors = [
            PolicyViolation("Host not in allowed list"),
            CollectionError("Network timeout", ErrorCategory.TRANSIENT_NETWORK),
            AutomationBlockedError("Login page detected"),
        ]
        
        for exc in errors:
            print(f"\n--- Processing: {type(exc).__name__} ---")
            
            # Quick checks
            if is_blocked_error(exc):
                print(f"⛔ Automation blocked - stopping collection")
                # Update source status to BLOCKED
                
            elif is_retryable_error(exc):
                print(f"🔄 Retryable error - will retry with backoff")
                # Apply retry logic
                
            else:
                print(f"❌ Terminal error - no retry")
                # Mark source as FAILED
            
            # Create sanitized error for persistence
            timestamp = datetime.utcnow().isoformat() + 'Z'
            sanitized = create_sanitized_error(exc, timestamp)
            print(f"   Category: {sanitized.category}")
            print(f"   Reason: {sanitized.reason_code}")
    
    simulate_adapter_collection()
    print()


def example_4_sanitize_response_headers():
    """Example: Sanitize HTTP response headers before logging."""
    print("=" * 60)
    print("Example 4: Sanitize Response Headers")
    print("=" * 60)
    
    # Raw headers from HTTP response
    raw_headers = {
        'Content-Type': 'application/json',
        'X-RateLimit-Remaining': '99',
        'Authorization': 'Bearer sk_live_1234567890abcdef',
        'Set-Cookie': 'session_id=abc123def456; HttpOnly',
        'X-API-Key': 'api_key_secret_789',
    }
    
    print("Raw headers:")
    for key, value in raw_headers.items():
        print(f"  {key}: {value}")
    
    # Sanitize before logging/storing
    sanitized = sanitize_headers(raw_headers)
    
    print("\nSanitized headers:")
    for key, value in sanitized.items():
        print(f"  {key}: {value}")
    print()


def example_5_sanitize_error_message():
    """Example: Sanitize error messages containing sensitive data."""
    print("=" * 60)
    print("Example 5: Sanitize Error Messages")
    print("=" * 60)
    
    # Error messages that might contain sensitive data
    messages = [
        "Failed to connect to https://admin:password123@api.example.com",
        "API request failed with Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.payload.signature",
        "Authentication error: api_key=sk_live_1234567890 is invalid",
        "AWS credentials aws_access_key_id=AKIAIOSFODNN7EXAMPLE not found",
    ]
    
    for msg in messages:
        sanitized = sanitize_text(msg, max_length=200)
        print(f"\nOriginal: {msg}")
        print(f"Sanitized: {sanitized}")
    print()


def example_6_orchestrator_usage():
    """Example: How the orchestrator would use error handling."""
    print("=" * 60)
    print("Example 6: Orchestrator Pattern")
    print("=" * 60)
    
    # Simulates orchestrator running multiple adapters
    adapters = [
        ("source_a", None),  # Success
        ("source_b", CollectionError("Timeout", ErrorCategory.TRANSIENT_NETWORK)),
        ("source_c", AutomationBlockedError("CAPTCHA")),
        ("source_d", PolicyViolation("Not permitted")),
    ]
    
    findings_errors = {}
    
    print("\nProcessing adapters:")
    for source_id, error in adapters:
        if error is None:
            print(f"  ✅ {source_id}: Success")
            continue
        
        classification = classify_exception(error)
        
        if classification.is_blocked:
            status = "BLOCKED"
            icon = "⛔"
        elif classification.is_terminal:
            status = "FAILED"
            icon = "❌"
        else:
            status = "RETRY_WAIT"
            icon = "🔄"
        
        print(f"  {icon} {source_id}: {status} - {classification.reason_code}")
        
        # Store sanitized error
        timestamp = datetime.utcnow().isoformat() + 'Z'
        sanitized_error = create_sanitized_error(error, timestamp)
        findings_errors[source_id] = sanitized_error
    
    print("\nFindings document will contain sanitized errors:")
    for source_id, error in findings_errors.items():
        print(f"  {source_id}: {error.category} - {error.message}")
    print()


if __name__ == "__main__":
    example_1_classify_automation_blocked()
    example_2_collection_error_with_context()
    example_3_adapter_error_handling()
    example_4_sanitize_response_headers()
    example_5_sanitize_error_message()
    example_6_orchestrator_usage()
    
    print("=" * 60)
    print("All examples completed!")
    print("=" * 60)
