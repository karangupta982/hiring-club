"""Tests for manifest v1.0.0."""

import pytest

from job_aggregator.data.manifest_v1_0_0 import MANIFEST_V1_0_0
from job_aggregator.domain.source_classification import CandidateClassification
from job_aggregator.domain.manifest import CANONICAL_SOURCE_IDS


def test_manifest_has_exactly_53_entries():
    """Manifest must contain exactly 53 source entries."""
    assert len(MANIFEST_V1_0_0.entries) == 53


def test_manifest_contains_all_canonical_sources():
    """Manifest must contain all 53 canonical source IDs."""
    manifest_ids = {entry.source_id for entry in MANIFEST_V1_0_0.entries}
    assert manifest_ids == CANONICAL_SOURCE_IDS


def test_manifest_has_no_duplicate_source_ids():
    """Each source ID must appear exactly once."""
    source_ids = [entry.source_id for entry in MANIFEST_V1_0_0.entries]
    assert len(source_ids) == len(set(source_ids))


def test_every_entry_has_exactly_one_classification():
    """Every entry must have exactly one classification."""
    for entry in MANIFEST_V1_0_0.entries:
        assert entry.classification in CandidateClassification


def test_enabled_sources_have_required_references():
    """Enabled sources must have evidence, profile, and contract test references."""
    enabled = [
        e for e in MANIFEST_V1_0_0.entries
        if e.classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD
    ]
    
    assert len(enabled) >= 1, "Must have at least one enabled source"
    
    for entry in enabled:
        assert entry.evidence_record_id is not None, f"{entry.source_id} missing evidence_record_id"
        assert entry.connector_profile_id is not None, f"{entry.source_id} missing connector_profile_id"
        assert entry.contract_test_record_id is not None, f"{entry.source_id} missing contract_test_record_id"
        assert entry.enablement_state == "enabled", f"{entry.source_id} not enabled"
        assert entry.owned_category is not None, f"{entry.source_id} missing owned_category"
        assert entry.owner_specification is None, f"{entry.source_id} should not have owner_specification"


def test_delegated_sources_have_owner_specification():
    """Delegated sources must have owner_specification and no owned_category."""
    delegated = [
        e for e in MANIFEST_V1_0_0.entries
        if e.classification == CandidateClassification.DELEGATED
    ]
    
    assert len(delegated) == 2, "Must have exactly 2 delegated sources"
    
    for entry in delegated:
        assert entry.owner_specification is not None, f"{entry.source_id} missing owner_specification"
        assert entry.owned_category is None, f"{entry.source_id} should not have owned_category"
        assert entry.enablement_state == "disabled", f"{entry.source_id} should be disabled"
        assert entry.connector_profile_id is None, f"{entry.source_id} should not have connector_profile_id"


def test_canada_job_bank_is_delegated_to_periodic():
    """Canada Job Bank must be delegated to periodic-opportunity-source-coverage."""
    entry = MANIFEST_V1_0_0.get_entry("canada-job-bank-monthly-open-data")
    assert entry is not None
    assert entry.classification == CandidateClassification.DELEGATED
    assert entry.owner_specification == "periodic-opportunity-source-coverage"


def test_gupy_ats_is_delegated_to_company():
    """Gupy ATS must be delegated to company-career-portal-coverage."""
    entry = MANIFEST_V1_0_0.get_entry("gupy-ats")
    assert entry is not None
    assert entry.classification == CandidateClassification.DELEGATED
    assert entry.owner_specification == "company-career-portal-coverage"


def test_linkedin_is_prohibited_with_explicit_zero_request():
    """LinkedIn must be prohibited with explicit_zero_request=True."""
    entry = MANIFEST_V1_0_0.get_entry("linkedin")
    assert entry is not None
    assert entry.classification == CandidateClassification.PROHIBITED_EXCLUDED
    assert entry.explicit_zero_request is True
    assert entry.enablement_state == "disabled"
    assert entry.connector_profile_id is None


def test_naukri_is_prohibited_with_explicit_zero_request():
    """Naukri must be prohibited with explicit_zero_request=True."""
    entry = MANIFEST_V1_0_0.get_entry("naukri")
    assert entry is not None
    assert entry.classification == CandidateClassification.PROHIBITED_EXCLUDED
    assert entry.explicit_zero_request is True
    assert entry.enablement_state == "disabled"
    assert entry.connector_profile_id is None


def test_non_enabled_sources_have_no_connector_profiles():
    """Non-enabled sources must not have connector profiles."""
    non_enabled = [
        e for e in MANIFEST_V1_0_0.entries
        if e.classification != CandidateClassification.ENABLED_WITH_VERIFIED_METHOD
    ]
    
    for entry in non_enabled:
        assert entry.connector_profile_id is None, (
            f"{entry.source_id} ({entry.classification}) should not have connector_profile_id"
        )
        assert entry.contract_test_record_id is None, (
            f"{entry.source_id} ({entry.classification}) should not have contract_test_record_id"
        )


def test_manifest_version_is_first_version():
    """First manifest version must have version 1.0.0 and no previous version."""
    assert MANIFEST_V1_0_0.manifest_version == "1.0.0"
    assert MANIFEST_V1_0_0.previous_version is None


def test_manifest_has_no_removal_records():
    """First manifest version must have no removal records."""
    assert len(MANIFEST_V1_0_0.removal_records) == 0


def test_enabled_sources_have_known_ids():
    """Verify the specific enabled sources in v1.0.0."""
    enabled_ids = {
        e.source_id for e in MANIFEST_V1_0_0.entries
        if e.classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD
    }
    
    expected_enabled = {"remote-ok", "usajobs", "reliefweb"}
    assert enabled_ids == expected_enabled
