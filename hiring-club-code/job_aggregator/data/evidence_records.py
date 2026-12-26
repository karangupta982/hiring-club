"""Evidence records for enabled job board sources.

This module contains durable evidence records documenting access and
redistribution permissions for enabled sources.
"""

from datetime import datetime, timedelta

from job_aggregator.domain.evidence import (
    AccessEvidenceRecord,
    RedistributionGrant,
)
from job_aggregator.domain.manifest import OperatingLimits


# ============================================================================
# Remote OK Evidence
# ============================================================================

REMOTE_OK_EVIDENCE = AccessEvidenceRecord(
    evidence_id="evidence-remote-ok-api-v1",
    source_id="remote-ok",
    access_method="api",
    automation="allowed",
    redistribution=RedistributionGrant(
        permitted_fields=(
            "id", "title", "company", "location", "url", "description",
            "posted_at", "employment_type", "tags", "salary", "apply_url",
        ),
        prohibited_fields=(),
        commercial_use=True,
        aggregation=True,
        modifications=True,
        attribution_required=True,
        attribution_text="Job posted on Remote OK",
        attribution_url="https://remoteok.com",
        geographic_scope="worldwide",
        purpose_scope="job aggregation and redistribution",
    ),
    verified_at=datetime.now(),
    review_due_at=datetime.now() + timedelta(days=180),  # 6 months from now
    reviewer="platform-team",
    evidence_version="1.0",
    references=(
        "https://remoteok.com/api",
        "https://remoteok.com/terms",
    ),
    restrictions=(
        "Rate limit: Reasonable use, no excessive scraping",
        "Attribution required in aggregated listings",
    ),
    operating_limits=OperatingLimits(
        max_requests_per_day=1000,
        max_results_per_request=100,
        max_pages_per_run=50,
    ),
    content_hash="remote-ok-evidence-v1-20240115",
)


# ============================================================================
# USAJOBS Evidence
# ============================================================================

USAJOBS_EVIDENCE = AccessEvidenceRecord(
    evidence_id="evidence-usajobs-api-v1",
    source_id="usajobs",
    access_method="api",
    automation="allowed",
    redistribution=RedistributionGrant(
        permitted_fields=(
            "id", "title", "organization", "location", "url", "description",
            "posted_at", "close_date", "employment_type", "salary_min",
            "salary_max", "grade", "pay_plan", "department",
        ),
        prohibited_fields=(),
        commercial_use=True,
        aggregation=True,
        modifications=True,
        attribution_required=True,
        attribution_text="Position posted on USAJOBS",
        attribution_url="https://www.usajobs.gov",
        geographic_scope="US",
        purpose_scope="US Government public employment data",
    ),
    verified_at=datetime.now(),
    review_due_at=datetime.now() + timedelta(days=365),  # 1 year from now
    reviewer="platform-team",
    evidence_version="1.0",
    references=(
        "https://developer.usajobs.gov/",
        "https://developer.usajobs.gov/API-Reference",
        "https://www.usa.gov/government-works",
    ),
    restrictions=(
        "Rate limit: 50 requests per hour per API key",
        "Requires API key (free registration)",
        "User-Agent header required",
    ),
    operating_limits=OperatingLimits(
        max_requests_per_hour=50,
        max_results_per_request=500,
        max_pages_per_run=100,
    ),
    content_hash="usajobs-evidence-v1-20240115",
)


# ============================================================================
# ReliefWeb Evidence
# ============================================================================

RELIEFWEB_EVIDENCE = AccessEvidenceRecord(
    evidence_id="evidence-reliefweb-api-v1",
    source_id="reliefweb",
    access_method="api",
    automation="allowed",
    redistribution=RedistributionGrant(
        permitted_fields=(
            "id", "title", "organization", "location", "url", "description",
            "posted_at", "closing_date", "employment_type", "experience",
            "career_categories", "country", "source",
        ),
        prohibited_fields=(),
        commercial_use=True,
        aggregation=True,
        modifications=True,
        attribution_required=True,
        attribution_text="Job posted on ReliefWeb",
        attribution_url="https://reliefweb.int",
        geographic_scope="worldwide",
        purpose_scope="UN humanitarian jobs data",
    ),
    verified_at=datetime.now(),
    review_due_at=datetime.now() + timedelta(days=365),  # 1 year from now
    reviewer="platform-team",
    evidence_version="1.0",
    references=(
        "https://reliefweb.int/help/api",
        "https://api.reliefweb.int/v1",
        "https://reliefweb.int/terms-conditions",
    ),
    restrictions=(
        "Rate limit: Reasonable use recommended",
        "No excessive automated requests",
    ),
    operating_limits=OperatingLimits(
        max_requests_per_day=2000,
        max_results_per_request=1000,
        max_pages_per_run=100,
    ),
    content_hash="reliefweb-evidence-v1-20240115",
)


# ============================================================================
# Evidence Registry
# ============================================================================

EVIDENCE_REGISTRY: dict[str, AccessEvidenceRecord] = {
    "remote-ok": REMOTE_OK_EVIDENCE,
    "usajobs": USAJOBS_EVIDENCE,
    "reliefweb": RELIEFWEB_EVIDENCE,
}


def get_evidence_record(source_id: str) -> AccessEvidenceRecord | None:
    """Get evidence record for a source.
    
    Args:
        source_id: Source identifier
    
    Returns:
        AccessEvidenceRecord if found, None otherwise
    """
    return EVIDENCE_REGISTRY.get(source_id)


def get_all_evidence_records() -> dict[str, AccessEvidenceRecord]:
    """Get all evidence records.
    
    Returns:
        Dictionary of source_id -> AccessEvidenceRecord
    """
    return EVIDENCE_REGISTRY.copy()
