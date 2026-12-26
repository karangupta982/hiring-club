"""Domain models for periodic opportunity sources.

This module defines the classification system, source outcomes, and manifest
structure for periodic opportunity platforms and government datasets.
"""

from dataclasses import dataclass, field
from datetime import datetime, date
from enum import Enum
from typing import Literal


# ============================================================================
# Source Outcome Classification
# ============================================================================

class SourceOutcome(str, Enum):
    """Classification assigned to periodic opportunity sources.
    
    Every tracked source receives exactly one terminal classification based on
    verified evidence and capability.
    """
    
    LISTING_CAPABLE = "listing_capable"
    """Source has current evidence for public listing collection."""
    
    LINK_ONLY_TALENT_POOL = "link_only_talent_pool"
    """Source provides verified opportunity/signup URL without listing capability."""
    
    DATASET = "dataset"
    """Government dataset with current evidence for periodic import."""
    
    PARTNER_ONLY = "partner_only"
    """Source requires commercial agreement or partnership."""
    
    PROHIBITED = "prohibited"
    """Source prohibited by policy or technical controls."""
    
    EVIDENCE_PENDING = "evidence_pending"
    """Source lacks current verified evidence."""


# ============================================================================
# Operating Limits and Freshness Rules
# ============================================================================

@dataclass(frozen=True)
class OperatingLimits:
    """Verified source restrictions and collection boundaries."""
    
    max_requests_per_minute: int | None = None
    max_requests_per_hour: int | None = None
    max_requests_per_day: int | None = None
    max_pages_per_run: int | None = None
    max_results_per_page: int | None = None
    max_concurrent_requests: int = 1
    retry_count: int = 3
    timeout_seconds: int = 30
    
    # Dataset-specific
    max_records_per_import: int | None = None
    
    restrictions: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class FreshnessRules:
    """Freshness thresholds for URLs, evidence, and dataset publications."""
    
    opportunity_url_days: int | None = None
    signup_url_days: int | None = None
    dataset_publication_days: int | None = None
    evidence_review_days: int | None = None
    
    def __post_init__(self):
        """Validate freshness thresholds are positive."""
        for field_name in ['opportunity_url_days', 'signup_url_days', 
                          'dataset_publication_days', 'evidence_review_days']:
            value = getattr(self, field_name)
            if value is not None and value <= 0:
                raise ValueError(f"{field_name} must be positive, got {value}")


# ============================================================================
# URL References
# ============================================================================

@dataclass(frozen=True)
class VerifiedURL:
    """Verified URL with freshness tracking."""
    
    url: str
    url_type: Literal["opportunity", "signup", "info"]
    verified_at: datetime
    is_fresh: bool = True
    canonical_redirect: str | None = None
    
    def __post_init__(self):
        """Validate URL fields."""
        if not self.url:
            raise ValueError("url is required")
        if not self.url.startswith(('http://', 'https://')):
            raise ValueError(f"url must start with http:// or https://, got: {self.url}")


# ============================================================================
# Evidence State
# ============================================================================

@dataclass(frozen=True)
class EvidenceState:
    """Current evidence status for a periodic source."""
    
    has_evidence: bool
    evidence_id: str | None = None
    evidence_status: Literal[
        "current",
        "missing",
        "expired",
        "method_mismatch",
        "redistribution_insufficient",
        "unclear",
    ] = "missing"
    verified_at: datetime | None = None
    review_due_at: datetime | None = None
    reviewer: str | None = None
    evidence_version: str | None = None
    
    def is_current(self, now: datetime | None = None) -> bool:
        """Check if evidence is still current."""
        if not self.has_evidence or self.evidence_status != "current":
            return False
        if self.review_due_at is None:
            return True
        check_time = now or datetime.now()
        return check_time < self.review_due_at


# ============================================================================
# Source Entry
# ============================================================================

