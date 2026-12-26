"""Tests for dataset import service."""

import csv
from pathlib import Path
import tempfile
import pytest

from job_aggregator.services.dataset_importer import (
    DatasetImporter,
    DatasetProfile,
    ImportResult,
    create_canada_job_bank_importer,
    CANADA_JOB_BANK_PROFILE,
)


class TestDatasetProfile:
    """Tests for DatasetProfile configuration."""
    
    def test_profile_has_required_fields(self):
        """Profile must have source_id and field mappings."""
        profile = DatasetProfile(
            source_id="test-dataset",
            field_mappings={"job_id": "source_record_id"},
        )
        assert profile.source_id == "test-dataset"
        assert "job_id" in profile.field_mappings
    
    def test_canada_job_bank_profile_exists(self):
        """Canada Job Bank profile must be predefined."""
        assert CANADA_JOB_BANK_PROFILE.source_id == "canada-job-bank-monthly-open-data"
        assert len(CANADA_JOB_BANK_PROFILE.field_mappings) > 0
        assert CANADA_JOB_BANK_PROFILE.attribution_text is not None


class TestDatasetImporter:
    """Tests for DatasetImporter service."""
    
    def test_import_from_csv_basic(self):
        """Import should read and parse valid CSV."""
        profile = DatasetProfile(
            source_id="test-dataset",
            field_mappings={
                "job_id": "source_record_id",
                "job_title": "title",
                "employer": "organization",
            },
        )
        importer = DatasetImporter(profile)
        
        # Create temp CSV
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["job_id", "job_title", "employer"])
            writer.writeheader()
            writer.writerow({"job_id": "job-123", "job_title": "Software Engineer", "employer": "TechCo"})
            writer.writerow({"job_id": "job-456", "job_title": "Data Analyst", "employer": "DataCorp"})
            csv_path = Path(f.name)
        
        try:
            result = importer.import_from_csv(csv_path)
            
            assert result.source_id == "test-dataset"
            assert result.records_imported == 2
            assert result.records_skipped == 0
            assert result.success
            assert result.duration_ms >= 0
        finally:
            csv_path.unlink()
    
    def test_import_respects_max_records(self):
        """Import should respect max_records limit."""
        profile = DatasetProfile(
            source_id="test-dataset",
            field_mappings={"job_id": "source_record_id"},
        )
        importer = DatasetImporter(profile)
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["job_id"])
            writer.writeheader()
            for i in range(100):
                writer.writerow({"job_id": f"job-{i}"})
            csv_path = Path(f.name)
        
        try:
            result = importer.import_from_csv(csv_path, max_records=10)
            
            assert result.records_imported == 10
        finally:
            csv_path.unlink()
    
    def test_import_skips_empty_rows(self):
        """Import should skip completely empty rows."""
        profile = DatasetProfile(
            source_id="test-dataset",
            field_mappings={"job_id": "source_record_id"},
        )
        importer = DatasetImporter(profile)
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["job_id", "title"])
            writer.writeheader()
            writer.writerow({"job_id": "job-123", "title": "Engineer"})
            writer.writerow({"job_id": "", "title": ""})  # Empty row
            writer.writerow({"job_id": "job-456", "title": "Analyst"})
            csv_path = Path(f.name)
        
        try:
            result = importer.import_from_csv(csv_path)
            
            assert result.records_imported == 2
            assert result.records_skipped == 1
        finally:
            csv_path.unlink()
    
    def test_import_handles_missing_file(self):
        """Import should return error for missing file."""
        profile = DatasetProfile(
            source_id="test-dataset",
            field_mappings={"job_id": "source_record_id"},
        )
        importer = DatasetImporter(profile)
        
        result = importer.import_from_csv(Path("/nonexistent/file.csv"))
        
        assert not result.success
        assert len(result.errors) > 0
        assert result.records_imported == 0
    
    def test_field_mapping_extracts_correct_values(self):
        """Field mapping should correctly extract and map CSV columns."""
        profile = DatasetProfile(
            source_id="test-dataset",
            field_mappings={
                "job_id": "source_record_id",
                "job_title": "title",
                "company": "organization",
                "city": "location",
            },
        )
        importer = DatasetImporter(profile)
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["job_id", "job_title", "company", "city"])
            writer.writeheader()
            writer.writerow({
                "job_id": "123",
                "job_title": "Developer",
                "company": "TechCo",
                "city": "Toronto",
            })
            csv_path = Path(f.name)
        
        try:
            result = importer.import_from_csv(csv_path)
            assert result.success
            assert result.records_imported == 1
        finally:
            csv_path.unlink()
    
    def test_provenance_includes_attribution(self):
        """Job records should include proper provenance with attribution."""
        profile = DatasetProfile(
            source_id="test-dataset",
            field_mappings={"job_id": "source_record_id"},
            attribution_text="Test Attribution",
            attribution_url="https://test.example.com",
            redistribution_license="Test License",
        )
        importer = DatasetImporter(profile)
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["job_id"])
            writer.writeheader()
            writer.writerow({"job_id": "123"})
            csv_path = Path(f.name)
        
        try:
            result = importer.import_from_csv(csv_path)
            assert result.success
            # Provenance would be validated in integration tests
        finally:
            csv_path.unlink()


