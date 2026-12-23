"""Example demonstrating the complete findings persistence flow.

This example shows how the findings store and assembler work together to:
1. Allocate unique paths for findings documents
2. Assemble complete documents from run state
3. Apply redistribution filtering
4. Write documents atomically
5. Read documents back
"""

from datetime import date, datetime, timezone

from job_aggregator.adapters import FilesystemFindingsStore
from job_aggregator.application import (
    SourceResultData,
    assemble_findings_document,
    build_source_result_data,
    prepare_retry_state,
)
from job_aggregator.domain import (
    CollectionMode,
    CollectionRun,
    ErrorRecord,
    JobRecord,
    Provenance,
    RedistributionPolicy,
    RedistributionStatus,
    RunStatus,
    SourceMetrics,
    SourceProgress,
    SourceStatus,
)


def create_sample_run() -> CollectionRun:
    """Create a sample collection run."""
    return CollectionRun(
        run_id="demo-run-001",
        mode=CollectionMode.DAILY,
        status=RunStatus.COMPLETED,
        created_at=datetime(2026, 1, 15, 8, 0, 0, tzinfo=timezone.utc),
        source_ids=("example_api", "another_source"),
        started_at=datetime(2026, 1, 15, 8, 0, 0, tzinfo=timezone.utc),
        completed_at=datetime(2026, 1, 15, 8, 2, 30, tzinfo=timezone.utc),
        requested_by="scheduler",
    )


def create_sample_job(source_id: str, job_num: int) -> JobRecord:
    """Create a sample job record."""
    provenance = Provenance(
        source_id=source_id,
        source_record_url=f"https://example.com/jobs/{job_num}",
        collected_via="public_api",
        policy_version="v1.0.0",
        attribution={
            "text": f"Data provided by {source_id}",
            "required": True,
        },
        redistribution={
            "status": "allowed_with_attribution",
            "obligations": ["retain_attribution"],
        },
    )
    
    return JobRecord(
        source_record_id=f"job-{job_num}",
        title=f"Software Engineer {job_num}",
        organization="Example Corp",
        location="Remote",
        canonical_url=f"https://example.com/jobs/{job_num}",
        description=f"Description for job {job_num}",
        publication_timestamp="2026-01-15T07:30:00Z",
        collection_timestamp="2026-01-15T08:01:00Z",
        employment_type="full_time",
        compensation={
            "min": 100000,
            "max": 150000,
            "currency": "USD",
        },
        experience="3-5 years",
        provenance=provenance,
        source_data={
            "internal_id": f"internal-{job_num}",
            "department": "Engineering",
        },
    )


def create_sample_progress(source_id: str, status: SourceStatus) -> SourceProgress:
    """Create sample source progress."""
    return SourceProgress(
        run_id="demo-run-001",
        source_id=source_id,
        status=status,
        started_at=datetime(2026, 1, 15, 8, 0, 10, tzinfo=timezone.utc),
        completed_at=datetime(2026, 1, 15, 8, 2, 0, tzinfo=timezone.utc),
        metrics=SourceMetrics(
            jobs=3 if status == SourceStatus.SUCCEEDED else 0,
            duplicates=0,
            duration_ms=110000,
            retries=0,
        ),
        policy_snapshot={
            "policy_version": "v1.0.0",
            "access_method": "public_api",
        },
        errors=[],
    )


