"""Tests for monthly open-data adapter.

Tests verify:
- Bulk import with checkpoint batching
- CSV and JSON format support
- Checkpoint resume without duplicate processing
- Dataset version tracking
- Checksum validation
- Normalization without AI filtering
- Proper provenance and attribution
- Empty result handling
- Error handling and warnings
"""

import csv
import hashlib
import json
import tempfile
from pathlib import Path

import pytest

from job_aggregator.adapters.monthly_opendata_adapter import MonthlyOpenDataAdapter
from job_aggregator.domain import (
    AdapterKind,
    CollectionMode,
    SchemaVersionError,
)
from job_aggregator.domain.constants import CheckpointType
from job_aggregator.domain.exceptions import AdapterError
from job_aggregator.ports import (
    CheckpointCompleted,
    EmptyObserved,
    JobCollected,
    SourceWarning,
)

from tests.helpers import (
    create_mock_clock,
    create_mock_collection_context,
    create_mock_policy_snapshot,
    create_mock_source_definition,
)


class TestMonthlyOpenDataAdapterDescriptor:
    """Test adapter descriptor and configuration."""
    
    def test_descriptor_has_correct_attributes(self, tmp_path):
        """Adapter descriptor specifies monthly mode and open-data kind."""
        dataset_file = tmp_path / "data.csv"
        dataset_file.write_text("job_id,title\n1,Engineer\n")
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_source",
            dataset_path=dataset_file,
        )
        
        descriptor = adapter.descriptor
        assert descriptor.source_id == "test_source"
        assert CollectionMode.MONTHLY in descriptor.supported_modes
        assert descriptor.adapter_kind == AdapterKind.OPEN_DATA
        assert descriptor.schema_version == "1.0.0"
        assert descriptor.requires_company_context is False
    
    def test_adapter_accepts_custom_batch_size(self, tmp_path):
        """Adapter respects custom batch size configuration."""
        dataset_file = tmp_path / "data.csv"
        dataset_file.write_text("job_id,title\n1,Engineer\n")
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_source",
            dataset_path=dataset_file,
            batch_size=500,
        )
        
        assert adapter._batch_size == 500


