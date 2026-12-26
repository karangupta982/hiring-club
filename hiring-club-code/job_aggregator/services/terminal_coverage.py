"""Terminal coverage validation.

Task 8.1-8.2: Terminal decision function, coverage validation.
Requirements: 6.1-6.8, 10.3, 10.4, 10.7

Design principles:
- Deterministic precedence for terminal classification
- Exact eligible-row coverage
- One status per eligible row
- Evidence-backed decisions
"""

from dataclasses import dataclass, field
from typing import Literal

from job_aggregator.domain.company_coverage import (
    CoverageStatus,
    CompanyResult,
    RowAccountingClassification,
)


# ============================================================================
# Exceptions
# ============================================================================

class MissingEvidenceError(Exception):
    """Raised when required evidence is missing for a terminal status."""
    pass


# ============================================================================
# Terminal Decision
# ============================================================================

class TerminalDecisionEngine:
    """Determines terminal classification with strict precedence.
    
    Precedence (from spec design):
    1. malformed row or override conflict → invalid_input
    2. denied policy or prohibited automation → policy_excluded
    3. observed access barrier → access_blocked
    4. recognized family without executable contract → unsupported_ats
    5. exhausted discovery or rejected candidates → unresolved
    6. failed pagination/details/reconciliation/bijection → collection_failed
    7. fully validated with zero accepted jobs → validated_empty
    8. complete with >= 1 job → covered
    """
    
    @staticmethod
    def determine_terminal_status(
        row_classification: RowAccountingClassification,
        has_override_conflict: bool,
        policy_denied: bool,
        access_barrier_observed: bool,
        ats_recognized: bool,
        has_executable_contract: bool,
        discovery_exhausted: bool,
        collection_started: bool,
        pagination_failed: bool,
        detail_failed: bool,
        reconciliation_failed: bool,
        bijection_failed: bool,
        jobs_accepted: int,
        source_validated: bool,
    ) -> tuple[CoverageStatus, str]:
        """Determine terminal status and reason.
        
        Returns:
            (status, reason_code)
        """
        # 1. Invalid input
        if row_classification == RowAccountingClassification.MALFORMED_COMPANY:
            return CoverageStatus.INVALID_INPUT, "malformed_company_row"
        
        if has_override_conflict:
            return CoverageStatus.INVALID_INPUT, "conflicting_overrides"
        
        # 2. Policy excluded
        if policy_denied:
            return CoverageStatus.POLICY_EXCLUDED, "policy_denied"
        
        # 3. Access blocked
        if access_barrier_observed:
            return CoverageStatus.ACCESS_BLOCKED, "access_barrier_observed"
        
        # 4. Unsupported ATS
        if ats_recognized and not has_executable_contract:
            return CoverageStatus.UNSUPPORTED_ATS, "no_executable_contract"
        
        # 5. Unresolved
        if not ats_recognized or (discovery_exhausted and not source_validated):
            return CoverageStatus.UNRESOLVED, "discovery_exhausted"
        
        # 6. Collection failed
        if collection_started:
            if pagination_failed:
                return CoverageStatus.COLLECTION_FAILED, "pagination_failed"
            if detail_failed:
                return CoverageStatus.COLLECTION_FAILED, "required_detail_failed"
            if reconciliation_failed:
                return CoverageStatus.COLLECTION_FAILED, "reconciliation_failed"
            if bijection_failed:
                return CoverageStatus.COLLECTION_FAILED, "bijection_validation_failed"
        
        # 7. Validated empty
        if source_validated and jobs_accepted == 0:
            return CoverageStatus.VALIDATED_EMPTY, "zero_jobs_validated"
        
        # 8. Covered
        if source_validated and jobs_accepted > 0:
            return CoverageStatus.COVERED, "collection_successful"
        
        # Fallback (shouldn't reach here)
        return CoverageStatus.UNRESOLVED, "terminal_decision_incomplete"


# ============================================================================
# Terminal Coverage Validator
# ============================================================================

@dataclass(frozen=True)
class TerminalCoverageViolation:
    """Violation of terminal coverage invariants."""
    
    violation_type: Literal[
        "missing_result",
        "extra_result",
        "multiple_statuses",
        "non_company_has_result",
        "status_total_mismatch",
    ]
    row_id: str | None = None
    details: str = ""


@dataclass(frozen=True)
class TerminalCoverageResult:
    """Result of terminal coverage validation."""
    
    is_valid: bool
    
    # Row sets
    eligible_row_ids: set[str] = field(default_factory=set)
    result_row_ids: set[str] = field(default_factory=set)
    
    # Counts
    eligible_count: int = 0
    result_count: int = 0
    status_count: int = 0
    
    # Violations
    violations: tuple[TerminalCoverageViolation, ...] = field(default_factory=tuple)
    
    # Details
    missing_results: set[str] = field(default_factory=set)
    extra_results: set[str] = field(default_factory=set)


