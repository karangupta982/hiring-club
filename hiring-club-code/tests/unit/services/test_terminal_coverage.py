"""
Unit tests for Task 8: Terminal Coverage Validation.

Tests TerminalDecisionEngine, TerminalCoverageValidator, and TerminalEvidenceValidator
following spec requirements for 8-level terminal classification precedence.
"""

import pytest
from datetime import datetime, timezone

from job_aggregator.domain.company_coverage import (
    ATSFamily,
    CompanyResult,
    CoverageStatus,
    RowAccountingClassification,
)
from job_aggregator.services.terminal_coverage import (
    TerminalDecisionEngine,
    TerminalCoverageValidator,
    TerminalEvidenceValidator,
    MissingEvidenceError,
)


class TestTerminalDecisionEngine:
    """Test TerminalDecisionEngine enforces 8-level precedence."""

    def test_level_1_invalid_input_malformed(self):
        """Test Level 1: INVALID_INPUT for malformed row."""
        status, reason = TerminalDecisionEngine.determine_terminal_status(
            row_classification=RowAccountingClassification.MALFORMED_COMPANY,
            has_override_conflict=False,
            policy_denied=False,
            access_barrier_observed=False,
            ats_recognized=False,
            has_executable_contract=False,
            discovery_exhausted=False,
            collection_started=False,
            pagination_failed=False,
            detail_failed=False,
            reconciliation_failed=False,
            bijection_failed=False,
            jobs_accepted=0,
            source_validated=False,
        )
        
        assert status == CoverageStatus.INVALID_INPUT
        assert reason == "malformed_company_row"

    def test_level_1_invalid_input_override_conflict(self):
        """Test Level 1: INVALID_INPUT for override conflict."""
        status, reason = TerminalDecisionEngine.determine_terminal_status(
            row_classification=RowAccountingClassification.VALID_COMPANY,
            has_override_conflict=True,
            policy_denied=False,
            access_barrier_observed=False,
            ats_recognized=False,
            has_executable_contract=False,
            discovery_exhausted=False,
            collection_started=False,
            pagination_failed=False,
            detail_failed=False,
            reconciliation_failed=False,
            bijection_failed=False,
            jobs_accepted=0,
            source_validated=False,
        )
        
        assert status == CoverageStatus.INVALID_INPUT
        assert reason == "conflicting_overrides"

    def test_level_2_policy_excluded(self):
        """Test Level 2: POLICY_EXCLUDED."""
        status, reason = TerminalDecisionEngine.determine_terminal_status(
            row_classification=RowAccountingClassification.VALID_COMPANY,
            has_override_conflict=False,
            policy_denied=True,
            access_barrier_observed=False,
            ats_recognized=False,
            has_executable_contract=False,
            discovery_exhausted=False,
            collection_started=False,
            pagination_failed=False,
            detail_failed=False,
            reconciliation_failed=False,
            bijection_failed=False,
            jobs_accepted=0,
            source_validated=False,
        )
        
        assert status == CoverageStatus.POLICY_EXCLUDED
        assert reason == "policy_denied"

    def test_level_3_access_blocked(self):
        """Test Level 3: ACCESS_BLOCKED."""
        status, reason = TerminalDecisionEngine.determine_terminal_status(
            row_classification=RowAccountingClassification.VALID_COMPANY,
            has_override_conflict=False,
            policy_denied=False,
            access_barrier_observed=True,
            ats_recognized=False,
            has_executable_contract=False,
            discovery_exhausted=False,
            collection_started=False,
            pagination_failed=False,
            detail_failed=False,
            reconciliation_failed=False,
            bijection_failed=False,
            jobs_accepted=0,
            source_validated=False,
        )
        
        assert status == CoverageStatus.ACCESS_BLOCKED
        assert reason == "access_barrier_observed"

    def test_level_4_unsupported_ats(self):
        """Test Level 4: UNSUPPORTED_ATS."""
        status, reason = TerminalDecisionEngine.determine_terminal_status(
            row_classification=RowAccountingClassification.VALID_COMPANY,
            has_override_conflict=False,
            policy_denied=False,
            access_barrier_observed=False,
            ats_recognized=True,
            has_executable_contract=False,
            discovery_exhausted=False,
            collection_started=False,
            pagination_failed=False,
            detail_failed=False,
            reconciliation_failed=False,
            bijection_failed=False,
            jobs_accepted=0,
            source_validated=False,
        )
        
        assert status == CoverageStatus.UNSUPPORTED_ATS
        assert reason == "no_executable_contract"

    def test_level_5_unresolved_no_ats(self):
        """Test Level 5: UNRESOLVED (no ATS recognized)."""
        status, reason = TerminalDecisionEngine.determine_terminal_status(
            row_classification=RowAccountingClassification.VALID_COMPANY,
            has_override_conflict=False,
            policy_denied=False,
            access_barrier_observed=False,
            ats_recognized=False,
            has_executable_contract=False,
            discovery_exhausted=True,
            collection_started=False,
            pagination_failed=False,
            detail_failed=False,
            reconciliation_failed=False,
            bijection_failed=False,
            jobs_accepted=0,
            source_validated=False,
        )
        
        assert status == CoverageStatus.UNRESOLVED
        assert reason == "discovery_exhausted"

    def test_level_6_collection_failed_pagination(self):
        """Test Level 6: COLLECTION_FAILED (pagination)."""
        status, reason = TerminalDecisionEngine.determine_terminal_status(
            row_classification=RowAccountingClassification.VALID_COMPANY,
            has_override_conflict=False,
            policy_denied=False,
            access_barrier_observed=False,
            ats_recognized=True,
            has_executable_contract=True,
            discovery_exhausted=False,
            collection_started=True,
            pagination_failed=True,
            detail_failed=False,
            reconciliation_failed=False,
            bijection_failed=False,
            jobs_accepted=0,
            source_validated=True,
        )
        
        assert status == CoverageStatus.COLLECTION_FAILED
        assert reason == "pagination_failed"

    def test_level_6_collection_failed_detail(self):
        """Test Level 6: COLLECTION_FAILED (detail)."""
        status, reason = TerminalDecisionEngine.determine_terminal_status(
            row_classification=RowAccountingClassification.VALID_COMPANY,
            has_override_conflict=False,
            policy_denied=False,
            access_barrier_observed=False,
            ats_recognized=True,
            has_executable_contract=True,
            discovery_exhausted=False,
            collection_started=True,
            pagination_failed=False,
            detail_failed=True,
            reconciliation_failed=False,
            bijection_failed=False,
            jobs_accepted=0,
            source_validated=True,
        )
        
        assert status == CoverageStatus.COLLECTION_FAILED
        assert reason == "required_detail_failed"

    def test_level_6_collection_failed_bijection(self):
        """Test Level 6: COLLECTION_FAILED (bijection)."""
        status, reason = TerminalDecisionEngine.determine_terminal_status(
            row_classification=RowAccountingClassification.VALID_COMPANY,
            has_override_conflict=False,
            policy_denied=False,
            access_barrier_observed=False,
            ats_recognized=True,
            has_executable_contract=True,
            discovery_exhausted=False,
            collection_started=True,
            pagination_failed=False,
            detail_failed=False,
            reconciliation_failed=False,
            bijection_failed=True,
            jobs_accepted=0,
            source_validated=True,
        )
        
        assert status == CoverageStatus.COLLECTION_FAILED
        assert reason == "bijection_validation_failed"

    def test_level_7_validated_empty(self):
        """Test Level 7: VALIDATED_EMPTY."""
        status, reason = TerminalDecisionEngine.determine_terminal_status(
            row_classification=RowAccountingClassification.VALID_COMPANY,
            has_override_conflict=False,
            policy_denied=False,
            access_barrier_observed=False,
            ats_recognized=True,
            has_executable_contract=True,
            discovery_exhausted=False,
            collection_started=False,
            pagination_failed=False,
            detail_failed=False,
            reconciliation_failed=False,
            bijection_failed=False,
            jobs_accepted=0,
            source_validated=True,
        )
        
        assert status == CoverageStatus.VALIDATED_EMPTY
        assert reason == "zero_jobs_validated"

    def test_level_8_covered(self):
        """Test Level 8: COVERED."""
        status, reason = TerminalDecisionEngine.determine_terminal_status(
            row_classification=RowAccountingClassification.VALID_COMPANY,
            has_override_conflict=False,
            policy_denied=False,
            access_barrier_observed=False,
            ats_recognized=True,
            has_executable_contract=True,
            discovery_exhausted=False,
            collection_started=False,
            pagination_failed=False,
            detail_failed=False,
            reconciliation_failed=False,
            bijection_failed=False,
            jobs_accepted=5,
            source_validated=True,
        )
        
        assert status == CoverageStatus.COVERED
        assert reason == "collection_successful"


