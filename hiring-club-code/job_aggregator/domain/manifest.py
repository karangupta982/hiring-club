"""Coverage manifest models for the Global Job Board Connectors specification.

This module defines the immutable versioned manifest containing exactly 53 source
candidates. Every candidate appears with one classification, evidence state, and
complete reporting metadata whether enabled, delegated, or excluded.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal

from job_aggregator.domain.source_classification import (
    CandidateClassification,
    OwnedSourceCategory,
)


# ============================================================================
# Operating Limits and Coverage Dimensions
# ============================================================================

@dataclass(frozen=True)
class OperatingLimits:
    """Verified source restrictions from evidence or provider terms.
    
    These are constraints established by the source provider or evidence review,
    not arbitrary collection preferences. The effective limit is the strictest
    intersection of manifest, evidence, credential, and run limits.
    """
    
    # Request limits
    max_requests_per_run: int | None = None
    max_requests_per_minute: int | None = None
    max_requests_per_hour: int | None = None
    max_requests_per_day: int | None = None
    
    # Result limits
    max_results_per_request: int | None = None
    max_pages_per_run: int | None = None
    max_total_results: int | None = None
    
    # Time windows
    date_window_days: int | None = None
    max_lookback_days: int | None = None
    
    # Detail collection limits
    max_detail_requests_per_run: int | None = None
    
    # Concurrency
    max_concurrent_requests: int | None = None
    
    # Other
    restrictions: tuple[str, ...] = field(default_factory=tuple)
    
    def __post_init__(self) -> None:
        """Validate that limits are non-negative when present."""
        for field_name in [
            "max_requests_per_run", "max_requests_per_minute",
            "max_requests_per_hour", "max_requests_per_day",
            "max_results_per_request", "max_pages_per_run",
            "max_total_results", "date_window_days",
            "max_lookback_days", "max_detail_requests_per_run",
            "max_concurrent_requests",
        ]:
            value = getattr(self, field_name)
            if value is not None and value < 0:
                raise ValueError(f"{field_name} must be non-negative, got {value}")


@dataclass(frozen=True)
class CoverageDimension:
    """A source-provided partition required to reach listings.
    
    Examples: pagination, location filters, category filters, date windows.
    The connector must exhaust every configured dimension to achieve maximum coverage.
    """
    
    dimension_type: str  # "page", "cursor", "location", "category", "date_range", etc.
    required: bool
    description: str


# ============================================================================
# Connector Capabilities
# ============================================================================

@dataclass(frozen=True)
class ConnectorCapabilities:
    """Capabilities supported by a source's connector profile.
    
    These describe what the connector can do, not what it's currently allowed to do
    (which depends on evidence and policy).
    """
    
    # Pagination strategies
    supports_pagination: bool
    pagination_strategy: str | None = None  # "page", "offset", "cursor", "next_link", etc.
    
    # Incremental collection
    supports_incremental: bool = False
    incremental_strategy: str | None = None  # "timestamp", "checkpoint", "feed_conditional"
    
    # Detail collection
    supports_detail_collection: bool = False
    detail_strategy: str | None = None  # "detail_endpoint", "detail_page", "listing_complete"
    
    # Checkpoint/resume
    supports_checkpoint: bool = False
    checkpoint_strategy: str | None = None  # "cursor", "page", "timestamp", "etag"
    
    def __post_init__(self) -> None:
        """Validate capability consistency."""
        if self.supports_pagination and self.pagination_strategy is None:
            raise ValueError("supports_pagination requires pagination_strategy")
        if self.supports_incremental and self.incremental_strategy is None:
            raise ValueError("supports_incremental requires incremental_strategy")
        if self.supports_detail_collection and self.detail_strategy is None:
            raise ValueError("supports_detail_collection requires detail_strategy")
        if self.supports_checkpoint and self.checkpoint_strategy is None:
            raise ValueError("supports_checkpoint requires checkpoint_strategy")


# ============================================================================
# Redistribution Scope
# ============================================================================

@dataclass(frozen=True)
class RedistributionScope:
    """Permitted redistribution behavior based on evidence review.
    
    Defines what fields can be retained, how data can be used, and any
    attribution requirements.
    """
    
    # What can be redistributed
    permitted_fields: tuple[str, ...] = field(default_factory=tuple)
    prohibited_fields: tuple[str, ...] = field(default_factory=tuple)
    
    # Attribution requirements
    requires_attribution: bool = False
    attribution_text: str | None = None
    attribution_url: str | None = None
    
    # Restrictions
    commercial_use_permitted: bool = True
    aggregation_permitted: bool = True
    modifications_permitted: bool = True
    
    # Scope
    scope_description: str = "All fields permitted for aggregation and redistribution"
    
    def __post_init__(self) -> None:
        """Validate redistribution scope consistency."""
        if self.requires_attribution and not self.attribution_text:
            raise ValueError("requires_attribution needs attribution_text")


# ============================================================================
# Evidence State
# ============================================================================

@dataclass(frozen=True)
class EvidenceState:
    """Current evidence status for a source candidate.
    
    Tracks whether evidence exists, is current, matches the intended method,
    and permits the intended redistribution.
    """
    
    has_evidence: bool
    evidence_id: str | None = None
    
    # Evidence status
    evidence_status: Literal[
        "current",
        "missing",
        "expired",
        "method_mismatch",
        "redistribution_insufficient",
        "unclear",
        "denied",
    ] = "missing"
    
    # Review dates
    verified_at: datetime | None = None
    review_due_at: datetime | None = None
    reviewer: str | None = None
    
    # Version tracking
    evidence_version: str | None = None
    
    def __post_init__(self) -> None:
        """Validate evidence state consistency."""
        if self.has_evidence and self.evidence_id is None:
            raise ValueError("has_evidence requires evidence_id")
        if not self.has_evidence and self.evidence_status != "missing":
            raise ValueError("No evidence must have status 'missing'")


# ============================================================================
# Source Coverage Entry
# ============================================================================

@dataclass(frozen=True)
class SourceCoverageEntry:
    """Single entry in the coverage manifest for one tracked source candidate.
    
    Every tracked source has exactly one entry containing its classification,
    ownership, evidence state, and reporting metadata. Non-executable sources
    (delegated, partner-only, prohibited, evidence-pending) have complete
    entries without connector profiles.
    """
    
    # Identity
    source_id: str
    display_name: str
    
    # Classification and ownership
    classification: CandidateClassification
    owned_category: OwnedSourceCategory | None
    owner_specification: str | None
    
    # Access method and collection mode
    intended_access_method: str | None  # "api", "feed", "permitted_browser"
    collection_mode: str  # "daily", "on_demand", "monthly"
    
    # Evidence and enablement
    evidence_state: EvidenceState
    enablement_state: Literal["enabled", "disabled"]
    
    # Profile and contract references (only for enabled sources)
    evidence_record_id: str | None = None
    connector_profile_id: str | None = None
    contract_test_record_id: str | None = None
    
    # Operating constraints
    operating_limits: OperatingLimits = field(default_factory=OperatingLimits)
    coverage_dimensions: tuple[CoverageDimension, ...] = field(default_factory=tuple)
    
    # Capabilities and redistribution
    capabilities: ConnectorCapabilities | None = None
    redistribution_scope: RedistributionScope = field(default_factory=RedistributionScope)
    
    # Classification metadata
    classification_rationale: str = ""
    evidence_review_date: date | None = None
    
    # Explicit zero-request flag (for LinkedIn, Naukri)
    explicit_zero_request: bool = False
    
    # Reporting metadata
    reporting_metadata: dict[str, str] = field(default_factory=dict)
    
    def __post_init__(self) -> None:
        """Validate source coverage entry invariants."""
        # Validate classification/ownership consistency
        if self.classification == CandidateClassification.DELEGATED:
            if self.owner_specification is None:
                raise ValueError(
                    f"Delegated source {self.source_id} must have owner_specification"
                )
            if self.owned_category is not None:
                raise ValueError(
                    f"Delegated source {self.source_id} cannot have owned_category"
                )
            if self.enablement_state != "disabled":
                raise ValueError(
                    f"Delegated source {self.source_id} must be disabled"
                )
            if self.connector_profile_id is not None:
                raise ValueError(
                    f"Delegated source {self.source_id} cannot have connector_profile_id"
                )
        
        elif self.classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD:
            if self.owned_category is None:
                raise ValueError(
                    f"Enabled source {self.source_id} must have owned_category"
                )
            if self.owner_specification is not None:
                raise ValueError(
                    f"Enabled source {self.source_id} cannot have owner_specification"
                )
            if self.enablement_state != "enabled":
                raise ValueError(
                    f"Enabled source {self.source_id} must have enablement_state='enabled'"
                )
            if self.evidence_record_id is None:
                raise ValueError(
                    f"Enabled source {self.source_id} must have evidence_record_id"
                )
            if self.connector_profile_id is None:
                raise ValueError(
                    f"Enabled source {self.source_id} must have connector_profile_id"
                )
            if self.contract_test_record_id is None:
                raise ValueError(
                    f"Enabled source {self.source_id} must have contract_test_record_id"
                )
        
        else:
            # Non-enabled, non-delegated sources
            if self.enablement_state != "disabled":
                raise ValueError(
                    f"Non-enabled source {self.source_id} must be disabled"
                )
            if self.connector_profile_id is not None:
                raise ValueError(
                    f"Non-enabled source {self.source_id} cannot have connector_profile_id"
                )
        
        # Validate explicit zero-request sources
        if self.explicit_zero_request:
            if self.classification != CandidateClassification.PROHIBITED_EXCLUDED:
                raise ValueError(
                    f"Explicit zero-request source {self.source_id} must be PROHIBITED_EXCLUDED"
                )
            if self.enablement_state != "disabled":
                raise ValueError(
                    f"Explicit zero-request source {self.source_id} must be disabled"
                )


# ============================================================================
# Removal Records
# ============================================================================

@dataclass(frozen=True)
class ApprovedRemovalRecord:
    """Record of an approved source removal from the manifest.
    
    Before a tracked source can be removed, an approved removal record must
    document the rationale, approval, and replacement owner (if ownership transfers).
    """
    
    source_id: str
    removal_rationale: str
    approval_reference: str  # ticket, PR, decision doc
    effective_version: str  # manifest version where removal takes effect
    removed_at: datetime
    
    # If ownership transfers, record the new owner
    replacement_owner: str | None = None
    
    def __post_init__(self) -> None:
        """Validate removal record completeness."""
        if not self.removal_rationale:
            raise ValueError("removal_rationale is required")
        if not self.approval_reference:
            raise ValueError("approval_reference is required")
        if not self.effective_version:
            raise ValueError("effective_version is required")


# ============================================================================
# Coverage Manifest
# ============================================================================

@dataclass(frozen=True)
class CoverageManifest:
    """Immutable versioned manifest containing exactly 53 source candidates.
    
    Every manifest version contains one entry for every tracked candidate.
    Candidates can be enabled, delegated, partner-only, prohibited, or
    evidence-pending. No candidate can be removed without an approved removal record.
    """
    
    manifest_version: str
    previous_version: str | None
    published_at: datetime
    
    # Exactly 53 entries in the current manifest
    entries: tuple[SourceCoverageEntry, ...]
    
    # Removal records for candidates removed in this or prior versions
    removal_records: tuple[ApprovedRemovalRecord, ...] = field(default_factory=tuple)
    
    def __post_init__(self) -> None:
        """Validate manifest invariants."""
        # Validate entry count
        if len(self.entries) != 53:
            raise ValueError(
                f"Manifest must contain exactly 53 entries, got {len(self.entries)}"
            )
        
        # Validate unique source IDs
        source_ids = [entry.source_id for entry in self.entries]
        if len(source_ids) != len(set(source_ids)):
            duplicates = [sid for sid in source_ids if source_ids.count(sid) > 1]
            raise ValueError(f"Duplicate source IDs in manifest: {set(duplicates)}")
        
        # Validate fixed delegations
        self._validate_fixed_delegations()
        
        # Validate hard exclusions
        self._validate_hard_exclusions()
    
    def _validate_fixed_delegations(self) -> None:
        """Validate that Canada Job Bank and Gupy ATS are properly delegated."""
        canada_job_bank = self.get_entry("canada-job-bank-monthly-open-data")
        if canada_job_bank is None:
            raise ValueError("Manifest missing canada-job-bank-monthly-open-data")
        if canada_job_bank.classification != CandidateClassification.DELEGATED:
            raise ValueError("canada-job-bank-monthly-open-data must be DELEGATED")
        if canada_job_bank.owner_specification != "periodic-opportunity-source-coverage":
            raise ValueError(
                "canada-job-bank-monthly-open-data must delegate to "
                "periodic-opportunity-source-coverage"
            )
        
        gupy_ats = self.get_entry("gupy-ats")
        if gupy_ats is None:
            raise ValueError("Manifest missing gupy-ats")
        if gupy_ats.classification != CandidateClassification.DELEGATED:
            raise ValueError("gupy-ats must be DELEGATED")
        if gupy_ats.owner_specification != "company-career-portal-coverage":
            raise ValueError(
                "gupy-ats must delegate to company-career-portal-coverage"
            )
    
    def _validate_hard_exclusions(self) -> None:
        """Validate that LinkedIn and Naukri are properly excluded."""
        linkedin = self.get_entry("linkedin")
        if linkedin is None:
            raise ValueError("Manifest missing linkedin")
        if linkedin.classification != CandidateClassification.PROHIBITED_EXCLUDED:
            raise ValueError("linkedin must be PROHIBITED_EXCLUDED")
        if not linkedin.explicit_zero_request:
            raise ValueError("linkedin must have explicit_zero_request=True")
        
        naukri = self.get_entry("naukri")
        if naukri is None:
            raise ValueError("Manifest missing naukri")
        if naukri.classification != CandidateClassification.PROHIBITED_EXCLUDED:
            raise ValueError("naukri must be PROHIBITED_EXCLUDED")
        if not naukri.explicit_zero_request:
            raise ValueError("naukri must have explicit_zero_request=True")
    
    def get_entry(self, source_id: str) -> SourceCoverageEntry | None:
        """Get the coverage entry for a source ID.
        
        Args:
            source_id: Source identifier
        
        Returns:
            SourceCoverageEntry if found, None otherwise
        """
        for entry in self.entries:
            if entry.source_id == source_id:
                return entry
        return None
    
    def get_enabled_entries(self) -> tuple[SourceCoverageEntry, ...]:
        """Get all entries classified as Enabled_With_Verified_Method.
        
        Returns:
            Tuple of enabled source entries
        """
        return tuple(
            entry for entry in self.entries
            if entry.classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD
        )
    
    def get_delegated_entries(self) -> tuple[SourceCoverageEntry, ...]:
        """Get all entries classified as Delegated.
        
        Returns:
            Tuple of delegated source entries
        """
        return tuple(
            entry for entry in self.entries
            if entry.classification == CandidateClassification.DELEGATED
        )
    
    def get_entries_by_classification(
        self,
        classification: CandidateClassification,
    ) -> tuple[SourceCoverageEntry, ...]:
        """Get all entries with a specific classification.
        
        Args:
            classification: Classification to filter by
        
        Returns:
            Tuple of matching source entries
        """
        return tuple(
            entry for entry in self.entries
            if entry.classification == classification
        )


# ============================================================================
# Canonical 53-Source Registry
# ============================================================================

# The fixed 53-source candidate list
CANONICAL_SOURCE_IDS: frozenset[str] = frozenset({
    # 1-20: Primary global, API, feed, and public candidates
    "remote-ok",
    "remotive",
    "himalayas",
    "we-work-remotely",
    "jobicy",
    "working-nomads",
    "arbeitnow",
    "get-on-board",
    "usajobs",
    "reliefweb",
    "jooble",
    "careerjet",
    "infojobs",
    "reed",
    "adzuna",
    "findwork",
    "freelancer-com",
    "hacker-news-who-is-hiring",
    "hh-ru",
    "saramin",
    
    # 21-37: Broader regional and public candidates
    "indeed",
    "glassdoor",
    "ziprecruiter",
    "occ-mexico",
    "stepstone",
    "eures",
    "welcome-to-the-jungle",
    "seek",
    "jobstreet",
    "jobsdb",
    "zhaopin",
    "daijob",
    "japan-dev",
    "computrabajo",
    "bayt",
    "pnet",
    "jobberman",
    
    # 38-49: Startup, remote, and India-focused candidates
    "wellfound",
    "work-at-a-startup",
    "hiring-cafe",
    "remote-co",
    "flexjobs",
    "foundit",
    "shine",
    "timesjobs",
    "internshala",
    "hirist",
    "cutshort",
    "instahyre",
    
    # 50-53: Delegated and hard exclusions
    "canada-job-bank-monthly-open-data",
    "gupy-ats",
    "linkedin",
    "naukri",
})


def validate_manifest_completeness(manifest: CoverageManifest) -> None:
    """Validate that manifest contains exactly the canonical 53 sources.
    
    Args:
        manifest: Manifest to validate
    
    Raises:
        ValueError: If manifest is missing sources or has unexpected sources
    """
    manifest_ids = {entry.source_id for entry in manifest.entries}
    
    missing = CANONICAL_SOURCE_IDS - manifest_ids
    if missing:
        raise ValueError(f"Manifest missing canonical sources: {sorted(missing)}")
    
    unexpected = manifest_ids - CANONICAL_SOURCE_IDS
    if unexpected:
        raise ValueError(f"Manifest has unexpected sources: {sorted(unexpected)}")
    
    # Validate count matches
    if len(manifest.entries) != len(CANONICAL_SOURCE_IDS):
        raise ValueError(
            f"Expected {len(CANONICAL_SOURCE_IDS)} sources, got {len(manifest.entries)}"
        )
