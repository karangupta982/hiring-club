"""Coverage report generation for job board connectors.

Generates machine-readable coverage.json containing exactly 53 rows with
status for all sources including enabled, disabled, delegated, partner-only,
prohibited, and evidence-pending sources.
"""

from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Literal

from job_aggregator.domain.manifest import CoverageManifest, SourceCoverageEntry
from job_aggregator.domain.source_classification import CandidateClassification
from job_aggregator.domain.evidence import AccessEvidenceRecord, SourceContractTestRecord


@dataclass(frozen=True)
class SourceCoverageRow:
    """Single row in the coverage report for one source."""
    
    # Identity
    source_id: str
    display_name: str
    
    # Classification
    classification: str
    owned_category: str | None
    owner_specification: str | None
    
    # State
    enablement_state: str
    evidence_status: str
    has_current_evidence: bool
    has_passing_contract_test: bool
    
    # Access
    intended_access_method: str | None
    collection_mode: str
    
    # Latest run result (if executed)
    last_run_status: str | None = None
    last_run_timestamp: str | None = None
    jobs_collected: int | None = None
    pages_fetched: int | None = None
    
    # Limits and capabilities
    max_requests_per_day: int | None = None
    supports_pagination: bool = False
    supports_incremental: bool = False
    supports_detail_collection: bool = False
    
    # Reporting
    explicit_zero_request: bool = False
    classification_rationale: str = ""
    
    # References
    evidence_record_id: str | None = None
    connector_profile_id: str | None = None
    contract_test_record_id: str | None = None


@dataclass(frozen=True)
class CoverageReport:
    """Complete coverage report for all 53 sources."""
    
    report_version: str
    generated_at: str
    manifest_version: str
    
    # Summary counts
    total_sources: int
    enabled_count: int
    evidence_pending_count: int
    partner_only_count: int
    delegated_count: int
    prohibited_count: int
    
    # Source rows (exactly 53)
    sources: dict[str, SourceCoverageRow]
    
    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        data = asdict(self)
        # Convert sources to dict of dicts
        data["sources"] = {
            source_id: asdict(row)
            for source_id, row in self.sources.items()
        }
        return data