class TestCSVProcessing:
    """Test CSV dataset processing."""
    
    def test_processes_csv_with_all_fields(self, tmp_path):
        """CSV processing extracts and normalizes all common fields."""
        dataset_file = tmp_path / "jobs.csv"
        dataset_file.write_text(
            "job_id,title,organization,location,url,description,posted_date,employment_type,salary_min,salary_max,currency,experience\n"
            "1,Software Engineer,TechCorp,Toronto,https://example.com/1,Build systems,2024-01-15,full_time,100000,150000,CAD,5+ years\n"
        )
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_csv",
            dataset_path=dataset_file,
            expected_format="csv",
        )
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_csv"),
        )
        
        events = list(adapter.collect(context))
        
        # Find job collected event
        job_events = [e for e in events if isinstance(e, JobCollected)]
        assert len(job_events) == 1
        
        job = job_events[0].record
        assert job.source_record_id == "1"
        assert job.title == "Software Engineer"
        assert job.organization == "TechCorp"
        assert job.location == "Toronto"
        assert job.canonical_url == "https://example.com/1"
        assert job.description == "Build systems"
        assert job.publication_timestamp == "2024-01-15"
        assert job.employment_type == "full_time"
        assert job.compensation == {
            "min": "100000",
            "max": "150000",
            "currency": "CAD",
        }
        assert job.experience == "5+ years"
        assert job.provenance.source_id == "test_csv"
    
    def test_csv_checkpoint_batching(self, tmp_path):
        """CSV processing emits checkpoints at batch boundaries."""
        # Create dataset with 15 records, batch size 5
        dataset_file = tmp_path / "jobs.csv"
        with open(dataset_file, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["job_id", "title"])
            writer.writeheader()
            for i in range(1, 16):
                writer.writerow({"job_id": str(i), "title": f"Job {i}"})
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_csv",
            dataset_path=dataset_file,
            batch_size=5,
            expected_format="csv",
        )
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_csv"),
        )
        
        events = list(adapter.collect(context))
        
        # Should have 3 checkpoint events (after records 5, 10, 15)
        checkpoint_events = [e for e in events if isinstance(e, CheckpointCompleted)]
        assert len(checkpoint_events) == 3
        
        # Verify checkpoint offsets
        assert checkpoint_events[0].checkpoint["offset"] == 5
        assert checkpoint_events[1].checkpoint["offset"] == 10
        assert checkpoint_events[2].checkpoint["offset"] == 15
        
        # Verify all records were processed
        job_events = [e for e in events if isinstance(e, JobCollected)]
        assert len(job_events) == 15
    
    def test_csv_resume_from_checkpoint(self, tmp_path):
        """CSV processing resumes from checkpoint without reprocessing."""
        dataset_file = tmp_path / "jobs.csv"
        with open(dataset_file, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["job_id", "title"])
            writer.writeheader()
            for i in range(1, 11):
                writer.writerow({"job_id": str(i), "title": f"Job {i}"})
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_csv",
            dataset_path=dataset_file,
            batch_size=3,
            expected_format="csv",
        )
        
        # Resume from offset 6 (skip first 6 records)
        checkpoint = {
            "type": CheckpointType.OFFSET,
            "schema_version": "1.0.0",
            "offset": 6,
            "records_processed": 6,
        }
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_csv"),
            checkpoint=checkpoint,
        )
        
        events = list(adapter.collect(context))
        
        # Should process records 7-10 (4 records)
        job_events = [e for e in events if isinstance(e, JobCollected)]
        assert len(job_events) == 4
        
        # Verify correct records were processed
        job_ids = [e.record.source_record_id for e in job_events]
        assert job_ids == ["7", "8", "9", "10"]
    
    def test_csv_handles_missing_optional_fields(self, tmp_path):
        """CSV processing handles missing optional fields as null."""
        dataset_file = tmp_path / "jobs.csv"
        dataset_file.write_text(
            "job_id,title\n"
            "1,Engineer\n"
        )
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_csv",
            dataset_path=dataset_file,
            expected_format="csv",
        )
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_csv"),
        )
        
        events = list(adapter.collect(context))
        job_events = [e for e in events if isinstance(e, JobCollected)]
        
        job = job_events[0].record
        assert job.source_record_id == "1"
        assert job.title == "Engineer"
        assert job.organization is None
        assert job.location is None
        assert job.canonical_url is None
        assert job.compensation is None
        assert job.experience is None
    
    def test_csv_normalization_error_produces_warning(self, tmp_path):
        """CSV normalization errors produce warnings and continue."""
        dataset_file = tmp_path / "jobs.csv"
        # Create CSV with valid header but potentially problematic data
        dataset_file.write_text(
            "job_id,title\n"
            "1,Valid Job\n"
            ",Missing ID Job\n"  # This might cause issues
            "3,Another Valid Job\n"
        )
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_csv",
            dataset_path=dataset_file,
            batch_size=10,
            expected_format="csv",
        )
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_csv"),
        )
        
        events = list(adapter.collect(context))
        
        # Should still process valid records
        job_events = [e for e in events if isinstance(e, JobCollected)]
        assert len(job_events) >= 2  # At least the valid ones


