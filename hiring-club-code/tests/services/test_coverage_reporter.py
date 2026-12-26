"""Tests for coverage reporter."""

import pytest

from job_aggregator.data.manifest_v1_0_0 import MANIFEST_V1_0_0
from job_aggregator.data.evidence_records import get_all_evidence_records
from job_aggregator.data.contract_test_records import get_all_contract_tests
from job_aggregator.services.coverage_reporter import (
    CoverageReporter,
    generate_coverage_json,
)


def test_coverage_reporter_generates_exactly_53_rows():
    """Coverage reporter must generate exactly 53 source rows."""
    evidence_records = get_all_evidence_records()
    contract_tests = get_all_contract_tests()
    
    reporter = CoverageReporter(MANIFEST_V1_0_0, evidence_records, contract_tests)
    report = reporter.generate_report()
    
    assert report.total_sources == 53
    assert len(report.sources) == 53


def test_coverage_report_includes_all_canonical_sources():
    """Coverage report must include all 53 canonical source IDs."""
    from job_aggregator.domain.manifest import CANONICAL_SOURCE_IDS
    
    evidence_records = get_all_evidence_records()
    contract_tests = get_all_contract_tests()
    
    reporter = CoverageReporter(MANIFEST_V1_0_0, evidence_records, contract_tests)
    report = reporter.generate_report()
    
    report_ids = set(report.sources.keys())
    assert report_ids == CANONICAL_SOURCE_IDS


def test_coverage_report_counts_sum_to_total():
    """Classification counts must sum to total sources."""
    evidence_records = get_all_evidence_records()
    contract_tests = get_all_contract_tests()
    
    reporter = CoverageReporter(MANIFEST_V1_0_0, evidence_records, contract_tests)
    report = reporter.generate_report()
    
    count_sum = (
        report.enabled_count +
        report.evidence_pending_count +
        report.partner_only_count +
        report.delegated_count +
        report.prohibited_count
    )
    
    assert count_sum == report.total_sources
    assert count_sum == 53


def test_coverage_report_has_expected_counts():
    """Coverage report should have expected classification counts."""
    evidence_records = get_all_evidence_records()
    contract_tests = get_all_contract_tests()
    
    reporter = CoverageReporter(MANIFEST_V1_0_0, evidence_records, contract_tests)
    report = reporter.generate_report()
    
    # Based on manifest v1.0.0
    assert report.enabled_count == 3  # remote-ok, usajobs, reliefweb
    assert report.evidence_pending_count == 35
    assert report.partner_only_count == 11
    assert report.delegated_count == 2  # canada-job-bank, gupy-ats
    assert report.prohibited_count == 2  # linkedin, naukri


def test_enabled_sources_have_evidence_and_contract_tests():
    """Enabled sources should have current evidence and passing contract tests."""
    evidence_records = get_all_evidence_records()
    contract_tests = get_all_contract_tests()
    
    reporter = CoverageReporter(MANIFEST_V1_0_0, evidence_records, contract_tests)
    report = reporter.generate_report()
    
    enabled_sources = [
        row for row in report.sources.values()
        if row.classification == "Enabled_With_Verified_Method"
    ]
    
    assert len(enabled_sources) == 3
    
    for source in enabled_sources:
        assert source.has_current_evidence, f"{source.source_id} should have current evidence"
        assert source.has_passing_contract_test, f"{source.source_id} should have passing contract test"
        assert source.enablement_state == "enabled"
        assert source.evidence_record_id is not None
        assert source.connector_profile_id is not None
        assert source.contract_test_record_id is not None


