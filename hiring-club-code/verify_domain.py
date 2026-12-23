#!/usr/bin/env python3
"""Verification script demonstrating the domain models work correctly."""

from datetime import datetime, date

from job_aggregator.domain import (
    AccessMethod,
    AccessPolicy,
    AdapterDescriptor,
    AdapterKind,
    AutomationPermission,
    CollectionMode,
    CollectionRun,
    JobRecord,
    OperatingLimits,
    PolicyClassification,
    PolicyEvidence,
    Provenance,
    RedistributionPolicy,
    RedistributionStatus,
    RunStatus,
    SourceDefinition,
    is_excluded_source,
    is_policy_permitted,
    validate_source_id,
)


def main():
    """Demonstrate core domain functionality."""
    
    print("=" * 70)
    print("Global Job Aggregation Platform - Domain Model Verification")
    print("=" * 70)
    
    # 1. Collection Modes
    print("\n1. Collection Modes:")
    for mode in CollectionMode:
        print(f"   - {mode.value}")
    
    # 2. Excluded Sources
    print("\n2. Excluded Sources (LinkedIn, Naukri):")
    print(f"   - Is 'linkedin' excluded? {is_excluded_source('linkedin')}")
    print(f"   - Is 'example_source' excluded? {is_excluded_source('example_source')}")
    
    # 3. Create a Source Definition
    print("\n3. Source Definition:")
    source = SourceDefinition(
        source_id="example_api_source",
        adapter_id="example_api_adapter",
        modes=(CollectionMode.DAILY, CollectionMode.MONTHLY),
        enabled=True
    )
    print(f"   - Source ID: {source.source_id}")
    print(f"   - Enabled: {source.enabled}")
    print(f"   - Modes: {[m.value for m in source.modes]}")
    
    # 4. Create an Access Policy
    print("\n4. Access Policy:")
    evidence = PolicyEvidence(
        url="https://example.com/terms",
        verified_at=date(2026, 1, 1),
        verified_by="reviewer_id"
    )
    
    redistribution = RedistributionPolicy(
        status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
        attribution_text="Provided by Example Source",
        license="example-license"
    )
    
    limits = OperatingLimits(
        requests_per_minute=30,
        max_pages=20,
        concurrency=1,
        retry_count=3
    )
    
    policy = AccessPolicy(
        source_id="example_api_source",
        classification=PolicyClassification.PERMITTED,
        access_method=AccessMethod.PUBLIC_API,
        automation_permission=AutomationPermission.ALLOWED,
        redistribution=redistribution,
        evidence=evidence,
        operating_limits=limits,
        enabled=True,
        policy_version="1.0"
    )
    
    print(f"   - Classification: {policy.classification.value}")
    print(f"   - Automation: {policy.automation_permission.value}")
    print(f"   - Redistribution: {policy.redistribution.status.value}")
    print(f"   - Is Permitted: {is_policy_permitted(policy)}")
    
    # 5. Create a Job Record with explicit nullable fields
    print("\n5. Job Record (with explicit nullable fields):")
    provenance = Provenance(
        source_id="example_api_source",
        source_record_url="https://example.com/job/123",
        collected_via="public_api",
        policy_version="1.0",
        attribution={"text": "Example Source"},
        redistribution={"status": "allowed_with_attribution"}
    )
    
    job = JobRecord(
        source_record_id="job-123",
        collection_timestamp=datetime.now().isoformat(),
        provenance=provenance,
        title="Senior Software Engineer",
        organization="Example Corp",
        location="Remote",
        canonical_url="https://example.com/job/123",
        # Other fields left as None to demonstrate explicit nullability
        description=None,
        publication_timestamp=None,
        employment_type=None,
        compensation=None,
        experience=None,
        source_data={"custom_field": "value"}
    )
    
    print(f"   - Title: {job.title}")
    print(f"   - Organization: {job.organization}")
    print(f"   - Description: {job.description} (explicitly None)")
    print(f"   - Compensation: {job.compensation} (explicitly None)")
    print(f"   - Source Data: {job.source_data}")
    
    # 6. Create a Collection Run
    print("\n6. Collection Run:")
    run = CollectionRun(
        run_id="run-20260101-001",
        mode=CollectionMode.DAILY,
        status=RunStatus.QUEUED,
        created_at=datetime.now(),
        source_ids=("example_api_source",)
    )
    
    print(f"   - Run ID: {run.run_id}")
    print(f"   - Mode: {run.mode.value}")
    print(f"   - Status: {run.status.value}")
    print(f"   - Sources: {run.source_ids}")
    
    # 7. Adapter Descriptor
    print("\n7. Adapter Descriptor:")
    descriptor = AdapterDescriptor(
        adapter_id="example_api_adapter",
        source_id="example_api_source",
        supported_modes=(CollectionMode.DAILY, CollectionMode.MONTHLY),
        adapter_kind=AdapterKind.PUBLIC_API,
        schema_version="1.0",
        requires_company_context=False
    )
    
    print(f"   - Adapter ID: {descriptor.adapter_id}")
    print(f"   - Kind: {descriptor.adapter_kind.value}")
    print(f"   - Supported Modes: {[m.value for m in descriptor.supported_modes]}")
    
    print("\n" + "=" * 70)
    print("✅ All domain models working correctly!")
    print("=" * 70)
    

if __name__ == "__main__":
    main()
