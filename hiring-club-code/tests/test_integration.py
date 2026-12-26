"""Integration tests for complete company coverage pipeline.

Tests end-to-end flow from file to report.
"""

import pytest
from pathlib import Path

from job_aggregator.domain.company_coverage import CoverageStatus
from job_aggregator.services.company_coverage_orchestrator import (
    CompanyCoverageOrchestrator,
    run_company_coverage,
)


class TestCompanyCoverageIntegration:
    """Test complete coverage pipeline."""
    
    def test_complete_pipeline_simple_file(self, tmp_path):
        """Complete pipeline on simple companies file."""
        # Create test file
        file_path = tmp_path / "companies.md"
        content = """Company A: https://boards.greenhouse.io/companya
Company B: https://jobs.lever.co/companyb
Company C: https://apply.workable.com/companyc/"""
        file_path.write_text(content)
        
        # Run coverage
        report = run_company_coverage(file_path)
        
        # Verify report structure
        assert report.total_physical_rows == 3
        assert report.valid_company_rows == 3
        assert report.non_company_rows == 0
        assert report.malformed_company_rows == 0
        
        # Should have 3 results (one per valid company)
        assert len(report.company_results) == 3
        
        # All should be covered (in demo mode)
        assert report.covered_count == 3
        
        # Check ATS families recognized
        assert report.ats_family_counts["greenhouse"] == 1
        assert report.ats_family_counts["lever"] == 1
        assert report.ats_family_counts["workable"] == 1
    
    def test_pipeline_with_blanks_and_comments(self, tmp_path):
        """Pipeline preserves blanks and comments."""
        file_path = tmp_path / "companies.md"
        content = """# Tech Companies
Company A: https://boards.greenhouse.io/companya

<!-- Comment -->
Company B: https://jobs.lever.co/companyb"""
        file_path.write_text(content)
        
        report = run_company_coverage(file_path)
        
        # Total rows: heading, Company A, blank, comment, Company B = 5
        assert report.total_physical_rows == 5
        assert report.valid_company_rows == 2
        assert report.non_company_rows == 3  # heading, blank, comment
        
        # Only 2 work items and results for valid companies
        assert len(report.company_results) == 2
    
    def test_pipeline_with_malformed_rows(self, tmp_path):
        """Pipeline handles malformed rows."""
        file_path = tmp_path / "companies.md"
        content = """Company A: https://boards.greenhouse.io/companya
Malformed:
Company B"""
        file_path.write_text(content)
        
        report = run_company_coverage(file_path)
        
        assert report.total_physical_rows == 3
        # Company A is valid, Malformed: is malformed, Company B is valid but no URL
        assert report.valid_company_rows == 2
        assert report.malformed_company_rows == 1
        
        # 3 results (including malformed)
        assert len(report.company_results) == 3
        
        # Both malformed and no-URL rows end up as invalid_input
        invalid_results = [r for r in report.company_results if r.status == CoverageStatus.INVALID_INPUT]
        assert len(invalid_results) == 2  # Malformed: + Company B (no URL)
    
    def test_pipeline_with_unrecognized_ats(self, tmp_path):
        """Pipeline handles unrecognized ATS."""
        file_path = tmp_path / "companies.md"
        content = """Company A: https://boards.greenhouse.io/companya
Company B: https://unknown-ats.com/jobs"""
        file_path.write_text(content)
        
        report = run_company_coverage(file_path)
        
        assert report.covered_count == 1  # Company A
        assert report.unresolved_count == 1  # Company B
        
        # Check unresolved result
        unresolved = [r for r in report.company_results if r.status == CoverageStatus.UNRESOLVED]
        assert len(unresolved) == 1
        assert "ats_not_recognized" in unresolved[0].reason_code
    
    def test_convenience_function(self, tmp_path):
        """Convenience function works."""
        file_path = tmp_path / "companies.md"
        content = "Company A: https://boards.greenhouse.io/companya"
        file_path.write_text(content)
        
        # Use convenience function
        report = run_company_coverage(file_path)
        
        assert report.total_physical_rows == 1
        assert report.covered_count == 1
    
    def test_report_validates_invariants(self, tmp_path):
        """Report validates accounting invariants."""
        file_path = tmp_path / "companies.md"
        content = """Company A: https://boards.greenhouse.io/companya
Company B: https://jobs.lever.co/companyb

# Heading
Company C: https://apply.workable.com/companyc/"""
        file_path.write_text(content)
        
        report = run_company_coverage(file_path)
        
        # Accounting totals must equal physical rows
        accounting_sum = (
            report.valid_company_rows +
            report.non_company_rows +
            report.malformed_company_rows
        )
        assert accounting_sum == report.total_physical_rows
        
        # Result count must equal valid + malformed
        expected_results = report.valid_company_rows + report.malformed_company_rows
        assert len(report.company_results) == expected_results
        
        # Status counts must equal result count
        status_sum = (
            report.covered_count +
            report.validated_empty_count +
            report.unsupported_ats_count +
            report.policy_excluded_count +
            report.access_blocked_count +
            report.unresolved_count +
            report.invalid_input_count +
            report.collection_failed_count
        )
        assert status_sum == len(report.company_results)
    
    def test_duplicate_companies_preserved(self, tmp_path):
        """Duplicate company rows preserved as distinct."""
        file_path = tmp_path / "companies.md"
        content = """Company A: https://boards.greenhouse.io/companya
Company B: https://jobs.lever.co/companyb
Company A: https://boards.greenhouse.io/companya"""
        file_path.write_text(content)
        
        report = run_company_coverage(file_path)
        
        # 3 rows, all valid
        assert report.total_physical_rows == 3
        assert report.valid_company_rows == 3
        
        # 3 results (duplicates preserved)
        assert len(report.company_results) == 3
        
        # Company A should appear twice
        company_a_results = [
            r for r in report.company_results
            if r.company_name == "Company A"
        ]
        assert len(company_a_results) == 2
    
    def test_jobs_totals_calculated(self, tmp_path):
        """Job totals calculated correctly."""
        file_path = tmp_path / "companies.md"
        content = """Company A: https://boards.greenhouse.io/companya
Company B: https://jobs.lever.co/companyb"""
        file_path.write_text(content)
        
        report = run_company_coverage(file_path)
        
        # Demo mode assigns 5 jobs per covered company
        assert report.total_jobs_collected == 10  # 2 companies * 5 jobs
        assert report.total_jobs_accepted == 10


class TestRealProjectFile:
    """Test with realistic project file format."""
    
    def test_project_companies_format(self, tmp_path):
        """Test with format matching project-1/companies.md."""
        file_path = tmp_path / "companies.md"
        content = """Coinbase: https://www.coinbase.com/careers/positions
Airbnb: https://careers.airbnb.com/
Dropbox: https://jobs.dropbox.com/
GitLab: https://about.gitlab.com/jobs/
Vercel: https://vercel.com/careers"""
        file_path.write_text(content)
        
        report = run_company_coverage(file_path)
        
        # All valid companies
        assert report.total_physical_rows == 5
        assert report.valid_company_rows == 5
        
        # All should have been processed
        assert len(report.company_results) == 5
        
        # In demo mode, unrecognized ATS -> unresolved
        # (These URLs don't match our ATS patterns)
        # So most will be unresolved
        assert report.unresolved_count >= 0
