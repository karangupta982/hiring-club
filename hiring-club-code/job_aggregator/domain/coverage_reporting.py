"""Coverage and failure reporting models.

This module defines the 53-row coverage projection and failure reporting
structures. Every run produces coverage.json with all 53 sources and
failures.json with any collection failures.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from job_aggregator.domain.source_classification import CandidateClassification


# ============================================================================
# Source Result Status
# ============================================================================

@dataclass(frozen=True)
class SourceResultStatus:
    """Result status for a single source in a collection run."""
    
    source_id: str
    
    # Result status
    status: Literal[
        "success",
        "limited",
        "incomplete",
        "failed",
        "blocked",
        "skipped",
        "not_selected",
        "delegated",
        "partner_only",
        "evidence_pending",
        "excluded",
        "disabled_contract_unverified",
    ]
    
    # Request and result counts
    request_count: int = 0
    listing_count: int = 0
    canonical_count: int = 0
    duplicate_count: int = 0
    
    # Completion status
    pagination_completion: Literal["complete", "limited", "incomplete", "not_started"] = "not_started"
    detail_completion: Literal["complete", "partial", "failed", "not_applicable"] = "not_applicable"
    
    # Boundaries reached
    terminal_boundary: str | None = None  # "empty_page", "declared_total", "feed_end"
    limiting_boundary: str | None = None  # "max_pages", "max_results", "rate_limit"
    
    # Checkpoint info
    has_checkpoint: bool = False
    checkpoint_position: str | None = None
    is_resumable: bool = False
    
    # Error info (if failed)
    error_category: str | None = None
    error_reason: str | None = None
    
    # Timing
    started_at: datetime | None = None
    completed_at: datetime | None = None
    duration_seconds: float | None = None


# ============================================================================
# Coverage Row
# ============================================================================

@dataclass(frozen=True)
class CoverageRow:
    """Single row in the 53-row coverage report.
    
    Every tracked source has exactly one coverage row in every report,
    regardless of whether it was selected, enabled, or executed.
    """
    
    # Identity
    source_id: str
    display_name: str
    
    # Classification and ownership
    classification: CandidateClassification
    owner_specification: str | None = None
    
    # Executability
    executable: bool = False
    enablement_state: Literal["enabled", "disabled"] = "disabled"
    
    # Evidence state
    evidence_status: str = "missing"
    evidence_review_date: str | None = None
    
    # Contract test state
    contract_test_status: str = "not_tested"
    contract_test_date: str | None = None
    
    # Intended configuration
    intended_access_method: str | None = None
    collection_mode: str = "daily"
    
    # Capabilities
    supports_pagination: bool = False
    supports_incremental: bool = False
    supports_detail: bool = False
    supports_checkpoint: bool = False
    
    # Operating limits (summarized)
    has_rate_limits: bool = False
    has_result_limits: bool = False
    
    # Redistribution
    redistribution_scope: str = "unknown"
    
    # Classification metadata
    classification_rationale: str = ""
    explicit_zero_request: bool = False
    
    # Latest result (if any)
    latest_result: SourceResultStatus | None = None
    
    # Run selection
    was_selected: bool = False
    selection_reason: str | None = None


# ============================================================================
# Coverage Report
# ============================================================================

@dataclass(frozen=True)
class CoverageReport:
    """Complete coverage report with all 53 sources.
    
    Generated from manifest before execution, then overlaid with run results.
    Every report contains exactly 53 rows in the sources dict.
    """
    
    # Metadata
    schema_version: str = "2.0"
    manifest_version: str = ""
    run_id: str | None = None
    generated_at: datetime = field(default_factory=datetime.now)
    
    # All 53 sources (keyed by source_id)
    sources: dict[str, CoverageRow] = field(default_factory=dict)
    
    # Summary counts
    summary: dict[str, int] = field(default_factory=dict)
    
    def __post_init__(self) -> None:
        """Validate coverage report invariants."""
        if len(self.sources) != 53:
            raise ValueError(
                f"Coverage report must have exactly 53 sources, got {len(self.sources)}"
            )
        
        # Validate summary matches
        expected_summary = {
            "candidate_count": 53,
            "reported_count": len(self.sources),
            "enabled_count": sum(1 for s in self.sources.values() if s.executable),
            "delegated_count": sum(
                1 for s in self.sources.values()
                if s.classification == CandidateClassification.DELEGATED
            ),
            "excluded_count": sum(
                1 for s in self.sources.values()
                if s.classification == CandidateClassification.PROHIBITED_EXCLUDED
            ),
        }
        
        # Update summary if empty
        if not self.summary:
            object.__setattr__(self, 'summary', expected_summary)
        
        # Validate counts
        if self.summary.get("candidate_count") != 53:
            raise ValueError("Summary candidate_count must be 53")
        if self.summary.get("reported_count") != 53:
            raise ValueError("Summary reported_count must be 53")
    
    def get_source_row(self, source_id: str) -> CoverageRow | None:
        """Get coverage row for a source.
        
        Args:
            source_id: Source identifier
        
        Returns:
            CoverageRow if found, None otherwise
        """
        return self.sources.get(source_id)
    
    def get_enabled_sources(self) -> list[CoverageRow]:
        """Get all enabled source rows.
        
        Returns:
            List of enabled source coverage rows
        """
        return [row for row in self.sources.values() if row.executable]
    
    def get_sources_by_status(self, status: str) -> list[CoverageRow]:
        """Get sources with a specific result status.
        
        Args:
            status: Status to filter by
        
        Returns:
            List of matching coverage rows
        """
        return [
            row for row in self.sources.values()
            if row.latest_result and row.latest_result.status == status
        ]


# ============================================================================
# Failure Record
# ============================================================================

@dataclass(frozen=True)
class FailureRecord:
    """Record of a source collection failure.
    
    Captures enough information to diagnose and potentially retry the failure.
    """
    
    # Identity
    source_id: str
    run_id: str
    
    # Failure details
    failure_stage: Literal[
        "policy_evaluation",
        "transport_construction",
        "listing_request",
        "pagination",
        "detail_request",
        "normalization",
        "checkpoint",
        "output_validation",
    ]
    
    # Error classification
    reason_code: str  # Stable machine-readable code
    retryable: bool
    
    # Context
    attempt_count: int = 1
    sanitized_message: str = ""
    
    # Last successful state
    last_checkpoint: str | None = None
    pagination_completion: Literal["complete", "limited", "incomplete", "not_started"] = "not_started"
    detail_completion: Literal["complete", "partial", "failed", "not_applicable"] = "not_applicable"
    
    # Counts at failure
    listings_processed: int = 0
    details_processed: int = 0
    records_emitted: int = 0
    
    # Timing
    failed_at: datetime = field(default_factory=datetime.now)
    
    # Additional context (sanitized)
    context: dict[str, str] = field(default_factory=dict)


# ============================================================================
# Failure Report
# ============================================================================

@dataclass(frozen=True)
class FailureReport:
    """Complete failure report for a collection run.
    
    Contains all failures that occurred during the run. Empty if no failures.
    One source failure does not affect other sources' findings or coverage rows.
    """
    
    # Metadata
    schema_version: str = "1.0"
    run_id: str = ""
    generated_at: datetime = field(default_factory=datetime.now)
    
    # Failures (empty if none)
    failures: tuple[FailureRecord, ...] = field(default_factory=tuple)
    
    # Summary
    total_failures: int = 0
    retryable_failures: int = 0
    terminal_failures: int = 0
    
    def __post_init__(self) -> None:
        """Compute summary counts."""
        if self.total_failures == 0 and self.failures:
            object.__setattr__(self, 'total_failures', len(self.failures))
        
        if self.retryable_failures == 0 and self.failures:
            retryable = sum(1 for f in self.failures if f.retryable)
            object.__setattr__(self, 'retryable_failures', retryable)
        
        if self.terminal_failures == 0 and self.failures:
            terminal = sum(1 for f in self.failures if not f.retryable)
            object.__setattr__(self, 'terminal_failures', terminal)
    
    def get_failures_for_source(self, source_id: str) -> list[FailureRecord]:
        """Get all failures for a source.
        
        Args:
            source_id: Source identifier
        
        Returns:
            List of failure records for that source
        """
        return [f for f in self.failures if f.source_id == source_id]
    
    def has_failures(self) -> bool:
        """Check if report contains any failures.
        
        Returns:
            True if failures exist
        """
        return len(self.failures) > 0


# ============================================================================
# Coverage Projection
# ============================================================================

def project_baseline_coverage(
    manifest,  # CoverageManifest - avoiding import cycle
    run_id: str | None = None,
) -> CoverageReport:
    """Project baseline 53-row coverage from manifest before execution.
    
    Creates coverage rows for all 53 sources from manifest data.
    Result overlay happens after execution.
    
    Args:
        manifest: Coverage manifest
        run_id: Optional run ID
    
    Returns:
        CoverageReport with baseline rows
    """
    rows = {}
    
    for entry in manifest.entries:
        # Determine executability
        executable = entry.classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD
        
        # Create baseline row
        row = CoverageRow(
            source_id=entry.source_id,
            display_name=entry.display_name,
            classification=entry.classification,
            owner_specification=entry.owner_specification,
            executable=executable,
            enablement_state=entry.enablement_state,
            evidence_status=entry.evidence_state.evidence_status,
            evidence_review_date=str(entry.evidence_review_date) if entry.evidence_review_date else None,
            contract_test_status="passed" if entry.contract_test_record_id else "not_tested",
            intended_access_method=entry.intended_access_method,
            collection_mode=entry.collection_mode,
            supports_pagination=entry.capabilities.supports_pagination if entry.capabilities else False,
            supports_incremental=entry.capabilities.supports_incremental if entry.capabilities else False,
            supports_detail=entry.capabilities.supports_detail_collection if entry.capabilities else False,
            supports_checkpoint=entry.capabilities.supports_checkpoint if entry.capabilities else False,
            has_rate_limits=entry.operating_limits.max_requests_per_minute is not None,
            has_result_limits=entry.operating_limits.max_total_results is not None,
            redistribution_scope=entry.redistribution_scope.scope_description,
            classification_rationale=entry.classification_rationale,
            explicit_zero_request=entry.explicit_zero_request,
            was_selected=False,  # Updated during execution
        )
        
        rows[entry.source_id] = row
    
    return CoverageReport(
        manifest_version=manifest.manifest_version,
        run_id=run_id,
        sources=rows,
    )


def overlay_execution_results(
    baseline: CoverageReport,
    results: dict[str, SourceResultStatus],
    selected_sources: set[str],
) -> CoverageReport:
    """Overlay execution results onto baseline coverage.
    
    Updates baseline rows with actual execution results while preserving
    all 53 rows.
    
    Args:
        baseline: Baseline coverage from manifest
        results: Execution results by source_id
        selected_sources: Set of source IDs that were selected for execution
    
    Returns:
        Updated CoverageReport with results overlaid
    """
    updated_rows = {}
    
    for source_id, row in baseline.sources.items():
        # Update selection status
        was_selected = source_id in selected_sources
        
        # Get result if available
        result = results.get(source_id)
        
        # Create updated row
        updated_row = CoverageRow(
            source_id=row.source_id,
            display_name=row.display_name,
            classification=row.classification,
            owner_specification=row.owner_specification,
            executable=row.executable,
            enablement_state=row.enablement_state,
            evidence_status=row.evidence_status,
            evidence_review_date=row.evidence_review_date,
            contract_test_status=row.contract_test_status,
            intended_access_method=row.intended_access_method,
            collection_mode=row.collection_mode,
            supports_pagination=row.supports_pagination,
            supports_incremental=row.supports_incremental,
            supports_detail=row.supports_detail,
            supports_checkpoint=row.supports_checkpoint,
            has_rate_limits=row.has_rate_limits,
            has_result_limits=row.has_result_limits,
            redistribution_scope=row.redistribution_scope,
            classification_rationale=row.classification_rationale,
            explicit_zero_request=row.explicit_zero_request,
            latest_result=result,
            was_selected=was_selected,
            selection_reason="selected_for_run" if was_selected else "not_selected",
        )
        
        updated_rows[source_id] = updated_row
    
    return CoverageReport(
        manifest_version=baseline.manifest_version,
        run_id=baseline.run_id,
        sources=updated_rows,
    )
