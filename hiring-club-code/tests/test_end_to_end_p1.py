"""Priority 1 End-to-End Integration Tests.

Tests the complete flow across all three phases:
- Phase 1: Company career portals
- Phase 2: Job board connectors (HTTP)  
- Phase 3: Periodic sources (datasets)
"""

import csv
from pathlib import Path
import tempfile
import pytest
from unittest.mock import Mock, patch

from job_aggregator.data.manifest_v1_0_0 import MANIFEST_V1_0_0
from job_aggregator.data.evidence_records import EVIDENCE_REGISTRY
from job_aggregator.data.contract_test_records import CONTRACT_TEST_REGISTRY
from job_aggregator.data.periodic_manifest_v1_0_0 import PERIODIC_MANIFEST_V1_0_0
from job_aggregator.services.job_board_orchestrator import run_job_board_collection
from job_aggregator.services.periodic_orchestrator import run_periodic_collection


class TestPhase2HTTPIntegration:
    """End-to-end tests for Phase 2 HTTP collection."""
    
    @patch('job_aggregator.services.http_connector.time.sleep')
    @patch('job_aggregator.services.http_connector.requests.Session')
    def test_remote_ok_collection_end_to_end(self, mock_session_class, mock_sleep):
        """Should collect from Remote OK using HTTP connector."""
        # Mock HTTP response with Remote OK structure
        mock_response1 = Mock()
        mock_response1.json.return_value = [
            {"legal": "terms"},  # First entry is legal notice
            {
                "id": "remote-123",
                "position": "Senior Python Developer",
                "company": "RemoteCo",
                "location": "Worldwide",
                "url": "https://remoteok.com/remote-jobs/remote-123",
                "description": "Build amazing things",
                "date": "2024-01-15",
                "position_type": "Full-time",
                "tags": ["python", "django", "remote"],
                "salary": "$120k-$180k",
            },
            {
                "id": "remote-456",
                "position": "DevOps Engineer",
                "company": "CloudTech",
                "location": "Remote",
                "url": "https://remoteok.com/remote-jobs/remote-456",
                "description": "Infrastructure work",
                "date": "2024-01-16",
                "position_type": "Full-time",
            }
        ]
        mock_response1.raise_for_status = Mock()
        
        # Empty response to stop pagination
        mock_response2 = Mock()
        mock_response2.json.return_value = []
        mock_response2.raise_for_status = Mock()
        
        mock_session = Mock()
        mock_session.get.side_effect = [mock_response1]  # Remote OK returns all in one call
        mock_session_class.return_value = mock_session
        
        # Run collection
        result = run_job_board_collection(
            manifest=MANIFEST_V1_0_0,
            evidence_records=EVIDENCE_REGISTRY,
            contract_tests=CONTRACT_TEST_REGISTRY,
            source_selection=["remote-ok"],
            run_mode="specific",
            max_pages_per_source=1,
        )
        
        assert result.sources_selected == 1
        assert result.sources_enabled == 1
        assert result.sources_executed == 1
        assert result.sources_succeeded == 1
        assert result.total_jobs_collected >= 1  # At least 1 real job collected
    
    @patch('job_aggregator.services.http_connector.time.sleep')
    @patch('job_aggregator.services.http_connector.requests.Session')
    def test_reliefweb_collection_end_to_end(self, mock_session_class, mock_sleep):
        """Should collect from ReliefWeb using HTTP connector."""
        # Mock ReliefWeb API response
        mock_response1 = Mock()
        mock_response1.json.return_value = {
            "data": [
                {
                    "id": "123456",
                    "fields": {
                        "title": "Emergency Response Coordinator",
                        "source": [{"name": "UN OCHA"}],
                        "country": [{"name": "Kenya"}],
                        "url": "https://reliefweb.int/job/123456",
                        "body": "Coordinate emergency response activities",
                        "date": {
                            "created": "2024-01-10T10:00:00+00:00",
                            "closing": "2024-02-10T23:59:59+00:00",
                        },
                        "type": [{"name": "Full-time"}],
                        "experience": [{"name": "5+ years"}],
                        "career_categories": [{"name": "Emergency"}],
                    }
                }
            ],
            "totalCount": 1,
        }
        mock_response1.raise_for_status = Mock()
        
        # Empty second page
        mock_response2 = Mock()
        mock_response2.json.return_value = {"data": [], "totalCount": 1}
        mock_response2.raise_for_status = Mock()
        
        mock_session = Mock()
        mock_session.get.side_effect = [mock_response1, mock_response2]
        mock_session_class.return_value = mock_session
        
        # Run collection
        result = run_job_board_collection(
            manifest=MANIFEST_V1_0_0,
            evidence_records=EVIDENCE_REGISTRY,
            contract_tests=CONTRACT_TEST_REGISTRY,
            source_selection=["reliefweb"],
            run_mode="specific",
            max_pages_per_source=2,
        )
        
        assert result.sources_selected == 1
        assert result.sources_enabled == 1
        assert result.sources_executed == 1
        assert result.sources_succeeded == 1
        assert result.total_jobs_collected == 1
    
    @patch('job_aggregator.services.http_connector.time.sleep')
    @patch('job_aggregator.services.http_connector.requests.Session')
    def test_all_three_enabled_sources(self, mock_session_class, mock_sleep):
        """Should collect from all 3 enabled sources (Remote OK, USAJOBS, ReliefWeb)."""
        # Mock responses for all sources
        def mock_get(url, **kwargs):
            mock_response = Mock()
            
            if "remoteok.com" in url:
                mock_response.json.return_value = [
                    {"id": "1", "position": "Job 1", "company": "Co1", "location": "Remote", "url": "http://test.com/1"}
                ]
            elif "usajobs.gov" in url:
                mock_response.json.return_value = {
                    "SearchResult": {
                        "SearchResultItems": [
                            {
                                "MatchedObjectDescriptor": {
                                    "PositionID": "USA-123",
                                    "PositionTitle": "Federal Developer",
                                    "OrganizationName": "Agency",
                                    "PositionLocationDisplay": "Washington, DC",
                                    "PositionURI": "https://usajobs.gov/job/USA-123",
                                }
                            }
                        ]
                    }
                }
            elif "reliefweb.int" in url:
                mock_response.json.return_value = {"data": [], "totalCount": 0}
            else:
                mock_response.json.return_value = []
            
            mock_response.raise_for_status = Mock()
            return mock_response
        
        mock_session = Mock()
        mock_session.get = mock_get
        mock_session_class.return_value = mock_session
        
        # Run collection for all enabled
        result = run_job_board_collection(
            manifest=MANIFEST_V1_0_0,
            evidence_records=EVIDENCE_REGISTRY,
            contract_tests=CONTRACT_TEST_REGISTRY,
            run_mode="all_enabled",
            max_pages_per_source=1,
        )
        
        assert result.sources_enabled == 3  # Remote OK, USAJOBS, ReliefWeb
        assert result.sources_executed == 3
        assert result.total_jobs_collected >= 2  # At least Remote OK + USAJOBS
    
    def test_coverage_report_includes_all_53_sources(self):
        """Coverage report should include all 53 job boards."""
        # Run collection (will skip actual HTTP due to no mock, but generates coverage)
        result = run_job_board_collection(
            manifest=MANIFEST_V1_0_0,
            evidence_records=EVIDENCE_REGISTRY,
            contract_tests=CONTRACT_TEST_REGISTRY,
            source_selection=["remote-ok"],  # Just one to avoid errors
            run_mode="specific",
        )
        
        coverage = result.coverage
        assert "sources" in coverage
        assert len(coverage["sources"]) == 53  # All 53 sources