@dataclass(frozen=True)
class SourceEntry:
    """Single entry in the periodic sources manifest."""
    
    # Identity
    source_id: str
    display_name: str
    
    # Classification
    outcome: SourceOutcome
    classification_rationale: str
    evidence_review_date: date | None
    
    # State
    enablement_state: Literal["enabled", "disabled"]
    evidence_state: EvidenceState
    
    # Access
    access_method: str | None  # "api", "dataset_import", "feed", "browser"
    collection_mode: str  # "monthly", "on_demand", "quarterly"
    
    # URLs
    opportunity_urls: tuple[VerifiedURL, ...] = field(default_factory=tuple)
    signup_urls: tuple[VerifiedURL, ...] = field(default_factory=tuple)
    info_urls: tuple[VerifiedURL, ...] = field(default_factory=tuple)
    
    # Limits and rules
    operating_limits: OperatingLimits = field(default_factory=OperatingLimits)
    freshness_rules: FreshnessRules = field(default_factory=FreshnessRules)
    
    # Collection groups
    collection_groups: tuple[str, ...] = field(default_factory=tuple)
    
    # References
    evidence_record_id: str | None = None
    adapter_profile_id: str | None = None
    
    # Metadata
    platform_category: str | None = None  # "ai_work", "talent_network", "data_work", etc.
    reporting_metadata: dict[str, str] = field(default_factory=dict)
    
    def __post_init__(self):
        """Validate source entry invariants."""
        # Listing capable requires enabled state and access method
        if self.outcome == SourceOutcome.LISTING_CAPABLE:
            if self.enablement_state != "enabled":
                raise ValueError(
                    f"Listing capable source {self.source_id} must be enabled"
                )
            if self.access_method is None:
                raise ValueError(
                    f"Listing capable source {self.source_id} must have access_method"
                )
            if self.evidence_record_id is None:
                raise ValueError(
                    f"Listing capable source {self.source_id} must have evidence_record_id"
                )
        
        # Link-only requires at least one URL
        elif self.outcome == SourceOutcome.LINK_ONLY_TALENT_POOL:
            if not self.opportunity_urls and not self.signup_urls:
                raise ValueError(
                    f"Link-only source {self.source_id} must have opportunity or signup URL"
                )
            if self.enablement_state != "disabled":
                raise ValueError(
                    f"Link-only source {self.source_id} must be disabled"
                )
        
        # Dataset requires enabled state and dataset access method
        elif self.outcome == SourceOutcome.DATASET:
            if self.enablement_state != "enabled":
                raise ValueError(
                    f"Dataset source {self.source_id} must be enabled"
                )
            if self.access_method != "dataset_import":
                raise ValueError(
                    f"Dataset source {self.source_id} must have access_method='dataset_import'"
                )
        
        # Non-enabled outcomes must be disabled
        elif self.outcome in (SourceOutcome.PARTNER_ONLY, 
                              SourceOutcome.PROHIBITED, 
                              SourceOutcome.EVIDENCE_PENDING):
            if self.enablement_state != "disabled":
                raise ValueError(
                    f"Non-enabled source {self.source_id} must be disabled"
                )


# ============================================================================
# Removal Records
# ============================================================================

@dataclass(frozen=True)
class RemovalRecord:
    """Record of an approved source removal from the manifest."""
    
    source_id: str
    removal_rationale: str
    approval_reference: str
    effective_version: str
    removed_at: datetime
    replacement_source: str | None = None
    
    def __post_init__(self):
        """Validate removal record completeness."""
        if not self.removal_rationale:
            raise ValueError("removal_rationale is required")
        if not self.approval_reference:
            raise ValueError("approval_reference is required")
        if not self.effective_version:
            raise ValueError("effective_version is required")


# ============================================================================
# Canonical Source Manifest
# ============================================================================

