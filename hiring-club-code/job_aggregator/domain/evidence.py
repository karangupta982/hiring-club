"""Evidence and contract-test record models.

This module defines durable evidence and contract-test records that gate
source enablement. Every enabled source must reference current evidence
and a passing contract-test record.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from job_aggregator.domain.manifest import OperatingLimits


# ============================================================================
# Redistribution Grant
# ============================================================================

@dataclass(frozen=True)
class RedistributionGrant:
    """Permitted redistribution behavior documented in evidence.
    
    Defines what can be redistributed, how it can be used, and any
    attribution or scope requirements.
    """
    
    # What is permitted
    permitted_fields: tuple[str, ...] = field(default_factory=tuple)
    prohibited_fields: tuple[str, ...] = field(default_factory=tuple)
    
    # Use permissions
    commercial_use: bool = True
    aggregation: bool = True
    modifications: bool = True
    
    # Attribution
    attribution_required: bool = False
    attribution_text: str | None = None
    attribution_url: str | None = None
    
    # Scope
    geographic_scope: str | None = None  # "worldwide", "US-only", "EU-only", etc.
    purpose_scope: str | None = None  # Any restrictions on purpose
    
    def __post_init__(self) -> None:
        """Validate redistribution grant consistency."""
        if self.attribution_required and not self.attribution_text:
            raise ValueError("attribution_required needs attribution_text")


# ============================================================================
# Access Evidence Record
# ============================================================================

@dataclass(frozen=True)
class AccessEvidenceRecord:
    """Durable evidence record for a source's access and redistribution permission.
    
    Every enabled source must reference a current evidence record whose source,
    access method, and redistribution grant match the configured profile and
    intended output.
    """
    
    # Identity
    evidence_id: str
    source_id: str
    
    # Access method
    access_method: str  # "api", "feed", "permitted_browser"
    
    # Automation and redistribution decisions
    automation: Literal["allowed", "denied", "unclear"]
    redistribution: RedistributionGrant
    
    # Verification metadata
    verified_at: datetime
    review_due_at: datetime | None
    reviewer: str
    evidence_version: str
    
    # Supporting documentation
    references: tuple[str, ...] = field(default_factory=tuple)  # URLs, docs, ToS links
    restrictions: tuple[str, ...] = field(default_factory=tuple)  # Documented restrictions
    
    # Operating limits from evidence
    operating_limits: OperatingLimits = field(default_factory=OperatingLimits)
    
    # Content hash for version tracking
    content_hash: str = ""
    
    def __post_init__(self) -> None:
        """Validate evidence record completeness."""
        if not self.evidence_id:
            raise ValueError("evidence_id is required")
        if not self.source_id:
            raise ValueError("source_id is required")
        if not self.access_method:
            raise ValueError("access_method is required")
        if not self.reviewer:
            raise ValueError("reviewer is required")
        if not self.evidence_version:
            raise ValueError("evidence_version is required")
        if self.automation == "denied":
            # Denied automation should not be used for enabled sources
            pass  # Allow construction but enablement logic will reject
    
    def is_current(self, now: datetime | None = None) -> bool:
        """Check if evidence is still current based on review_due_at.
        
        Args:
            now: Current time (defaults to datetime.now())
        
        Returns:
            True if evidence is current, False if expired
        """
        if self.review_due_at is None:
            # No expiration
            return True
        
        check_time = now or datetime.now()
        return check_time < self.review_due_at
    
    def matches_method(self, method: str) -> bool:
        """Check if evidence access method matches the given method.
        
        Args:
            method: Access method to check
        
        Returns:
            True if methods match
        """
        return self.access_method == method


# ============================================================================
# Source Contract-Test Record
# ============================================================================

@dataclass(frozen=True)
class SourceContractTestRecord:
    """Record of a passing contract-test run for a source connector.
    
    Every enabled source must reference a passing contract-test record for its
    exact profile, connector family, core contract, schema, and evidence version.
    Contract tests prove software conformance, not live permission.
    """
    
    # Identity
    record_id: str
    source_id: str
    
    # Profile and family
    connector_profile_id: str
    connector_family: Literal["api", "feed", "permitted_public_browser"]
    
    # Version tracking
    profile_schema_version: str
    core_contract_version: str
    evidence_version: str
    
    # Fixture tracking
    fixture_set_id: str
    fixture_digest: str  # Hash of fixture data
    
    # Test scenarios validated
    scenarios: tuple[str, ...] = field(default_factory=tuple)
    
    # Test result
    passed: bool = False
    tested_at: datetime = field(default_factory=datetime.now)
    test_suite_version: str = ""
    
    # Failure info (if any)
    failure_summary: str | None = None
    
    def __post_init__(self) -> None:
        """Validate contract-test record completeness."""
        if not self.record_id:
            raise ValueError("record_id is required")
        if not self.source_id:
            raise ValueError("source_id is required")
        if not self.connector_profile_id:
            raise ValueError("connector_profile_id is required")
        if not self.profile_schema_version:
            raise ValueError("profile_schema_version is required")
        if not self.core_contract_version:
            raise ValueError("core_contract_version is required")
        if not self.fixture_set_id:
            raise ValueError("fixture_set_id is required")
        if not self.fixture_digest:
            raise ValueError("fixture_digest is required")
        
        # Passed tests should have no failure summary
        if self.passed and self.failure_summary:
            raise ValueError("Passed test cannot have failure_summary")
        
        # Failed tests should have failure summary
        if not self.passed and not self.failure_summary:
            raise ValueError("Failed test must have failure_summary")
    
    def is_compatible_with(
        self,
        profile_id: str,
        profile_schema: str,
        core_contract: str,
        evidence_ver: str,
    ) -> bool:
        """Check if this test record is compatible with given versions.
        
        Args:
            profile_id: Connector profile ID
            profile_schema: Profile schema version
            core_contract: Core contract version
            evidence_ver: Evidence version
        
        Returns:
            True if all versions match
        """
        return (
            self.connector_profile_id == profile_id
            and self.profile_schema_version == profile_schema
            and self.core_contract_version == core_contract
            and self.evidence_version == evidence_ver
        )


# ============================================================================
# Evidence Evaluation
# ============================================================================

@dataclass(frozen=True)
class EvidenceEvaluation:
    """Result of evaluating evidence for enablement decision.
    
    Determines whether a source can be enabled based on evidence currency,
    method match, and redistribution coverage.
    """
    
    source_id: str
    evidence_id: str | None
    
    # Evaluation outcome
    can_enable: bool
    evaluation_status: Literal[
        "current_and_matched",
        "missing",
        "expired",
        "method_mismatch",
        "redistribution_insufficient",
        "automation_denied",
        "automation_unclear",
    ]
    
    # Reasons
    reason: str = ""
    missing_fields: tuple[str, ...] = field(default_factory=tuple)
    
    # Effective limits (intersection)
    effective_limits: OperatingLimits = field(default_factory=OperatingLimits)


def evaluate_evidence(
    evidence: AccessEvidenceRecord | None,
    intended_method: str,
    intended_redistribution_fields: tuple[str, ...],
    manifest_limits: OperatingLimits | None = None,
    run_limits: OperatingLimits | None = None,
) -> EvidenceEvaluation:
    """Evaluate evidence to determine if source can be enabled.
    
    Args:
        evidence: Evidence record (None if missing)
        intended_method: Intended access method
        intended_redistribution_fields: Fields the connector wants to redistribute
        manifest_limits: Limits from manifest
        run_limits: Limits from run configuration
    
    Returns:
        EvidenceEvaluation with enablement decision and reason
    """
    if evidence is None:
        return EvidenceEvaluation(
            source_id="unknown",
            evidence_id=None,
            can_enable=False,
            evaluation_status="missing",
            reason="No evidence record found",
        )
    
    # Check if current
    if not evidence.is_current():
        return EvidenceEvaluation(
            source_id=evidence.source_id,
            evidence_id=evidence.evidence_id,
            can_enable=False,
            evaluation_status="expired",
            reason=f"Evidence expired at {evidence.review_due_at}",
        )
    
    # Check automation permission
    if evidence.automation == "denied":
        return EvidenceEvaluation(
            source_id=evidence.source_id,
            evidence_id=evidence.evidence_id,
            can_enable=False,
            evaluation_status="automation_denied",
            reason="Automation explicitly denied",
        )
    
    if evidence.automation == "unclear":
        return EvidenceEvaluation(
            source_id=evidence.source_id,
            evidence_id=evidence.evidence_id,
            can_enable=False,
            evaluation_status="automation_unclear",
            reason="Automation permission unclear",
        )
    
    # Check method match
    if not evidence.matches_method(intended_method):
        return EvidenceEvaluation(
            source_id=evidence.source_id,
            evidence_id=evidence.evidence_id,
            can_enable=False,
            evaluation_status="method_mismatch",
            reason=f"Evidence for {evidence.access_method}, intended {intended_method}",
        )
    
    # Check redistribution coverage
    missing_fields = []
    for field in intended_redistribution_fields:
        if field in evidence.redistribution.prohibited_fields:
            missing_fields.append(field)
        elif evidence.redistribution.permitted_fields:
            # If permitted list exists, field must be in it
            if field not in evidence.redistribution.permitted_fields:
                missing_fields.append(field)
    
    if missing_fields:
        return EvidenceEvaluation(
            source_id=evidence.source_id,
            evidence_id=evidence.evidence_id,
            can_enable=False,
            evaluation_status="redistribution_insufficient",
            reason=f"Cannot redistribute: {', '.join(missing_fields)}",
            missing_fields=tuple(missing_fields),
        )
    
    # Compute effective limits (strictest intersection)
    effective = compute_effective_limits(
        evidence.operating_limits,
        manifest_limits,
        run_limits,
    )
    
    return EvidenceEvaluation(
        source_id=evidence.source_id,
        evidence_id=evidence.evidence_id,
        can_enable=True,
        evaluation_status="current_and_matched",
        reason="Evidence current and matched",
        effective_limits=effective,
    )


def compute_effective_limits(
    evidence_limits: OperatingLimits,
    manifest_limits: OperatingLimits | None,
    run_limits: OperatingLimits | None,
) -> OperatingLimits:
    """Compute strictest intersection of all operating limits.
    
    Args:
        evidence_limits: Limits from evidence
        manifest_limits: Limits from manifest
        run_limits: Limits from run configuration
    
    Returns:
        OperatingLimits with strictest values from all sources
    """
    def min_or_none(*values):
        """Return minimum of non-None values, or None if all None."""
        non_none = [v for v in values if v is not None]
        return min(non_none) if non_none else None
    
    all_limits = [evidence_limits]
    if manifest_limits:
        all_limits.append(manifest_limits)
    if run_limits:
        all_limits.append(run_limits)
    
    return OperatingLimits(
        max_requests_per_run=min_or_none(
            *(lim.max_requests_per_run for lim in all_limits)
        ),
        max_requests_per_minute=min_or_none(
            *(lim.max_requests_per_minute for lim in all_limits)
        ),
        max_requests_per_hour=min_or_none(
            *(lim.max_requests_per_hour for lim in all_limits)
        ),
        max_requests_per_day=min_or_none(
            *(lim.max_requests_per_day for lim in all_limits)
        ),
        max_results_per_request=min_or_none(
            *(lim.max_results_per_request for lim in all_limits)
        ),
        max_pages_per_run=min_or_none(
            *(lim.max_pages_per_run for lim in all_limits)
        ),
        max_total_results=min_or_none(
            *(lim.max_total_results for lim in all_limits)
        ),
        date_window_days=min_or_none(
            *(lim.date_window_days for lim in all_limits)
        ),
        max_lookback_days=min_or_none(
            *(lim.max_lookback_days for lim in all_limits)
        ),
        max_detail_requests_per_run=min_or_none(
            *(lim.max_detail_requests_per_run for lim in all_limits)
        ),
        max_concurrent_requests=min_or_none(
            *(lim.max_concurrent_requests for lim in all_limits)
        ),
    )
