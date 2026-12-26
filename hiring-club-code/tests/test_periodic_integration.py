"""Integration tests for periodic source collection."""

import pytest

from job_aggregator.data.periodic_manifest_v1_0_0 import PERIODIC_MANIFEST_V1_0_0
from job_aggregator.services.periodic_orchestrator import run_periodic_collection


class TestPeriodicIntegration:
    """Integration tests for periodic collection pipeline."""
    
    def test_run_canada_job_bank_dataset(self):
        """Test running Canada Job Bank dataset import."""
        result = run_periodic_collection(
            PERIODIC_MANIFEST_V1_0_0,
            source_selection=["canada-job-bank-monthly-open-data"],
            run_mode="on_demand",
        )
        
        # Should select 1 source
        assert result.sources_selected == 1
        assert result.sources_enabled == 1
        assert result.sources_link_only == 0
        assert result.sources_zero_request == 0
        
        # Should execute
        assert result.sources_executed == 1
        
        # Coverage should have all 18 sources
        assert result.coverage["total_sources"] == 18
        assert len(result.coverage["sources"]) == 18
    
    def test_run_link_only_platform(self):
        """Test running a link-only platform (no collection)."""
        result = run_periodic_collection(
            PERIODIC_MANIFEST_V1_0_0,
            source_selection=["outlier"],
            run_mode="on_demand",
        )
        
        # Should select 1 source
        assert result.sources_selected == 1
        assert result.sources_enabled == 0
        assert result.sources_link_only == 1
        assert result.sources_zero_request == 0
        
        # Should not execute collection
        assert result.sources_executed == 0
        
        # Coverage should still have all 18 sources
        assert result.coverage["total_sources"] == 18
    
    def test_run_collection_group(self):
        """Test running a collection group."""
        result = run_periodic_collection(
            PERIODIC_MANIFEST_V1_0_0,
            collection_group="ai_work_platforms",
            run_mode="group",
        )
        
        # Should select multiple AI work platforms
        assert result.sources_selected >= 4
        
        # Most should be link-only
        assert result.sources_link_only >= 4
        
        # Coverage should have all 18 sources
        assert result.coverage["total_sources"] == 18
    
    def test_run_government_datasets_group(self):
        """Test running government datasets collection group."""
        result = run_periodic_collection(
            PERIODIC_MANIFEST_V1_0_0,
            collection_group="government_datasets",
            run_mode="group",
        )
        
        # Should select 1 dataset (Canada Job Bank)
        assert result.sources_selected == 1
        assert result.sources_enabled == 1
        
        # Should execute
        assert result.sources_executed == 1
    
    def test_run_monthly_mode(self):
        """Test running monthly collection mode."""
        result = run_periodic_collection(
            PERIODIC_MANIFEST_V1_0_0,
            run_mode="monthly",
        )
        
        # Should select enabled monthly sources (Canada Job Bank)
        assert result.sources_selected >= 1
        assert result.sources_enabled >= 1
        
        # Should execute
        assert result.sources_executed >= 1
    
    def test_coverage_includes_all_sources(self):
        """Coverage report must include all 18 sources."""
        result = run_periodic_collection(
            PERIODIC_MANIFEST_V1_0_0,
            source_selection=["outlier"],
            run_mode="on_demand",
        )
        
        coverage = result.coverage
        
        # All 18 sources present
        assert coverage["total_sources"] == 18
        assert len(coverage["sources"]) == 18
        
        # Check outcome counts
        outcomes = coverage["outcome_counts"]
        assert outcomes.get("link_only_talent_pool", 0) >= 15
        assert outcomes.get("dataset", 0) == 1
    
    def test_coverage_includes_canada_job_bank(self):
        """Coverage report must include Canada Job Bank as dataset."""
        result = run_periodic_collection(
            PERIODIC_MANIFEST_V1_0_0,
            source_selection=["canada-job-bank-monthly-open-data"],
            run_mode="on_demand",
        )
        
        coverage = result.coverage
        sources = coverage["sources"]
        
        # Canada Job Bank
        assert "canada-job-bank-monthly-open-data" in sources
        cjb = sources["canada-job-bank-monthly-open-data"]
        assert cjb["outcome"] == "dataset"
        assert cjb["enablement_state"] == "enabled"
        assert cjb["platform_category"] == "government_dataset"
    
    def test_coverage_includes_link_only_platforms(self):
        """Coverage report must show link-only platforms with URLs."""
        result = run_periodic_collection(
            PERIODIC_MANIFEST_V1_0_0,
            source_selection=["outlier"],
            run_mode="on_demand",
        )
        
        coverage = result.coverage
        sources = coverage["sources"]
        
        # Outlier
        outlier = sources["outlier"]
        assert outlier["outcome"] == "link_only_talent_pool"
        assert outlier["enablement_state"] == "disabled"
        assert outlier["has_opportunity_url"] or outlier["has_signup_url"]
    
    def test_link_only_platforms_do_not_execute(self):
        """Link-only platforms should not execute collection."""
        result = run_periodic_collection(
            PERIODIC_MANIFEST_V1_0_0,
            collection_group="talent_networks",
            run_mode="group",
        )
        
        # Should have link-only sources
        assert result.sources_link_only >= 3
        
        # Link-only should not contribute to execution count
        # (enabled might be 0 if no listing-capable sources in group)
        assert result.sources_executed <= result.sources_enabled
    
    def test_specific_platforms_present(self):
        """Verify specific platforms are in coverage."""
        result = run_periodic_collection(
            PERIODIC_MANIFEST_V1_0_0,
            collection_group="ai_work_platforms",
            run_mode="group",
        )
        
        sources = result.coverage["sources"]
        
        # Check specific AI work platforms
        assert "outlier" in sources
        assert "data-annotation" in sources
        assert "alignerr" in sources
        assert "mindrift" in sources
    
    def test_collection_groups_work(self):
        """Test all defined collection groups work."""
        groups = [
            "ai_work_platforms",
            "talent_networks",
            "data_work_platforms",
            "localization_platforms",
            "government_datasets",
        ]
        
        for group in groups:
            result = run_periodic_collection(
                PERIODIC_MANIFEST_V1_0_0,
                collection_group=group,
                run_mode="group",
            )
            
            # Should select at least one source
            assert result.sources_selected >= 1, f"Group {group} has no sources"
            
            # Should have coverage for all 18 sources
            assert result.coverage["total_sources"] == 18
    
    def test_run_result_structure(self):
        """Test that run result has expected structure."""
        result = run_periodic_collection(
            PERIODIC_MANIFEST_V1_0_0,
            source_selection=["canada-job-bank-monthly-open-data"],
            run_mode="on_demand",
        )
        
        # Required fields
        assert result.run_id is not None
        assert result.run_mode == "on_demand"
        assert result.started_at is not None
        assert result.completed_at is not None
        
        # Counts
        assert isinstance(result.sources_selected, int)
        assert isinstance(result.sources_enabled, int)
        assert isinstance(result.sources_link_only, int)
        assert isinstance(result.sources_zero_request, int)
        assert isinstance(result.sources_executed, int)
        assert isinstance(result.sources_succeeded, int)
        assert isinstance(result.sources_failed, int)
        
        # Coverage
        assert isinstance(result.coverage, dict)
        assert "sources" in result.coverage
        
        # Errors
        assert isinstance(result.errors, list)
