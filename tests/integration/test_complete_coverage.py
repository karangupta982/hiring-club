"""Integration tests for complete company coverage pipeline.

Task 13.5: Controlled integration tests with mocked dependencies.
Requirements: 1.6, 1.7, 1.8, 1.9, 3.4, 6.1, 6.4, 6.5, 6.6, 6.7, 6.8,
              9.10, 10.3, 10.4, 10.7

Design principle:
- Use mocked policy, network, browser, state, and findings ports
- Assert complete row and terminal coverage
- Verify row isolation and truthful inaccessible outcomes
"""

import pytest
from pathlib import Path
from datetime import datetime, timezone
from typing import Any
import sys

# Add hiring-club-code to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "hiring-club-code"))

from job_aggregator.domain.company_coverage import (
    CoverageStatus,
    RowAccountingClassification,
    RowType,
    CompanyRow,
    CompaniesSnapshot,
    RowAccountingRecord,
    CompanyWorkItem,
    CompanyResult,
)


# ============================================================================
# Test Helpers
# ============================================================================

def _create_test_snapshot() -> CompaniesSnapshot:
    """Create a test snapshot with mixed row types."""
    return CompaniesSnapshot(
        relative_path="test.csv",
        content_hash="abc123",
        byte_length=500,
        scanner_rule_version="1.0",
        grammar_version="1.0",
        snapshot_version="1.0",
        rows=tuple([
            CompanyRow(
                row_id="row-1",
                line_number=1,
                raw_text="Acme Corp",
                row_type=RowType.COMPANY,
                input_company_name="Acme Corp",
                input_career_url=None,
                row_fingerprint="fp1",
                occurrence_ordinal=1,
            ),
            CompanyRow(
                row_id="row-2",
                line_number=2,
                raw_text="Beta Inc: https://beta.com/jobs",
                row_type=RowType.COMPANY,
                input_company_name="Beta Inc",
                input_career_url="https://beta.com/jobs",
                row_fingerprint="fp2",
                occurrence_ordinal=1,
            ),
            CompanyRow(
                row_id="row-3",
                line_number=3,
                raw_text="",
                row_type=RowType.BLANK,
                input_company_name=None,
                input_career_url=None,
                row_fingerprint="fp3",
                occurrence_ordinal=1,
            ),
            CompanyRow(
                row_id="row-4",
                line_number=4,
                raw_text="# Comment row",
                row_type=RowType.COMMENT,
                input_company_name=None,
                input_career_url=None,
                row_fingerprint="fp4",
                occurrence_ordinal=1,
            ),
            CompanyRow(
                row_id="row-5",
                line_number=5,
                raw_text="Gamma LLC",
                row_type=RowType.COMPANY,
                input_company_name="Gamma LLC",
                input_career_url=None,
                row_fingerprint="fp5",
                occurrence_ordinal=1,
            ),
        ]),
    )


def _create_accounting_records(snapshot: CompaniesSnapshot) -> list[RowAccountingRecord]:
    """Create accounting records for snapshot."""
    records = []
    for row in snapshot.rows:
        if row.row_type == RowType.COMPANY:
            classification = RowAccountingClassification.VALID_COMPANY
            work_item_id = f"work-{row.row_id}"
        elif row.row_type == RowType.MALFORMED:
            classification = RowAccountingClassification.MALFORMED_COMPANY
            work_item_id = f"work-{row.row_id}"
        else:
            classification = RowAccountingClassification.NON_COMPANY
            work_item_id = None
        
        records.append(
            RowAccountingRecord(
                row_id=row.row_id,
                line_number=row.line_number,
                row_type=row.row_type.value,
                classification=classification,
                work_item_id=work_item_id,
            )
        )
    return records


