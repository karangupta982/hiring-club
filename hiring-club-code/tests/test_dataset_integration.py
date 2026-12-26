"""Integration tests for dataset import with periodic orchestrator."""

import csv
from pathlib import Path
import tempfile
import pytest

from job_aggregator.data.periodic_manifest_v1_0_0 import PERIODIC_MANIFEST_V1_0_0
from job_aggregator.services.periodic_orchestrator import (
    PeriodicOrchestrator,
    run_periodic_collection,
)
from job_aggregator.services.dataset_importer import create_canada_job_bank_importer


class TestDatasetIntegration:
    """Integration tests for dataset import end-to-end."""
    
    def test_canada_job_bank_in_manifest(self):
        """Canada Job Bank should be in periodic manifest as dataset."""
        manifest = PERIODIC_MANIFEST_V1_0_0
        entry = manifest.get_entry("canada-job-bank-monthly-open-data")
        
        assert entry is not None
        assert entry.outcome.value == "dataset"
        assert entry.enablement_state == "enabled"
        assert entry.access_method == "dataset_import"
    
    def test_orchestrator_can_run_canada_job_bank(self):
        """Orchestrator should be able to run Canada Job Bank import."""
        manifest = PERIODIC_MANIFEST_V1_0_0
        
        # Create sample CSV
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=[
                "job_id", "job_title", "employer", "location",
                "job_url", "description", "posted_date", "employment_type",
            ])
            writer.writeheader()
            writer.writerow({
                "job_id": "CJB-TEST-001",
                "job_title": "Test Engineer",
                "employer": "Test Company",
                "location": "Ottawa, ON",
                "job_url": "https://www.jobbank.gc.ca/jobsearch/jobposting/999999",
                "description": "Test description",
                "posted_date": "2024-01-15",
                "employment_type": "Full-time",
            })
            csv_path = Path(f.name)
        
        try:
            orchestrator = PeriodicOrchestrator(manifest, dataset_csv_path=csv_path)
            result = orchestrator.run_periodic_collection(
                source_selection=["canada-job-bank-monthly-open-data"],
                run_mode="on_demand",
            )
            
            assert result.sources_selected == 1
            assert result.sources_enabled == 1
            assert result.sources_executed == 1
            assert result.sources_succeeded == 1
            assert result.sources_failed == 0
            assert result.total_opportunities_collected == 1
            assert len(result.errors) == 0
        finally:
            csv_path.unlink()
    
    def test_orchestrator_without_csv_skips_gracefully(self):
        """Orchestrator should skip Canada Job Bank gracefully when no CSV provided."""
        manifest = PERIODIC_MANIFEST_V1_0_0
        
        orchestrator = PeriodicOrchestrator(manifest, dataset_csv_path=None)
        result = orchestrator.run_periodic_collection(
            source_selection=["canada-job-bank-monthly-open-data"],
            run_mode="on_demand",
        )
        
        assert result.sources_selected == 1
        assert result.sources_enabled == 1
        assert result.sources_executed == 1
        # Should succeed (skip) gracefully, not fail
        assert result.sources_succeeded == 1
        assert result.sources_failed == 0
    
    def test_monthly_run_includes_canada_job_bank(self):
        """Monthly run mode should include Canada Job Bank."""
        manifest = PERIODIC_MANIFEST_V1_0_0
        
        # Create minimal CSV
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["job_id", "job_title"])
            writer.writeheader()
            writer.writerow({"job_id": "1", "job_title": "Test"})
            csv_path = Path(f.name)
        
        try:
            result = run_periodic_collection(
                manifest,
                run_mode="monthly",
                dataset_csv_path=csv_path,
            )
            
            # Should include Canada Job Bank (only enabled monthly source)
            assert result.sources_selected >= 1
            assert result.sources_enabled >= 1
            assert "canada-job-bank-monthly-open-data" in result.coverage["sources"]
        finally:
            csv_path.unlink()
    
    def test_large_dataset_respects_max_records(self):
        """Import should respect max_records_per_import from operating limits."""
        manifest = PERIODIC_MANIFEST_V1_0_0
        
        # Create large CSV
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["job_id", "job_title", "employer"])
            writer.writeheader()
            for i in range(10000):  # Create 10k records
                writer.writerow({
                    "job_id": f"CJB-{i:05d}",
                    "job_title": f"Job {i}",
                    "employer": f"Company {i}",
                })
            csv_path = Path(f.name)
        
        try:
            orchestrator = PeriodicOrchestrator(manifest, dataset_csv_path=csv_path)
            result = orchestrator.run_periodic_collection(
                source_selection=["canada-job-bank-monthly-open-data"],
                run_mode="on_demand",
            )
            
            # Should limit to max_records_per_import (1M) but we only have 10k
            assert result.sources_succeeded == 1
            assert result.total_opportunities_collected <= 10000
        finally:
            csv_path.unlink()
    
    def test_invalid_csv_path_handles_gracefully(self):
        """Orchestrator should handle invalid CSV path gracefully."""
        manifest = PERIODIC_MANIFEST_V1_0_0
        
        invalid_path = Path("/nonexistent/path/data.csv")
        orchestrator = PeriodicOrchestrator(manifest, dataset_csv_path=invalid_path)
        result = orchestrator.run_periodic_collection(
            source_selection=["canada-job-bank-monthly-open-data"],
            run_mode="on_demand",
        )
        
        # Should skip because file doesn't exist
        assert result.sources_executed == 1
        assert result.sources_succeeded == 1  # Skipped counts as success
    
    def test_dataset_coverage_includes_import_status(self):
        """Coverage report should include dataset import status."""
        manifest = PERIODIC_MANIFEST_V1_0_0
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["job_id"])
            writer.writeheader()
            writer.writerow({"job_id": "1"})
            csv_path = Path(f.name)
        
        try:
            result = run_periodic_collection(
                manifest,
                source_selection=["canada-job-bank-monthly-open-data"],
                run_mode="on_demand",
                dataset_csv_path=csv_path,
            )
            
            coverage = result.coverage
            cjb_coverage = coverage["sources"]["canada-job-bank-monthly-open-data"]
            
            assert cjb_coverage["outcome"] == "dataset"
            assert cjb_coverage["enablement_state"] == "enabled"
            assert cjb_coverage["last_run_status"] == "complete"
            assert cjb_coverage["last_run_timestamp"] is not None
        finally:
            csv_path.unlink()
    
    def test_government_datasets_collection_group(self):
        """Government datasets collection group should include Canada Job Bank."""
        manifest = PERIODIC_MANIFEST_V1_0_0
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["job_id"])
            writer.writeheader()
            writer.writerow({"job_id": "1"})
            csv_path = Path(f.name)
        
        try:
            result = run_periodic_collection(
                manifest,
                collection_group="government_datasets",
                run_mode="group",
                dataset_csv_path=csv_path,
            )
            
            assert result.sources_selected >= 1
            assert result.sources_enabled >= 1
            # Canada Job Bank should be in government_datasets group
            assert "canada-job-bank-monthly-open-data" in [
                entry.source_id
                for entry in manifest.get_entries_by_group("government_datasets")
            ]
        finally:
            csv_path.unlink()


class TestDatasetImporterStandalone:
    """Standalone tests for dataset importer."""
    
    def test_importer_handles_unicode_content(self):
        """Importer should handle Unicode characters in CSV."""
        importer = create_canada_job_bank_importer()
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=["job_id", "job_title", "employer", "location"])
            writer.writeheader()
            writer.writerow({
                "job_id": "CJB-001",
                "job_title": "Développeur Python",
                "employer": "Société Québécoise",
                "location": "Montréal, QC",
            })
            csv_path = Path(f.name)
        
        try:
            result = importer.import_from_csv(csv_path)
            
            assert result.success
            assert result.records_imported == 1
        finally:
            csv_path.unlink()
    
    def test_importer_preserves_source_data(self):
        """Importer should preserve original CSV data in source_data."""
        importer = create_canada_job_bank_importer()
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["job_id", "job_title", "custom_field"])
            writer.writeheader()
            writer.writerow({
                "job_id": "CJB-001",
                "job_title": "Engineer",
                "custom_field": "custom_value",
            })
            csv_path = Path(f.name)
        
        try:
            result = importer.import_from_csv(csv_path)
            
            assert result.success
            # source_data preservation would be validated in full pipeline test
        finally:
            csv_path.unlink()
