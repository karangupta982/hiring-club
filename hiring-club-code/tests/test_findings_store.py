"""Tests for filesystem findings store implementation.

Tests cover:
1. Unique path allocation
2. Atomic write behavior
3. JSON schema validation
4. Concurrent allocation safety
5. Read operations
6. Error handling
"""

import json
import tempfile
from datetime import date, datetime
from pathlib import Path
from threading import Thread

import pytest

from job_aggregator.adapters import FilesystemFindingsStore
from job_aggregator.domain import (
    FINDINGS_SCHEMA_VERSION,
    CollectionMode,
    CollectionRun,
    ErrorRecord,
    FindingsDocument,
    JobRecord,
    Provenance,
    RunMetadata,
    RunStatus,
    SourceMetrics,
    SourceResult,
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


@pytest.fixture
def sample_findings_document():
    """Create a sample findings document."""
    run_metadata = RunMetadata(
        run_id="test-run-1",
        mode=CollectionMode.DAILY,
        started_at="2026-01-01T00:00:00Z",
        completed_at="2026-01-01T00:02:00Z",
        status=RunStatus.COMPLETED,
        source_status_counts={"succeeded": 1, "failed": 0, "blocked": 0, "skipped": 0},
        requested_by="test-user",
    )
    
    provenance = Provenance(
        source_id="test_source",
        source_record_url="https://example.com/job/123",
        collected_via="public_api",
        policy_version="v1",
        attribution={"text": "Test Source", "required": True},
        redistribution={"status": "allowed_with_attribution"},
    )
    
    job = JobRecord(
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
        source_data={"custom_field": "custom_value"},
    )
    
    metrics = SourceMetrics(
        jobs=1,
        duplicates=0,
        duration_ms=1200,
        retries=0,
    )
    
    source_result = SourceResult(
        source_id="test_source",
        status=SourceStatus.SUCCEEDED,
        policy={
            "decision": "permit",
            "policy_version": "v1",
            "evidence_reference": "test-evidence",
        },
        attribution={
            "text": "Test Source",
            "url": "https://example.com",
            "license": "test-license",
        },
        redistribution={
            "status": "allowed_with_attribution",
            "obligations": ["retain_attribution"],
            "verified_at": "2026-01-01",
        },
        metrics=metrics,
        jobs=(job,),
        errors=(),
    )
    
    return FindingsDocument(
        schema_version=FINDINGS_SCHEMA_VERSION,
        run=run_metadata,
        sources={"test_source": source_result},
    )


class TestPathAllocation:
    """Tests for unique path allocation."""
    
    def test_allocates_run_1_for_new_date(self, findings_store):
        """Should allocate run-1 for a new date."""
        run_date = date(2026, 1, 1)
        path = findings_store.allocate_run_path(run_date)
        
        assert path.date_path == "2026-01-01"
        assert path.run_number == 1
        assert path.full_path.endswith("2026-01-01/run-1/findings.json")
    
    def test_allocates_sequential_run_numbers(self, findings_store):
        """Should allocate sequential run numbers for the same date."""
        run_date = date(2026, 1, 1)
        
        path1 = findings_store.allocate_run_path(run_date)
        path2 = findings_store.allocate_run_path(run_date)
        path3 = findings_store.allocate_run_path(run_date)
        
        assert path1.run_number == 1
        assert path2.run_number == 2
        assert path3.run_number == 3
    
    def test_different_dates_get_independent_numbering(self, findings_store):
        """Different dates should have independent run numbering."""
        date1 = date(2026, 1, 1)
        date2 = date(2026, 1, 2)
        
        path1a = findings_store.allocate_run_path(date1)
        path2a = findings_store.allocate_run_path(date2)
        path1b = findings_store.allocate_run_path(date1)
        
        assert path1a.run_number == 1
        assert path2a.run_number == 1  # Independent numbering
        assert path1b.run_number == 2
    
    def test_concurrent_allocation_is_thread_safe(self, findings_store):
        """Concurrent allocations should receive unique run numbers."""
        run_date = date(2026, 1, 1)
        allocated_paths = []
        
        def allocate():
            path = findings_store.allocate_run_path(run_date)
            allocated_paths.append(path)
        
        # Create 10 threads allocating paths concurrently
        threads = [Thread(target=allocate) for _ in range(10)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        
        # All run numbers should be unique
        run_numbers = [path.run_number for path in allocated_paths]
        assert len(run_numbers) == len(set(run_numbers))
        assert sorted(run_numbers) == list(range(1, 11))
    
    def test_creates_directory_structure(self, findings_store, temp_findings_dir):
        """Should create the full directory structure."""
        run_date = date(2026, 1, 15)
        path = findings_store.allocate_run_path(run_date)
        
        # Check that directories exist
        date_dir = Path(temp_findings_dir) / "2026-01-15"
        run_dir = date_dir / "run-1"
        
        assert date_dir.exists()
        assert run_dir.exists()
        assert run_dir.is_dir()


class TestAtomicWrites:
    """Tests for atomic write behavior."""
    
    def test_writes_valid_json(self, findings_store, sample_findings_document):
        """Should write valid JSON that can be parsed."""
        run_date = date(2026, 1, 1)
        path = findings_store.allocate_run_path(run_date)
        
        findings_store.write_atomic(path, sample_findings_document)
        
        # Read and parse the file
        with open(path.full_path, 'r') as f:
            data = json.load(f)
        
        assert data["schema_version"] == FINDINGS_SCHEMA_VERSION
        assert data["run"]["run_id"] == "test-run-1"
        assert "test_source" in data["sources"]
    
    def test_write_is_atomic(self, findings_store, sample_findings_document, temp_findings_dir):
        """Should use atomic write (no partial files visible)."""
        run_date = date(2026, 1, 1)
        path = findings_store.allocate_run_path(run_date)
        
        findings_store.write_atomic(path, sample_findings_document)
        
        # Check no temporary files left behind
        date_dir = Path(temp_findings_dir) / "2026-01-01" / "run-1"
        temp_files = list(date_dir.glob(".findings-*.tmp"))
        
        assert len(temp_files) == 0
        assert Path(path.full_path).exists()
    
    def test_overwrites_existing_file(self, findings_store, sample_findings_document):
        """Should overwrite existing file atomically."""
        run_date = date(2026, 1, 1)
        path = findings_store.allocate_run_path(run_date)
        
        # Write first time
        findings_store.write_atomic(path, sample_findings_document)
        
        # Modify document and write again
        modified_doc = FindingsDocument(
            schema_version=sample_findings_document.schema_version,
            run=RunMetadata(
                run_id="modified-run",
                mode=sample_findings_document.run.mode,
                started_at=sample_findings_document.run.started_at,
                completed_at=sample_findings_document.run.completed_at,
                status=sample_findings_document.run.status,
                source_status_counts=sample_findings_document.run.source_status_counts,
            ),
            sources=sample_findings_document.sources,
        )
        
        findings_store.write_atomic(path, modified_doc)
        
        # Read and verify new content
        with open(path.full_path, 'r') as f:
            data = json.load(f)
        
        assert data["run"]["run_id"] == "modified-run"


class TestValidation:
    """Tests for document validation."""
    
    def test_rejects_invalid_schema_version(self, findings_store):
        """Should reject document with invalid schema version."""
        run_date = date(2026, 1, 1)
        path = findings_store.allocate_run_path(run_date)
        
        # Create document with wrong schema version
        invalid_doc = FindingsDocument(
            schema_version="999.0",  # Invalid version
            run=RunMetadata(
                run_id="test",
                mode=CollectionMode.DAILY,
                started_at="2026-01-01T00:00:00Z",
                completed_at=None,
                status=RunStatus.RUNNING,
                source_status_counts={},
            ),
            sources={},
        )
        
        with pytest.raises(ValueError, match="Invalid schema version"):
            findings_store.write_atomic(path, invalid_doc)
    
    def test_validates_required_fields(self, findings_store, sample_findings_document):
        """Validation should check for required fields."""
        run_date = date(2026, 1, 1)
        path = findings_store.allocate_run_path(run_date)
        
        # This should succeed with all required fields
        findings_store.write_atomic(path, sample_findings_document)
        
        # Verify the document was written
        assert Path(path.full_path).exists()


class TestReadOperations:
    """Tests for reading findings documents."""
    
    def test_reads_written_document(self, findings_store, sample_findings_document):
        """Should read back a written document correctly."""
        run_date = date(2026, 1, 1)
        path = findings_store.allocate_run_path(run_date)
        
        findings_store.write_atomic(path, sample_findings_document)
        result = findings_store.read_findings(path)
        
        assert result is not None
        assert result.schema_version == sample_findings_document.schema_version
        assert result.run.run_id == sample_findings_document.run.run_id
        assert len(result.sources) == len(sample_findings_document.sources)
    
    def test_returns_none_for_nonexistent_path(self, findings_store):
        """Should return None for non-existent path."""
        from job_aggregator.domain import RunPath
        
        nonexistent_path = RunPath(
            date_path="2026-01-01",
            run_number=999,
            full_path="findings/2026-01-01/run-999/findings.json"
        )
        
        result = findings_store.read_findings(nonexistent_path)
        assert result is None
    
    def test_raises_on_invalid_json(self, findings_store, temp_findings_dir):
        """Should raise ValueError for invalid JSON."""
        from job_aggregator.domain import RunPath
        
        # Create a file with invalid JSON
        date_dir = Path(temp_findings_dir) / "2026-01-01"
        run_dir = date_dir / "run-1"
        run_dir.mkdir(parents=True)
        
        invalid_file = run_dir / "findings.json"
        invalid_file.write_text("{ invalid json }")
        
        path = RunPath(
            date_path="2026-01-01",
            run_number=1,
            full_path=str(invalid_file)
        )
        
        with pytest.raises(ValueError, match="Invalid JSON"):
            findings_store.read_findings(path)


class TestErrorHandling:
    """Tests for error handling."""
    
    def test_cleans_up_temp_file_on_error(self, findings_store, temp_findings_dir):
        """Should clean up temporary file if write fails."""
        run_date = date(2026, 1, 1)
        path = findings_store.allocate_run_path(run_date)
        
        # Create an invalid document that will fail validation
        invalid_doc = FindingsDocument(
            schema_version="invalid",
            run=RunMetadata(
                run_id="test",
                mode=CollectionMode.DAILY,
                started_at="2026-01-01T00:00:00Z",
                completed_at=None,
                status=RunStatus.RUNNING,
                source_status_counts={},
            ),
            sources={},
        )
        
        with pytest.raises(ValueError):
            findings_store.write_atomic(path, invalid_doc)
        
        # Check no temp files left behind
        date_dir = Path(temp_findings_dir) / "2026-01-01" / "run-1"
        temp_files = list(date_dir.glob(".findings-*.tmp"))
        
        assert len(temp_files) == 0
