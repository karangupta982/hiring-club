"""Example demonstrating how the application ports are used.

This file shows the intended usage patterns for the defined ports
without implementing the actual adapters (that's for later tasks).
"""

from collections.abc import Iterator

from job_aggregator.domain import (
    AdapterDescriptor,
    AdapterKind,
    CollectionMode,
    JobRecord,
    OperatingLimits,
    Provenance,
)
from job_aggregator.ports import (
    AdapterEvent,
    CheckpointCompleted,
    CollectionContext,
    EmptyObserved,
    JobCollected,
    SourceAdapter,
    SourceWarning,
    StartCollectionCommand,
)


# Example 1: Implementing a source adapter
class ExampleApiAdapter:
    """Example implementation of SourceAdapter protocol.
    
    This demonstrates how a real adapter would implement the contract.
    The adapter receives constrained capabilities through CollectionContext
    and cannot bypass policy or enable itself.
    """
    
    @property
    def descriptor(self) -> AdapterDescriptor:
        return AdapterDescriptor(
            source_id="example_api",
            modes=(CollectionMode.DAILY,),
            kind=AdapterKind.PUBLIC_API,
            schema_version="1.0.0",
            requires_company_context=False,
        )
    
    def collect(self, context: CollectionContext) -> Iterator[AdapterEvent]:
        """Collect jobs using policy-constrained HTTP client.
        
        Note: Adapter CANNOT:
        - Enable/disable itself
        - Modify policy
        - Create unrestricted HTTP clients
        - Bypass operating limits
        """
        # Use the policy-aware HTTP client provided in context
        response = context.http.get("https://api.example.com/jobs")
        
        # Adapter can only yield events, not manipulate policy
        for item in response.body:  # type: ignore
            job = JobRecord(
                source_record_id=str(item["id"]),  # type: ignore
                title=item["title"],  # type: ignore
                organization=item.get("company"),  # type: ignore
                location=item.get("location"),  # type: ignore
                canonical_url=item["url"],  # type: ignore
                description=item.get("description"),  # type: ignore
                publication_timestamp=item.get("posted_at"),  # type: ignore
                collection_timestamp=context.clock.utc_timestamp(),
                employment_type=None,
                compensation=None,
                experience=None,
                provenance=Provenance(
                    source_id=context.source.source_id,
                    source_record_url=item["url"],  # type: ignore
                    collected_via="public_api",
                    policy_version=context.policy.policy_version,
                    attribution={"required": True},
                    redistribution={"status": "allowed_with_attribution"},
                ),
                source_data=item,  # type: ignore
            )
            yield JobCollected(record=job)
        
        # Signal checkpoint completion for resume capability
        yield CheckpointCompleted(
            checkpoint={"page": 1, "last_id": "123"}  # type: ignore
        )


# Example 2: Creating a collection command (from CLI or REST)
def example_start_collection():
    """Example of creating a collection command.
    
    Both CLI and REST transports create this same command structure,
    ensuring transport-independent application logic.
    """
    command = StartCollectionCommand(
        mode=CollectionMode.DAILY,
        source_ids=("example_api", "another_source"),
        resume_run_id=None,
        requested_by="operator@example.com",
    )
    
    # This command would be passed to CollectionApplication.start()
    return command


# Example 3: Demonstrating security constraints
def example_security_constraints():
    """Demonstrate that adapters receive only constrained capabilities."""
    
    # An adapter receives CollectionContext with these constraints:
    # 
    # context = CollectionContext(
    #     run_id="run-123",
    #     source=source_definition,          # Read-only
    #     policy=policy_snapshot,            # Read-only, immutable
    #     checkpoint=None,
    #     http=policy_aware_http_client,     # Enforces OperatingLimits
    #     browser=None,                      # Optional, also constrained
    #     clock=clock,
    # )
    
    # The adapter CANNOT:
    # ❌ context.policy.automation_permitted = True  # Frozen dataclass
    # ❌ context.enable_source()                     # Method doesn't exist
    # ❌ context.bypass_policy()                     # Method doesn't exist
    # ❌ context.get_raw_http_client()               # Method doesn't exist
    # ❌ import requests; requests.get(...)          # Still can, but shouldn't
    
    # The adapter CAN:
    # ✅ response = context.http.get(url)            # Uses constrained client
    # ✅ yield JobCollected(record)                  # Emit events
    # ✅ yield CheckpointCompleted(checkpoint)       # Signal progress
    # ✅ yield EmptyObserved("No jobs found")        # Report empty result
    # ✅ yield SourceWarning("Rate limit approached") # Report warnings
    # ✅ raise AdapterError("Failed to parse")       # Raise exceptions
    
    print("Security constraints demonstrated in comments above")


# Example 4: Policy-aware transport usage
def example_transport_constraints():
    """Demonstrate how transport protocols enforce limits."""
    
    # PolicyAwareHttpClient enforces these from OperatingLimits:
    limits = OperatingLimits(
        requests_per_minute=30,
        max_pages=20,
        concurrency=1,
        retry_count=3,
        backoff_initial_seconds=2,
        backoff_max_seconds=30,
    )
    
    # The HTTP client implementation would:
    # 1. Rate limit to 30 requests/minute
    # 2. Stop after 20 pages
    # 3. Enforce serial execution (concurrency=1)
    # 4. Retry up to 3 times on transient failures
    # 5. Use exponential backoff (2s initial, 30s max)
    # 6. Honor Retry-After headers within max backoff
    # 7. Classify responses (retryable, terminal, blocked, empty)
    # 8. Raise AutomationBlockedError for login/CAPTCHA
    
    print(f"Transport would enforce: {limits}")


# Example 5: Event streaming pattern
def example_event_streaming():
    """Demonstrate adapter event streaming pattern."""
    
    # Adapters yield events as they collect, enabling:
    # - Streaming results (no need to load all jobs in memory)
    # - Progress tracking (checkpoints enable resume)
    # - Error handling (warnings don't stop collection)
    # - Auditability (events captured in platform state)
    
    def mock_adapter_collect() -> Iterator[AdapterEvent]:
        # Collect first page
        for i in range(10):
            yield JobCollected(record=None)  # type: ignore
        yield CheckpointCompleted(checkpoint={"page": 1})  # type: ignore
        
        # Collect second page
        for i in range(10):
            yield JobCollected(record=None)  # type: ignore
        yield CheckpointCompleted(checkpoint={"page": 2})  # type: ignore
        
        # Report a warning
        yield SourceWarning(
            category="rate_limit_approached",
            message="80% of rate limit used",
        )
        
        # Empty result
        yield EmptyObserved(message="Page 3 returned no results")
    
    events = list(mock_adapter_collect())
    print(f"Adapter yielded {len(events)} events")


if __name__ == "__main__":
    print("=" * 60)
    print("Application Ports Usage Examples")
    print("=" * 60)
    print()
    
    print("1. Source Adapter Implementation")
    print("   See ExampleApiAdapter class above")
    print()
    
    print("2. Collection Command Creation")
    command = example_start_collection()
    print(f"   Created: {command.mode} with {len(command.source_ids)} sources")
    print()
    
    print("3. Security Constraints")
    example_security_constraints()
    print()
    
    print("4. Transport Constraints")
    example_transport_constraints()
    print()
    
    print("5. Event Streaming Pattern")
    example_event_streaming()
    print()
    
    print("=" * 60)
    print("All examples completed successfully!")
    print("=" * 60)
