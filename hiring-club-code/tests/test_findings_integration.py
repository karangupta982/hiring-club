"""Integration tests for findings persistence flow.

Tests the complete flow from run state to persisted findings document,
including path allocation, document assembly, redistribution filtering,
atomic writes, and document reading.
"""

import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from job_aggregator.adapters import FilesystemFindingsStore
from job_aggregator.application import (
    SourceResultData,
    assemble_findings_document,
    build_source_result_data,
)
from job_aggregator.domain import (
    CollectionMode,
    CollectionRun,
    JobRecord,
    Provenance,
    RedistributionPolicy,
    RedistributionStatus,
    RunStatus,
    SourceMetrics,
    SourceProgress,
    SourceStatus,
)


@pytest.fixture
def temp_findings_dir():
    """Create a temporary directory for findings storage."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield tmpdir


@pytest.fixture
def findings_store(temp_findings_dir):
    """Create a findings store with temporary storage."""
    return FilesystemFindingsStore(base_path=temp_findings_dir)


class TestEndToEndFindingsFlow:
    """Integration tests for the complete findings persistence flow."""
    
    def test_complete_flow_with_mixed_sources(self, findings_store):
        """Test complete flow with successful and failed sources."""
        # 1. Create a collection run
        run = CollectionRun(
            run_id="integration-test-run",
            mode=CollectionMode.DAILY,
            status=RunStatus.COMPLETED,
            created_at=datetime(2026, 1, 20, 10, 0, tzinfo=timezone.utc),
            source_ids=("success_source", "failed_source"),
            started_at=datetime(2026, 1, 20, 10, 0, tzinfo=timezone.utc),
            completed_at=datetime(2026, 1, 20, 10, 5, tzinfo=timezone.utc),
            requested_by="integration-test",
        )
        
        # 2. Build successful source result with filtered fields
        provenance = Provenance(
            source_id="success_source",
            source_record_url="https://example.com/job/1",
            collected_via="public_api",
            policy_version="v1",
            attribution={"text": "Example Source"},
            redistribution={"status": "allowed_with_attribution"},
        )
        
        job = JobRecord(
            source_record_id="1",
            title="Engineer",
            organization="Corp",
            location="Remote",
            canonical_url="https://example.com/job/1",
            description="Secret description",  # Will be filtered
            publication_timestamp="2026-01-20T09:00:00Z",
            collection_timestamp="2026-01-20T10:01:00Z",
            employment_type="full_time",
            compensation={"min": 100000},  # Will be filtered
            experience="3 years",
            provenance=provenance,
            source_data={"internal": "data"},  # Will be filtered
        )
        
        policy = RedistributionPolicy(
            status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
            allowed_fields=["title", "organization", "location", "experience"],
            attribution_text="Example",
            license=None,
        )
        
        progress = SourceProgress(
            run_id=run.run_id,
            source_id="success_source",
            status=SourceStatus.SUCCEEDED,
            metrics=SourceMetrics(jobs=1, duplicates=0, duration_ms=1000, retries=0),
        )
        
        success_result = build_source_result_data(
            source_id="success_source",
            progress=progress,
            jobs=[job],
            errors=[],
            redistribution_policy=policy,
            attribution_dict={"text": "Example"},
            redistribution_dict={"status": "allowed_with_attribution"},
            policy_dict={"decision": "permit"},
        )
        
        # 3. Build failed source result
        failed_progress = SourceProgress(
            run_id=run.run_id,
            source_id="failed_source",
            status=SourceStatus.FAILED,
            metrics=SourceMetrics(jobs=0, duplicates=0, duration_ms=500, retries=3),
        )
        
        failed_result = build_source_result_data(
            source_id="failed_source",
            progress=failed_progress,
            jobs=[],
            errors=[],
            redistribution_policy=None,
            attribution_dict=None,
            redistribution_dict={"status": "not_permitted"},
            policy_dict={"decision": "permit"},
        )
        
        source_results = {
            "success_source": success_result,
            "failed_source": failed_result,
        }
        
        # 4. Assemble document
        document = assemble_findings_document(run, source_results)
        
        # 5. Allocate path and write atomically
        path = findings_store.allocate_run_path(date(2026, 1, 20))
        findings_store.write_atomic(path, document)
        
        # 6. Read back and verify
        read_doc = findings_store.read_findings(path)
        
        assert read_doc is not None
        assert read_doc.run.run_id == "integration-test-run"
        assert len(read_doc.sources) == 2
        
        # Verify successful source with filtering
        success = read_doc.sources["success_source"]
        assert success.status == SourceStatus.SUCCEEDED
        assert len(success.jobs) == 1
        
        filtered_job = success.jobs[0]
        assert filtered_job.title == "Engineer"
        assert filtered_job.organization == "Corp"
        assert filtered_job.location == "Remote"
        assert filtered_job.experience == "3 years"
        assert filtered_job.description is None  # Filtered
        assert filtered_job.compensation is None  # Filtered
        assert filtered_job.source_data == {}  # Filtered
        
        # Verify failed source
        failed = read_doc.sources["failed_source"]
        assert failed.status == SourceStatus.FAILED
        assert len(failed.jobs) == 0
        
        # Verify status counts
        counts = read_doc.run.source_status_counts
        assert counts["succeeded"] == 1
        assert counts["failed"] == 1
    
    def test_concurrent_path_allocation_produces_unique_paths(self, findings_store):
        """Test that concurrent allocations get unique paths."""
        run_date = date(2026, 1, 20)
        
        # Allocate 3 paths
        path1 = findings_store.allocate_run_path(run_date)
        path2 = findings_store.allocate_run_path(run_date)
        path3 = findings_store.allocate_run_path(run_date)
        
        # All should be unique
        assert path1.run_number == 1
        assert path2.run_number == 2
        assert path3.run_number == 3
        
        # All should be for the same date
        assert path1.date_path == "2026-01-20"
        assert path2.date_path == "2026-01-20"
        assert path3.date_path == "2026-01-20"
    
    def test_write_and_read_preserves_all_metadata(self, findings_store):
        """Test that write/read cycle preserves all metadata."""
        run = CollectionRun(
            run_id="metadata-test",
            mode=CollectionMode.MONTHLY,
            status=RunStatus.COMPLETED,
            created_at=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
            source_ids=("test",),
            started_at=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
            completed_at=datetime(2026, 1, 1, 1, 0, tzinfo=timezone.utc),
            requested_by="metadata-tester",
        )
        
        progress = SourceProgress(
            run_id=run.run_id,
            source_id="test",
            status=SourceStatus.SUCCEEDED,
            metrics=SourceMetrics(jobs=0, duplicates=0, duration_ms=1000, retries=0),
        )
        
        policy_unrestricted = RedistributionPolicy(
            status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
            allowed_fields=None,  # No restrictions
            attribution_text="Test",
            license="MIT",
        )
        
        result = build_source_result_data(
            source_id="test",
            progress=progress,
            jobs=[],
            errors=[],
            redistribution_policy=policy_unrestricted,
            attribution_dict={
                "text": "Test Source",
                "url": "https://test.com",
                "license": "MIT",
            },
            redistribution_dict={
                "status": "allowed_with_attribution",
                "obligations": ["retain_attribution"],
                "verified_at": "2026-01-01",
            },
            policy_dict={
                "decision": "permit",
                "policy_version": "v2.0.0",
                "evidence_reference": "ref-456",
            },
        )
        
        document = assemble_findings_document(run, {"test": result})
        
        path = findings_store.allocate_run_path(date(2026, 1, 1))
        findings_store.write_atomic(path, document)
        
        read_doc = findings_store.read_findings(path)
        
        # Verify all metadata preserved
        assert read_doc.run.mode == CollectionMode.MONTHLY
        assert read_doc.run.requested_by == "metadata-tester"
        
        source = read_doc.sources["test"]
        assert source.policy["policy_version"] == "v2.0.0"
        assert source.attribution["license"] == "MIT"
        assert "retain_attribution" in source.redistribution["obligations"]
