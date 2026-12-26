"""Initial periodic sources manifest (v1.0.0).

This module builds the first versioned manifest containing:
- 17 required periodic opportunity platforms
- 1 required government dataset (Canada Job Bank)
"""

from datetime import datetime, date, timedelta

from job_aggregator.domain.periodic_sources import (
    CanonicalSourceManifest,
    SourceEntry,
    SourceOutcome,
    OperatingLimits,
    FreshnessRules,
    VerifiedURL,
    EvidenceState,
)


def _create_link_only_platform(
    source_id: str,
    display_name: str,
    platform_category: str,
    opportunity_url: str | None = None,
    signup_url: str | None = None,
    classification_rationale: str = "",
    collection_groups: tuple[str, ...] = (),
) -> SourceEntry:
    """Create a link-only talent platform entry."""
    urls = []
    if opportunity_url:
        urls.append(VerifiedURL(
            url=opportunity_url,
            url_type="opportunity",
            verified_at=datetime.now(),
        ))
    
    signup_urls = []
    if signup_url:
        signup_urls.append(VerifiedURL(
            url=signup_url,
            url_type="signup",
            verified_at=datetime.now(),
        ))
    
    return SourceEntry(
        source_id=source_id,
        display_name=display_name,
        outcome=SourceOutcome.LINK_ONLY_TALENT_POOL,
        classification_rationale=classification_rationale,
        evidence_review_date=None,
        enablement_state="disabled",
        evidence_state=EvidenceState(
            has_evidence=False,
            evidence_status="missing",
        ),
        access_method=None,
        collection_mode="on_demand",
        opportunity_urls=tuple(urls),
        signup_urls=tuple(signup_urls),
        freshness_rules=FreshnessRules(
            opportunity_url_days=90,
            signup_url_days=90,
        ),
        collection_groups=collection_groups,
        platform_category=platform_category,
    )


def _create_evidence_pending_platform(
    source_id: str,
    display_name: str,
    platform_category: str,
    access_method: str | None = None,
    classification_rationale: str = "",
    collection_groups: tuple[str, ...] = (),
) -> SourceEntry:
    """Create an evidence-pending platform entry."""
    return SourceEntry(
        source_id=source_id,
        display_name=display_name,
        outcome=SourceOutcome.EVIDENCE_PENDING,
        classification_rationale=classification_rationale,
        evidence_review_date=None,
        enablement_state="disabled",
        evidence_state=EvidenceState(
            has_evidence=False,
            evidence_status="missing",
        ),
        access_method=access_method,
        collection_mode="on_demand",
        collection_groups=collection_groups,
        platform_category=platform_category,
    )


def _create_dataset_source(
    source_id: str,
    display_name: str,
    evidence_record_id: str,
    adapter_profile_id: str,
    classification_rationale: str,
    operating_limits: OperatingLimits | None = None,
) -> SourceEntry:
    """Create an enabled dataset source entry."""
    return SourceEntry(
        source_id=source_id,
        display_name=display_name,
        outcome=SourceOutcome.DATASET,
        classification_rationale=classification_rationale,
        evidence_review_date=date.today(),
        enablement_state="enabled",
        evidence_state=EvidenceState(
            has_evidence=True,
            evidence_id=evidence_record_id,
            evidence_status="current",
            verified_at=datetime.now(),
            review_due_at=datetime.now() + timedelta(days=365),
            reviewer="platform-team",
            evidence_version="1.0",
        ),
        access_method="dataset_import",
        collection_mode="monthly",
        operating_limits=operating_limits or OperatingLimits(),
        freshness_rules=FreshnessRules(
            dataset_publication_days=45,  # Monthly + 2 week buffer
            evidence_review_days=365,
        ),
        collection_groups=("government_datasets",),
        evidence_record_id=evidence_record_id,
        adapter_profile_id=adapter_profile_id,
        platform_category="government_dataset",
    )


