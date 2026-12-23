"""Tests for findings document assembly.

Tests cover:
1. Complete document assembly from run state
2. Redistribution filtering application
3. Aggregate status count calculation
4. Source result data building
5. Retry state preparation
"""

from datetime import datetime

import pytest

from job_aggregator.application.findings_assembler import (
    SourceResultData,
    assemble_findings_document,
    build_source_result_data,
    prepare_retry_state,
)
from job_aggregator.domain import (
    FINDINGS_SCHEMA_VERSION,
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


@pytest.fixture
def sample_job_record():
    """Create a sample job record."""
    provenance = Provenance(
        source_id="test_source",
        source_record_url="https://example.com/job/123",
        collected_via="public_api",
        policy_version="v1",
        attribution={"text": "Test Source", "required": True},
        redistribution={"status": "allowed_with_attribution"},
    )
    
    return JobRecord(
        source_record_id="123",
        title="Software Engineer",
        organization="Test Company",
        location="Remote",
        canonical_url="https://example.com/job/123",
        description="Test job description",
        publication_timestamp="2026-01-01T00:00:00Z",
        collection_timestamp="2026-01-01T00:01:00Z",
        employment_type="full_time",
        compensation={"min": 100000, "max": 150000, "currency": "USD"},
        experience="3-5 years",
        provenance=provenance,
        source_data={"custom_field": "custom_value", "internal_id": "xyz789"},
    )


@pytest.fixture
def sample_collection_run():
    """Create a sample collection run."""
    return CollectionRun(
        run_id="test-run-1",
        mode=CollectionMode.DAILY,
        status=RunStatus.COMPLETED,
        created_at=datetime.fromisoformat("2026-01-01T00:00:00+00:00"),
        source_ids=("test_source", "another_source"),
        started_at=datetime.fromisoformat("2026-01-01T00:00:00+00:00"),
        completed_at=datetime.fromisoformat("2026-01-01T00:02:00+00:00"),
        requested_by="test-user",
        schedule_key=None,
        metadata={},
    )


@pytest.fixture
def sample_source_progress():
    """Create sample source progress."""
    return SourceProgress(
        run_id="test-run-1",
        source_id="test_source",
        status=SourceStatus.SUCCEEDED,
        metrics=SourceMetrics(
            jobs=1,
            duplicates=0,
            duration_ms=1200,
            retries=0,
        ),
        checkpoint=None,
        policy_snapshot={
            "policy_version": "v1",
            "access_method": "public_api",
        },
        errors=[],
    )


class TestFindingsAssembly:
    """Tests for findings document assembly."""
    
    def test_assembles_complete_document(
        self,
        sample_collection_run,
        sample_job_record,
        sample_source_progress,
    ):
        """Should assemble a complete findings document."""
        # Build source result data with unrestricted redistribution
        redistribution_policy = RedistributionPolicy(
            status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
            allowed_fields=None,  # No restrictions
            attribution_text="Test Source",
            license=None,
        )
        
        source_results = {
            "test_source": SourceResultData(
                source_id="test_source",
                status=SourceStatus.SUCCEEDED,
                policy_dict={
                    "decision": "permit",
                    "policy_version": "v1",
                },
                attribution_dict={
                    "text": "Test Source",
                    "url": "https://example.com",
                },
                redistribution_dict={
                    "status": "allowed_with_attribution",
                    "verified_at": "2026-01-01",
                },
                redistribution_policy=redistribution_policy,
                metrics=sample_source_progress.metrics,
                jobs=(sample_job_record,),
                errors=(),
            )
        }
        
        # Assemble document
        document = assemble_findings_document(sample_collection_run, source_results)
        
        # Verify document structure
        assert document.schema_version == FINDINGS_SCHEMA_VERSION
        assert document.run.run_id == "test-run-1"
        assert document.run.mode == CollectionMode.DAILY
        assert document.run.status == RunStatus.COMPLETED
        assert len(document.sources) == 1
        assert "test_source" in document.sources
        
        # Verify source result
        source = document.sources["test_source"]
        assert source.status == SourceStatus.SUCCEEDED
        assert len(source.jobs) == 1
        assert source.jobs[0].title == "Software Engineer"
    
    def test_applies_redistribution_filtering(
        self,
        sample_collection_run,
        sample_job_record,
        sample_source_progress,
    ):
        """Should apply redistribution filtering to job records."""
        # Create policy that only allows title and organization
        redistribution_policy = RedistributionPolicy(
            status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
            allowed_fields=["title", "organization"],
            attribution_text="Test Source",
            license=None,
        )
        
        source_results = {
            "test_source": SourceResultData(
                source_id="test_source",
                status=SourceStatus.SUCCEEDED,
                policy_dict={"decision": "permit"},
                attribution_dict={"text": "Test Source"},
                redistribution_dict={"status": "allowed_with_attribution"},
                redistribution_policy=redistribution_policy,
                metrics=sample_source_progress.metrics,
                jobs=(sample_job_record,),
                errors=(),
            )
        }
        
        document = assemble_findings_document(sample_collection_run, source_results)
        
        # Verify filtering was applied
        job = document.sources["test_source"].jobs[0]
        assert job.title == "Software Engineer"
        assert job.organization == "Test Company"
        assert job.location is None  # Filtered out
        assert job.description is None  # Filtered out
        assert job.source_data == {}  # Filtered out
    
    def test_calculates_aggregate_counts(self, sample_collection_run):
        """Should calculate correct aggregate source status counts."""
        source_results = {
            "source1": SourceResultData(
                source_id="source1",
                status=SourceStatus.SUCCEEDED,
                policy_dict={},
                attribution_dict=None,
                redistribution_dict={"status": "not_permitted"},
                redistribution_policy=None,
                metrics=SourceMetrics(jobs=5, duplicates=0, duration_ms=1000, retries=0),
                jobs=(),
                errors=(),
            ),
            "source2": SourceResultData(
                source_id="source2",
                status=SourceStatus.FAILED,
                policy_dict={},
                attribution_dict=None,
                redistribution_dict={"status": "not_permitted"},
                redistribution_policy=None,
                metrics=SourceMetrics(jobs=0, duplicates=0, duration_ms=500, retries=2),
                jobs=(),
                errors=(),
            ),
            "source3": SourceResultData(
                source_id="source3",
                status=SourceStatus.POLICY_REJECTED,
                policy_dict={},
                attribution_dict=None,
                redistribution_dict={"status": "not_permitted"},
                redistribution_policy=None,
                metrics=SourceMetrics(jobs=0, duplicates=0, duration_ms=0, retries=0),
                jobs=(),
                errors=(),
            ),
            "source4": SourceResultData(
                source_id="source4",
                status=SourceStatus.BLOCKED,
                policy_dict={},
                attribution_dict=None,
                redistribution_dict={"status": "not_permitted"},
                redistribution_policy=None,
                metrics=SourceMetrics(jobs=0, duplicates=0, duration_ms=100, retries=0),
                jobs=(),
                errors=(),
            ),
        }
        
        document = assemble_findings_document(sample_collection_run, source_results)
        
        counts = document.run.source_status_counts
        assert counts["succeeded"] == 1
        assert counts["failed"] == 1
        assert counts["skipped"] == 1
        assert counts["blocked"] == 1
    
    def test_includes_errors_in_output(
        self,
        sample_collection_run,
        sample_source_progress,
    ):
        """Should include error records in the output."""
        error = ErrorRecord(
            category="network_error",
            code="timeout",
            message="Request timed out",
            timestamp="2026-01-01T00:01:00Z",
            retry_attempt=1,
        )
        
        source_results = {
            "test_source": SourceResultData(
                source_id="test_source",
                status=SourceStatus.FAILED,
                policy_dict={},
                attribution_dict=None,
                redistribution_dict={"status": "not_permitted"},
                redistribution_policy=None,
                metrics=sample_source_progress.metrics,
                jobs=(),
                errors=(error,),
                reason={"code": "collection_failed", "message": "Failed"},
            )
        }
        
        document = assemble_findings_document(sample_collection_run, source_results)
        
        source = document.sources["test_source"]
        assert len(source.errors) == 1
        assert source.errors[0].code == "timeout"
        assert source.reason is not None
        assert source.reason["code"] == "collection_failed"
    
    def test_preserves_policy_and_attribution(
        self,
        sample_collection_run,
        sample_source_progress,
    ):
        """Should preserve policy decisions and attribution."""
        source_results = {
            "test_source": SourceResultData(
                source_id="test_source",
                status=SourceStatus.SUCCEEDED,
                policy_dict={
                    "decision": "permit",
                    "policy_version": "v1.2.3",
                    "evidence_reference": "ref-123",
                },
                attribution_dict={
                    "text": "Data provided by Test Source",
                    "url": "https://example.com",
                    "license": "CC-BY-4.0",
                },
                redistribution_dict={
                    "status": "allowed_with_attribution",
                    "obligations": ["retain_attribution", "share_alike"],
                    "verified_at": "2026-01-01",
                },
                redistribution_policy=None,
                metrics=sample_source_progress.metrics,
                jobs=(),
                errors=(),
            )
        }
        
        document = assemble_findings_document(sample_collection_run, source_results)
        
        source = document.sources["test_source"]
        assert source.policy["policy_version"] == "v1.2.3"
        assert source.attribution["license"] == "CC-BY-4.0"
        assert "retain_attribution" in source.redistribution["obligations"]


class TestSourceResultDataBuilder:
    """Tests for building source result data."""
    
    def test_builds_complete_source_data(
        self,
        sample_source_progress,
        sample_job_record,
    ):
        """Should build complete source result data."""
        result = build_source_result_data(
            source_id="test_source",
            progress=sample_source_progress,
            jobs=[sample_job_record],
            errors=[],
            redistribution_policy=None,
            attribution_dict={"text": "Test"},
            redistribution_dict={"status": "allowed"},
            policy_dict={"decision": "permit"},
        )
        
        assert result.source_id == "test_source"
        assert result.status == SourceStatus.SUCCEEDED
        assert len(result.jobs) == 1
        assert result.jobs[0] == sample_job_record
        assert result.metrics.jobs == 1
    
    def test_builds_reason_for_non_success_status(self):
        """Should build reason dictionary for non-success statuses."""
        progress = SourceProgress(
            run_id="test",
            source_id="test_source",
            status=SourceStatus.POLICY_REJECTED,
            metrics=SourceMetrics(jobs=0, duplicates=0, duration_ms=0, retries=0),
            checkpoint=None,
            policy_snapshot={},
            errors=[],
        )
        
        result = build_source_result_data(
            source_id="test_source",
            progress=progress,
            jobs=[],
            errors=[],
            redistribution_policy=None,
            attribution_dict=None,
            redistribution_dict={"status": "not_permitted"},
            policy_dict={},
        )
        
        assert result.reason is not None
        assert result.reason["code"] == "policy_not_permitted"


class TestRetryStatePreparation:
    """Tests for retry state preparation."""
    
    def test_prepares_retry_state(self, sample_collection_run):
        """Should prepare state for retry without recollection."""
        source_results = {
            "source1": SourceResultData(
                source_id="source1",
                status=SourceStatus.SUCCEEDED,
                policy_dict={},
                attribution_dict=None,
                redistribution_dict={},
                redistribution_policy=None,
                metrics=SourceMetrics(jobs=5, duplicates=0, duration_ms=1000, retries=0),
                jobs=(),
                errors=(),
            ),
            "source2": SourceResultData(
                source_id="source2",
                status=SourceStatus.FAILED,
                policy_dict={},
                attribution_dict=None,
                redistribution_dict={},
                redistribution_policy=None,
                metrics=SourceMetrics(jobs=0, duplicates=0, duration_ms=500, retries=2),
                jobs=(),
                errors=(),
            ),
        }
        
        retry_state = prepare_retry_state(sample_collection_run, source_results)
        
        assert retry_state["run_id"] == "test-run-1"
        assert retry_state["mode"] == "daily"
        assert retry_state["source_count"] == 2
        assert set(retry_state["source_ids"]) == {"source1", "source2"}
        assert "timestamp" in retry_state
        assert "note" in retry_state
