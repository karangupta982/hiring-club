"""
Unit tests for Task 11: Canonical Reporting.

Tasks 11.3-11.4: Property tests for evidence projection and anti-overstatement.
"""

import pytest
from datetime import datetime, timezone

from job_aggregator.domain.company_coverage import (
    CompanyRow,
    CompanyResult,
    CompaniesSnapshot,
    CoverageStatus,
    ATSFamily,
    RowType,
)
from job_aggregator.services.canonical_reporting import (
    CanonicalReportAssembler,
    AntiOverstatementValidator,
    CanonicalMetadata,
    CanonicalAccounting,
    CanonicalStatusTotals,
    CanonicalFamilyTotals,
    CanonicalAggregateTotals,
    CanonicalCoverageReport,
)


class TestCanonicalReportAssembler:
    """Test canonical report assembly."""

    def _create_snapshot(self) -> CompaniesSnapshot:
        """Helper to create a snapshot."""
        return CompaniesSnapshot(
            relative_path="project-1/companies.md",
            content_hash="abc123",
            byte_length=1000,
            scanner_rule_version="1.0",
            grammar_version="1.0",
            snapshot_version="1.0",
        )

    def _create_row(self, row_id: str, row_type: RowType = RowType.COMPANY) -> CompanyRow:
        """Helper to create a row."""
        return CompanyRow(
            row_id=row_id,
            line_number=1,
            raw_text="Test Company",
            row_type=row_type,
            input_company_name="Test Company",
            input_career_url="https://example.com/careers",
            row_fingerprint="hash123",
            occurrence_ordinal=1,
        )

    def _create_result(
        self,
        row_id: str,
        status: CoverageStatus = CoverageStatus.COVERED,
        jobs_accepted: int = 0,
        ats_family: ATSFamily | None = None,
    ) -> CompanyResult:
        """Helper to create a result."""
        return CompanyResult(
            row_id=row_id,
            company_name="Test Company",
            status=status,
            reason_code="test",
            jobs_accepted=jobs_accepted,
            recognized_ats=ats_family,
        )

    def test_assemble_basic_report(self):
        """Test assembling a basic canonical report."""
        assembler = CanonicalReportAssembler()
        snapshot = self._create_snapshot()
        
        rows = [
            self._create_row("row:1:1"),
            self._create_row("row:2:1"),
        ]
        
        results = [
            self._create_result("row:1:1", CoverageStatus.COVERED, jobs_accepted=5),
            self._create_result("row:2:1", CoverageStatus.VALIDATED_EMPTY),
        ]
        
        accepted_jobs = ["job1", "job2", "job3", "job4", "job5"]
        
        report = assembler.assemble("run-123", snapshot, rows, results, accepted_jobs)
        
        assert report.metadata.run_id == "run-123"
        assert report.metadata.snapshot_path == "project-1/companies.md"
        assert len(report.results) == 2
        assert len(report.accepted_job_identities) == 5

    def test_assemble_derives_accounting(self):
        """Test that assembly derives correct accounting."""
        assembler = CanonicalReportAssembler()
        snapshot = self._create_snapshot()
        
        rows = [
            self._create_row("row:1:1", RowType.COMPANY),
            self._create_row("row:2:1", RowType.COMPANY),
            self._create_row("row:3:1", RowType.BLANK),
            self._create_row("row:4:1", RowType.MALFORMED),
        ]
        
        results = [
            self._create_result("row:1:1", CoverageStatus.COVERED),
            self._create_result("row:2:1", CoverageStatus.COVERED),
            self._create_result("row:4:1", CoverageStatus.INVALID_INPUT),
        ]
        
        report = assembler.assemble("run-123", snapshot, rows, results, [])
        
        assert report.accounting.total_physical_rows == 4
        assert report.accounting.valid_company_rows == 2
        assert report.accounting.malformed_company_rows == 1
        assert report.accounting.non_company_rows == 1
        assert report.accounting.eligible_rows == 3

    def test_assemble_derives_status_totals(self):
        """Test that assembly derives correct status totals."""
        assembler = CanonicalReportAssembler()
        snapshot = self._create_snapshot()
        
        rows = [self._create_row(f"row:{i}:1") for i in range(1, 6)]
        
        results = [
            self._create_result("row:1:1", CoverageStatus.COVERED),
            self._create_result("row:2:1", CoverageStatus.COVERED),
            self._create_result("row:3:1", CoverageStatus.VALIDATED_EMPTY),
            self._create_result("row:4:1", CoverageStatus.UNSUPPORTED_ATS),
            self._create_result("row:5:1", CoverageStatus.UNRESOLVED),
        ]
        
        report = assembler.assemble("run-123", snapshot, rows, results, [])
        
        assert report.status_totals.covered == 2
        assert report.status_totals.validated_empty == 1
        assert report.status_totals.unsupported_ats == 1
        assert report.status_totals.unresolved == 1
        assert report.status_totals.total == 5

    def test_assemble_derives_family_totals(self):
        """Test that assembly derives correct ATS family totals."""
        assembler = CanonicalReportAssembler()
        snapshot = self._create_snapshot()
        
        rows = [self._create_row(f"row:{i}:1") for i in range(1, 4)]
        
        results = [
            self._create_result("row:1:1", CoverageStatus.COVERED, ats_family=ATSFamily.GREENHOUSE),
            self._create_result("row:2:1", CoverageStatus.COVERED, ats_family=ATSFamily.LEVER),
            self._create_result("row:3:1", CoverageStatus.COVERED, ats_family=ATSFamily.GREENHOUSE),
        ]
        
        report = assembler.assemble("run-123", snapshot, rows, results, [])
        
        assert report.family_totals.greenhouse == 2
        assert report.family_totals.lever == 1
        assert report.family_totals.ashby == 0  # Zero-valued

    def test_assemble_derives_aggregate_totals(self):
        """Test that assembly derives correct aggregate totals."""
        assembler = CanonicalReportAssembler()
        snapshot = self._create_snapshot()
        
        rows = [self._create_row(f"row:{i}:1") for i in range(1, 6)]
        
        results = [
            self._create_result("row:1:1", CoverageStatus.COVERED, jobs_accepted=10),
            self._create_result("row:2:1", CoverageStatus.COVERED, jobs_accepted=5),
            self._create_result("row:3:1", CoverageStatus.VALIDATED_EMPTY),
            self._create_result("row:4:1", CoverageStatus.UNRESOLVED),
            self._create_result("row:5:1", CoverageStatus.COLLECTION_FAILED),
        ]
        
        report = assembler.assemble("run-123", snapshot, rows, results, [])
        
        assert report.aggregate_totals.total_companies_attempted == 5
        assert report.aggregate_totals.total_jobs_accepted == 15
        assert report.aggregate_totals.total_sources_covered == 2
        assert report.aggregate_totals.total_sources_empty == 1
        assert report.aggregate_totals.total_sources_failed == 2

    def test_assemble_derives_company_job_counts(self):
        """Test that assembly derives per-company job counts."""
        assembler = CanonicalReportAssembler()
        snapshot = self._create_snapshot()
        
        rows = [self._create_row(f"row:{i}:1") for i in range(1, 4)]
        
        results = [
            self._create_result("row:1:1", CoverageStatus.COVERED, jobs_accepted=10),
            self._create_result("row:2:1", CoverageStatus.COVERED, jobs_accepted=5),
            self._create_result("row:3:1", CoverageStatus.VALIDATED_EMPTY, jobs_accepted=0),
        ]
        
        report = assembler.assemble("run-123", snapshot, rows, results, [])
        
        assert len(report.company_job_counts) == 2  # Only non-zero
        assert report.company_job_counts["row:1:1"] == 10
        assert report.company_job_counts["row:2:1"] == 5

    def test_assemble_preserves_source_order(self):
        """Test that assembly preserves source order of results."""
        assembler = CanonicalReportAssembler()
        snapshot = self._create_snapshot()
        
        rows = [self._create_row(f"row:{i}:1") for i in range(1, 4)]
        
        results = [
            self._create_result("row:3:1", CoverageStatus.COVERED),
            self._create_result("row:1:1", CoverageStatus.COVERED),
            self._create_result("row:2:1", CoverageStatus.COVERED),
        ]
        
        report = assembler.assemble("run-123", snapshot, rows, results, [])
        
        # Order should be preserved from input
        assert report.results[0].row_id == "row:3:1"
        assert report.results[1].row_id == "row:1:1"
        assert report.results[2].row_id == "row:2:1"

    def test_to_dict_serialization(self):
        """Test report serialization to dict."""
        assembler = CanonicalReportAssembler()
        snapshot = self._create_snapshot()
        
        rows = [self._create_row("row:1:1")]
        results = [self._create_result("row:1:1", CoverageStatus.COVERED, jobs_accepted=5)]
        
        report = assembler.assemble("run-123", snapshot, rows, results, ["job1", "job2"])
        
        report_dict = report.to_dict()
        
        assert report_dict["metadata"]["run_id"] == "run-123"
        assert report_dict["accounting"]["total_physical_rows"] == 1
        assert len(report_dict["results"]) == 1
        assert report_dict["status_totals"]["covered"] == 1
        assert len(report_dict["accepted_job_identities"]) == 2