def main():
    """Demonstrate the complete findings flow."""
    print("=== Findings Persistence Flow Demo ===\n")
    
    # 1. Initialize the findings store
    print("1. Initializing findings store...")
    findings_store = FilesystemFindingsStore(base_path="demo_findings")
    print("   ✓ Store initialized at demo_findings/\n")
    
    # 2. Allocate a unique path for today's run
    print("2. Allocating unique path...")
    run_date = date(2026, 1, 15)
    path = findings_store.allocate_run_path(run_date)
    print(f"   ✓ Allocated path: {path.full_path}")
    print(f"   ✓ Run number: {path.run_number}\n")
    
    # 3. Create sample run and source results
    print("3. Creating sample collection run...")
    run = create_sample_run()
    print(f"   ✓ Run ID: {run.run_id}")
    print(f"   ✓ Mode: {run.mode.value}")
    print(f"   ✓ Status: {run.status.value}\n")
    
    # 4. Build source result data with jobs
    print("4. Building source results...")
    
    # Successful source with jobs
    success_progress = create_sample_progress("example_api", SourceStatus.SUCCEEDED)
    success_jobs = [create_sample_job("example_api", i) for i in range(1, 4)]
    
    # Redistribution policy that allows most fields
    redistribution_policy = RedistributionPolicy(
        status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
        allowed_fields=[
            "source_record_id",
            "title",
            "organization",
            "location",
            "canonical_url",
            "employment_type",
            "experience",
        ],
        attribution_text="Data provided by example_api",
        license="CC-BY-4.0",
    )
    
    success_result = build_source_result_data(
        source_id="example_api",
        progress=success_progress,
        jobs=success_jobs,
        errors=[],
        redistribution_policy=redistribution_policy,
        attribution_dict={
            "text": "Data provided by example_api",
            "url": "https://example.com",
            "license": "CC-BY-4.0",
        },
        redistribution_dict={
            "status": "allowed_with_attribution",
            "obligations": ["retain_attribution"],
            "verified_at": "2026-01-15",
        },
        policy_dict={
            "decision": "permit",
            "policy_version": "v1.0.0",
            "evidence_reference": "example-evidence-123",
        },
    )
    
    # Failed source with error
    failed_progress = create_sample_progress("another_source", SourceStatus.FAILED)
    failed_error = ErrorRecord(
        code="timeout",
        message="Request timed out after 30s",
        category="network_error",
        timestamp="2026-01-15T08:01:30Z",
        retry_attempt=3,
    )
    
    failed_result = build_source_result_data(
        source_id="another_source",
        progress=failed_progress,
        jobs=[],
        errors=[failed_error],
        redistribution_policy=None,
        attribution_dict=None,
        redistribution_dict={"status": "not_permitted"},
        policy_dict={
            "decision": "permit",
            "policy_version": "v1.0.0",
        },
    )
    
    source_results = {
        "example_api": success_result,
        "another_source": failed_result,
    }
    
    print(f"   ✓ Built results for {len(source_results)} sources")
    print(f"   ✓ example_api: {len(success_jobs)} jobs collected")
    print(f"   ✓ another_source: failed with error\n")
    
    # 5. Assemble complete findings document
    print("5. Assembling findings document...")
    document = assemble_findings_document(run, source_results)
    print(f"   ✓ Schema version: {document.schema_version}")
    print(f"   ✓ Run metadata: {document.run.run_id}")
    print(f"   ✓ Sources: {len(document.sources)}")
    print(f"   ✓ Status counts: {document.run.source_status_counts}\n")
    
    # 6. Demonstrate redistribution filtering
    print("6. Verifying redistribution filtering...")
    example_job = document.sources["example_api"].jobs[0]
    print(f"   ✓ Title preserved: {example_job.title}")
    print(f"   ✓ Organization preserved: {example_job.organization}")
    print(f"   ✗ Description filtered: {example_job.description is None}")
    print(f"   ✗ Compensation filtered: {example_job.compensation is None}")
    print(f"   ✗ Source data filtered: {len(example_job.source_data) == 0}\n")
    
    # 7. Write document atomically
    print("7. Writing findings document atomically...")
    try:
        findings_store.write_atomic(path, document)
        print(f"   ✓ Document written successfully")
        print(f"   ✓ Location: {path.full_path}\n")
    except Exception as e:
        print(f"   ✗ Write failed: {e}")
        
        # Prepare retry state
        retry_state = prepare_retry_state(run, source_results)
        print(f"   ✓ Retry state prepared: {retry_state['run_id']}")
        print(f"   ✓ Can retry without recollecting {retry_state['source_count']} sources\n")
        return
    
    # 8. Read document back
    print("8. Reading document back...")
    read_document = findings_store.read_findings(path)
    if read_document:
        print(f"   ✓ Document read successfully")
        print(f"   ✓ Run ID matches: {read_document.run.run_id == run.run_id}")
        print(f"   ✓ Job count matches: {len(read_document.sources['example_api'].jobs) == 3}")
        print(f"   ✓ Error recorded: {len(read_document.sources['another_source'].errors) == 1}\n")
    else:
        print(f"   ✗ Failed to read document\n")
    
    # 9. Allocate another path to show sequential numbering
    print("9. Demonstrating sequential run numbering...")
    path2 = findings_store.allocate_run_path(run_date)
    print(f"   ✓ Next run path: {path2.full_path}")
    print(f"   ✓ Run number incremented: {path2.run_number} (was {path.run_number})\n")
    
    print("=== Demo Complete ===")
    print(f"\nCheck {path.full_path} to see the persisted findings document.")


if __name__ == "__main__":
    main()
