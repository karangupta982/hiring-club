"""Example usage of policy-aware transport clients.

This demonstrates how to create and use the HTTP and browser clients
with proper policy enforcement.
"""

from job_aggregator.adapters import create_browser_client, create_http_client
from job_aggregator.domain import (
    AutomationBlockedError,
    CollectionError,
    OperatingLimits,
    PolicyViolation,
)
from job_aggregator.ports.transport import BrowserRequest, HttpRequest


def example_http_usage():
    """Demonstrate HTTP client usage."""
    print("=" * 60)
    print("HTTP Client Example")
    print("=" * 60)

    # Define operating limits
    limits = OperatingLimits(
        requests_per_minute=60,  # Rate limit
        max_pages=10,  # Page limit
        concurrency=1,  # Serial execution
        retry_count=3,  # Retry attempts
        backoff_initial_seconds=2.0,  # Initial backoff
        backoff_max_seconds=30.0,  # Maximum backoff
        timeout_seconds=30.0,  # Request timeout
    )

    # Define allowed hosts
    allowed_hosts = {"httpbin.org"}

    # Create the client
    http = create_http_client(
        limits=limits,
        allowed_hosts=allowed_hosts,
        user_agent="JobAggregator/1.0 Example",
    )

    try:
        # Make a simple GET request
        print("\n1. Making a GET request to httpbin.org/get...")
        response = http.get("https://httpbin.org/get", params={"test": "value"})

        print(f"   Status: {response.status_code}")
        print(f"   Classification: {response.classification.reason_code}")
        print(f"   Success: {response.classification.is_success}")

        # Demonstrate host validation
        print("\n2. Attempting request to unauthorized host...")
        try:
            http.get("https://unauthorized.com/api")
        except PolicyViolation as e:
            print(f"   ✅ Blocked: {e}")

        # Demonstrate retry behavior with 429
        print("\n3. Requesting rate-limited endpoint...")
        # httpbin doesn't actually rate limit, but this shows the pattern
        req = HttpRequest(
            url="https://httpbin.org/status/200",
            headers={"X-Custom-Header": "value"},
        )
        response = http.request(req)
        print(f"   Status: {response.status_code}")
        print(f"   Retryable: {response.classification.is_retryable}")

        print("\n✅ HTTP client example completed successfully!")

    except CollectionError as e:
        print(f"\n❌ Collection error: {e}")
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
    finally:
        http.close()


def example_browser_usage():
    """Demonstrate browser client usage (requires Playwright)."""
    print("\n" + "=" * 60)
    print("Browser Client Example")
    print("=" * 60)

    # Define operating limits
    limits = OperatingLimits(
        max_pages=5,  # Page limit
        timeout_seconds=30.0,  # Navigation timeout
    )

    # Define allowed hosts
    allowed_hosts = {"example.com"}

    try:
        # Create the client
        print("\n1. Creating browser client...")
        browser = create_browser_client(
            limits=limits,
            allowed_hosts=allowed_hosts,
            headless=True,  # Run without UI
        )

        # Navigate to a page
        print("\n2. Navigating to example.com...")
        req = BrowserRequest(url="https://example.com")
        response = browser.navigate(req)

        print(f"   URL: {response.url}")
        print(f"   Status: {response.status_code}")
        print(f"   HTML length: {len(response.html)} chars")
        print(f"   Automation blocked: {response.detected_automation_block}")
        print(f"   Classification: {response.classification.reason_code}")

        # Extract content
        print("\n3. Extracting page title...")
        titles = browser.extract_text("h1")
        if titles:
            print(f"   Title: {titles[0]}")

        # Demonstrate host validation
        print("\n4. Attempting navigation to unauthorized host...")
        try:
            req = BrowserRequest(url="https://unauthorized.com")
            browser.navigate(req)
        except PolicyViolation as e:
            print(f"   ✅ Blocked: {e}")

        print("\n✅ Browser client example completed successfully!")

        browser.close()

    except CollectionError as e:
        print(f"\n⚠️  Browser not available: {e}")
        print("   Install with: pip install playwright && playwright install")
    except AutomationBlockedError as e:
        print(f"\n❌ Automation blocked: {e}")
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")


def example_error_handling():
    """Demonstrate error handling patterns."""
    print("\n" + "=" * 60)
    print("Error Handling Examples")
    print("=" * 60)

    limits = OperatingLimits(retry_count=2)
    allowed_hosts = {"httpbin.org"}

    http = create_http_client(limits, allowed_hosts)

    # 1. Policy violation
    print("\n1. Policy Violation (unauthorized host):")
    try:
        http.get("https://evil.com/api")
    except PolicyViolation as e:
        print(f"   Caught: {e}")

    # 2. Non-retryable error (404)
    print("\n2. Non-retryable Error (404):")
    response = http.get("https://httpbin.org/status/404")
    print(f"   Status: {response.status_code}")
    print(f"   Retryable: {response.classification.is_retryable}")
    print(f"   Terminal: {response.classification.is_terminal}")

    # 3. Successful empty response
    print("\n3. Empty Response Detection:")
    # This would need a real endpoint that returns empty content
    # Just demonstrating the classification
    print("   Empty responses are marked with is_empty_candidate=True")

    http.close()


if __name__ == "__main__":
    # Run HTTP example (should work without additional setup)
    example_http_usage()

    # Run browser example (requires Playwright)
    example_browser_usage()

    # Run error handling example
    example_error_handling()

    print("\n" + "=" * 60)
    print("All examples completed!")
    print("=" * 60)