class TestTerminalCoverageValidator:
    """Test TerminalCoverageValidator ensures required coverage."""

    def _create_result(self, row_id: str, status: CoverageStatus) -> CompanyResult:
        """Helper to create a CompanyResult."""
        return CompanyResult(
            row_id=row_id,
            company_name="Test Company",
            status=status,
            reason_code="test_reason",
        )

    def test_valid_coverage(self):
        """Test valid coverage with all eligible rows having results."""
        all_row_ids = ["row:1:1", "row:2:1", "row:3:1"]
        
        row_classifications = {
            "row:1:1": RowAccountingClassification.VALID_COMPANY,
            "row:2:1": RowAccountingClassification.VALID_COMPANY,
            "row:3:1": RowAccountingClassification.NON_COMPANY,
        }
        
        results = [
            self._create_result("row:1:1", CoverageStatus.COVERED),
            self._create_result("row:2:1", CoverageStatus.VALIDATED_EMPTY),
        ]
        
        validator = TerminalCoverageValidator()
        result = validator.validate(all_row_ids, row_classifications, results)
        
        assert result.is_valid is True
        assert result.eligible_count == 2
        assert result.result_count == 2

    def test_missing_result(self):
        """Test validation fails when eligible row has no result."""
        all_row_ids = ["row:1:1", "row:2:1"]
        
        row_classifications = {
            "row:1:1": RowAccountingClassification.VALID_COMPANY,
            "row:2:1": RowAccountingClassification.VALID_COMPANY,
        }
        
        results = [
            self._create_result("row:1:1", CoverageStatus.COVERED),
            # Missing row:2:1
        ]
        
        validator = TerminalCoverageValidator()
        result = validator.validate(all_row_ids, row_classifications, results)
        
        assert result.is_valid is False
        assert "row:2:1" in result.missing_results
        assert any(v.violation_type == "missing_result" for v in result.violations)

    def test_extra_result(self):
        """Test validation fails when non-eligible row has result."""
        all_row_ids = ["row:1:1", "row:2:1"]
        
        row_classifications = {
            "row:1:1": RowAccountingClassification.VALID_COMPANY,
            "row:2:1": RowAccountingClassification.NON_COMPANY,
        }
        
        results = [
            self._create_result("row:1:1", CoverageStatus.COVERED),
            self._create_result("row:2:1", CoverageStatus.COVERED),  # Extra
        ]
        
        validator = TerminalCoverageValidator()
        result = validator.validate(all_row_ids, row_classifications, results)
        
        assert result.is_valid is False
        assert "row:2:1" in result.extra_results

    def test_multiple_statuses(self):
        """Test validation fails when row has multiple results."""
        all_row_ids = ["row:1:1"]
        
        row_classifications = {
            "row:1:1": RowAccountingClassification.VALID_COMPANY,
        }
        
        results = [
            self._create_result("row:1:1", CoverageStatus.COVERED),
            self._create_result("row:1:1", CoverageStatus.VALIDATED_EMPTY),  # Duplicate
        ]
        
        validator = TerminalCoverageValidator()
        result = validator.validate(all_row_ids, row_classifications, results)
        
        assert result.is_valid is False
        assert any(v.violation_type == "multiple_statuses" for v in result.violations)

    def test_malformed_rows_included(self):
        """Test malformed company rows are eligible."""
        all_row_ids = ["row:1:1", "row:2:1"]
        
        row_classifications = {
            "row:1:1": RowAccountingClassification.VALID_COMPANY,
            "row:2:1": RowAccountingClassification.MALFORMED_COMPANY,
        }
        
        results = [
            self._create_result("row:1:1", CoverageStatus.COVERED),
            self._create_result("row:2:1", CoverageStatus.INVALID_INPUT),
        ]
        
        validator = TerminalCoverageValidator()
        result = validator.validate(all_row_ids, row_classifications, results)
        
        assert result.is_valid is True
        assert result.eligible_count == 2


