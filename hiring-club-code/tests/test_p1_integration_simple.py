"""Simplified Priority 1 Integration Tests - Core Functionality Validation.

These tests validate that P1.1, P1.2, and P1.3 components are properly integrated
and can work together.
"""

import csv
from pathlib import Path
import tempfile
import pytest

from job_aggregator.data.manifest_v1_0_0 import MANIFEST_V1_0_0
from job_aggregator.data.evidence_records import EVIDENCE_REGISTRY, get_evidence_record
from job_aggregator.data.contract_test_records import CONTRACT_TEST_REGISTRY, get_contract_test_record
from job_aggregator.data.connector_profiles_data import (
    REMOTE_OK_PROFILE,
    USAJOBS_PROFILE,
    RELIEFWEB_PROFILE,
    get_profile_for_source,
)
from job_aggregator.data.periodic_manifest_v1_0_0 import PERIODIC_MANIFEST_V1_0_0
from job_aggregator.services.dataset_importer import create_canada_job_bank_importer
from job_aggregator.services.http_connector import create_http_connector
from job_aggregator.services.periodic_orchestrator import run_periodic_collection


class TestP1_1_DatasetImport:
    """Validate P1.1 - Dataset Import is production ready."""
    
    def test_canada_job_bank_importer_exists(self):
        """Canada Job Bank importer can be created."""
        importer = create_canada_job_bank_importer()
        assert importer is not None
        assert importer.profile.source_id == "canada-job-bank-monthly-open-data"
    
    def test_canada_job_bank_csv_import_works(self):
        """Can import CSV data end-to-end."""
        # Create sample CSV
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["job_id", "job_title", "employer"])
            writer.writeheader()
            writer.writerow({"job_id": "CJB-001", "job_title": "Test Job", "employer": "TestCo"})
            csv_path = Path(f.name)
        
        try:
            importer = create_canada_job_bank_importer()
            result = importer.import_from_csv(csv_path)
            
            assert result.success
            assert result.records_imported == 1
            assert result.source_id == "canada-job-bank-monthly-open-data"
        finally:
            csv_path.unlink()
    
    def test_periodic_orchestrator_integration(self):
        """Periodic orchestrator can run dataset import."""
        # Create sample CSV
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["job_id", "job_title"])
            writer.writeheader()
            writer.writerow({"job_id": "1", "job_title": "Job"})
            csv_path = Path(f.name)
        
        try:
            result = run_periodic_collection(
                manifest=PERIODIC_MANIFEST_V1_0_0,
                source_selection=["canada-job-bank-monthly-open-data"],
                run_mode="on_demand",
                dataset_csv_path=csv_path,
            )
            
            assert result.sources_selected == 1
            assert result.sources_enabled == 1
            assert result.sources_succeeded == 1
            assert result.total_opportunities_collected == 1
        finally:
            csv_path.unlink()


class TestP1_2_HTTPConnector:
    """Validate P1.2 - HTTP Transport is production ready."""
    
    def test_remote_ok_profile_exists(self):
        """Remote OK profile is configured."""
        assert REMOTE_OK_PROFILE is not None
        assert REMOTE_OK_PROFILE.source_id == "remote-ok"
        assert REMOTE_OK_PROFILE.base_url == "https://remoteok.com/api"
    
    def test_usajobs_profile_exists(self):
        """USAJOBS profile is configured."""
        assert USAJOBS_PROFILE is not None
        assert USAJOBS_PROFILE.source_id == "usajobs"
        assert USAJOBS_PROFILE.base_url == "https://data.usajobs.gov/api/search"
    
    def test_reliefweb_profile_exists(self):
        """ReliefWeb profile is configured."""
        assert RELIEFWEB_PROFILE is not None
        assert RELIEFWEB_PROFILE.source_id == "reliefweb"
        assert RELIEFWEB_PROFILE.base_url == "https://api.reliefweb.int/v1"
    
    def test_http_connector_can_be_created(self):
        """HTTP connector can be created with profiles."""
        connector = create_http_connector(REMOTE_OK_PROFILE, max_pages=1)
        assert connector is not None
        assert connector.profile.source_id == "remote-ok"
    
    def test_profile_lookup_works(self):
        """Can look up profiles by source ID."""
        profile = get_profile_for_source("remote-ok")
        assert profile is not None
        assert profile.profile_id == "profile-remote-ok-api-v1"


