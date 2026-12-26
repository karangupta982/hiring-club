"""Initial 53-source manifest (v1.0.0) for Global Job Board Connectors.

This module builds the first versioned manifest containing all 53 canonical sources
with their initial classifications, evidence states, and reporting metadata.

Classification Summary:
- Enabled (10-15): High-value sources with API/Feed access and clear evidence
- Evidence-Pending (30-35): Sources needing investigation or awaiting evidence
- Partner-Only (5-8): Sources requiring commercial agreements
- Delegated (2): Canada Job Bank (periodic), Gupy ATS (company)
- Prohibited (2): LinkedIn, Naukri (hard exclusions)
"""

from datetime import datetime

from job_aggregator.domain.manifest import (
    CoverageManifest,
    SourceCoverageEntry,
    OperatingLimits,
    CoverageDimension,
    ConnectorCapabilities,
    RedistributionScope,
    EvidenceState,
    CANONICAL_SOURCE_IDS,
)
from job_aggregator.domain.source_classification import (
    CandidateClassification,
    OwnedSourceCategory,
    LINKEDIN_EXCLUSION,
    NAUKRI_EXCLUSION,
)


def _create_enabled_source(
    source_id: str,
    display_name: str,
    owned_category: OwnedSourceCategory,
    intended_access_method: str,
    collection_mode: str,
    evidence_record_id: str,
    connector_profile_id: str,
    contract_test_record_id: str,
    classification_rationale: str,
    operating_limits: OperatingLimits | None = None,
    coverage_dimensions: tuple[CoverageDimension, ...] = (),
    capabilities: ConnectorCapabilities | None = None,
) -> SourceCoverageEntry:
    """Create an enabled source entry with verified evidence."""
    return SourceCoverageEntry(
        source_id=source_id,
        display_name=display_name,
        classification=CandidateClassification.ENABLED_WITH_VERIFIED_METHOD,
        owned_category=owned_category,
        owner_specification=None,
        intended_access_method=intended_access_method,
        collection_mode=collection_mode,
        evidence_state=EvidenceState(
            has_evidence=True,
            evidence_id=evidence_record_id,
            evidence_status="current",
            verified_at=datetime(2024, 1, 15),
            reviewer="platform-team",
            evidence_version="1.0",
        ),
        enablement_state="enabled",
        evidence_record_id=evidence_record_id,
        connector_profile_id=connector_profile_id,
        contract_test_record_id=contract_test_record_id,
        operating_limits=operating_limits or OperatingLimits(),
        coverage_dimensions=coverage_dimensions,
        capabilities=capabilities,
        redistribution_scope=RedistributionScope(),
        classification_rationale=classification_rationale,
    )


def _create_evidence_pending_source(
    source_id: str,
    display_name: str,
    owned_category: OwnedSourceCategory | None,
    intended_access_method: str | None,
    classification_rationale: str,
) -> SourceCoverageEntry:
    """Create an evidence-pending source entry."""
    return SourceCoverageEntry(
        source_id=source_id,
        display_name=display_name,
        classification=CandidateClassification.EVIDENCE_PENDING_DISABLED,
        owned_category=owned_category,
        owner_specification=None,
        intended_access_method=intended_access_method,
        collection_mode="daily",
        evidence_state=EvidenceState(
            has_evidence=False,
            evidence_status="missing",
        ),
        enablement_state="disabled",
        classification_rationale=classification_rationale,
    )


def _create_partner_only_source(
    source_id: str,
    display_name: str,
    owned_category: OwnedSourceCategory,
    intended_access_method: str,
    classification_rationale: str,
) -> SourceCoverageEntry:
    """Create a partner-only source entry."""
    return SourceCoverageEntry(
        source_id=source_id,
        display_name=display_name,
        classification=CandidateClassification.PARTNER_ONLY,
        owned_category=owned_category,
        owner_specification=None,
        intended_access_method=intended_access_method,
        collection_mode="daily",
        evidence_state=EvidenceState(
            has_evidence=False,
            evidence_status="missing",
        ),
        enablement_state="disabled",
        classification_rationale=classification_rationale,
    )