class TestPhase3DatasetIntegration:
    """End-to-end tests for Phase 3 dataset collection."""
    
    def test_canada_job_bank_dataset_import(self):
        """Should import Canada Job Bank dataset end-to-end."""
        # Create sample CSV
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=[
                "job_id", "job_title", "employer", "location",
                "job_url", "description", "posted_date", "employment_type",
            ])
            writer.writeheader()
            for i in range(10):
                writer.writerow({
                    "job_id": f"CJB-{i:04d}",
                    "job_title": f"Job Title {i}",
                    "employer": f"Company {i}",
                    "location": "Toronto, ON",
                    "job_url": f"https://www.jobbank.gc.ca/jobsearch/jobposting/{i}",
                    "description": f"Job description {i}",
                    "posted_date": "2024-01-15",
                    "employment_type": "Full-time",
                })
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
            assert result.sources_executed == 1
            assert result.sources_succeeded == 1
            assert result.total_opportunities_collected == 10
            assert len(result.errors) == 0
        finally:
            csv_path.unlink()


class TestCrossPhaseIntegration:
    """Tests spanning multiple phases."""
    
    @patch('job_aggregator.services.http_connector.time.sleep')
    @patch('job_aggregator.services.http_connector.requests.Session')
    def test_phase2_and_phase3_together(self, mock_session_class, mock_sleep):
        """Should run Phase 2 (job boards) and Phase 3 (datasets) successfully."""
        # Mock HTTP for job boards
        mock_response = Mock()
        mock_response.json.return_value = [
            {"id": "1", "position": "Job 1", "company": "Co1", "location": "Remote", "url": "http://test.com/1"}
        ]
        mock_response.raise_for_status = Mock()
        
        mock_session = Mock()
        mock_session.get.return_value = mock_response
        mock_session_class.return_value = mock_session
        
        # Create dataset CSV
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["job_id", "job_title", "employer"])
            writer.writeheader()
            writer.writerow({"job_id": "CJB-001", "job_title": "Test Job", "employer": "TestCo"})
            csv_path = Path(f.name)
        
        try:
            # Run Phase 2 collection
            job_board_result = run_job_board_collection(
                manifest=MANIFEST_V1_0_0,
                evidence_records=EVIDENCE_REGISTRY,
                contract_tests=CONTRACT_TEST_REGISTRY,
                source_selection=["remote-ok"],
                run_mode="specific",
                max_pages_per_source=1,
            )
            
            # Run Phase 3 collection
            periodic_result = run_periodic_collection(
                manifest=PERIODIC_MANIFEST_V1_0_0,
                source_selection=["canada-job-bank-monthly-open-data"],
                run_mode="on_demand",
                dataset_csv_path=csv_path,
            )
            
            # Both should succeed
            assert job_board_result.sources_succeeded >= 1
            assert periodic_result.sources_succeeded == 1
            
            # Combined job count
            total_jobs = job_board_result.total_jobs_collected + periodic_result.total_opportunities_collected
            assert total_jobs >= 2  # At least 1 from each phase
        finally:
            csv_path.unlink()
    
    def test_zero_request_enforcement_across_phases(self):
        """Zero-request policy should be enforced across all phases."""
        # Phase 2: Try collecting from LinkedIn (prohibited)
        result_p2 = run_job_board_collection(
            manifest=MANIFEST_V1_0_0,
            evidence_records=EVIDENCE_REGISTRY,
            contract_tests=CONTRACT_TEST_REGISTRY,
            source_selection=["linkedin"],
            run_mode="specific",
        )
        
        assert result_p2.sources_zero_request == 1  # LinkedIn blocked
        assert result_p2.sources_executed == 0  # Not executed
        
        # Phase 3: Link-only platforms should not execute
        result_p3 = run_periodic_collection(
            manifest=PERIODIC_MANIFEST_V1_0_0,
            source_selection=["outlier"],  # Link-only platform
            run_mode="on_demand",
        )
        
        assert result_p3.sources_link_only == 1
        assert result_p3.sources_executed == 0  # Not executed
    
    def test_manifest_completeness_all_phases(self):
        """All manifests should maintain complete source inventories."""
        # Phase 2: 53 job boards
        job_board_result = run_job_board_collection(
            manifest=MANIFEST_V1_0_0,
            evidence_records=EVIDENCE_REGISTRY,
            contract_tests=CONTRACT_TEST_REGISTRY,
            source_selection=[],
            run_mode="specific",
        )
        
        assert len(job_board_result.coverage["sources"]) == 53
        
        # Phase 3: 18 periodic sources
        periodic_result = run_periodic_collection(
            manifest=PERIODIC_MANIFEST_V1_0_0,
            source_selection=["canada-job-bank-monthly-open-data"],  # Select one to generate coverage
            run_mode="on_demand",
        )
        
        assert len(periodic_result.coverage["sources"]) == 18