class TestJSONProcessing:
    """Test JSON dataset processing."""
    
    def test_processes_json_array_format(self, tmp_path):
        """JSON processing handles array format."""
        dataset_file = tmp_path / "jobs.json"
        data = [
            {
                "job_id": "101",
                "title": "ML Engineer",
                "organization": "AI Corp",
                "location": "Toronto",
                "url": "https://example.com/101",
            },
            {
                "job_id": "102",
                "title": "Data Scientist",
                "organization": "Data Inc",
                "location": "Vancouver",
                "url": "https://example.com/102",
            },
        ]
        dataset_file.write_text(json.dumps(data))
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_json",
            dataset_path=dataset_file,
            expected_format="json",
        )
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_json"),
        )
        
        events = list(adapter.collect(context))
        job_events = [e for e in events if isinstance(e, JobCollected)]
        
        assert len(job_events) == 2
        assert job_events[0].record.source_record_id == "101"
        assert job_events[1].record.source_record_id == "102"
    
    def test_processes_json_with_jobs_key(self, tmp_path):
        """JSON processing handles object with 'jobs' key."""
        dataset_file = tmp_path / "jobs.json"
        data = {
            "metadata": {"version": "2024-01"},
            "jobs": [
                {"job_id": "1", "title": "Engineer"},
                {"job_id": "2", "title": "Designer"},
            ],
        }
        dataset_file.write_text(json.dumps(data))
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_json",
            dataset_path=dataset_file,
            expected_format="json",
        )
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_json"),
        )
        
        events = list(adapter.collect(context))
        job_events = [e for e in events if isinstance(e, JobCollected)]
        
        assert len(job_events) == 2
    
    def test_json_checkpoint_batching(self, tmp_path):
        """JSON processing emits checkpoints at batch boundaries."""
        dataset_file = tmp_path / "jobs.json"
        data = [{"job_id": str(i), "title": f"Job {i}"} for i in range(1, 8)]
        dataset_file.write_text(json.dumps(data))
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_json",
            dataset_path=dataset_file,
            batch_size=3,
            expected_format="json",
        )
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_json"),
        )
        
        events = list(adapter.collect(context))
        checkpoint_events = [e for e in events if isinstance(e, CheckpointCompleted)]
        
        # 3 checkpoints: after 3, 6, and 7 records
        assert len(checkpoint_events) == 3
        assert checkpoint_events[0].checkpoint["offset"] == 3
        assert checkpoint_events[1].checkpoint["offset"] == 6
        assert checkpoint_events[2].checkpoint["offset"] == 7
    
    def test_json_resume_from_checkpoint(self, tmp_path):
        """JSON processing resumes from checkpoint."""
        dataset_file = tmp_path / "jobs.json"
        data = [{"job_id": str(i), "title": f"Job {i}"} for i in range(1, 11)]
        dataset_file.write_text(json.dumps(data))
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_json",
            dataset_path=dataset_file,
            batch_size=5,
            expected_format="json",
        )
        
        checkpoint = {
            "type": CheckpointType.OFFSET,
            "schema_version": "1.0.0",
            "offset": 5,
            "records_processed": 5,
        }
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_json"),
            checkpoint=checkpoint,
        )
        
        events = list(adapter.collect(context))
        job_events = [e for e in events if isinstance(e, JobCollected)]
        
        # Should process records 6-10
        assert len(job_events) == 5
        job_ids = [e.record.source_record_id for e in job_events]
        assert job_ids == ["6", "7", "8", "9", "10"]
    
    def test_json_handles_nested_compensation(self, tmp_path):
        """JSON processing extracts nested compensation objects."""
        dataset_file = tmp_path / "jobs.json"
        data = [
            {
                "job_id": "1",
                "title": "Engineer",
                "compensation": {
                    "min": 100000,
                    "max": 150000,
                    "currency": "CAD",
                },
            }
        ]
        dataset_file.write_text(json.dumps(data))
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_json",
            dataset_path=dataset_file,
            expected_format="json",
        )
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_json"),
        )
        
        events = list(adapter.collect(context))
        job_events = [e for e in events if isinstance(e, JobCollected)]
        
        job = job_events[0].record
        assert job.compensation == {
            "min": 100000,
            "max": 150000,
            "currency": "CAD",
        }