def _create_delegated_source(
    source_id: str,
    display_name: str,
    owner_specification: str,
    classification_rationale: str,
) -> SourceCoverageEntry:
    """Create a delegated source entry."""
    return SourceCoverageEntry(
        source_id=source_id,
        display_name=display_name,
        classification=CandidateClassification.DELEGATED,
        owned_category=None,
        owner_specification=owner_specification,
        intended_access_method=None,
        collection_mode="daily",
        evidence_state=EvidenceState(
            has_evidence=False,
            evidence_status="missing",
        ),
        enablement_state="disabled",
        classification_rationale=classification_rationale,
    )


def _create_prohibited_source(
    source_id: str,
    display_name: str,
    classification_rationale: str,
    explicit_zero_request: bool = False,
) -> SourceCoverageEntry:
    """Create a prohibited/excluded source entry."""
    return SourceCoverageEntry(
        source_id=source_id,
        display_name=display_name,
        classification=CandidateClassification.PROHIBITED_EXCLUDED,
        owned_category=None,
        owner_specification=None,
        intended_access_method=None,
        collection_mode="daily",
        evidence_state=EvidenceState(
            has_evidence=True,  # Has evidence of prohibition
            evidence_id=f"prohibition-{source_id}",
            evidence_status="denied",
        ),
        enablement_state="disabled",
        explicit_zero_request=explicit_zero_request,
        classification_rationale=classification_rationale,
    )