class TerminalCoverageValidator:
    """Validates terminal coverage invariants.
    
    Ensures:
    - Every eligible row (valid_company or malformed_company) has exactly one result
    - Non-company rows have no results
    - Status counts equal result count
    """
    
    def validate(
        self,
        all_row_ids: list[str],
        row_classifications: dict[str, RowAccountingClassification],
        company_results: list[CompanyResult],
    ) -> TerminalCoverageResult:
        """Validate terminal coverage.
        
        Args:
            all_row_ids: All physical row IDs
            row_classifications: Row ID -> classification mapping
            company_results: All company results
        
        Returns:
            TerminalCoverageResult with validation status
        """
        violations = []
        
        # Determine eligible rows (valid_company or malformed_company)
        eligible_row_ids = {
            row_id for row_id in all_row_ids
            if row_classifications.get(row_id) in (
                RowAccountingClassification.VALID_COMPANY,
                RowAccountingClassification.MALFORMED_COMPANY,
            )
        }
        
        # Get result row IDs
        result_row_ids = {result.row_id for result in company_results}
        
        # Check ID equality
        missing = eligible_row_ids - result_row_ids
        extra = result_row_ids - eligible_row_ids
        
        for row_id in missing:
            violations.append(TerminalCoverageViolation(
                violation_type="missing_result",
                row_id=row_id,
                details="Eligible row has no result",
            ))
        
        for row_id in extra:
            violations.append(TerminalCoverageViolation(
                violation_type="extra_result",
                row_id=row_id,
                details="Result for non-eligible row",
            ))
        
        # Check for duplicate results (multiple statuses for same row)
        result_counts: dict[str, int] = {}
        for result in company_results:
            result_counts[result.row_id] = result_counts.get(result.row_id, 0) + 1
        
        for row_id, count in result_counts.items():
            if count > 1:
                violations.append(TerminalCoverageViolation(
                    violation_type="multiple_statuses",
                    row_id=row_id,
                    details=f"Row has {count} results",
                ))
        
        # Check non-company rows don't have results
        non_company_row_ids = {
            row_id for row_id in all_row_ids
            if row_classifications.get(row_id) == RowAccountingClassification.NON_COMPANY
        }
        
        non_company_with_results = result_row_ids & non_company_row_ids
        for row_id in non_company_with_results:
            violations.append(TerminalCoverageViolation(
                violation_type="non_company_has_result",
                row_id=row_id,
                details="Non-company row has result",
            ))
        
        # Check status counts equal result count
        status_count = len(company_results)
        if status_count != len(eligible_row_ids):
            violations.append(TerminalCoverageViolation(
                violation_type="status_total_mismatch",
                details=f"Status count {status_count} != eligible rows {len(eligible_row_ids)}",
            ))
        
        is_valid = len(violations) == 0
        
        return TerminalCoverageResult(
            is_valid=is_valid,
            eligible_row_ids=eligible_row_ids,
            result_row_ids=result_row_ids,
            eligible_count=len(eligible_row_ids),
            result_count=len(company_results),
            status_count=status_count,
            violations=tuple(violations),
            missing_results=missing,
            extra_results=extra,
        )


# ============================================================================
# Evidence Validator
# ============================================================================

@dataclass(frozen=True)
class EvidenceRequirement:
    """Evidence required for a status."""
    
    status: CoverageStatus
    required_evidence_types: tuple[str, ...]
    
    # Evidence presence checks
    requires_source_validation: bool = False
    requires_pagination_completion: bool = False
    requires_detail_completion: bool = False
    requires_reconciliation: bool = False
    requires_bijection: bool = False
    requires_jobs: bool = False


class TerminalEvidenceValidator:
    """Validates that terminal status has supporting evidence."""
    
    # Evidence requirements per status
    REQUIREMENTS = {
        CoverageStatus.COVERED: EvidenceRequirement(
            status=CoverageStatus.COVERED,
            required_evidence_types=("source_validation", "pagination", "reconciliation", "bijection"),
            requires_source_validation=True,
            requires_pagination_completion=True,
            requires_reconciliation=True,
            requires_bijection=True,
            requires_jobs=True,
        ),
        CoverageStatus.VALIDATED_EMPTY: EvidenceRequirement(
            status=CoverageStatus.VALIDATED_EMPTY,
            required_evidence_types=("source_validation", "empty_validation"),
            requires_source_validation=True,
        ),
        CoverageStatus.UNSUPPORTED_ATS: EvidenceRequirement(
            status=CoverageStatus.UNSUPPORTED_ATS,
            required_evidence_types=("ats_recognition",),
        ),
        CoverageStatus.POLICY_EXCLUDED: EvidenceRequirement(
            status=CoverageStatus.POLICY_EXCLUDED,
            required_evidence_types=("policy_decision",),
        ),
        CoverageStatus.ACCESS_BLOCKED: EvidenceRequirement(
            status=CoverageStatus.ACCESS_BLOCKED,
            required_evidence_types=("access_barrier",),
        ),
        CoverageStatus.UNRESOLVED: EvidenceRequirement(
            status=CoverageStatus.UNRESOLVED,
            required_evidence_types=("discovery_exhausted",),
        ),
        CoverageStatus.INVALID_INPUT: EvidenceRequirement(
            status=CoverageStatus.INVALID_INPUT,
            required_evidence_types=("row_classification",),
        ),
        CoverageStatus.COLLECTION_FAILED: EvidenceRequirement(
            status=CoverageStatus.COLLECTION_FAILED,
            required_evidence_types=("failure_evidence",),
        ),
    }
    
    def validate_evidence(
        self,
        result: CompanyResult,
        available_evidence: dict[str, bool],
    ) -> tuple[bool, list[str]]:
        """Validate that result has required evidence.
        
        Args:
            result: Company result
            available_evidence: Evidence availability map
        
        Returns:
            (is_valid, missing_evidence_list)
        """
        requirement = self.REQUIREMENTS.get(result.status)
        if not requirement:
            return True, []
        
        missing = []
        
        # Check required evidence types
        for evidence_type in requirement.required_evidence_types:
            if not available_evidence.get(evidence_type, False):
                missing.append(evidence_type)
        
        # Check specific requirements
        if requirement.requires_jobs and result.jobs_accepted == 0:
            missing.append("jobs_accepted")
        
        is_valid = len(missing) == 0
        return is_valid, missing