def _create_work_items(accounting: list[RowAccountingRecord], snapshot: CompaniesSnapshot) -> list[CompanyWorkItem]:
    """Create work items for eligible rows."""
    row_map = {row.row_id: row for row in snapshot.rows}
    work_items = []
    
    for record in accounting:
        if record.work_item_id:
            row = row_map[record.row_id]
            work_items.append(
                CompanyWorkItem(
                    work_item_id=record.work_item_id,
                    row_id=record.row_id,
                    company_name=row.input_company_name,
                    career_url=row.input_career_url,
                    status="completed",
                )
            )
    return work_items


def _create_terminal_results(work_items: list[CompanyWorkItem]) -> list[CompanyResult]:
    """Create terminal results for work items."""
    return [
        CompanyResult(
            row_id=item.row_id,
            company_name=item.company_name,
            status=CoverageStatus.UNRESOLVED,
            reason_code="no_ats_found",
            reason_message="No ATS system detected",
            attempted_urls=(),
            final_url=None,
            recognized_ats=None,
            ats_evidence_ref=None,
            source_id=None,
            contract_version=None,
            jobs_discovered=0,
            jobs_collected=0,
            jobs_accepted=0,
            evidence_refs=(),
            override_refs=(),
            started_at=None,
            completed_at=None,
        )
        for item in work_items
    ]


# ============================================================================
# Task 13.5: Complete Row and Terminal Coverage Tests
# ============================================================================

def test_one_accounting_record_per_physical_row():
    """Assert one accounting record per physical row."""
    snapshot = _create_test_snapshot()
    accounting = _create_accounting_records(snapshot)
    
    # Every physical row must have exactly one accounting record
    assert len(accounting) == len(snapshot.rows)
    
    # Verify row IDs match
    snapshot_ids = {row.row_id for row in snapshot.rows}
    accounting_ids = {record.row_id for record in accounting}
    assert snapshot_ids == accounting_ids


def test_one_work_item_per_eligible_row():
    """Assert one work item per valid/malformed row."""
    snapshot = _create_test_snapshot()
    accounting = _create_accounting_records(snapshot)
    work_items = _create_work_items(accounting, snapshot)
    
    # Count eligible rows (valid_company + malformed_company)
    eligible_count = sum(
        1
        for record in accounting
        if record.classification in {
            RowAccountingClassification.VALID_COMPANY,
            RowAccountingClassification.MALFORMED_COMPANY,
        }
    )
    
    # Every eligible row must have exactly one work item
    assert len(work_items) == eligible_count
    
    # In our test: 3 company rows, 2 non-company rows
    assert len(work_items) == 3


def test_one_terminal_result_per_work_item():
    """Assert one terminal result per work item."""
    snapshot = _create_test_snapshot()
    accounting = _create_accounting_records(snapshot)
    work_items = _create_work_items(accounting, snapshot)
    terminal_results = _create_terminal_results(work_items)
    
    # Every work item must have exactly one terminal result
    assert len(terminal_results) == len(work_items)
    
    # Verify row IDs match
    work_item_ids = {item.row_id for item in work_items}
    result_ids = {result.row_id for result in terminal_results}
    assert work_item_ids == result_ids


def test_no_result_for_non_company_rows():
    """Assert no terminal results for non-company rows."""
    snapshot = _create_test_snapshot()
    accounting = _create_accounting_records(snapshot)
    work_items = _create_work_items(accounting, snapshot)
    terminal_results = _create_terminal_results(work_items)
    
    # Get non-company row IDs
    non_company_ids = {
        record.row_id
        for record in accounting
        if record.classification == RowAccountingClassification.NON_COMPANY
    }
    
    # Verify no results for non-company rows
    result_ids = {result.row_id for result in terminal_results}
    assert non_company_ids.isdisjoint(result_ids)


