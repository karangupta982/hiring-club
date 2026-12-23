"""Example usage of the On-Demand Opportunities Adapter.

This demonstrates:
- Creating an on-demand opportunity adapter
- Two collection patterns: full listing and URL-only
- Explicit triggering (never auto-scheduled)
- Policy-aware collection with rate limits
"""

from datetime import datetime, timezone
from job_aggregator.adapters.sources.example_ondemand_opportunities import ExampleOnDemandOpportunitiesAdapter
from job_aggregator.domain import (
    AccessMethod,
    CollectionMode,
    OperatingLimits,
    PolicyEvidence,
    RedistributionPolicy,
    RedistributionStatus,
    SourceDefinition,
)
from job_aggregator.ports import CollectionContext
from job_aggregator.ports.policy_snapshot import PolicySnapshot


def example_full_listing_collection():
    """Example: Collect full opportunity listings when platform permits."""
    
    print("=== Example: Full Listing Collection (On-Demand) ===\n")
    
    # 1. Create adapter
    adapter = ExampleOnDemandOpportunitiesAdapter(url_only_mode=False)
    
    print(f"Adapter ID: {adapter.descriptor.adapter_id}")
    print(f"Source ID: {adapter.descriptor.source_id}")
    print(f"Supported Modes: {[m.value for m in adapter.descriptor.supported_modes]}")
    print(f"Mode: {adapter.descriptor.supported_modes[0].value}")
    print(f"Requires Company Context: {adapter.descriptor.requires_company_context}")
    print()
    
    # 2. Create source definition
    source = SourceDefinition(
        source_id="example_ondemand_opportunities",
        adapter_id="example_opportunity_adapter",
        modes=(CollectionMode.ON_DEMAND,),
        enabled=False,  # Disabled until policy verified
        extraction_profile=None,
        metadata={
            "description": "Example on-demand opportunity source",
            "api_base_url": "https://api.opportunities.example.com",
            "url_only_mode": False,
        },
    )
    
    # 3. Create policy snapshot
    policy = PolicySnapshot(
        source_id="example_ondemand_opportunities",
        policy_version="v1.0",
        access_method=AccessMethod.PUBLIC_API,
        automation_permitted=True,
        redistribution=RedistributionPolicy(
            status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
            allowed_fields=(
                "source_record_id",
                "title",
                "organization",
                "canonical_url",
                "publication_timestamp",
                "collection_timestamp",
                "employment_type",
                "compensation",
            ),
            attribution_text="Opportunities from Example Network",
            attribution_url="https://opportunities.example.com",
            license="proprietary",
            obligations=("retain_attribution", "non_commercial_only", "explicit_trigger_required"),
        ),
        evidence=PolicyEvidence(
            url="https://opportunities.example.com/api-terms",
            verified_at="2024-01-01",
            verified_by="pending",
            expiry_date="2024-12-31",
            notes="PLACEHOLDER - requires real verification before enablement",
        ),
        limits=OperatingLimits(
            requests_per_minute=15,  # Stricter rate limit for on-demand
            max_pages=5,             # Limited pagination
            max_records=50,          # Maximum 50 opportunities per run
            concurrency=1,
            retry_count=2,
            backoff_initial_seconds=2.0,
            backoff_max_seconds=20.0,
            timeout_seconds=30.0,
        ),
        snapshot_timestamp=datetime.now(timezone.utc).isoformat(),
    )
    
    print("Source Configuration:")
    print(f"  - Enabled: {source.enabled} (disabled until policy verified)")
    print(f"  - Mode: {source.modes[0].value}")
    print(f"  - URL-Only Mode: {source.metadata.get('url_only_mode', False)}")
    print()
    
    print("Policy Configuration:")
    print(f"  - Access Method: {policy.access_method.value}")
    print(f"  - Redistribution: {policy.redistribution.status.value}")
    print(f"  - Max Records: {policy.limits.max_records}")
    print(f"  - Max Pages: {policy.limits.max_pages}")
    print(f"  - Requests/Min: {policy.limits.requests_per_minute}")
    print(f"  - Obligations: {', '.join(policy.redistribution.obligations)}")
    print()
    
    print("Collection Pattern:")
    print("  - Full listing collection (title, description, compensation, etc.)")
    print("  - Explicitly triggered by operator (never auto-scheduled)")
    print("  - Policy-aware HTTP client enforces rate limits")
    print("  - Supports checkpoint resume for interrupted runs")
    print()
    
    print("Note: This adapter is DISABLED and uses placeholder policy evidence.")
    print("Real usage requires verified access and redistribution terms.")
    print()


