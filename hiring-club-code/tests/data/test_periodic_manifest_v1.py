"""Tests for periodic sources manifest v1.0.0."""

import pytest

from job_aggregator.data.periodic_manifest_v1_0_0 import PERIODIC_MANIFEST_V1_0_0
from job_aggregator.domain.periodic_sources import (
    SourceOutcome,
    REQUIRED_PLATFORMS,
    REQUIRED_DATASETS,
)


def test_manifest_has_all_required_platforms():
    """Manifest must contain all 17 required platforms."""
    entry_ids = set(PERIODIC_MANIFEST_V1_0_0.entries.keys())
    assert REQUIRED_PLATFORMS.issubset(entry_ids)


def test_manifest_has_all_required_datasets():
    """Manifest must contain Canada Job Bank dataset."""
    entry_ids = set(PERIODIC_MANIFEST_V1_0_0.entries.keys())
    assert REQUIRED_DATASETS.issubset(entry_ids)


def test_manifest_has_exactly_18_entries():
    """Manifest must have exactly 18 entries (17 platforms + 1 dataset)."""
    assert len(PERIODIC_MANIFEST_V1_0_0.entries) == 18


def test_manifest_has_no_duplicate_source_ids():
    """Each source ID must appear exactly once."""
    source_ids = list(PERIODIC_MANIFEST_V1_0_0.entries.keys())
    assert len(source_ids) == len(set(source_ids))


def test_every_entry_has_valid_outcome():
    """Every entry must have a valid source outcome."""
    for entry in PERIODIC_MANIFEST_V1_0_0.entries.values():
        assert entry.outcome in SourceOutcome


def test_canada_job_bank_is_dataset():
    """Canada Job Bank must be classified as DATASET."""
    cjb = PERIODIC_MANIFEST_V1_0_0.get_entry("canada-job-bank-monthly-open-data")
    assert cjb is not None
    assert cjb.outcome == SourceOutcome.DATASET
    assert cjb.enablement_state == "enabled"
    assert cjb.access_method == "dataset_import"


def test_canada_job_bank_has_evidence():
    """Canada Job Bank must have evidence record."""
    cjb = PERIODIC_MANIFEST_V1_0_0.get_entry("canada-job-bank-monthly-open-data")
    assert cjb.evidence_record_id is not None
    assert cjb.adapter_profile_id is not None
    assert cjb.evidence_state.has_evidence is True
    assert cjb.evidence_state.is_current()


def test_link_only_platforms_have_urls():
    """Link-only platforms must have at least one URL."""
    link_only = PERIODIC_MANIFEST_V1_0_0.get_entries_by_outcome(
        SourceOutcome.LINK_ONLY_TALENT_POOL
    )
    
    assert len(link_only) > 0
    
    for entry in link_only:
        has_url = (
            len(entry.opportunity_urls) > 0 or
            len(entry.signup_urls) > 0
        )
        assert has_url, f"{entry.source_id} has no URLs"


def test_link_only_platforms_are_disabled():
    """Link-only platforms must be disabled."""
    link_only = PERIODIC_MANIFEST_V1_0_0.get_entries_by_outcome(
        SourceOutcome.LINK_ONLY_TALENT_POOL
    )
    
    for entry in link_only:
        assert entry.enablement_state == "disabled"
        assert entry.evidence_record_id is None
        assert entry.adapter_profile_id is None


def test_enabled_sources_have_evidence():
    """Enabled sources must have evidence record."""
    enabled = PERIODIC_MANIFEST_V1_0_0.get_enabled_entries()
    
    assert len(enabled) >= 1
    
    for entry in enabled:
        assert entry.evidence_record_id is not None
        assert entry.evidence_state.has_evidence is True


def test_collection_groups_assigned():
    """Sources must be assigned to collection groups."""
    # AI work platforms
    ai_work = PERIODIC_MANIFEST_V1_0_0.get_entries_by_group("ai_work_platforms")
    assert len(ai_work) >= 4
    
    # Talent networks
    talent = PERIODIC_MANIFEST_V1_0_0.get_entries_by_group("talent_networks")
    assert len(talent) >= 4
    
    # Government datasets
    datasets = PERIODIC_MANIFEST_V1_0_0.get_entries_by_group("government_datasets")
    assert len(datasets) == 1


def test_manifest_version_is_first():
    """First manifest version must have version 1.0.0 and no previous."""
    assert PERIODIC_MANIFEST_V1_0_0.manifest_version == "1.0.0"
    assert PERIODIC_MANIFEST_V1_0_0.previous_version is None


def test_manifest_has_no_removal_records():
    """First manifest version must have no removal records."""
    assert len(PERIODIC_MANIFEST_V1_0_0.removal_records) == 0


def test_outcome_distribution():
    """Verify outcome distribution in manifest."""
    outcomes = {}
    for entry in PERIODIC_MANIFEST_V1_0_0.entries.values():
        outcome = entry.outcome.value
        outcomes[outcome] = outcomes.get(outcome, 0) + 1
    
    # Should have mostly link-only (16) + 1 dataset + maybe 1 evidence-pending
    assert outcomes.get("link_only_talent_pool", 0) >= 15
    assert outcomes.get("dataset", 0) == 1


def test_platform_categories_assigned():
    """Sources must have platform categories."""
    for entry in PERIODIC_MANIFEST_V1_0_0.entries.values():
        assert entry.platform_category is not None
        assert entry.platform_category in [
            "ai_work",
            "talent_network",
            "data_work",
            "localization",
            "government_dataset",
        ]


def test_freshness_rules_configured():
    """Sources must have freshness rules configured."""
    for entry in PERIODIC_MANIFEST_V1_0_0.entries.values():
        if entry.outcome == SourceOutcome.LINK_ONLY_TALENT_POOL:
            # Link-only should have URL freshness rules
            assert entry.freshness_rules.opportunity_url_days or entry.freshness_rules.signup_url_days
        
        elif entry.outcome == SourceOutcome.DATASET:
            # Datasets should have publication freshness rules
            assert entry.freshness_rules.dataset_publication_days is not None


def test_specific_platforms_present():
    """Verify specific required platforms are present."""
    required = [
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
    ]
    
    for source_id in required:
        entry = PERIODIC_MANIFEST_V1_0_0.get_entry(source_id)
        assert entry is not None, f"Missing platform: {source_id}"


def test_urls_are_valid():
    """URLs must start with http:// or https://."""
    for entry in PERIODIC_MANIFEST_V1_0_0.entries.values():
        for url in entry.opportunity_urls:
            assert url.url.startswith(('http://', 'https://'))
        
        for url in entry.signup_urls:
            assert url.url.startswith(('http://', 'https://'))