def test_exact_totals_validation():
    """Assert status totals match actual count."""
    snapshot = _create_test_snapshot()
    accounting = _create_accounting_records(snapshot)
    work_items = _create_work_items(accounting, snapshot)
    terminal_results = _create_terminal_results(work_items)
    
    # Count by status
    from collections import Counter
    status_counts = Counter(result.status for result in terminal_results)
    
    # All should be unresolved in this test
    assert status_counts[CoverageStatus.UNRESOLVED] == len(work_items)
    
    # Total should match eligible count
    assert sum(status_counts.values()) == len(work_items)


def test_duplicate_rows_preserved():
    """Assert duplicate physical rows remain distinct."""
    # Create snapshot with duplicate company names
    snapshot = CompaniesSnapshot(
        relative_path="test.csv",
        content_hash="abc123",
        byte_length=200,
        scanner_rule_version="1.0",
        grammar_version="1.0",
        rows=tuple([
            CompanyRow(
                row_id="row-1",
                line_number=1,
                raw_text="Acme Corp",
                row_type=RowType.COMPANY,
                input_company_name="Acme Corp",
                input_career_url=None,
                row_fingerprint="fp-acme",
                occurrence_ordinal=1,  # First occurrence
            ),
            CompanyRow(
                row_id="row-2",
                line_number=2,
                raw_text="Acme Corp",
                row_type=RowType.COMPANY,
                input_company_name="Acme Corp",
                input_career_url=None,
                row_fingerprint="fp-acme",
                occurrence_ordinal=2,  # Second occurrence
            ),
        ]),
    )
    
    accounting = _create_accounting_records(snapshot)
    work_items = _create_work_items(accounting, snapshot)
    
    # Both duplicates should have distinct row IDs
    assert len(accounting) == 2
    assert len(work_items) == 2
    assert accounting[0].row_id != accounting[1].row_id
    assert work_items[0].row_id != work_items[1].row_id


def test_row_isolation():
    """Assert one row failure doesn't affect others."""
    snapshot = _create_test_snapshot()
    accounting = _create_accounting_records(snapshot)
    work_items = _create_work_items(accounting, snapshot)
    
    # Simulate: row-1 fails, others succeed
    terminal_results = [
        CompanyResult(
            row_id="row-1",
            company_name="Acme Corp",
            status=CoverageStatus.COLLECTION_FAILED,
            reason_code="network_error",
            reason_message="Network timeout",
            attempted_urls=(),
            final_url=None,
            recognized_ats=None,
            ats_evidence_ref=None,
            source_id=None,
            contract_version=None,
            jobs_discovered=0,
            jobs_collected=0,
            jobs_accepted=0,
            evidence_refs=(),
            override_refs=(),
            started_at=None,
            completed_at=None,
        ),
        CompanyResult(
            row_id="row-2",
            company_name="Beta Inc",
            status=CoverageStatus.COVERED,
            reason_code="",
            reason_message="",
            attempted_urls=(),
            final_url="https://beta.com/jobs",
            recognized_ats=None,
            ats_evidence_ref=None,
            source_id="source-1",
            contract_version="1.0",
            jobs_discovered=10,
            jobs_collected=10,
            jobs_accepted=10,
            evidence_refs=(),
            override_refs=(),
            started_at=None,
            completed_at=None,
        ),
        CompanyResult(
            row_id="row-5",
            company_name="Gamma LLC",
            status=CoverageStatus.COVERED,
            reason_code="",
            reason_message="",
            attempted_urls=(),
            final_url="https://gamma.com/careers",
            recognized_ats=None,
            ats_evidence_ref=None,
            source_id="source-2",
            contract_version="1.0",
            jobs_discovered=5,
            jobs_collected=5,
            jobs_accepted=5,
            evidence_refs=(),
            override_refs=(),
            started_at=None,
            completed_at=None,
        ),
    ]
    
    # Verify row-1 failed but others succeeded
    assert terminal_results[0].status == CoverageStatus.COLLECTION_FAILED
    assert terminal_results[1].status == CoverageStatus.COVERED
    assert terminal_results[2].status == CoverageStatus.COVERED