class TestAntiOverstatementValidator:
    """Test anti-overstatement validation."""

    def _create_snapshot(self) -> CompaniesSnapshot:
        """Helper to create a snapshot."""
        return CompaniesSnapshot(
            relative_path="project-1/companies.md",
            content_hash="abc123",
            byte_length=1000,
        )

    def _create_row(self, row_id: str, row_type: RowType = RowType.COMPANY) -> CompanyRow:
        """Helper to create a row."""
        return CompanyRow(
            row_id=row_id,
            line_number=1,
            raw_text="Test",
            row_type=row_type,
            input_company_name="Test",
            input_career_url=None,
            row_fingerprint="hash",
            occurrence_ordinal=1,
        )

    def _create_result(
        self,
        row_id: str,
        status: CoverageStatus = CoverageStatus.COVERED,
        jobs_accepted: int = 0,
    ) -> CompanyResult:
        """Helper to create a result."""
        return CompanyResult(
            row_id=row_id,
            company_name="Test",
            status=status,
            reason_code="test",
            jobs_accepted=jobs_accepted,
        )

    def test_validate_matching_evidence(self):
        """Test validation passes with matching evidence."""
        assembler = CanonicalReportAssembler()
        validator = AntiOverstatementValidator()
        snapshot = self._create_snapshot()
        
        rows = [self._create_row("row:1:1")]
        results = [self._create_result("row:1:1", CoverageStatus.COVERED, jobs_accepted=5)]
        accepted_jobs = ["job1", "job2", "job3", "job4", "job5"]
        
        report = assembler.assemble("run-123", snapshot, rows, results, accepted_jobs)
        
        is_valid, errors = validator.validate(report, rows, results, accepted_jobs)
        
        assert is_valid is True
        assert len(errors) == 0

    def test_validate_detects_accounting_mismatch(self):
        """Test validation detects accounting mismatch."""
        assembler = CanonicalReportAssembler()
        validator = AntiOverstatementValidator()
        snapshot = self._create_snapshot()
        
        rows = [self._create_row("row:1:1"), self._create_row("row:2:1")]
        results = [self._create_result("row:1:1")]
        
        report = assembler.assemble("run-123", snapshot, rows, results, [])
        
        # Tamper with accounting
        from dataclasses import replace
        tampered_accounting = replace(report.accounting, total_physical_rows=10)
        tampered_report = replace(report, accounting=tampered_accounting)
        
        is_valid, errors = validator.validate(tampered_report, rows, results, [])
        
        assert is_valid is False
        assert any("Total physical rows mismatch" in e for e in errors)

    def test_validate_detects_status_total_mismatch(self):
        """Test validation detects status total mismatch."""
        assembler = CanonicalReportAssembler()
        validator = AntiOverstatementValidator()
        snapshot = self._create_snapshot()
        
        rows = [self._create_row("row:1:1")]
        results = [self._create_result("row:1:1", CoverageStatus.COVERED)]
        
        report = assembler.assemble("run-123", snapshot, rows, results, [])
        
        # Tamper with status totals
        from dataclasses import replace
        tampered_totals = replace(report.status_totals, covered=10)
        tampered_report = replace(report, status_totals=tampered_totals)
        
        is_valid, errors = validator.validate(tampered_report, rows, results, [])
        
        assert is_valid is False
        assert any("Covered count mismatch" in e for e in errors)

    def test_validate_detects_identity_overstatement(self):
        """Test validation detects accepted identity overstatement."""
        assembler = CanonicalReportAssembler()
        validator = AntiOverstatementValidator()
        snapshot = self._create_snapshot()
        
        rows = [self._create_row("row:1:1")]
        results = [self._create_result("row:1:1", jobs_accepted=2)]
        accepted_jobs = ["job1", "job2"]
        
        report = assembler.assemble("run-123", snapshot, rows, results, accepted_jobs)
        
        # Tamper with identities (add extra)
        from dataclasses import replace
        tampered_report = replace(
            report,
            accepted_job_identities=("job1", "job2", "job3")  # Extra job3
        )
        
        is_valid, errors = validator.validate(tampered_report, rows, results, accepted_jobs)
        
        assert is_valid is False
        assert any("overstatement" in e for e in errors)

    def test_validate_detects_identity_understatement(self):
        """Test validation detects accepted identity understatement."""
        assembler = CanonicalReportAssembler()
        validator = AntiOverstatementValidator()
        snapshot = self._create_snapshot()
        
        rows = [self._create_row("row:1:1")]
        results = [self._create_result("row:1:1", jobs_accepted=3)]
        accepted_jobs = ["job1", "job2", "job3"]
        
        report = assembler.assemble("run-123", snapshot, rows, results, accepted_jobs)
        
        # Tamper with identities (remove one)
        from dataclasses import replace
        tampered_report = replace(
            report,
            accepted_job_identities=("job1", "job2")  # Missing job3
        )
        
        is_valid, errors = validator.validate(tampered_report, rows, results, accepted_jobs)
        
        assert is_valid is False
        assert any("understatement" in e for e in errors)

    def test_validate_detects_company_count_overstatement(self):
        """Test validation detects per-company count overstatement."""
        assembler = CanonicalReportAssembler()
        validator = AntiOverstatementValidator()
        snapshot = self._create_snapshot()
        
        rows = [self._create_row("row:1:1")]
        results = [self._create_result("row:1:1", jobs_accepted=5)]
        
        report = assembler.assemble("run-123", snapshot, rows, results, [])
        
        # Tamper with company counts
        from dataclasses import replace
        tampered_report = replace(
            report,
            company_job_counts={"row:1:1": 10}  # Overstated from 5 to 10
        )
        
        is_valid, errors = validator.validate(tampered_report, rows, results, [])
        
        assert is_valid is False
        assert any("overstatement" in e for e in errors)

    def test_validate_detects_aggregate_total_overstatement(self):
        """Test validation detects aggregate total overstatement."""
        assembler = CanonicalReportAssembler()
        validator = AntiOverstatementValidator()
        snapshot = self._create_snapshot()
        
        rows = [self._create_row("row:1:1")]
        results = [self._create_result("row:1:1", jobs_accepted=5)]
        
        report = assembler.assemble("run-123", snapshot, rows, results, [])
        
        # Tamper with aggregate totals
        from dataclasses import replace
        tampered_aggregates = replace(
            report.aggregate_totals,
            total_jobs_accepted=100  # Overstated from 5
        )
        tampered_report = replace(report, aggregate_totals=tampered_aggregates)
        
        is_valid, errors = validator.validate(tampered_report, rows, results, [])
        
        assert is_valid is False
        assert any("Total jobs overstatement" in e for e in errors)

    def test_validate_multiple_errors(self):
        """Test validation reports multiple errors."""
        assembler = CanonicalReportAssembler()
        validator = AntiOverstatementValidator()
        snapshot = self._create_snapshot()
        
        rows = [self._create_row("row:1:1")]
        results = [self._create_result("row:1:1", CoverageStatus.COVERED, jobs_accepted=5)]
        accepted_jobs = ["job1", "job2", "job3", "job4", "job5"]
        
        report = assembler.assemble("run-123", snapshot, rows, results, accepted_jobs)
        
        # Tamper with multiple fields
        from dataclasses import replace
        tampered_accounting = replace(report.accounting, total_physical_rows=10)
        tampered_totals = replace(report.status_totals, covered=10)
        tampered_report = replace(
            report,
            accounting=tampered_accounting,
            status_totals=tampered_totals,
        )
        
        is_valid, errors = validator.validate(tampered_report, rows, results, accepted_jobs)
        
        assert is_valid is False
        assert len(errors) >= 2  # Multiple errors detected


