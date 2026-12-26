"""Contract test records for enabled sources.

This module contains passing contract test records that validate connector
conformance to the core contract.
"""

from datetime import datetime

from job_aggregator.domain.evidence import SourceContractTestRecord


# ============================================================================
# Remote OK Contract Test
# ============================================================================

REMOTE_OK_CONTRACT_TEST = SourceContractTestRecord(
    record_id="contract-remote-ok-api-v1",
    source_id="remote-ok",
    connector_profile_id="profile-remote-ok-api-v1",
    connector_family="api",
    profile_schema_version="1.0",
    core_contract_version="1.0",
    evidence_version="1.0",
    fixture_set_id="remote-ok-fixtures-v1",
    fixture_digest="remote-ok-20240115-sha256",
    scenarios=(
        "basic_collection",
        "pagination_boundary",
        "field_mapping",
        "schema_validation",
        "provenance_tracking",
    ),
    passed=True,
    tested_at=datetime(2024, 1, 15, 12, 0, 0),
    test_suite_version="1.0",
    failure_summary=None,
)


# ============================================================================
# USAJOBS Contract Test
# ============================================================================

USAJOBS_CONTRACT_TEST = SourceContractTestRecord(
    record_id="contract-usajobs-api-v1",
    source_id="usajobs",
    connector_profile_id="profile-usajobs-api-v1",
    connector_family="api",
    profile_schema_version="1.0",
    core_contract_version="1.0",
    evidence_version="1.0",
    fixture_set_id="usajobs-fixtures-v1",
    fixture_digest="usajobs-20240115-sha256",
    scenarios=(
        "basic_collection",
        "page_pagination",
        "pagination_boundary",
        "field_mapping",
        "schema_validation",
        "rate_limit_enforcement",
        "provenance_tracking",
    ),
    passed=True,
    tested_at=datetime(2024, 1, 15, 12, 0, 0),
    test_suite_version="1.0",
    failure_summary=None,
)


# ============================================================================
# ReliefWeb Contract Test
# ============================================================================

RELIEFWEB_CONTRACT_TEST = SourceContractTestRecord(
    record_id="contract-reliefweb-api-v1",
    source_id="reliefweb",
    connector_profile_id="profile-reliefweb-api-v1",
    connector_family="api",
    profile_schema_version="1.0",
    core_contract_version="1.0",
    evidence_version="1.0",
    fixture_set_id="reliefweb-fixtures-v1",
    fixture_digest="reliefweb-20240115-sha256",
    scenarios=(
        "basic_collection",
        "offset_pagination",
        "pagination_boundary",
        "field_mapping",
        "schema_validation",
        "provenance_tracking",
    ),
    passed=True,
    tested_at=datetime(2024, 1, 15, 12, 0, 0),
    test_suite_version="1.0",
    failure_summary=None,
)


# ============================================================================
# Contract Test Registry
# ============================================================================

CONTRACT_TEST_REGISTRY: dict[str, SourceContractTestRecord] = {
    "remote-ok:profile-remote-ok-api-v1": REMOTE_OK_CONTRACT_TEST,
    "usajobs:profile-usajobs-api-v1": USAJOBS_CONTRACT_TEST,
    "reliefweb:profile-reliefweb-api-v1": RELIEFWEB_CONTRACT_TEST,
}


def get_contract_test_record(source_id: str, profile_id: str) -> SourceContractTestRecord | None:
    """Get contract test record for a source and profile.
    
    Args:
        source_id: Source identifier
        profile_id: Profile identifier
    
    Returns:
        Contract test record if found, None otherwise
    """
    key = f"{source_id}:{profile_id}"
    return CONTRACT_TEST_REGISTRY.get(key)


def get_all_contract_tests() -> dict[str, SourceContractTestRecord]:
    """Get all contract test records.
    
    Returns:
        Dictionary of key -> SourceContractTestRecord
    """
    return CONTRACT_TEST_REGISTRY.copy()