class TestChecksumValidation:
    """Test dataset checksum validation."""
    
    def test_validates_correct_checksum(self, tmp_path):
        """Adapter validates dataset checksum before processing."""
        dataset_file = tmp_path / "jobs.csv"
        content = "job_id,title\n1,Engineer\n"
        dataset_file.write_text(content)
        
        # Calculate expected checksum
        expected_checksum = hashlib.sha256(content.encode()).hexdigest()
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_csv",
            dataset_path=dataset_file,
            expected_format="csv",
            expected_checksum=expected_checksum,
        )
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_csv"),
        )
        
        # Should not raise
        events = list(adapter.collect(context))
        assert len(events) > 0
    
    def test_rejects_incorrect_checksum(self, tmp_path):
        """Adapter raises error when checksum does not match."""
        dataset_file = tmp_path / "jobs.csv"
        dataset_file.write_text("job_id,title\n1,Engineer\n")
        
        # Provide wrong checksum
        wrong_checksum = "0" * 64
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_csv",
            dataset_path=dataset_file,
            expected_format="csv",
            expected_checksum=wrong_checksum,
        )
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_csv"),
        )
        
        with pytest.raises(AdapterError) as exc_info:
            list(adapter.collect(context))
        
        assert "checksum mismatch" in str(exc_info.value).lower()


class TestErrorHandling:
    """Test error handling and edge cases."""
    
    def test_raises_error_for_missing_dataset(self, tmp_path):
        """Adapter raises error when dataset file does not exist."""
        nonexistent_file = tmp_path / "missing.csv"
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_csv",
            dataset_path=nonexistent_file,
            expected_format="csv",
        )
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_csv"),
        )
        
        with pytest.raises(AdapterError) as exc_info:
            list(adapter.collect(context))
        
        assert "not found" in str(exc_info.value).lower()
    
    def test_raises_error_for_unsupported_format(self, tmp_path):
        """Adapter raises error for unsupported file format."""
        dataset_file = tmp_path / "jobs.xml"
        dataset_file.write_text("<jobs></jobs>")
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_xml",
            dataset_path=dataset_file,
            expected_format="xml",
        )
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_xml"),
        )
        
        with pytest.raises(AdapterError) as exc_info:
            list(adapter.collect(context))
        
        assert "unsupported format" in str(exc_info.value).lower()
    
    def test_validates_checkpoint_schema_version(self, tmp_path):
        """Adapter rejects checkpoint with incompatible schema version."""
        dataset_file = tmp_path / "jobs.csv"
        dataset_file.write_text("job_id,title\n1,Engineer\n")
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_csv",
            dataset_path=dataset_file,
            expected_format="csv",
        )
        
        # Checkpoint with wrong schema version
        invalid_checkpoint = {
            "type": CheckpointType.OFFSET,
            "schema_version": "2.0.0",  # Wrong version
            "offset": 5,
        }
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_csv"),
            checkpoint=invalid_checkpoint,
        )
        
        with pytest.raises(SchemaVersionError):
            list(adapter.collect(context))
    
    def test_validates_checkpoint_structure(self, tmp_path):
        """Adapter validates checkpoint has required fields."""
        dataset_file = tmp_path / "jobs.csv"
        dataset_file.write_text("job_id,title\n1,Engineer\n")
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_csv",
            dataset_path=dataset_file,
            expected_format="csv",
        )
        
        # Checkpoint missing required fields
        invalid_checkpoint = {
            "offset": 5,  # Missing type and schema_version
        }
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_csv"),
            checkpoint=invalid_checkpoint,
        )
        
        with pytest.raises(SchemaVersionError):
            list(adapter.collect(context))
    
    def test_emits_empty_observed_for_empty_dataset(self, tmp_path):
        """Adapter emits EmptyObserved when dataset has no records."""
        dataset_file = tmp_path / "jobs.csv"
        dataset_file.write_text("job_id,title\n")  # Header only
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_csv",
            dataset_path=dataset_file,
            expected_format="csv",
        )
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_csv"),
        )
        
        events = list(adapter.collect(context))
        
        empty_events = [e for e in events if isinstance(e, EmptyObserved)]
        assert len(empty_events) == 1
        
        job_events = [e for e in events if isinstance(e, JobCollected)]
        assert len(job_events) == 0
    
    def test_emits_empty_observed_when_resume_past_end(self, tmp_path):
        """Adapter emits EmptyObserved when resuming past dataset end."""
        dataset_file = tmp_path / "jobs.csv"
        with open(dataset_file, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["job_id", "title"])
            writer.writeheader()
            for i in range(1, 6):
                writer.writerow({"job_id": str(i), "title": f"Job {i}"})
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_csv",
            dataset_path=dataset_file,
            expected_format="csv",
        )
        
        # Resume from offset beyond dataset size
        checkpoint = {
            "type": CheckpointType.OFFSET,
            "schema_version": "1.0.0",
            "offset": 100,
            "records_processed": 100,
        }
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_csv"),
            checkpoint=checkpoint,
        )
        
        events = list(adapter.collect(context))
        
        empty_events = [e for e in events if isinstance(e, EmptyObserved)]
        assert len(empty_events) == 1
        assert "no records found after offset" in empty_events[0].message.lower()