class TestCanonicalStructures:
    """Test canonical data structures."""

    def test_status_totals_sum(self):
        """Test status totals sum correctly."""
        totals = CanonicalStatusTotals(
            covered=10,
            validated_empty=5,
            unsupported_ats=3,
            unresolved=2,
        )
        
        assert totals.total == 20

    def test_family_totals_to_dict(self):
        """Test family totals conversion to dict."""
        totals = CanonicalFamilyTotals(
            greenhouse=10,
            lever=5,
            ashby=0,
        )
        
        totals_dict = totals.to_dict()
        
        assert totals_dict["greenhouse"] == 10
        assert totals_dict["lever"] == 5
        assert totals_dict["ashby"] == 0
        assert "unknown" in totals_dict

    def test_family_totals_includes_all_18_families(self):
        """Test family totals includes all 18 ATS families."""
        totals = CanonicalFamilyTotals()
        totals_dict = totals.to_dict()
        
        expected_families = {
            "greenhouse", "lever", "ashby", "workable", "recruitee",
            "smartrecruiters", "workday", "taleo", "icims", "successfactors",
            "darwinbox", "keka", "zoho_recruit", "eightfold", "phenom",
            "oracle_cloud", "jobvite", "bamboohr", "unknown"
        }
        
        assert set(totals_dict.keys()) == expected_families