class CoverageReporter:
    """Service for generating coverage reports."""
    
    def __init__(
        self,
        manifest: CoverageManifest,
        evidence_records: dict[str, AccessEvidenceRecord],
        contract_tests: dict[str, SourceContractTestRecord],
    ):
        self.manifest = manifest
        self.evidence_records = evidence_records
        self.contract_tests = contract_tests
    
    def generate_report(
        self,
        run_results: dict[str, dict] | None = None,
    ) -> CoverageReport:
        """Generate complete coverage report for all 53 sources.
        
        Args:
            run_results: Optional dictionary of source_id -> run result data
        
        Returns:
            CoverageReport with exactly 53 source rows
        """
        run_results = run_results or {}
        
        # Build source rows
        source_rows = {}
        for entry in self.manifest.entries:
            row = self._build_source_row(entry, run_results.get(entry.source_id))
            source_rows[entry.source_id] = row
        
        # Validate exactly 53 rows
        if len(source_rows) != 53:
            raise ValueError(f"Coverage report must have exactly 53 rows, got {len(source_rows)}")
        
        # Count by classification
        classifications = [row.classification for row in source_rows.values()]
        enabled_count = classifications.count(CandidateClassification.ENABLED_WITH_VERIFIED_METHOD.value)
        evidence_pending_count = classifications.count(CandidateClassification.EVIDENCE_PENDING_DISABLED.value)
        partner_only_count = classifications.count(CandidateClassification.PARTNER_ONLY.value)
        delegated_count = classifications.count(CandidateClassification.DELEGATED.value)
        prohibited_count = classifications.count(CandidateClassification.PROHIBITED_EXCLUDED.value)
        
        return CoverageReport(
            report_version="1.0",
            generated_at=datetime.now().isoformat(),
            manifest_version=self.manifest.manifest_version,
            total_sources=len(source_rows),
            enabled_count=enabled_count,
            evidence_pending_count=evidence_pending_count,
            partner_only_count=partner_only_count,
            delegated_count=delegated_count,
            prohibited_count=prohibited_count,
            sources=source_rows,
        )
    
    def _build_source_row(
        self,
        entry: SourceCoverageEntry,
        run_result: dict | None,
    ) -> SourceCoverageRow:
        """Build coverage row for a single source entry."""
        # Check evidence currency
        evidence = self.evidence_records.get(entry.source_id)
        has_current_evidence = False
        if evidence:
            has_current_evidence = evidence.is_current()
        
        # Check contract test
        contract_key = f"{entry.source_id}:{entry.connector_profile_id}" if entry.connector_profile_id else None
        has_passing_test = False
        if contract_key and contract_key in self.contract_tests:
            contract_test = self.contract_tests[contract_key]
            has_passing_test = contract_test.passed
        
        # Extract run results
        last_run_status = None
        last_run_timestamp = None
        jobs_collected = None
        pages_fetched = None
        
        if run_result:
            last_run_status = run_result.get("status")
            last_run_timestamp = run_result.get("timestamp")
            jobs_collected = run_result.get("jobs_collected")
            pages_fetched = run_result.get("pages_fetched")
        
        # Extract limits
        max_requests_per_day = entry.operating_limits.max_requests_per_day
        
        # Extract capabilities
        supports_pagination = False
        supports_incremental = False
        supports_detail_collection = False
        
        if entry.capabilities:
            supports_pagination = entry.capabilities.supports_pagination
            supports_incremental = entry.capabilities.supports_incremental
            supports_detail_collection = entry.capabilities.supports_detail_collection
        
        return SourceCoverageRow(
            source_id=entry.source_id,
            display_name=entry.display_name,
            classification=entry.classification.value,
            owned_category=entry.owned_category.value if entry.owned_category else None,
            owner_specification=entry.owner_specification,
            enablement_state=entry.enablement_state,
            evidence_status=entry.evidence_state.evidence_status,
            has_current_evidence=has_current_evidence,
            has_passing_contract_test=has_passing_test,
            intended_access_method=entry.intended_access_method,
            collection_mode=entry.collection_mode,
            last_run_status=last_run_status,
            last_run_timestamp=last_run_timestamp,
            jobs_collected=jobs_collected,
            pages_fetched=pages_fetched,
            max_requests_per_day=max_requests_per_day,
            supports_pagination=supports_pagination,
            supports_incremental=supports_incremental,
            supports_detail_collection=supports_detail_collection,
            explicit_zero_request=entry.explicit_zero_request,
            classification_rationale=entry.classification_rationale,
            evidence_record_id=entry.evidence_record_id,
            connector_profile_id=entry.connector_profile_id,
            contract_test_record_id=entry.contract_test_record_id,
        )
    
    def validate_report(self, report: CoverageReport) -> list[str]:
        """Validate coverage report invariants.
        
        Args:
            report: Coverage report to validate
        
        Returns:
            List of validation errors (empty if valid)
        """
        errors = []
        
        # Must have exactly 53 sources
        if report.total_sources != 53:
            errors.append(f"Report must have exactly 53 sources, got {report.total_sources}")
        
        if len(report.sources) != 53:
            errors.append(f"Report must have exactly 53 source rows, got {len(report.sources)}")
        
        # Counts must sum to total
        count_sum = (
            report.enabled_count + 
            report.evidence_pending_count + 
            report.partner_only_count + 
            report.delegated_count + 
            report.prohibited_count
        )
        if count_sum != report.total_sources:
            errors.append(
                f"Classification counts ({count_sum}) != total sources ({report.total_sources})"
            )
        
        # Validate hard exclusions present
        if "linkedin" not in report.sources:
            errors.append("LinkedIn must be in coverage report")
        else:
            linkedin = report.sources["linkedin"]
            if not linkedin.explicit_zero_request:
                errors.append("LinkedIn must have explicit_zero_request=True")
        
        if "naukri" not in report.sources:
            errors.append("Naukri must be in coverage report")
        else:
            naukri = report.sources["naukri"]
            if not naukri.explicit_zero_request:
                errors.append("Naukri must have explicit_zero_request=True")
        
        # Validate delegations
        if "canada-job-bank-monthly-open-data" in report.sources:
            cjb = report.sources["canada-job-bank-monthly-open-data"]
            if cjb.owner_specification != "periodic-opportunity-source-coverage":
                errors.append("Canada Job Bank must delegate to periodic-opportunity-source-coverage")
        
        if "gupy-ats" in report.sources:
            gupy = report.sources["gupy-ats"]
            if gupy.owner_specification != "company-career-portal-coverage":
                errors.append("Gupy ATS must delegate to company-career-portal-coverage")
        
        return errors


def generate_coverage_json(
    manifest: CoverageManifest,
    evidence_records: dict[str, AccessEvidenceRecord],
    contract_tests: dict[str, SourceContractTestRecord],
    run_results: dict[str, dict] | None = None,
) -> dict:
    """Generate coverage.json report.
    
    Args:
        manifest: Coverage manifest
        evidence_records: Evidence record registry
        contract_tests: Contract test registry
        run_results: Optional run results
    
    Returns:
        Dictionary suitable for JSON serialization
    """
    reporter = CoverageReporter(manifest, evidence_records, contract_tests)
    report = reporter.generate_report(run_results)
    
    # Validate before returning
    errors = reporter.validate_report(report)
    if errors:
        raise ValueError(f"Coverage report validation failed: {errors}")
    
    return report.to_dict()