def build_periodic_manifest_v1_0_0() -> CanonicalSourceManifest:
    """Build the initial v1.0.0 periodic sources manifest.
    
    Returns:
        CanonicalSourceManifest with 18 sources (17 platforms + 1 dataset)
    """
    entries = {}
    
    # ========================================================================
    # AI Work Platforms (5)
    # ========================================================================
    
    # Outlier - Link Only
    entries["outlier"] = _create_link_only_platform(
        source_id="outlier",
        display_name="Outlier",
        platform_category="ai_work",
        opportunity_url="https://outlier.ai/",
        signup_url="https://outlier.ai/join",
        classification_rationale="Talent pool with invitation-only projects, no public listing API",
        collection_groups=("ai_work_platforms",),
    )
    
    # DataAnnotation - Link Only
    entries["data-annotation"] = _create_link_only_platform(
        source_id="data-annotation",
        display_name="DataAnnotation",
        platform_category="ai_work",
        opportunity_url="https://www.dataannotation.tech/",
        signup_url="https://www.dataannotation.tech/apply",
        classification_rationale="AI training data platform with application-based access",
        collection_groups=("ai_work_platforms",),
    )
    
    # Alignerr - Link Only
    entries["alignerr"] = _create_link_only_platform(
        source_id="alignerr",
        display_name="Alignerr",
        platform_category="ai_work",
        signup_url="https://alignerr.com/",
        classification_rationale="AI alignment work platform requiring signup",
        collection_groups=("ai_work_platforms",),
    )
    
    # Mindrift - Link Only
    entries["mindrift"] = _create_link_only_platform(
        source_id="mindrift",
        display_name="Mindrift",
        platform_category="ai_work",
        signup_url="https://www.mindrift.ai/",
        classification_rationale="AI training platform with account-based access",
        collection_groups=("ai_work_platforms",),
    )
    
    # Turing - Link Only
    entries["turing"] = _create_link_only_platform(
        source_id="turing",
        display_name="Turing",
        platform_category="ai_work",
        opportunity_url="https://www.turing.com/jobs",
        signup_url="https://www.turing.com/developers",
        classification_rationale="Talent network with account-based job matching",
        collection_groups=("ai_work_platforms", "talent_networks"),
    )
    
    # ========================================================================
    # Talent Networks (5)
    # ========================================================================
    
    # Toptal - Link Only
    entries["toptal"] = _create_link_only_platform(
        source_id="toptal",
        display_name="Toptal",
        platform_category="talent_network",
        opportunity_url="https://www.toptal.com/",
        signup_url="https://www.toptal.com/talent/apply",
        classification_rationale="Exclusive talent network with vetting process",
        collection_groups=("talent_networks",),
    )
    
    # Arc - Link Only
    entries["arc"] = _create_link_only_platform(
        source_id="arc",
        display_name="Arc",
        platform_category="talent_network",
        opportunity_url="https://arc.dev/",
        signup_url="https://arc.dev/developer",
        classification_rationale="Developer talent network with matching system",
        collection_groups=("talent_networks",),
    )
    
    # Lemon.io - Link Only
    entries["lemon-io"] = _create_link_only_platform(
        source_id="lemon-io",
        display_name="Lemon.io",
        platform_category="talent_network",
        opportunity_url="https://lemon.io/",
        signup_url="https://lemon.io/for-developers",
        classification_rationale="Vetted developer network with private matching",
        collection_groups=("talent_networks",),
    )
    
    # Braintrust - Evidence Pending (potential API)
    entries["braintrust"] = _create_evidence_pending_platform(
        source_id="braintrust",
        display_name="Braintrust",
        platform_category="talent_network",
        access_method="api",
        classification_rationale="Evidence review pending for public API access",
        collection_groups=("talent_networks",),
    )
    
    # Surge AI - Link Only
    entries["surge-ai"] = _create_link_only_platform(
        source_id="surge-ai",
        display_name="Surge AI",
        platform_category="ai_work",
        opportunity_url="https://www.surgehq.ai/",
        signup_url="https://www.surgehq.ai/join",
        classification_rationale="AI labeling platform with application process",
        collection_groups=("ai_work_platforms",),
    )
    
    # ========================================================================
    # Data Work Platforms (3)
    # ========================================================================
    
    # OpenTrain AI - Link Only
    entries["opentrain-ai"] = _create_link_only_platform(
        source_id="opentrain-ai",
        display_name="OpenTrain AI",
        platform_category="data_work",
        signup_url="https://www.opentrain.ai/",
        classification_rationale="AI training platform requiring signup",
        collection_groups=("data_work_platforms",),
    )
    
    # Begun - Link Only
    entries["begun"] = _create_link_only_platform(
        source_id="begun",
        display_name="Begun",
        platform_category="data_work",
        signup_url="https://www.begun.ai/",
        classification_rationale="Data annotation platform with account access",
        collection_groups=("data_work_platforms",),
    )
    
    # OneForma - Link Only
    entries["oneforma"] = _create_link_only_platform(
        source_id="oneforma",
        display_name="OneForma",
        platform_category="data_work",
        opportunity_url="https://www.oneforma.com/",
        signup_url="https://www.oneforma.com/register",
        classification_rationale="Multilingual data work platform with registration",
        collection_groups=("data_work_platforms",),
    )
    
    # ========================================================================
    # Localization Platforms (4)
    # ========================================================================
    
    # Appen/CrowdGen - Link Only
    entries["appen-crowdgen"] = _create_link_only_platform(
        source_id="appen-crowdgen",
        display_name="Appen/CrowdGen",
        platform_category="localization",
        opportunity_url="https://appen.com/",
        signup_url="https://connect.appen.com/qrp/public/jobs",
        classification_rationale="Crowdsourcing platform with account-based projects",
        collection_groups=("localization_platforms",),
    )
    
    # TELUS AI Community - Link Only
    entries["telus-ai-community"] = _create_link_only_platform(
        source_id="telus-ai-community",
        display_name="TELUS AI Community",
        platform_category="localization",
        opportunity_url="https://www.telusinternational.com/",
        signup_url="https://www.telusinternational.com/careers/ai-community",
        classification_rationale="AI data services with community membership",
        collection_groups=("localization_platforms",),
    )
    
    # RWS TrainAI - Link Only
    entries["rws-trainai"] = _create_link_only_platform(
        source_id="rws-trainai",
        display_name="RWS TrainAI",
        platform_category="localization",
        signup_url="https://www.rws.com/trainai/",
        classification_rationale="Linguistic AI training with registration",
        collection_groups=("localization_platforms",),
    )
    
    # Welocalize - Link Only
    entries["welocalize"] = _create_link_only_platform(
        source_id="welocalize",
        display_name="Welocalize",
        platform_category="localization",
        opportunity_url="https://www.welocalize.com/",
        signup_url="https://www.welocalize.com/careers/",
        classification_rationale="Localization services with contractor application",
        collection_groups=("localization_platforms",),
    )
    
    # ========================================================================
    # Government Datasets (1)
    # ========================================================================
    
    # Canada Job Bank Monthly Open Data - ENABLED
    entries["canada-job-bank-monthly-open-data"] = _create_dataset_source(
        source_id="canada-job-bank-monthly-open-data",
        display_name="Canada Job Bank Monthly Open Data",
        evidence_record_id="evidence-canada-job-bank-dataset-v1",
        adapter_profile_id="adapter-canada-job-bank-dataset-v1",
        classification_rationale="Government open data with monthly publication and clear redistribution terms",
        operating_limits=OperatingLimits(
            max_records_per_import=1000000,  # 1M records per import
            timeout_seconds=300,
        ),
    )
    
    # ========================================================================
    # Build Manifest
    # ========================================================================
    
    manifest = CanonicalSourceManifest(
        manifest_version="1.0.0",
        effective_date=date.today(),
        previous_version=None,
        entries=entries,
        removal_records=(),
        content_hash="periodic-manifest-v1-0-0-20250101",
    )
    
    # Validate completeness
    if len(manifest.entries) != 18:
        raise ValueError(
            f"Manifest must have exactly 18 entries (17 platforms + 1 dataset), "
            f"got {len(manifest.entries)}"
        )
    
    return manifest


# Singleton instance
PERIODIC_MANIFEST_V1_0_0 = build_periodic_manifest_v1_0_0()
