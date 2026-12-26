"""Integration tests for job board collection."""

import pytest

from job_aggregator.data.manifest_v1_0_0 import MANIFEST_V1_0_0
from job_aggregator.data.evidence_records import get_all_evidence_records
from job_aggregator.data.contract_test_records import get_all_contract_tests
from job_aggregator.services.job_board_orchestrator import run_job_board_collection


class TestJobBoardIntegration:
    """Integration tests for job board collection pipeline."""
    
    def test_run_all_enabled_sources(self):
        """Test running collection for all enabled sources."""
        result = run_job_board_collection(
            MANIFEST_V1_0_0,
            get_all_evidence_records(),
            get_all_contract_tests(),
            run_mode="all_enabled",
        )
        
        # Should select 3 enabled sources
        assert result.sources_selected == 3
        assert result.sources_enabled == 3
        assert result.sources_zero_request == 0
        
        # All should execute
        assert result.sources_executed == 3
        
        # Coverage should have all 53 sources
        assert result.coverage["total_sources"] == 53
        assert len(result.coverage["sources"]) == 53
    
    def test_run_specific_enabled_source(self):
        """Test running collection for a specific enabled source."""
        result = run_job_board_collection(
            MANIFEST_V1_0_0,
            get_all_evidence_records(),
            get_all_contract_tests(),
            source_selection=["remote-ok"],
            run_mode="specific",
        )
        
        # Should select 1 source
        assert result.sources_selected == 1
        assert result.sources_enabled == 1
        assert result.sources_zero_request == 0
        
        # Should execute
        assert result.sources_executed == 1
        
        # Coverage should still have all 53 sources
        assert result.coverage["total_sources"] == 53
    
    def test_run_zero_request_source(self):
        """Test running collection for a prohibited source (zero requests)."""
        result = run_job_board_collection(
            MANIFEST_V1_0_0,
            get_all_evidence_records(),
            get_all_contract_tests(),
            source_selection=["linkedin"],
            run_mode="specific",
        )
        
        # Should select 1 source
        assert result.sources_selected == 1
        assert result.sources_enabled == 0
        assert result.sources_zero_request == 1
        
        # Should not execute
        assert result.sources_executed == 0
        
        # Should have policy outcome
        assert len(result.policy_outcomes) == 1
        assert result.policy_outcomes[0].source_id == "linkedin"
        assert result.policy_outcomes[0].request_count == 0
    
    def test_run_delegated_source(self):
        """Test running collection for a delegated source (zero requests)."""
        result = run_job_board_collection(
            MANIFEST_V1_0_0,
            get_all_evidence_records(),
            get_all_contract_tests(),
            source_selection=["gupy-ats"],
            run_mode="specific",
        )
        
        # Should select 1 source
        assert result.sources_selected == 1
        assert result.sources_enabled == 0
        assert result.sources_zero_request == 1
        
        # Should not execute
        assert result.sources_executed == 0
        
        # Should have policy outcome
        assert len(result.policy_outcomes) == 1
        assert result.policy_outcomes[0].source_id == "gupy-ats"
        assert result.policy_outcomes[0].outcome == "delegated"
    
    def test_run_evidence_pending_source(self):
        """Test running collection for evidence-pending source (zero requests)."""
        result = run_job_board_collection(
            MANIFEST_V1_0_0,
            get_all_evidence_records(),
            get_all_contract_tests(),
            source_selection=["remotive"],
            run_mode="specific",
        )
        
        # Should select 1 source
        assert result.sources_selected == 1
        assert result.sources_enabled == 0
        assert result.sources_zero_request == 1
        
        # Should not execute
        assert result.sources_executed == 0
        
        # Should have policy outcome
        assert len(result.policy_outcomes) == 1
        assert result.policy_outcomes[0].source_id == "remotive"
        assert result.policy_outcomes[0].outcome == "evidence_pending"
    
    def test_coverage_report_has_all_53_sources(self):
        """Coverage report must always have all 53 sources."""
        result = run_job_board_collection(
            MANIFEST_V1_0_0,
            get_all_evidence_records(),
            get_all_contract_tests(),
            run_mode="all_enabled",
        )
        
        coverage = result.coverage
        
        # All 53 sources present
        assert coverage["total_sources"] == 53
        assert len(coverage["sources"]) == 53
        
        # Counts correct
        assert coverage["enabled_count"] == 3
        assert coverage["evidence_pending_count"] == 35
        assert coverage["partner_only_count"] == 11
        assert coverage["delegated_count"] == 2
        assert coverage["prohibited_count"] == 2
    
    def test_coverage_includes_hard_exclusions(self):
        """Coverage report must include LinkedIn and Naukri as explicit zero-request."""
        result = run_job_board_collection(
            MANIFEST_V1_0_0,
            get_all_evidence_records(),
            get_all_contract_tests(),
            run_mode="all_enabled",
        )
        
        coverage = result.coverage
        sources = coverage["sources"]
        
        # LinkedIn
        assert "linkedin" in sources
        linkedin = sources["linkedin"]
        assert linkedin["classification"] == "Prohibited_Excluded"
        assert linkedin["explicit_zero_request"] is True
        
        # Naukri
        assert "naukri" in sources
        naukri = sources["naukri"]
        assert naukri["classification"] == "Prohibited_Excluded"
        assert naukri["explicit_zero_request"] is True
    
    def test_coverage_includes_delegations(self):
        """Coverage report must include delegated sources with owner specs."""
        result = run_job_board_collection(
            MANIFEST_V1_0_0,
            get_all_evidence_records(),
            get_all_contract_tests(),
            run_mode="all_enabled",
        )
        
        coverage = result.coverage
        sources = coverage["sources"]
        
        # Canada Job Bank
        cjb = sources["canada-job-bank-monthly-open-data"]
        assert cjb["classification"] == "Delegated"
        assert cjb["owner_specification"] == "periodic-opportunity-source-coverage"
        
        # Gupy ATS
        gupy = sources["gupy-ats"]
        assert gupy["classification"] == "Delegated"
        assert gupy["owner_specification"] == "company-career-portal-coverage"
    
    def test_enabled_sources_have_evidence_references(self):
        """Enabled sources in coverage should have evidence references."""
        result = run_job_board_collection(
            MANIFEST_V1_0_0,
            get_all_evidence_records(),
            get_all_contract_tests(),
            run_mode="all_enabled",
        )
        
        coverage = result.coverage
        sources = coverage["sources"]
        
        for source_id in ["remote-ok", "usajobs", "reliefweb"]:
            source = sources[source_id]
            assert source["classification"] == "Enabled_With_Verified_Method"
            assert source["enablement_state"] == "enabled"
            assert source["has_current_evidence"] is True
            assert source["has_passing_contract_test"] is True
            assert source["evidence_record_id"] is not None
            assert source["connector_profile_id"] is not None
            assert source["contract_test_record_id"] is not None