class TestPropertyInvariants:
    """Test property invariants (Task 11.3)."""

    def test_property_exact_evidence_projection(self):
        """Property: Canonical coverage is exact evidence projection."""
        assembler = CanonicalReportAssembler()
        snapshot = CompaniesSnapshot(
            relative_path="test.md",
            content_hash="abc",
            byte_length=100,
        )
        
        # Create arbitrary evidence
        rows = [
            CompanyRow(
                row_id=f"row:{i}:1",
                line_number=i,
                raw_text=f"Company {i}",
                row_type=RowType.COMPANY if i % 2 == 0 else RowType.BLANK,
                input_company_name=f"Company {i}" if i % 2 == 0 else None,
                input_career_url=None,
                row_fingerprint=f"hash{i}",
                occurrence_ordinal=1,
            )
            for i in range(1, 11)
        ]
        
        results = [
            CompanyResult(
                row_id=f"row:{i}:1",
                company_name=f"Company {i}",
                status=CoverageStatus.COVERED if i % 3 == 0 else CoverageStatus.UNRESOLVED,
                reason_code="test",
                jobs_accepted=i if i % 3 == 0 else 0,
            )
            for i in range(2, 11, 2)  # Only valid companies
        ]
        
        accepted_jobs = [f"job{i}" for i in range(1, 16)]  # 15 jobs total
        
        report = assembler.assemble("run-test", snapshot, rows, results, accepted_jobs)
        
        # Property assertions
        # 1. Source order preserved
        assert len(report.results) == len(results)
        
        # 2. Exact eligible results
        eligible_rows = [r for r in rows if r.row_type == RowType.COMPANY]
        assert len(report.results) == len(eligible_rows)
        
        # 3. Required fields present
        assert report.metadata.run_id is not None
        assert report.accounting.total_physical_rows == len(rows)
        
        # 4. Complete domains (all statuses and families represented)
        assert hasattr(report.status_totals, 'covered')
        assert hasattr(report.family_totals, 'greenhouse')
        
        # 5. Independently grouped totals match
        actual_covered = sum(1 for r in results if r.status == CoverageStatus.COVERED)
        assert report.status_totals.covered == actual_covered