class TestP1_3_Integration:
    """Validate P1.3 - Components work together."""
    
    def test_all_three_enabled_sources_have_profiles(self):
        """All 3 enabled sources have connector profiles."""
        enabled_sources = ["remote-ok", "usajobs", "reliefweb"]
        
        for source_id in enabled_sources:
            profile = get_profile_for_source(source_id)
            assert profile is not None, f"Missing profile for {source_id}"
            assert profile.source_id == source_id
    
    def test_all_three_enabled_sources_have_evidence(self):
        """All 3 enabled sources have evidence records."""
        enabled_sources = ["remote-ok", "usajobs", "reliefweb"]
        
        for source_id in enabled_sources:
            evidence = get_evidence_record(source_id)
            assert evidence is not None, f"Missing evidence for {source_id}"
            assert evidence.verified_at is not None
    
    def test_all_three_enabled_sources_have_contract_tests(self):
        """All 3 enabled sources have passing contract tests."""
        enabled_sources = [
            ("remote-ok", "profile-remote-ok-api-v1"),
            ("usajobs", "profile-usajobs-api-v1"),
            ("reliefweb", "profile-reliefweb-api-v1"),
        ]
        
        for source_id, profile_id in enabled_sources:
            test = get_contract_test_record(source_id, profile_id)
            assert test is not None, f"Missing contract test for {source_id}"
            assert test.passed is True, f"Contract test not passing for {source_id}"
    
    def test_manifest_completeness(self):
        """Job board manifest includes all 53 sources."""
        assert len(MANIFEST_V1_0_0.entries) == 53
    
    def test_periodic_manifest_completeness(self):
        """Periodic manifest includes all 18 sources."""
        assert len(PERIODIC_MANIFEST_V1_0_0.entries) == 18
    
    def test_canada_job_bank_in_periodic_manifest(self):
        """Canada Job Bank is in periodic manifest as dataset."""
        entry = PERIODIC_MANIFEST_V1_0_0.get_entry("canada-job-bank-monthly-open-data")
        assert entry is not None
        assert entry.outcome.value == "dataset"
        assert entry.enablement_state == "enabled"


class TestProductionReadiness:
    """Validate production readiness criteria."""
    
    def test_p1_1_dataset_import_ready(self):
        """P1.1 dataset import is production ready."""
        # Can create importer
        importer = create_canada_job_bank_importer()
        assert importer is not None
        
        # Has attribution
        assert importer.profile.attribution_text is not None
        assert "Government of Canada" in importer.profile.attribution_text
        
        # Has license
        assert importer.profile.redistribution_license is not None
    
    def test_p1_2_http_connector_ready(self):
        """P1.2 HTTP connector is production ready."""
        # Can create connectors for all 3 sources
        for source_id in ["remote-ok", "usajobs", "reliefweb"]:
            profile = get_profile_for_source(source_id)
            assert profile is not None
            
            connector = create_http_connector(profile, max_pages=1)
            assert connector is not None
    
    def test_zero_breaking_changes(self):
        """No breaking changes to existing functionality."""
        # Manifests still load
        assert MANIFEST_V1_0_0 is not None
        assert PERIODIC_MANIFEST_V1_0_0 is not None
        
        # Evidence registry still accessible
        assert EVIDENCE_REGISTRY is not None
        assert len(EVIDENCE_REGISTRY) > 0
        
        # Contract test registry still accessible
        assert CONTRACT_TEST_REGISTRY is not None
        assert len(CONTRACT_TEST_REGISTRY) > 0


class TestEndToEndCapabilities:
    """Validate end-to-end capabilities work."""
    
    def test_can_import_dataset(self):
        """System can import dataset end-to-end."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["job_id", "job_title", "employer"])
            writer.writeheader()
            for i in range(5):
                writer.writerow({
                    "job_id": f"JOB-{i}",
                    "job_title": f"Title {i}",
                    "employer": f"Company {i}",
                })
            csv_path = Path(f.name)
        
        try:
            result = run_periodic_collection(
                manifest=PERIODIC_MANIFEST_V1_0_0,
                source_selection=["canada-job-bank-monthly-open-data"],
                run_mode="on_demand",
                dataset_csv_path=csv_path,
            )
            
            assert result.sources_succeeded == 1
            assert result.total_opportunities_collected == 5
        finally:
            csv_path.unlink()
    
    def test_coverage_reporting_works(self):
        """Coverage reporting includes all sources."""
        # Run collection for Canada Job Bank to get coverage report
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["job_id"])
            writer.writeheader()
            writer.writerow({"job_id": "1"})
            csv_path = Path(f.name)
        
        try:
            result = run_periodic_collection(
                manifest=PERIODIC_MANIFEST_V1_0_0,
                source_selection=["canada-job-bank-monthly-open-data"],
                run_mode="on_demand",
                dataset_csv_path=csv_path,
            )
            
            assert "sources" in result.coverage
            assert len(result.coverage["sources"]) == 18
            assert "canada-job-bank-monthly-open-data" in result.coverage["sources"]
        finally:
            csv_path.unlink()