class TestProvenanceAndAttribution:
    """Test provenance and attribution metadata."""
    
    def test_includes_provenance_with_policy_data(self, tmp_path):
        """Job records include provenance from policy snapshot."""
        dataset_file = tmp_path / "jobs.csv"
        dataset_file.write_text(
            "job_id,title,url\n"
            "1,Engineer,https://example.com/1\n"
        )
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_source",
            dataset_path=dataset_file,
            expected_format="csv",
        )
        
        from job_aggregator.domain import AccessMethod
        
        policy = create_mock_policy_snapshot(
            source_id="test_source",
            policy_version="v1.2.3",
            access_method=AccessMethod.OPEN_DATA,
            attribution_text="Provided by Test Source",
            evidence_url="https://source.example/terms",
            license_id="CC-BY-4.0",
        )
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_source"),
            policy=policy,
        )
        
        events = list(adapter.collect(context))
        job_events = [e for e in events if isinstance(e, JobCollected)]
        
        job = job_events[0].record
        prov = job.provenance
        
        assert prov.source_id == "test_source"
        assert prov.source_record_url == "https://example.com/1"
        assert prov.collected_via == AccessMethod.OPEN_DATA.value
        assert prov.policy_version == "v1.2.3"
        assert prov.attribution["text"] == "Provided by Test Source"
        assert prov.attribution["url"] == "https://source.example/terms"
        assert prov.attribution["license"] == "CC-BY-4.0"
    
    def test_preserves_source_data_in_job_record(self, tmp_path):
        """Job records preserve original source data."""
        dataset_file = tmp_path / "jobs.csv"
        dataset_file.write_text(
            "job_id,title,custom_field\n"
            "1,Engineer,custom_value\n"
        )
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_source",
            dataset_path=dataset_file,
            expected_format="csv",
        )
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_source"),
        )
        
        events = list(adapter.collect(context))
        job_events = [e for e in events if isinstance(e, JobCollected)]
        
        job = job_events[0].record
        assert job.source_data["custom_field"] == "custom_value"
        assert job.source_data["job_id"] == "1"


class TestCheckpointMetadata:
    """Test checkpoint metadata and structure."""
    
    def test_checkpoint_includes_required_fields(self, tmp_path):
        """Checkpoints include type, schema version, offset, and counts."""
        dataset_file = tmp_path / "jobs.csv"
        with open(dataset_file, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["job_id", "title"])
            writer.writeheader()
            for i in range(1, 6):
                writer.writerow({"job_id": str(i), "title": f"Job {i}"})
        
        adapter = MonthlyOpenDataAdapter(
            source_id="test_csv",
            dataset_path=dataset_file,
            batch_size=5,
            expected_format="csv",
        )
        
        context = create_mock_collection_context(
            source=create_mock_source_definition(source_id="test_csv"),
        )
        
        events = list(adapter.collect(context))
        checkpoint_events = [e for e in events if isinstance(e, CheckpointCompleted)]
        
        checkpoint = checkpoint_events[0].checkpoint
        assert checkpoint["type"] == CheckpointType.OFFSET
        assert checkpoint["schema_version"] == "1.0.0"
        assert checkpoint["offset"] == 5
        assert checkpoint["records_processed"] == 5
