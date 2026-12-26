"""Source classification and ownership models for Global Job Board Connectors.

This module defines the classification system, ownership boundaries, and delegated
references for the 53-source candidate inventory. Every tracked source receives exactly
one classification: Enabled_With_Verified_Method, Delegated, Partner_Only,
Prohibited_Excluded, or Evidence_Pending_Disabled.

LinkedIn and Naukri are fixed as non-overridable explicit zero-request exclusions.
"""

from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Literal


# ============================================================================
# Source Classification
# ============================================================================

class CandidateClassification(str, Enum):
    """Classification assigned to every tracked source candidate.
    
    Exactly one classification is assigned per source. Classification determines
    whether a source is executable, delegated, or excluded from collection.
    """
    
    ENABLED_WITH_VERIFIED_METHOD = "Enabled_With_Verified_Method"
    """Source has current evidence for automation and redistribution; executable."""
    
    DELEGATED = "Delegated"
    """Source ownership belongs to another specification; non-executable here."""
    
    PARTNER_ONLY = "Partner_Only"
    """Source requires approved commercial agreement or partner credential; non-executable."""
    
    PROHIBITED_EXCLUDED = "Prohibited_Excluded"
    """Source is prohibited by policy, terms, or project decision; non-executable."""
    
    EVIDENCE_PENDING_DISABLED = "Evidence_Pending_Disabled"
    """Source lacks current verified evidence for intended method; non-executable."""


class OwnedSourceCategory(str, Enum):
    """Category for locally owned source candidates.
    
    Delegated sources have an owner_specification instead of an owned category.
    Categories help organize connector implementation but do not determine classification.
    """
    
    GLOBAL_JOB_BOARD = "global_job_board"
    """Job board publishing opportunities across multiple organizations or regions."""
    
    AGGREGATOR = "aggregator"
    """Source that republishes job listings collected from multiple systems."""
    
    PUBLIC_EMPLOYMENT_API = "public_employment_api"
    """Public API publishing current employment opportunities for external collection."""
    
    FEED = "feed"
    """RSS, Atom, or documented public feed of current opportunities."""
    
    FREQUENT_GOVERNMENT_API = "frequent_government_api"
    """Government job API collected more than once per calendar month."""
    
    FREELANCE_PROJECT_API = "freelance_project_api"
    """API returning discrete public project postings without worker-account browsing."""
    
    APPROVED_PUBLIC_BROWSER = "approved_public_browser"
    """Public job board with current evidence explicitly permitting browser automation."""


# ============================================================================
# Ownership and Delegation
# ============================================================================

@dataclass(frozen=True)
class SourceOwnership:
    """Ownership assignment for a tracked source candidate.
    
    Every source has either a local owned category OR an owning specification,
    never both. Delegated sources reference the specification owning their adapter.
    """
    
    source_id: str
    classification: CandidateClassification
    
    # Exactly one of these is set
    owned_category: OwnedSourceCategory | None
    owner_specification: str | None
    
    def __post_init__(self) -> None:
        """Validate ownership invariants."""
        if self.classification == CandidateClassification.DELEGATED:
            if self.owned_category is not None:
                raise ValueError(
                    f"Delegated source {self.source_id} cannot have owned_category"
                )
            if self.owner_specification is None:
                raise ValueError(
                    f"Delegated source {self.source_id} must have owner_specification"
                )
        else:
            if self.owned_category is None and self.classification not in {
                CandidateClassification.PROHIBITED_EXCLUDED,
                CandidateClassification.PARTNER_ONLY,
                CandidateClassification.EVIDENCE_PENDING_DISABLED,
            }:
                # Enabled sources must have a category
                if self.classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD:
                    raise ValueError(
                        f"Enabled source {self.source_id} must have owned_category"
                    )
            if self.owner_specification is not None:
                raise ValueError(
                    f"Non-delegated source {self.source_id} cannot have owner_specification"
                )


@dataclass(frozen=True)
class DelegatedSourceReference:
    """Reference to a source managed by another specification.
    
    Delegated sources appear in the manifest and coverage reports but have no
    executable connector profile. They are reporting metadata, not runtime
    package dependencies.
    """
    
    source_id: str
    display_name: str
    owner_specification: str
    delegation_rationale: str
    
    # Always disabled for delegated sources
    enablement_state: Literal["disabled"] = "disabled"
    
    # Always false - delegated sources cannot be enabled
    explicit_zero_request: bool = False
    
    def __post_init__(self) -> None:
        """Validate delegation invariants."""
        if self.enablement_state != "disabled":
            raise ValueError(
                f"Delegated source {self.source_id} must have enablement_state='disabled'"
            )


# ============================================================================
# Hard Exclusions
# ============================================================================

@dataclass(frozen=True)
class ExplicitZeroRequestSource:
    """Fixed exclusion that appears in manifest but never executes.
    
    LinkedIn and Naukri are non-overridable explicit zero-request exclusions.
    They remain in the manifest and reports but produce zero source requests.
    """
    
    source_id: str
    display_name: str
    exclusion_rationale: str
    
    # Always prohibited
    classification: Literal[CandidateClassification.PROHIBITED_EXCLUDED] = (
        CandidateClassification.PROHIBITED_EXCLUDED
    )
    
    # Always disabled
    enablement_state: Literal["disabled"] = "disabled"
    
    # Always true - these are explicit zero-request sources
    explicit_zero_request: Literal[True] = True
    
    def __post_init__(self) -> None:
        """Validate hard-exclusion invariants."""
        if self.classification != CandidateClassification.PROHIBITED_EXCLUDED:
            raise ValueError(
                f"Explicit zero-request source {self.source_id} must be PROHIBITED_EXCLUDED"
            )
        if self.enablement_state != "disabled":
            raise ValueError(
                f"Explicit zero-request source {self.source_id} must be disabled"
            )
        if not self.explicit_zero_request:
            raise ValueError(
                f"Explicit zero-request source {self.source_id} must have explicit_zero_request=True"
            )