class TestTerminalEvidenceValidator:
    """Test TerminalEvidenceValidator ensures evidence requirements."""

    def _create_result(self, status: CoverageStatus, jobs_accepted: int = 0) -> CompanyResult:
        """Helper to create a CompanyResult."""
        return CompanyResult(
            row_id="row:1:1",
            company_name="Test Company",
            status=status,
            reason_code="test_reason",
            jobs_accepted=jobs_accepted,
        )

    def test_covered_requires_evidence(self):
        """Test COVERED status requires all evidence."""
        result = self._create_result(CoverageStatus.COVERED, jobs_accepted=5)
        
        # Missing evidence
        available_evidence = {
            "source_validation": True,
            "pagination": False,  # Missing
            "reconciliation": True,
            "bijection": True,
        }
        
        validator = TerminalEvidenceValidator()
        is_valid, missing = validator.validate_evidence(result, available_evidence)
        
        assert is_valid is False
        assert "pagination" in missing

    def test_covered_requires_jobs(self):
        """Test COVERED status requires jobs_accepted > 0."""
        result = self._create_result(CoverageStatus.COVERED, jobs_accepted=0)  # Invalid
        
        available_evidence = {
            "source_validation": True,
            "pagination": True,
            "reconciliation": True,
            "bijection": True,
        }
        
        validator = TerminalEvidenceValidator()
        is_valid, missing = validator.validate_evidence(result, available_evidence)
        
        assert is_valid is False
        assert "jobs_accepted" in missing

    def test_validated_empty_requires_validation(self):
        """Test VALIDATED_EMPTY requires source validation."""
        result = self._create_result(CoverageStatus.VALIDATED_EMPTY)
        
        available_evidence = {
            "source_validation": False,  # Missing
            "empty_validation": True,
        }
        
        validator = TerminalEvidenceValidator()
        is_valid, missing = validator.validate_evidence(result, available_evidence)
        
        assert is_valid is False
        assert "source_validation" in missing

    def test_unsupported_ats_requires_recognition(self):
        """Test UNSUPPORTED_ATS requires ATS recognition."""
        result = self._create_result(CoverageStatus.UNSUPPORTED_ATS)
        
        available_evidence = {
            "ats_recognition": True,
        }
        
        validator = TerminalEvidenceValidator()
        is_valid, missing = validator.validate_evidence(result, available_evidence)
        
        assert is_valid is True
        assert len(missing) == 0

    def test_all_evidence_present(self):
        """Test validation passes when all evidence present."""
        result = self._create_result(CoverageStatus.COVERED, jobs_accepted=10)
        
        available_evidence = {
            "source_validation": True,
            "pagination": True,
            "reconciliation": True,
            "bijection": True,
        }
        
        validator = TerminalEvidenceValidator()
        is_valid, missing = validator.validate_evidence(result, available_evidence)
        
        assert is_valid is True
        assert len(missing) == 0
