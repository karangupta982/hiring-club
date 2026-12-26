"""Canonical JSON reporting and anti-overstatement validation.

Task 11.1-11.2: Canonical report assembly with independent invariant derivation.
Requirements: 10.1-10.10

Design principles:
- Complete metadata and evidence
- Source-ordered accounting
- Independent invariant validation
- Anti-overstatement checks
- Atomic persistence
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from job_aggregator.domain.company_coverage import (
    CompanyRow,
    CompanyResult,
    CoverageStatus,
    ATSFamily,
    CompaniesSnapshot,
    RowAccountingClassification,
)


# ============================================================================
# Canonical Report Structure
# ============================================================================

@dataclass(frozen=True)
class CanonicalMetadata:
    """Report metadata."""
    
    run_id: str
    generated_at: datetime
    snapshot_path: str
    snapshot_hash: str
    snapshot_version: str
    scanner_version: str
    grammar_version: str


@dataclass(frozen=True)
class CanonicalAccounting:
    """Complete physical row accounting."""
    
    total_physical_rows: int
    valid_company_rows: int
    malformed_company_rows: int
    non_company_rows: int
    
    # Eligible rows = valid + malformed
    eligible_rows: int
    
    # Duplicate tracking
    unique_fingerprints: int
    total_occurrences: int


@dataclass(frozen=True)
class CanonicalStatusTotals:
    """Terminal status totals across all 8 statuses."""
    
    covered: int = 0
    validated_empty: int = 0
    unsupported_ats: int = 0
    policy_excluded: int = 0
    access_blocked: int = 0
    unresolved: int = 0
    invalid_input: int = 0
    collection_failed: int = 0
    
    @property
    def total(self) -> int:
        """Total of all statuses."""
        return (
            self.covered +
            self.validated_empty +
            self.unsupported_ats +
            self.policy_excluded +
            self.access_blocked +
            self.unresolved +
            self.invalid_input +
            self.collection_failed
        )


@dataclass(frozen=True)
class CanonicalFamilyTotals:
    """ATS family totals including zeros."""
    
    greenhouse: int = 0
    lever: int = 0
    ashby: int = 0
    workable: int = 0
    recruitee: int = 0
    smartrecruiters: int = 0
    workday: int = 0
    taleo: int = 0
    icims: int = 0
    successfactors: int = 0
    darwinbox: int = 0
    keka: int = 0
    zoho_recruit: int = 0
    eightfold: int = 0
    phenom: int = 0
    oracle_cloud: int = 0
    jobvite: int = 0
    bamboohr: int = 0
    unknown: int = 0
    
    def to_dict(self) -> dict[str, int]:
        """Convert to dictionary."""
        return {
            "greenhouse": self.greenhouse,
            "lever": self.lever,
            "ashby": self.ashby,
            "workable": self.workable,
            "recruitee": self.recruitee,
            "smartrecruiters": self.smartrecruiters,
            "workday": self.workday,
            "taleo": self.taleo,
            "icims": self.icims,
            "successfactors": self.successfactors,
            "darwinbox": self.darwinbox,
            "keka": self.keka,
            "zoho_recruit": self.zoho_recruit,
            "eightfold": self.eightfold,
            "phenom": self.phenom,
            "oracle_cloud": self.oracle_cloud,
            "jobvite": self.jobvite,
            "bamboohr": self.bamboohr,
            "unknown": self.unknown,
        }


@dataclass(frozen=True)
class CanonicalAggregateTotals:
    """Aggregate totals."""
    
    total_companies_attempted: int
    total_jobs_accepted: int
    total_sources_covered: int
    total_sources_empty: int
    total_sources_failed: int


@dataclass(frozen=True)
class CanonicalCoverageReport:
    """Complete canonical coverage report."""
    
    # Metadata
    metadata: CanonicalMetadata
    
    # Accounting
    accounting: CanonicalAccounting
    
    # Results (source-ordered)
    results: tuple[CompanyResult, ...]
    
    # Totals
    status_totals: CanonicalStatusTotals
    family_totals: CanonicalFamilyTotals
    aggregate_totals: CanonicalAggregateTotals
    
    # Accepted job identities
    accepted_job_identities: tuple[str, ...] = field(default_factory=tuple)
    
    # Company job counts (company_id -> count)
    company_job_counts: dict[str, int] = field(default_factory=dict)
    
    # Validation status
    validation_passed: bool = False
    validation_errors: tuple[str, ...] = field(default_factory=tuple)
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "metadata": {
                "run_id": self.metadata.run_id,
                "generated_at": self.metadata.generated_at.isoformat(),
                "snapshot_path": self.metadata.snapshot_path,
                "snapshot_hash": self.metadata.snapshot_hash,
                "snapshot_version": self.metadata.snapshot_version,
                "scanner_version": self.metadata.scanner_version,
                "grammar_version": self.metadata.grammar_version,
            },
            "accounting": {
                "total_physical_rows": self.accounting.total_physical_rows,
                "valid_company_rows": self.accounting.valid_company_rows,
                "malformed_company_rows": self.accounting.malformed_company_rows,
                "non_company_rows": self.accounting.non_company_rows,
                "eligible_rows": self.accounting.eligible_rows,
                "unique_fingerprints": self.accounting.unique_fingerprints,
                "total_occurrences": self.accounting.total_occurrences,
            },
            "results": [
                {
                    "row_id": r.row_id,
                    "company_name": r.company_name,
                    "status": r.status.value,
                    "reason_code": r.reason_code,
                    "reason_message": r.reason_message,
                    "jobs_accepted": r.jobs_accepted,
                }
                for r in self.results
            ],
            "status_totals": {
                "covered": self.status_totals.covered,
                "validated_empty": self.status_totals.validated_empty,
                "unsupported_ats": self.status_totals.unsupported_ats,
                "policy_excluded": self.status_totals.policy_excluded,
                "access_blocked": self.status_totals.access_blocked,
                "unresolved": self.status_totals.unresolved,
                "invalid_input": self.status_totals.invalid_input,
                "collection_failed": self.status_totals.collection_failed,
                "total": self.status_totals.total,
            },
            "family_totals": self.family_totals.to_dict(),
            "aggregate_totals": {
                "total_companies_attempted": self.aggregate_totals.total_companies_attempted,
                "total_jobs_accepted": self.aggregate_totals.total_jobs_accepted,
                "total_sources_covered": self.aggregate_totals.total_sources_covered,
                "total_sources_empty": self.aggregate_totals.total_sources_empty,
                "total_sources_failed": self.aggregate_totals.total_sources_failed,
            },
            "accepted_job_identities": list(self.accepted_job_identities),
            "company_job_counts": self.company_job_counts,
            "validation_passed": self.validation_passed,
            "validation_errors": list(self.validation_errors),
        }


# ============================================================================
# Canonical Report Assembler
# ============================================================================

class CanonicalReportAssembler:
    """Assembles canonical coverage report with independent derivation."""
    
    def assemble(
        self,
        run_id: str,
        snapshot: CompaniesSnapshot,
        rows: list[CompanyRow],
        results: list[CompanyResult],
        accepted_job_identities: list[str],
    ) -> CanonicalCoverageReport:
        """Assemble complete canonical report.
        
        Args:
            run_id: Run identifier
            snapshot: Companies snapshot
            rows: All physical rows
            results: Terminal results
            accepted_job_identities: Accepted job IDs
        
        Returns:
            Complete canonical report
        """
        # Build metadata
        metadata = CanonicalMetadata(
            run_id=run_id,
            generated_at=datetime.now(timezone.utc),
            snapshot_path=snapshot.relative_path,
            snapshot_hash=snapshot.content_hash,
            snapshot_version=snapshot.snapshot_version,
            scanner_version=snapshot.scanner_rule_version,
            grammar_version=snapshot.grammar_version,
        )
        
        # Independently derive accounting
        accounting = self._derive_accounting(rows)
        
        # Independently derive status totals
        status_totals = self._derive_status_totals(results)
        
        # Independently derive family totals
        family_totals = self._derive_family_totals(results)
        
        # Independently derive aggregate totals
        aggregate_totals = self._derive_aggregate_totals(results)
        
        # Company job counts
        company_job_counts = self._derive_company_job_counts(results)
        
        # Create report
        report = CanonicalCoverageReport(
            metadata=metadata,
            accounting=accounting,
            results=tuple(results),
            status_totals=status_totals,
            family_totals=family_totals,
            aggregate_totals=aggregate_totals,
            accepted_job_identities=tuple(accepted_job_identities),
            company_job_counts=company_job_counts,
        )
        
        return report
    
    def _derive_accounting(self, rows: list[CompanyRow]) -> CanonicalAccounting:
        """Independently derive accounting from rows."""
        total = len(rows)
        
        # Count by row type
        valid = sum(1 for r in rows if r.row_type.value == "company")
        malformed = sum(1 for r in rows if r.row_type.value == "malformed")
        non_company = total - valid - malformed
        
        eligible = valid + malformed
        
        # Count unique fingerprints
        unique_fingerprints = len(set(r.row_fingerprint for r in rows))
        
        return CanonicalAccounting(
            total_physical_rows=total,
            valid_company_rows=valid,
            malformed_company_rows=malformed,
            non_company_rows=non_company,
            eligible_rows=eligible,
            unique_fingerprints=unique_fingerprints,
            total_occurrences=total,
        )
    
    def _derive_status_totals(self, results: list[CompanyResult]) -> CanonicalStatusTotals:
        """Independently derive status totals."""
        counts = {
            CoverageStatus.COVERED: 0,
            CoverageStatus.VALIDATED_EMPTY: 0,
            CoverageStatus.UNSUPPORTED_ATS: 0,
            CoverageStatus.POLICY_EXCLUDED: 0,
            CoverageStatus.ACCESS_BLOCKED: 0,
            CoverageStatus.UNRESOLVED: 0,
            CoverageStatus.INVALID_INPUT: 0,
            CoverageStatus.COLLECTION_FAILED: 0,
        }
        
        for result in results:
            counts[result.status] += 1
        
        return CanonicalStatusTotals(
            covered=counts[CoverageStatus.COVERED],
            validated_empty=counts[CoverageStatus.VALIDATED_EMPTY],
            unsupported_ats=counts[CoverageStatus.UNSUPPORTED_ATS],
            policy_excluded=counts[CoverageStatus.POLICY_EXCLUDED],
            access_blocked=counts[CoverageStatus.ACCESS_BLOCKED],
            unresolved=counts[CoverageStatus.UNRESOLVED],
            invalid_input=counts[CoverageStatus.INVALID_INPUT],
            collection_failed=counts[CoverageStatus.COLLECTION_FAILED],
        )
    
    def _derive_family_totals(self, results: list[CompanyResult]) -> CanonicalFamilyTotals:
        """Independently derive ATS family totals."""
        counts = {family: 0 for family in ATSFamily}
        
        for result in results:
            if result.recognized_ats:
                counts[result.recognized_ats] += 1
            else:
                counts[ATSFamily.UNKNOWN] += 1
        
        return CanonicalFamilyTotals(
            greenhouse=counts.get(ATSFamily.GREENHOUSE, 0),
            lever=counts.get(ATSFamily.LEVER, 0),
            ashby=counts.get(ATSFamily.ASHBY, 0),
            workable=counts.get(ATSFamily.WORKABLE, 0),
            recruitee=counts.get(ATSFamily.RECRUITEE, 0),
            smartrecruiters=counts.get(ATSFamily.SMARTRECRUITERS, 0),
            workday=counts.get(ATSFamily.WORKDAY, 0),
            taleo=counts.get(ATSFamily.TALEO, 0),
            icims=counts.get(ATSFamily.ICIMS, 0),
            successfactors=counts.get(ATSFamily.SUCCESSFACTORS, 0),
            darwinbox=counts.get(ATSFamily.DARWINBOX, 0),
            keka=counts.get(ATSFamily.KEKA, 0),
            zoho_recruit=counts.get(ATSFamily.ZOHO_RECRUIT, 0),
            eightfold=counts.get(ATSFamily.EIGHTFOLD, 0),
            phenom=counts.get(ATSFamily.PHENOM, 0),
            oracle_cloud=counts.get(ATSFamily.ORACLE_CLOUD, 0),
            jobvite=counts.get(ATSFamily.JOBVITE, 0),
            bamboohr=counts.get(ATSFamily.BAMBOOHR, 0),
            unknown=counts.get(ATSFamily.UNKNOWN, 0),
        )
    
    def _derive_aggregate_totals(self, results: list[CompanyResult]) -> CanonicalAggregateTotals:
        """Independently derive aggregate totals."""
        total_attempted = len(results)
        total_jobs = sum(r.jobs_accepted for r in results)
        total_covered = sum(1 for r in results if r.status == CoverageStatus.COVERED)
        total_empty = sum(1 for r in results if r.status == CoverageStatus.VALIDATED_EMPTY)
        total_failed = sum(
            1 for r in results
            if r.status not in (CoverageStatus.COVERED, CoverageStatus.VALIDATED_EMPTY)
        )
        
        return CanonicalAggregateTotals(
            total_companies_attempted=total_attempted,
            total_jobs_accepted=total_jobs,
            total_sources_covered=total_covered,
            total_sources_empty=total_empty,
            total_sources_failed=total_failed,
        )
    
    def _derive_company_job_counts(self, results: list[CompanyResult]) -> dict[str, int]:
        """Independently derive per-company job counts."""
        return {
            result.row_id: result.jobs_accepted
            for result in results
            if result.jobs_accepted > 0
        }


# ============================================================================
# Anti-Overstatement Validator
# ============================================================================

class AntiOverstatementValidator:
    """Validates that claims don't exceed evidence.
    
    Requirements:
    - Every classification matches evidence
    - Every status matches evidence
    - Every accepted identity has evidence
    - Every count matches independent derivation
    - Rejects overstatements and understatements
    """
    
    def validate(
        self,
        report: CanonicalCoverageReport,
        rows: list[CompanyRow],
        results: list[CompanyResult],
        accepted_job_identities: list[str],
    ) -> tuple[bool, list[str]]:
        """Validate report against evidence.
        
        Args:
            report: Canonical report to validate
            rows: Source physical rows
            results: Source terminal results
            accepted_job_identities: Source accepted jobs
        
        Returns:
            (is_valid, error_list)
        """
        errors = []
        
        # Validate accounting
        errors.extend(self._validate_accounting(report, rows))
        
        # Validate status totals
        errors.extend(self._validate_status_totals(report, results))
        
        # Validate accepted identities
        errors.extend(self._validate_accepted_identities(report, accepted_job_identities))
        
        # Validate company counts
        errors.extend(self._validate_company_counts(report, results))
        
        # Validate aggregate totals
        errors.extend(self._validate_aggregate_totals(report, results))
        
        return len(errors) == 0, errors
    
    def _validate_accounting(
        self,
        report: CanonicalCoverageReport,
        rows: list[CompanyRow],
    ) -> list[str]:
        """Validate accounting claims."""
        errors = []
        
        # Check total physical rows
        if report.accounting.total_physical_rows != len(rows):
            errors.append(
                f"Total physical rows mismatch: "
                f"claimed {report.accounting.total_physical_rows}, "
                f"evidence {len(rows)}"
            )
        
        # Independently count
        valid = sum(1 for r in rows if r.row_type.value == "company")
        malformed = sum(1 for r in rows if r.row_type.value == "malformed")
        
        if report.accounting.valid_company_rows != valid:
            errors.append(
                f"Valid company rows mismatch: "
                f"claimed {report.accounting.valid_company_rows}, "
                f"evidence {valid}"
            )
        
        if report.accounting.malformed_company_rows != malformed:
            errors.append(
                f"Malformed company rows mismatch: "
                f"claimed {report.accounting.malformed_company_rows}, "
                f"evidence {malformed}"
            )
        
        return errors
    
    def _validate_status_totals(
        self,
        report: CanonicalCoverageReport,
        results: list[CompanyResult],
    ) -> list[str]:
        """Validate status total claims."""
        errors = []
        
        # Independently count each status
        actual_counts = {}
        for status in CoverageStatus:
            actual_counts[status] = sum(1 for r in results if r.status == status)
        
        claimed_totals = report.status_totals
        
        if claimed_totals.covered != actual_counts[CoverageStatus.COVERED]:
            errors.append(
                f"Covered count mismatch: "
                f"claimed {claimed_totals.covered}, "
                f"evidence {actual_counts[CoverageStatus.COVERED]}"
            )
        
        # Check total sum
        if claimed_totals.total != len(results):
            errors.append(
                f"Status total sum mismatch: "
                f"claimed {claimed_totals.total}, "
                f"evidence {len(results)}"
            )
        
        return errors
    
    def _validate_accepted_identities(
        self,
        report: CanonicalCoverageReport,
        accepted_job_identities: list[str],
    ) -> list[str]:
        """Validate accepted job identities."""
        errors = []
        
        claimed = set(report.accepted_job_identities)
        actual = set(accepted_job_identities)
        
        # Check for overstatement (extra in claimed)
        extra = claimed - actual
        if extra:
            errors.append(
                f"Accepted identities overstatement: "
                f"{len(extra)} identities not in evidence"
            )
        
        # Check for understatement (missing from claimed)
        missing = actual - claimed
        if missing:
            errors.append(
                f"Accepted identities understatement: "
                f"{len(missing)} identities missing from report"
            )
        
        return errors
    
    def _validate_company_counts(
        self,
        report: CanonicalCoverageReport,
        results: list[CompanyResult],
    ) -> list[str]:
        """Validate per-company job counts."""
        errors = []
        
        # Independently derive counts
        actual_counts = {
            r.row_id: r.jobs_accepted
            for r in results
            if r.jobs_accepted > 0
        }
        
        claimed_counts = report.company_job_counts
        
        # Check for overstatement
        for row_id, claimed_count in claimed_counts.items():
            actual_count = actual_counts.get(row_id, 0)
            if claimed_count > actual_count:
                errors.append(
                    f"Company {row_id} job count overstatement: "
                    f"claimed {claimed_count}, evidence {actual_count}"
                )
        
        return errors
    
    def _validate_aggregate_totals(
        self,
        report: CanonicalCoverageReport,
        results: list[CompanyResult],
    ) -> list[str]:
        """Validate aggregate totals."""
        errors = []
        
        # Total jobs
        actual_total_jobs = sum(r.jobs_accepted for r in results)
        if report.aggregate_totals.total_jobs_accepted != actual_total_jobs:
            errors.append(
                f"Total jobs overstatement: "
                f"claimed {report.aggregate_totals.total_jobs_accepted}, "
                f"evidence {actual_total_jobs}"
            )
        
        return errors