def example_url_only_collection():
    """Example: Collect only URLs when platform prohibits full listing scraping."""
    
    print("=== Example: URL-Only Collection (On-Demand) ===\n")
    
    # 1. Create adapter in URL-only mode
    adapter = ExampleOnDemandOpportunitiesAdapter(url_only_mode=True)
    
    print(f"Adapter ID: {adapter.descriptor.adapter_id}")
    print(f"Mode: URL-Only Collection")
    print()
    
    # 2. Create source definition for URL-only
    source = SourceDefinition(
        source_id="example_ondemand_urls",
        adapter_id="example_opportunity_adapter",
        modes=(CollectionMode.ON_DEMAND,),
        enabled=False,
        extraction_profile=None,
        metadata={
            "description": "Example on-demand opportunity source (URL-only)",
            "api_base_url": "https://api.opportunities.example.com",
            "url_only_mode": True,  # Explicitly set URL-only mode
        },
    )
    
    # 3. Create policy snapshot with stricter limits for URL-only
    policy = PolicySnapshot(
        source_id="example_ondemand_urls",
        policy_version="v1.0",
        access_method=AccessMethod.PUBLIC_API,
        automation_permitted=True,
        redistribution=RedistributionPolicy(
            status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
            allowed_fields=(
                "source_record_id",
                "canonical_url",
                "title",  # May be available
                "publication_timestamp",
                "collection_timestamp",
            ),
            attribution_text="Opportunity URLs from Example Network",
            attribution_url="https://opportunities.example.com",
            license="proprietary",
            obligations=(
                "retain_attribution",
                "non_commercial_only",
                "explicit_trigger_required",
                "url_only_collection",
            ),
        ),
        evidence=PolicyEvidence(
            url="https://opportunities.example.com/api-terms",
            verified_at="2024-01-01",
            verified_by="pending",
            expiry_date="2024-12-31",
            notes="PLACEHOLDER - URL-only mode for platforms prohibiting listing scraping",
        ),
        limits=OperatingLimits(
            requests_per_minute=10,  # Even stricter for URL-only
            max_pages=3,             # Fewer pages
            max_records=30,          # Fewer records
            concurrency=1,
            retry_count=2,
            backoff_initial_seconds=2.0,
            backoff_max_seconds=20.0,
            timeout_seconds=30.0,
        ),
        snapshot_timestamp=datetime.now(timezone.utc).isoformat(),
    )
    
    print("Source Configuration:")
    print(f"  - Enabled: {source.enabled} (disabled until policy verified)")
    print(f"  - Mode: {source.modes[0].value}")
    print(f"  - URL-Only Mode: {source.metadata.get('url_only_mode', True)}")
    print()
    
    print("Policy Configuration:")
    print(f"  - Access Method: {policy.access_method.value}")
    print(f"  - Redistribution: {policy.redistribution.status.value}")
    print(f"  - Max Records: {policy.limits.max_records} (stricter than full listing)")
    print(f"  - Max Pages: {policy.limits.max_pages}")
    print(f"  - Requests/Min: {policy.limits.requests_per_minute} (stricter rate limit)")
    print()
    
    print("Collection Pattern:")
    print("  - URL-only collection (canonical URLs with minimal metadata)")
    print("  - Most JobRecord fields are null (organization, description, etc.)")
    print("  - Used when platform API doesn't permit full listing scraping")
    print("  - Still provides verified opportunity URLs for downstream processing")
    print()
    
    print("Collected Fields:")
    print("  - source_record_id: Yes")
    print("  - canonical_url: Yes")
    print("  - title: Maybe (if provided)")
    print("  - organization: No")
    print("  - description: No")
    print("  - location: No")
    print("  - compensation: No")
    print("  - employment_type: No")
    print()
    
    print("Note: This adapter is DISABLED and uses placeholder policy evidence.")
    print("Real usage requires verified access and redistribution terms.")
    print()


def example_on_demand_trigger():
    """Example: How on-demand adapters are explicitly triggered."""
    
    print("=== Example: On-Demand Trigger (Never Auto-Scheduled) ===\n")
    
    print("On-Demand Mode Characteristics:")
    print("  1. Never runs automatically on a schedule")
    print("  2. Must be explicitly selected by operator")
    print("  3. Triggered through CLI or Internal REST interface")
    print("  4. Suitable for:")
    print("     - AI-work/talent platforms (Turing, Toptal, Upwork, etc.)")
    print("     - Opportunity networks that don't provide daily feeds")
    print("     - Platforms requiring manual/authenticated access")
    print("     - Sources with strict rate limits or usage quotas")
    print()
    
    print("CLI Trigger Example:")
    print("  $ jobs collect --mode on-demand --source example_ondemand_opportunities")
    print()
    
    print("REST Trigger Example:")
    print("  POST /internal/v1/runs")
    print("  {")
    print('    "mode": "on_demand",')
    print('    "source_ids": ["example_ondemand_opportunities"]')
    print("  }")
    print()
    
    print("Daily/Monthly Mode Comparison:")
    print("  - Daily Mode: Runs automatically once per day for all enabled sources")
    print("  - Monthly Mode: Runs automatically once per month for all enabled sources")
    print("  - On-Demand Mode: ONLY runs when explicitly requested with source IDs")
    print()
    
    print("Policy Obligations:")
    print("  - explicit_trigger_required: Never add to auto-schedule")
    print("  - Operator must name specific sources")
    print("  - Respects stricter rate limits and quotas")
    print()


if __name__ == "__main__":
    # Run examples
    example_full_listing_collection()
    print("-" * 70)
    print()
    
    example_url_only_collection()
    print("-" * 70)
    print()
    
    example_on_demand_trigger()