# ============================================================================
# Fixed Hard Exclusions
# ============================================================================

# LinkedIn - fixed explicit zero-request exclusion
LINKEDIN_EXCLUSION = ExplicitZeroRequestSource(
    source_id="linkedin",
    display_name="LinkedIn",
    exclusion_rationale="Prohibited by project policy and technical controls",
)

# Naukri - fixed explicit zero-request exclusion
NAUKRI_EXCLUSION = ExplicitZeroRequestSource(
    source_id="naukri",
    display_name="Naukri",
    exclusion_rationale="Prohibited by project policy and technical controls",
)

# Registry of all hard exclusions
HARD_EXCLUSIONS: dict[str, ExplicitZeroRequestSource] = {
    "linkedin": LINKEDIN_EXCLUSION,
    "naukri": NAUKRI_EXCLUSION,
}


# ============================================================================
# Classification Logic
# ============================================================================

def classify_source_overlap(
    *,
    is_company_career_portal: bool = False,
    is_monthly_dataset: bool = False,
    is_periodic_opportunity_platform: bool = False,
    is_freelance_with_discrete_api: bool = False,
    is_frequent_government_api: bool = False,
) -> tuple[bool, str | None]:
    """Apply documented overlap precedence rules to determine local ownership.
    
    Returns (is_locally_owned, delegation_target_or_none).
    
    Classification precedence:
    1. Company career portals and ATS → delegated to company-career-portal-coverage
    2. Monthly datasets and periodic platforms → delegated to periodic-opportunity-source-coverage
    3. Freelance with discrete public API → locally owned as freelance_project_api
    4. Frequent government API (more than monthly) → locally owned as frequent_government_api
    5. Otherwise locally owned under appropriate category
    
    Args:
        is_company_career_portal: True if source is a company ATS or career portal
        is_monthly_dataset: True if source is a monthly open data source
        is_periodic_opportunity_platform: True if source is an on-demand opportunity platform
        is_freelance_with_discrete_api: True if freelance API exposes discrete public projects
        is_frequent_government_api: True if government API collected more than monthly
    
    Returns:
        Tuple of (is_locally_owned, delegation_specification_or_none)
    """
    # Rule 1: Company career portals delegate
    if is_company_career_portal:
        return (False, "company-career-portal-coverage")
    
    # Rule 2: Monthly datasets and periodic platforms delegate
    if is_monthly_dataset or is_periodic_opportunity_platform:
        return (False, "periodic-opportunity-source-coverage")
    
    # Rule 3: Freelance with discrete API is locally owned
    # Rule 4: Frequent government API is locally owned
    # (These don't delegate despite potential overlap)
    
    # Everything else is locally owned
    return (True, None)


def validate_classification_disjoint(
    source_id: str,
    classification: CandidateClassification,
    ownership: SourceOwnership,
) -> None:
    """Validate that classification and ownership are consistent.
    
    Ensures:
    - Delegated sources have owner_specification and no owned_category
    - Enabled sources have owned_category and no owner_specification
    - Prohibited/excluded sources have neither
    - Evidence-pending sources may have owned_category for future enablement
    
    Raises:
        ValueError: If classification and ownership are inconsistent
    """
    if classification != ownership.classification:
        raise ValueError(
            f"Source {source_id}: classification mismatch "
            f"({classification} != {ownership.classification})"
        )
    
    if classification == CandidateClassification.DELEGATED:
        if ownership.owner_specification is None:
            raise ValueError(
                f"Delegated source {source_id} missing owner_specification"
            )
        if ownership.owned_category is not None:
            raise ValueError(
                f"Delegated source {source_id} cannot have owned_category"
            )
    elif classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD:
        if ownership.owned_category is None:
            raise ValueError(
                f"Enabled source {source_id} missing owned_category"
            )
        if ownership.owner_specification is not None:
            raise ValueError(
                f"Enabled source {source_id} cannot have owner_specification"
            )
    elif classification in {
        CandidateClassification.PROHIBITED_EXCLUDED,
        CandidateClassification.PARTNER_ONLY,
    }:
        # These may have neither category nor owner
        if ownership.owner_specification is not None:
            raise ValueError(
                f"{classification} source {source_id} cannot have owner_specification"
            )


def is_hard_exclusion(source_id: str) -> bool:
    """Check if source_id is a fixed hard exclusion (LinkedIn or Naukri).
    
    Args:
        source_id: Source identifier to check
    
    Returns:
        True if source is LinkedIn or Naukri
    """
    return source_id in HARD_EXCLUSIONS


def get_hard_exclusion(source_id: str) -> ExplicitZeroRequestSource | None:
    """Get the hard exclusion record for a source, if it exists.
    
    Args:
        source_id: Source identifier
    
    Returns:
        ExplicitZeroRequestSource if source is LinkedIn or Naukri, else None
    """
    return HARD_EXCLUSIONS.get(source_id)