def test_delegated_sources_have_owner_specification():
    """Delegated sources should have owner_specification set."""
    evidence_records = get_all_evidence_records()
    contract_tests = get_all_contract_tests()
    
    reporter = CoverageReporter(MANIFEST_V1_0_0, evidence_records, contract_tests)
    report = reporter.generate_report()
    
    # Canada Job Bank
    cjb = report.sources["canada-job-bank-monthly-open-data"]
    assert cjb.classification == "Delegated"
    assert cjb.owner_specification == "periodic-opportunity-source-coverage"
    assert cjb.enablement_state == "disabled"
    
    # Gupy ATS
    gupy = report.sources["gupy-ats"]
    assert gupy.classification == "Delegated"
    assert gupy.owner_specification == "company-career-portal-coverage"
    assert gupy.enablement_state == "disabled"


def test_hard_exclusions_have_explicit_zero_request():
    """LinkedIn and Naukri should have explicit_zero_request=True."""
    evidence_records = get_all_evidence_records()
    contract_tests = get_all_contract_tests()
    
    reporter = CoverageReporter(MANIFEST_V1_0_0, evidence_records, contract_tests)
    report = reporter.generate_report()
    
    # LinkedIn
    linkedin = report.sources["linkedin"]
    assert linkedin.classification == "Prohibited_Excluded"
    assert linkedin.explicit_zero_request is True
    assert linkedin.enablement_state == "disabled"
    
    # Naukri
    naukri = report.sources["naukri"]
    assert naukri.classification == "Prohibited_Excluded"
    assert naukri.explicit_zero_request is True
    assert naukri.enablement_state == "disabled"


def test_coverage_report_validation_passes():
    """Coverage report should pass all validation checks."""
    evidence_records = get_all_evidence_records()
    contract_tests = get_all_contract_tests()
    
    reporter = CoverageReporter(MANIFEST_V1_0_0, evidence_records, contract_tests)
    report = reporter.generate_report()
    
    errors = reporter.validate_report(report)
    assert errors == [], f"Validation errors: {errors}"


def test_coverage_json_serializable():
    """Coverage report should be JSON serializable."""
    import json
    
    coverage_dict = generate_coverage_json(
        MANIFEST_V1_0_0,
        get_all_evidence_records(),
        get_all_contract_tests(),
    )
    
    # Should serialize without error
    json_str = json.dumps(coverage_dict, indent=2)
    assert json_str is not None
    assert len(json_str) > 0
    
    # Should have all required fields
    assert "report_version" in coverage_dict
    assert "manifest_version" in coverage_dict
    assert "total_sources" in coverage_dict
    assert "sources" in coverage_dict
    assert len(coverage_dict["sources"]) == 53


def test_coverage_report_includes_run_results():
    """Coverage report should include run results when provided."""
    evidence_records = get_all_evidence_records()
    contract_tests = get_all_contract_tests()
    
    # Simulate run results for one source
    run_results = {
        "remote-ok": {
            "status": "complete",
            "timestamp": "2024-01-15T14:00:00",
            "jobs_collected": 150,
            "pages_fetched": 2,
        }
    }
    
    reporter = CoverageReporter(MANIFEST_V1_0_0, evidence_records, contract_tests)
    report = reporter.generate_report(run_results)
    
    # Check run results attached
    remote_ok = report.sources["remote-ok"]
    assert remote_ok.last_run_status == "complete"
    assert remote_ok.last_run_timestamp == "2024-01-15T14:00:00"
    assert remote_ok.jobs_collected == 150
    assert remote_ok.pages_fetched == 2
    
    # Other sources should have no run results
    usajobs = report.sources["usajobs"]
    assert usajobs.last_run_status is None
    assert usajobs.jobs_collected is None


def test_enabled_sources_are_known():
    """Verify the specific enabled sources in coverage report."""
    evidence_records = get_all_evidence_records()
    contract_tests = get_all_contract_tests()
    
    reporter = CoverageReporter(MANIFEST_V1_0_0, evidence_records, contract_tests)
    report = reporter.generate_report()
    
    expected_enabled = {"remote-ok", "usajobs", "reliefweb"}
    actual_enabled = {
        source_id for source_id, row in report.sources.items()
        if row.classification == "Enabled_With_Verified_Method"
    }
    
    assert actual_enabled == expected_enabled