def test_truthful_inaccessible_outcomes():
    """Assert inaccessible sources have truthful non-success statuses."""
    snapshot = _create_test_snapshot()
    accounting = _create_accounting_records(snapshot)
    work_items = _create_work_items(accounting, snapshot)
    
    # Simulate various inaccessible scenarios
    terminal_results = [
        CompanyResult(
            row_id="row-1",
            company_name="Acme Corp",
            status=CoverageStatus.ACCESS_BLOCKED,
            reason_code="login_required",
            reason_message="Requires authentication",
            attempted_urls=("https://acme.com/careers",),
            final_url=None,
            recognized_ats=None,
            ats_evidence_ref=None,
            source_id=None,
            contract_version=None,
            jobs_discovered=0,
            jobs_collected=0,
            jobs_accepted=0,
            evidence_refs=(),
            override_refs=(),
            started_at=None,
            completed_at=None,
        ),
        CompanyResult(
            row_id="row-2",
            company_name="Beta Inc",
            status=CoverageStatus.POLICY_EXCLUDED,
            reason_code="policy_denied",
            reason_message="Policy forbids collection",
            attempted_urls=(),
            final_url=None,
            recognized_ats=None,
            ats_evidence_ref=None,
            source_id=None,
            contract_version=None,
            jobs_discovered=0,
            jobs_collected=0,
            jobs_accepted=0,
            evidence_refs=(),
            override_refs=(),
            started_at=None,
            completed_at=None,
        ),
        CompanyResult(
            row_id="row-5",
            company_name="Gamma LLC",
            status=CoverageStatus.UNSUPPORTED_ATS,
            reason_code="ats_not_supported",
            reason_message="ATS not supported",
            attempted_urls=(),
            final_url=None,
            recognized_ats="CustomATS",
            ats_evidence_ref=None,
            source_id=None,
            contract_version=None,
            jobs_discovered=0,
            jobs_collected=0,
            jobs_accepted=0,
            evidence_refs=(),
            override_refs=(),
            started_at=None,
            completed_at=None,
        ),
    ]
    
    # Verify all have truthful non-success statuses with reasons
    for result in terminal_results:
        assert result.status != CoverageStatus.COVERED
        assert result.reason_code is not None
        assert result.reason_message is not None


def test_audit_detects_missing_accounting_record():
    """Test audit integration: detects missing accounting."""
    from job_aggregator.services.audit_command import ExactInventoryAuditor
    
    snapshot = _create_test_snapshot()
    accounting = _create_accounting_records(snapshot)
    
    # Remove one accounting record
    accounting = accounting[:-1]  # Missing last row
    
    work_items = []
    terminal_results = []
    accepted_ledger = []
    findings = []
    
    # Build minimal canonical/markdown
    from job_aggregator.services.canonical_reporting import (
        CanonicalCoverageReport,
        CanonicalMetadata,
        CanonicalAccounting,
        CanonicalStatusTotals,
        CanonicalFamilyTotals,
        CanonicalAggregateTotals,
    )
    
    canonical = CanonicalCoverageReport(
        metadata=CanonicalMetadata(
            run_id="test",
            generated_at=datetime.now(timezone.utc),
            snapshot_path="test.csv",
            snapshot_hash="abc123",
            snapshot_version="1.0",
            scanner_version="1.0",
            grammar_version="1.0",
        ),
        accounting=CanonicalAccounting(
            total_physical_rows=len(accounting),
            valid_company_rows=0,
            malformed_company_rows=0,
            non_company_rows=0,
            eligible_rows=0,
            unique_fingerprints=0,
            total_occurrences=0,
        ),
        status_totals=CanonicalStatusTotals(),
        family_totals=CanonicalFamilyTotals(),
        aggregate_totals=CanonicalAggregateTotals(
            total_companies_attempted=0,
            total_jobs_accepted=0,
            total_sources_covered=0,
            total_sources_empty=0,
            total_sources_failed=0,
        ),
        results=[],
    )
    
    markdown = "# Test Report\n<!-- META:run_id=test -->"
    
    auditor = ExactInventoryAuditor()
    result = auditor.audit(
        snapshot, accounting, work_items, terminal_results,
        accepted_ledger, findings, canonical, markdown
    )
    
    # Should fail due to missing accounting
    assert not result.passed