# Required 17 periodic opportunity platforms
REQUIRED_PLATFORMS = frozenset({
    "outlier",
    "data-annotation",
    "alignerr",
    "mindrift",
    "turing",
    "toptal",
    "arc",
    "lemon-io",
    "braintrust",
    "surge-ai",
    "opentrain-ai",
    "begun",
    "oneforma",
    "appen-crowdgen",
    "telus-ai-community",
    "rws-trainai",
    "welocalize",
})

# Required government datasets
REQUIRED_DATASETS = frozenset({
    "canada-job-bank-monthly-open-data",
})


@dataclass(frozen=True)
class CanonicalSourceManifest:
    """Versioned manifest for periodic opportunity sources.
    
    Contains exactly one entry for each required platform and dataset,
    plus any approved additional government datasets.
    """
    
    manifest_version: str
    effective_date: date
    previous_version: str | None
    
    # Source entries
    entries: dict[str, SourceEntry]
    
    # Removal history
    removal_records: tuple[RemovalRecord, ...] = field(default_factory=tuple)
    
    # Content hash for version tracking
    content_hash: str = ""
    
    def __post_init__(self):
        """Validate manifest invariants."""
        # Validate required platforms present
        entry_ids = set(self.entries.keys())
        missing_platforms = REQUIRED_PLATFORMS - entry_ids
        if missing_platforms:
            raise ValueError(
                f"Manifest missing required platforms: {sorted(missing_platforms)}"
            )
        
        # Validate required datasets present
        missing_datasets = REQUIRED_DATASETS - entry_ids
        if missing_datasets:
            raise ValueError(
                f"Manifest missing required datasets: {sorted(missing_datasets)}"
            )
        
        # Validate no duplicate source IDs
        if len(self.entries) != len(entry_ids):
            raise ValueError("Manifest has duplicate source IDs")
        
        # Validate Canada Job Bank is classified as DATASET
        cjb = self.entries.get("canada-job-bank-monthly-open-data")
        if cjb and cjb.outcome != SourceOutcome.DATASET:
            raise ValueError("Canada Job Bank must be classified as DATASET")
    
    def get_entry(self, source_id: str) -> SourceEntry | None:
        """Get entry for a source ID."""
        return self.entries.get(source_id)
    
    def get_enabled_entries(self) -> list[SourceEntry]:
        """Get all enabled entries."""
        return [
            entry for entry in self.entries.values()
            if entry.enablement_state == "enabled"
        ]
    
    def get_entries_by_outcome(self, outcome: SourceOutcome) -> list[SourceEntry]:
        """Get all entries with a specific outcome."""
        return [
            entry for entry in self.entries.values()
            if entry.outcome == outcome
        ]
    
    def get_entries_by_group(self, group_name: str) -> list[SourceEntry]:
        """Get all entries in a collection group."""
        return [
            entry for entry in self.entries.values()
            if group_name in entry.collection_groups
        ]


def validate_manifest_history(
    current: CanonicalSourceManifest,
    previous: CanonicalSourceManifest | None,
) -> list[str]:
    """Validate manifest version history.
    
    Returns list of validation errors (empty if valid).
    """
    errors = []
    
    if previous is not None:
        # Validate version chain
        if current.previous_version != previous.manifest_version:
            errors.append(
                f"Version chain broken: current.previous_version={current.previous_version} "
                f"!= previous.manifest_version={previous.manifest_version}"
            )
        
        # Check for dropped sources without approval
        previous_ids = set(previous.entries.keys())
        current_ids = set(current.entries.keys())
        dropped = previous_ids - current_ids
        
        for dropped_id in dropped:
            # Check if there's an approved removal record
            has_approval = any(
                record.source_id == dropped_id
                for record in current.removal_records
            )
            if not has_approval:
                errors.append(
                    f"Source '{dropped_id}' removed without approved removal record"
                )
    else:
        # First version should have no previous_version
        if current.previous_version is not None:
            errors.append(
                f"First version should have previous_version=None, got '{current.previous_version}'"
            )
    
    return errors