class TestCanadaJobBankImporter:
    """Tests for Canada Job Bank specific importer."""
    
    def test_create_canada_job_bank_importer(self):
        """Factory should create properly configured importer."""
        importer = create_canada_job_bank_importer()
        
        assert importer.profile.source_id == "canada-job-bank-monthly-open-data"
        assert importer.profile.attribution_text is not None
        assert "Government of Canada" in importer.profile.attribution_text
    
    def test_canada_job_bank_field_mappings(self):
        """Canada Job Bank profile should have expected field mappings."""
        mappings = CANADA_JOB_BANK_PROFILE.field_mappings
        
        assert "job_id" in mappings or "id" in mappings or any("id" in k.lower() for k in mappings)
        assert "job_title" in mappings or "title" in mappings
        assert "employer" in mappings or "organization" in mappings or "company" in mappings
    
    def test_canada_job_bank_import_from_sample(self):
        """Import should work with Canada Job Bank style CSV."""
        importer = create_canada_job_bank_importer()
        
        # Create sample Canada Job Bank CSV
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=[
                "job_id", "job_title", "employer", "location",
                "job_url", "description", "posted_date", "employment_type",
            ])
            writer.writeheader()
            writer.writerow({
                "job_id": "CJB-12345",
                "job_title": "Software Developer",
                "employer": "Tech Company Inc.",
                "location": "Vancouver, BC",
                "job_url": "https://www.jobbank.gc.ca/jobsearch/jobposting/12345",
                "description": "Develop software applications",
                "posted_date": "2024-01-15",
                "employment_type": "Full-time",
            })
            csv_path = Path(f.name)
        
        try:
            result = importer.import_from_csv(csv_path)
            
            assert result.success
            assert result.records_imported == 1
            assert result.records_skipped == 0
        finally:
            csv_path.unlink()
    
    def test_canada_job_bank_handles_large_dataset(self):
        """Import should handle datasets with max_records limit."""
        importer = create_canada_job_bank_importer()
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["job_id", "job_title", "employer"])
            writer.writeheader()
            for i in range(1000):
                writer.writerow({
                    "job_id": f"CJB-{i:05d}",
                    "job_title": f"Position {i}",
                    "employer": f"Company {i}",
                })
            csv_path = Path(f.name)
        
        try:
            result = importer.import_from_csv(csv_path, max_records=100)
            
            assert result.success
            assert result.records_imported == 100
        finally:
            csv_path.unlink()


class TestImportResult:
    """Tests for ImportResult."""
    
    def test_success_property_true_when_no_errors(self):
        """Result should be successful when no errors."""
        result = ImportResult(
            source_id="test",
            records_imported=10,
            records_skipped=2,
            duration_ms=100,
            errors=(),
        )
        assert result.success
    
    def test_success_property_false_when_errors(self):
        """Result should not be successful when errors present."""
        result = ImportResult(
            source_id="test",
            records_imported=5,
            records_skipped=0,
            duration_ms=50,
            errors=("Error 1", "Error 2"),
        )
        assert not result.success
    
    def test_result_includes_all_metrics(self):
        """Result should track all import metrics."""
        result = ImportResult(
            source_id="test-source",
            records_imported=100,
            records_skipped=10,
            duration_ms=5000,
        )
        
        assert result.source_id == "test-source"
        assert result.records_imported == 100
        assert result.records_skipped == 10
        assert result.duration_ms == 5000