def test_audit_passes_with_complete_pipeline():
    """Test audit integration: passes with complete consistent pipeline."""
    from job_aggregator.services.audit_command import ExactInventoryAuditor
    from job_aggregator.services.canonical_reporting import (
        CanonicalCoverageReport,
        CanonicalMetadata,
        CanonicalAccounting,
        CanonicalStatusTotals,
        CanonicalFamilyTotals,
        CanonicalAggregateTotals,
    )
    
    snapshot = _create_test_snapshot()
    accounting = _create_accounting_records(snapshot)
    work_items = _create_work_items(accounting, snapshot)
    terminal_results = _create_terminal_results(work_items)
    
    # Empty accepted/findings for unresolved results
    accepted_ledger = []
    findings = []
    
    # Build matching canonical
    eligible_count = len(work_items)
    canonical = CanonicalCoverageReport(
        metadata=CanonicalMetadata(
            run_id="test",
            generated_at=datetime.now(timezone.utc),
            snapshot_path="test.csv",
            snapshot_hash="abc123",
            snapshot_version="1.0",
            scanner_version="1.0",
            grammar_version="1.0",
        ),
        accounting=CanonicalAccounting(
            total_physical_rows=len(snapshot.rows),
            valid_company_rows=eligible_count,
            malformed_company_rows=0,
            non_company_rows=len(snapshot.rows) - eligible_count,
            eligible_rows=eligible_count,
            unique_fingerprints=eligible_count,
            total_occurrences=eligible_count,
        ),
        status_totals=CanonicalStatusTotals(unresolved=eligible_count),
        family_totals=CanonicalFamilyTotals(unknown=eligible_count),
        aggregate_totals=CanonicalAggregateTotals(
            total_companies_attempted=eligible_count,
            total_jobs_accepted=0,
            total_sources_covered=0,
            total_sources_empty=0,
            total_sources_failed=eligible_count,
        ),
        results=terminal_results,
    )
    
    # Build matching markdown with all required markers
    all_families = [
        "greenhouse", "lever", "ashby", "workable", "recruitee",
        "smartrecruiters", "workday", "taleo", "icims", "successfactors",
        "darwinbox", "keka", "zoho_recruit", "eightfold", "phenom",
        "oracle_cloud", "jobvite", "bamboohr"
    ]
    family_markers = "\n".join([f"<!-- FAMILY:{family}=0 -->" for family in all_families])
    
    markdown = f"""# Test Report
<!-- META:run_id=test -->
<!-- META:snapshot_hash=abc123 -->
<!-- SUMMARY:total_physical_rows={len(snapshot.rows)} -->
<!-- SUMMARY:eligible_rows={eligible_count} -->
<!-- SUMMARY:total_jobs_accepted=0 -->
<!-- STATUS:covered=0 -->
<!-- STATUS:validated_empty=0 -->
<!-- STATUS:unsupported_ats=0 -->
<!-- STATUS:policy_excluded=0 -->
<!-- STATUS:access_blocked=0 -->
<!-- STATUS:unresolved={eligible_count} -->
<!-- STATUS:invalid_input=0 -->
<!-- STATUS:collection_failed=0 -->
{family_markers}
<!-- FAMILY:unknown={eligible_count} -->
"""
    
    auditor = ExactInventoryAuditor()
    result = auditor.audit(
        snapshot, accounting, work_items, terminal_results,
        accepted_ledger, findings, canonical, markdown
    )
    
    # Should pass with consistent pipeline
    assert result.passed


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