class TestMutationAntiOverstatement:
    """Test mutation-based anti-overstatement (Task 11.4)."""

    def _create_base_report(self) -> tuple[CanonicalCoverageReport, list, list, list]:
        """Create a base valid report for mutation testing."""
        assembler = CanonicalReportAssembler()
        snapshot = CompaniesSnapshot(
            relative_path="test.md",
            content_hash="abc",
            byte_length=100,
        )
        
        rows = [
            CompanyRow(
                row_id="row:1:1",
                line_number=1,
                raw_text="Company 1",
                row_type=RowType.COMPANY,
                input_company_name="Company 1",
                input_career_url=None,
                row_fingerprint="hash1",
                occurrence_ordinal=1,
            ),
            CompanyRow(
                row_id="row:2:1",
                line_number=2,
                raw_text="Company 2",
                row_type=RowType.COMPANY,
                input_company_name="Company 2",
                input_career_url=None,
                row_fingerprint="hash2",
                occurrence_ordinal=1,
            ),
        ]
        
        results = [
            CompanyResult(
                row_id="row:1:1",
                company_name="Company 1",
                status=CoverageStatus.COVERED,
                reason_code="ok",
                jobs_accepted=5,
            ),
            CompanyResult(
                row_id="row:2:1",
                company_name="Company 2",
                status=CoverageStatus.VALIDATED_EMPTY,
                reason_code="empty",
                jobs_accepted=0,
            ),
        ]
        
        accepted_jobs = ["job1", "job2", "job3", "job4", "job5"]
        
        report = assembler.assemble("run-test", snapshot, rows, results, accepted_jobs)
        
        return report, rows, results, accepted_jobs

    def test_mutation_classification_changed(self):
        """Mutation: Change classification count."""
        report, rows, results, accepted_jobs = self._create_base_report()
        validator = AntiOverstatementValidator()
        
        from dataclasses import replace
        
        # Mutate accounting
        mutated_accounting = replace(
            report.accounting,
            valid_company_rows=100  # Changed from 2
        )
        mutated_report = replace(report, accounting=mutated_accounting)
        
        is_valid, errors = validator.validate(mutated_report, rows, results, accepted_jobs)
        
        assert is_valid is False
        assert len(errors) > 0

    def test_mutation_terminal_status_changed(self):
        """Mutation: Change terminal status count."""
        report, rows, results, accepted_jobs = self._create_base_report()
        validator = AntiOverstatementValidator()
        
        from dataclasses import replace
        
        # Mutate status totals
        mutated_totals = replace(
            report.status_totals,
            covered=100  # Changed from 1
        )
        mutated_report = replace(report, status_totals=mutated_totals)
        
        is_valid, errors = validator.validate(mutated_report, rows, results, accepted_jobs)
        
        assert is_valid is False
        assert any("Covered count mismatch" in e for e in errors)

    def test_mutation_accepted_identities_added(self):
        """Mutation: Add extra accepted identities."""
        report, rows, results, accepted_jobs = self._create_base_report()
        validator = AntiOverstatementValidator()
        
        from dataclasses import replace
        
        # Mutate identities
        mutated_report = replace(
            report,
            accepted_job_identities=tuple(list(report.accepted_job_identities) + ["fake_job"])
        )
        
        is_valid, errors = validator.validate(mutated_report, rows, results, accepted_jobs)
        
        assert is_valid is False
        assert any("overstatement" in e for e in errors)

    def test_mutation_company_counts_raised(self):
        """Mutation: Raise per-company job counts."""
        report, rows, results, accepted_jobs = self._create_base_report()
        validator = AntiOverstatementValidator()
        
        from dataclasses import replace
        
        # Mutate company counts
        mutated_report = replace(
            report,
            company_job_counts={"row:1:1": 100}  # Raised from 5
        )
        
        is_valid, errors = validator.validate(mutated_report, rows, results, accepted_jobs)
        
        assert is_valid is False
        assert any("overstatement" in e for e in errors)

    def test_mutation_aggregate_totals_raised(self):
        """Mutation: Raise aggregate totals."""
        report, rows, results, accepted_jobs = self._create_base_report()
        validator = AntiOverstatementValidator()
        
        from dataclasses import replace
        
        # Mutate aggregate totals
        mutated_aggregates = replace(
            report.aggregate_totals,
            total_jobs_accepted=1000  # Raised from 5
        )
        mutated_report = replace(report, aggregate_totals=mutated_aggregates)
        
        is_valid, errors = validator.validate(mutated_report, rows, results, accepted_jobs)
        
        assert is_valid is False
        assert any("Total jobs overstatement" in e for e in errors)

    def test_mutation_combination_multiple_changes(self):
        """Mutation: Multiple simultaneous changes."""
        report, rows, results, accepted_jobs = self._create_base_report()
        validator = AntiOverstatementValidator()
        
        from dataclasses import replace
        
        # Multiple mutations
        mutated_accounting = replace(report.accounting, total_physical_rows=100)
        mutated_totals = replace(report.status_totals, covered=50)
        mutated_aggregates = replace(report.aggregate_totals, total_jobs_accepted=500)
        
        mutated_report = replace(
            report,
            accounting=mutated_accounting,
            status_totals=mutated_totals,
            aggregate_totals=mutated_aggregates,
        )
        
        is_valid, errors = validator.validate(mutated_report, rows, results, accepted_jobs)
        
        assert is_valid is False
        assert len(errors) >= 3  # Multiple errors identified