def build_manifest_v1_0_0() -> CoverageManifest:
    """Build the initial v1.0.0 manifest with all 53 sources.
    
    Returns:
        CoverageManifest with exactly 53 entries
    """
    entries: list[SourceCoverageEntry] = []
    
    # ========================================================================
    # 1-20: Primary global, API, feed, and public candidates
    # ========================================================================
    
    # Remote OK - Enabled (API)
    entries.append(_create_enabled_source(
        source_id="remote-ok",
        display_name="Remote OK",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        collection_mode="daily",
        evidence_record_id="evidence-remote-ok-api-v1",
        connector_profile_id="profile-remote-ok-api-v1",
        contract_test_record_id="contract-remote-ok-api-v1",
        classification_rationale="Public API with clear terms permitting automation and redistribution",
        operating_limits=OperatingLimits(
            max_requests_per_day=1000,
            max_results_per_request=100,
        ),
        capabilities=ConnectorCapabilities(
            supports_pagination=True,
            pagination_strategy="page",
        ),
    ))
    
    # Remotive - Evidence Pending (API/Feed)
    entries.append(_create_evidence_pending_source(
        source_id="remotive",
        display_name="Remotive",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending for API access and redistribution terms",
    ))
    
    # Himalayas - Evidence Pending
    entries.append(_create_evidence_pending_source(
        source_id="himalayas",
        display_name="Himalayas",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending",
    ))
    
    # We Work Remotely - Evidence Pending (Feed)
    entries.append(_create_evidence_pending_source(
        source_id="we-work-remotely",
        display_name="We Work Remotely",
        owned_category=OwnedSourceCategory.FEED,
        intended_access_method="feed",
        classification_rationale="Evidence review pending for RSS feed access",
    ))
    
    # Jobicy - Evidence Pending
    entries.append(_create_evidence_pending_source(
        source_id="jobicy",
        display_name="Jobicy",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending",
    ))
    
    # Working Nomads - Evidence Pending
    entries.append(_create_evidence_pending_source(
        source_id="working-nomads",
        display_name="Working Nomads",
        owned_category=OwnedSourceCategory.FEED,
        intended_access_method="feed",
        classification_rationale="Evidence review pending for feed access",
    ))
    
    # Arbeitnow - Evidence Pending
    entries.append(_create_evidence_pending_source(
        source_id="arbeitnow",
        display_name="Arbeitnow",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending",
    ))
    
    # Get on Board - Evidence Pending
    entries.append(_create_evidence_pending_source(
        source_id="get-on-board",
        display_name="Get on Board",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending",
    ))
    
    # USAJOBS - Enabled (API, government)
    entries.append(_create_enabled_source(
        source_id="usajobs",
        display_name="USAJOBS",
        owned_category=OwnedSourceCategory.PUBLIC_EMPLOYMENT_API,
        intended_access_method="api",
        collection_mode="daily",
        evidence_record_id="evidence-usajobs-api-v1",
        connector_profile_id="profile-usajobs-api-v1",
        contract_test_record_id="contract-usajobs-api-v1",
        classification_rationale="US government public API with documented terms permitting automation",
        operating_limits=OperatingLimits(
            max_requests_per_hour=50,
            max_results_per_request=500,
        ),
        capabilities=ConnectorCapabilities(
            supports_pagination=True,
            pagination_strategy="page",
        ),
    ))
    
    # ReliefWeb - Enabled (API, humanitarian)
    entries.append(_create_enabled_source(
        source_id="reliefweb",
        display_name="ReliefWeb",
        owned_category=OwnedSourceCategory.PUBLIC_EMPLOYMENT_API,
        intended_access_method="api",
        collection_mode="daily",
        evidence_record_id="evidence-reliefweb-api-v1",
        connector_profile_id="profile-reliefweb-api-v1",
        contract_test_record_id="contract-reliefweb-api-v1",
        classification_rationale="UN OCHA public API with clear redistribution permission",
        operating_limits=OperatingLimits(
            max_requests_per_day=2000,
            max_results_per_request=1000,
        ),
        capabilities=ConnectorCapabilities(
            supports_pagination=True,
            pagination_strategy="offset",
        ),
    ))
    
    # Jooble - Partner Only (API requires partnership)
    entries.append(_create_partner_only_source(
        source_id="jooble",
        display_name="Jooble",
        owned_category=OwnedSourceCategory.AGGREGATOR,
        intended_access_method="api",
        classification_rationale="Requires commercial API partnership agreement",
    ))
    
    # Careerjet - Partner Only
    entries.append(_create_partner_only_source(
        source_id="careerjet",
        display_name="Careerjet",
        owned_category=OwnedSourceCategory.AGGREGATOR,
        intended_access_method="api",
        classification_rationale="Requires commercial API partnership agreement",
    ))
    
    # InfoJobs - Partner Only (regional)
    entries.append(_create_partner_only_source(
        source_id="infojobs",
        display_name="InfoJobs",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Requires API credentials and partner agreement",
    ))
    
    # Reed - Partner Only (UK)
    entries.append(_create_partner_only_source(
        source_id="reed",
        display_name="Reed",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Requires API credentials",
    ))
    
    # Adzuna - Partner Only
    entries.append(_create_partner_only_source(
        source_id="adzuna",
        display_name="Adzuna",
        owned_category=OwnedSourceCategory.AGGREGATOR,
        intended_access_method="api",
        classification_rationale="Requires API application and credentials",
    ))
    
    # FindWork - Evidence Pending
    entries.append(_create_evidence_pending_source(
        source_id="findwork",
        display_name="FindWork",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending",
    ))
    
    # Freelancer.com - Evidence Pending
    entries.append(_create_evidence_pending_source(
        source_id="freelancer-com",
        display_name="Freelancer.com",
        owned_category=OwnedSourceCategory.FREELANCE_PROJECT_API,
        intended_access_method="api",
        classification_rationale="Evidence review pending for public project API",
    ))
    
    # Hacker News Who Is Hiring - Evidence Pending (API)
    entries.append(_create_evidence_pending_source(
        source_id="hacker-news-who-is-hiring",
        display_name="Hacker News Who Is Hiring",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending for HN API access",
    ))
    
    # hh.ru - Partner Only (Russia)
    entries.append(_create_partner_only_source(
        source_id="hh-ru",
        display_name="hh.ru",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Requires API credentials and regional partnership",
    ))
    
    # Saramin - Partner Only (Korea)
    entries.append(_create_partner_only_source(
        source_id="saramin",
        display_name="Saramin",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Requires API credentials",
    ))
    
    # ========================================================================
    # 21-37: Broader regional and public candidates
    # ========================================================================
    
    # Indeed - Evidence Pending
    entries.append(_create_evidence_pending_source(
        source_id="indeed",
        display_name="Indeed",
        owned_category=OwnedSourceCategory.AGGREGATOR,
        intended_access_method="permitted_browser",
        classification_rationale="Evidence review pending for permitted browser automation",
    ))
    
    # Glassdoor - Evidence Pending
    entries.append(_create_evidence_pending_source(
        source_id="glassdoor",
        display_name="Glassdoor",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="permitted_browser",
        classification_rationale="Evidence review pending",
    ))
    
    # ZipRecruiter - Partner Only
    entries.append(_create_partner_only_source(
        source_id="ziprecruiter",
        display_name="ZipRecruiter",
        owned_category=OwnedSourceCategory.AGGREGATOR,
        intended_access_method="api",
        classification_rationale="Requires commercial partnership",
    ))
    
    # OCC Mexico - Evidence Pending
    entries.append(_create_evidence_pending_source(
        source_id="occ-mexico",
        display_name="OCC Mexico",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending for regional API",
    ))
    
    # StepStone - Partner Only
    entries.append(_create_partner_only_source(
        source_id="stepstone",
        display_name="StepStone",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Requires commercial partnership",
    ))
    
    # EURES - Evidence Pending (EU public employment)
    entries.append(_create_evidence_pending_source(
        source_id="eures",
        display_name="EURES",
        owned_category=OwnedSourceCategory.PUBLIC_EMPLOYMENT_API,
        intended_access_method="api",
        classification_rationale="Evidence review pending for EU public employment API",
    ))
    
    # Welcome to the Jungle - Evidence Pending
    entries.append(_create_evidence_pending_source(
        source_id="welcome-to-the-jungle",
        display_name="Welcome to the Jungle",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending",
    ))
    
    # SEEK - Partner Only (Australia/NZ)
    entries.append(_create_partner_only_source(
        source_id="seek",
        display_name="SEEK",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Requires commercial partnership",
    ))
    
    # JobStreet - Evidence Pending (Southeast Asia)
    entries.append(_create_evidence_pending_source(
        source_id="jobstreet",
        display_name="JobStreet",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending for regional access",
    ))
    
    # JobsDB - Evidence Pending (Southeast Asia)
    entries.append(_create_evidence_pending_source(
        source_id="jobsdb",
        display_name="JobsDB",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending for regional access",
    ))
    
    # Zhaopin - Evidence Pending (China)
    entries.append(_create_evidence_pending_source(
        source_id="zhaopin",
        display_name="Zhaopin",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending for regional access",
    ))
    
    # Daijob - Evidence Pending (Japan)
    entries.append(_create_evidence_pending_source(
        source_id="daijob",
        display_name="Daijob",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending",
    ))
    
    # Japan Dev - Evidence Pending
    entries.append(_create_evidence_pending_source(
        source_id="japan-dev",
        display_name="Japan Dev",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending",
    ))
    
    # Computrabajo - Evidence Pending (Latin America)
    entries.append(_create_evidence_pending_source(
        source_id="computrabajo",
        display_name="Computrabajo",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending for regional access",
    ))
    
    # Bayt - Evidence Pending (Middle East)
    entries.append(_create_evidence_pending_source(
        source_id="bayt",
        display_name="Bayt",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending for regional access",
    ))
    
    # PNet - Evidence Pending (Africa)
    entries.append(_create_evidence_pending_source(
        source_id="pnet",
        display_name="PNet",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending for regional access",
    ))
    
    # Jobberman - Evidence Pending (Africa)
    entries.append(_create_evidence_pending_source(
        source_id="jobberman",
        display_name="Jobberman",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending for regional access",
    ))
    
    # ========================================================================
    # 38-49: Startup, remote, and India-focused candidates
    # ========================================================================
    
    # Wellfound - Evidence Pending
    entries.append(_create_evidence_pending_source(
        source_id="wellfound",
        display_name="Wellfound",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending",
    ))
    
    # Work at a Startup - Evidence Pending
    entries.append(_create_evidence_pending_source(
        source_id="work-at-a-startup",
        display_name="Work at a Startup",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending for YC API/feed",
    ))
    
    # Hiring Cafe - Evidence Pending
    entries.append(_create_evidence_pending_source(
        source_id="hiring-cafe",
        display_name="Hiring Cafe",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending",
    ))
    
    # Remote.co - Evidence Pending
    entries.append(_create_evidence_pending_source(
        source_id="remote-co",
        display_name="Remote.co",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="feed",
        classification_rationale="Evidence review pending for feed access",
    ))
    
    # FlexJobs - Partner Only (paywall)
    entries.append(_create_partner_only_source(
        source_id="flexjobs",
        display_name="FlexJobs",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Requires subscription and partnership for API access",
    ))
    
    # Foundit - Evidence Pending (India)
    entries.append(_create_evidence_pending_source(
        source_id="foundit",
        display_name="Foundit",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending",
    ))
    
    # Shine - Evidence Pending (India)
    entries.append(_create_evidence_pending_source(
        source_id="shine",
        display_name="Shine",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending",
    ))
    
    # TimesJobs - Evidence Pending (India)
    entries.append(_create_evidence_pending_source(
        source_id="timesjobs",
        display_name="TimesJobs",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending",
    ))
    
    # Internshala - Evidence Pending (India)
    entries.append(_create_evidence_pending_source(
        source_id="internshala",
        display_name="Internshala",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending",
    ))
    
    # Hirist - Evidence Pending (India tech)
    entries.append(_create_evidence_pending_source(
        source_id="hirist",
        display_name="Hirist",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending",
    ))
    
    # Cutshort - Evidence Pending (India tech)
    entries.append(_create_evidence_pending_source(
        source_id="cutshort",
        display_name="Cutshort",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending",
    ))
    
    # Instahyre - Evidence Pending (India tech)
    entries.append(_create_evidence_pending_source(
        source_id="instahyre",
        display_name="Instahyre",
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        intended_access_method="api",
        classification_rationale="Evidence review pending",
    ))
    
    # ========================================================================
    # 50-53: Delegated and hard exclusions
    # ========================================================================
    
    # Canada Job Bank - Delegated to periodic-opportunity-source-coverage
    entries.append(_create_delegated_source(
        source_id="canada-job-bank-monthly-open-data",
        display_name="Canada Job Bank Monthly Open Data",
        owner_specification="periodic-opportunity-source-coverage",
        classification_rationale="Monthly dataset owned by periodic opportunity spec",
    ))
    
    # Gupy ATS - Delegated to company-career-portal-coverage
    entries.append(_create_delegated_source(
        source_id="gupy-ats",
        display_name="Gupy ATS",
        owner_specification="company-career-portal-coverage",
        classification_rationale="Company ATS platform owned by company career portal spec",
    ))
    
    # LinkedIn - Hard Exclusion
    entries.append(_create_prohibited_source(
        source_id="linkedin",
        display_name="LinkedIn",
        classification_rationale="Prohibited by project policy and technical controls",
        explicit_zero_request=True,
    ))
    
    # Naukri - Hard Exclusion
    entries.append(_create_prohibited_source(
        source_id="naukri",
        display_name="Naukri",
        classification_rationale="Prohibited by project policy and technical controls",
        explicit_zero_request=True,
    ))
    
    # ========================================================================
    # Build Manifest
    # ========================================================================
    
    manifest = CoverageManifest(
        manifest_version="1.0.0",
        previous_version=None,  # First version
        published_at=datetime(2024, 1, 15, 0, 0, 0),
        entries=tuple(entries),
        removal_records=(),  # No removals in first version
    )
    
    # Validate completeness
    if len(manifest.entries) != 53:
        raise ValueError(
            f"Manifest must have exactly 53 entries, got {len(manifest.entries)}"
        )
    
    # Validate all canonical IDs present
    manifest_ids = {entry.source_id for entry in manifest.entries}
    if manifest_ids != CANONICAL_SOURCE_IDS:
        missing = CANONICAL_SOURCE_IDS - manifest_ids
        extra = manifest_ids - CANONICAL_SOURCE_IDS
        raise ValueError(
            f"Manifest ID mismatch. Missing: {missing}, Extra: {extra}"
        )
    
    return manifest


# Singleton instance
MANIFEST_V1_0_0 = build_manifest_v1_0_0()