class TestProductionReadiness:
    """Tests validating production readiness criteria."""
    
    def test_all_enabled_sources_have_profiles(self):
        """All enabled sources must have connector profiles."""
        from job_aggregator.data.connector_profiles_data import get_profile_for_source
        
        enabled_sources = ["remote-ok", "usajobs", "reliefweb"]
        
        for source_id in enabled_sources:
            profile = get_profile_for_source(source_id)
            assert profile is not None, f"Missing profile for {source_id}"
            assert profile.source_id == source_id
    
    def test_evidence_completeness(self):
        """All enabled sources must have evidence."""
        from job_aggregator.data.evidence_records import get_evidence_record
        
        enabled_sources = ["remote-ok", "usajobs", "reliefweb"]
        
        for source_id in enabled_sources:
            evidence = get_evidence_record(source_id)
            assert evidence is not None, f"Missing evidence for {source_id}"
            assert evidence.verified_at is not None
    
    def test_contract_test_completeness(self):
        """All enabled sources must have passing contract tests."""
        from job_aggregator.data.contract_test_records import get_contract_test_record
        from job_aggregator.data.connector_profiles_data import get_profile_for_source
        
        enabled_sources = ["remote-ok", "usajobs", "reliefweb"]
        
        for source_id in enabled_sources:
            profile = get_profile_for_source(source_id)
            assert profile is not None, f"Missing profile for {source_id}"
            
            test = get_contract_test_record(source_id, profile.profile_id)
            assert test is not None, f"Missing contract test for {source_id}"
            assert test.passed == True, f"Contract test not passing for {source_id}"
