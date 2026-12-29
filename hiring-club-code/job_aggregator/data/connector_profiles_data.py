"""Connector profile instances for enabled sources.

This module contains the actual connector profile configurations for enabled
job board sources.
"""

from job_aggregator.domain.connector_profiles import (
    APIConnectorProfile,
)


# ============================================================================
# Remote OK Connector Profile
# ============================================================================

REMOTE_OK_PROFILE = APIConnectorProfile(
    profile_id="profile-remote-ok-api-v1",
    source_id="remote-ok",
    schema_version="1.0",
    access_method="api",
    pagination_strategy="page",
    base_url="https://remoteok.com/api",
    listing_endpoint="/",  # Base URL is the listing endpoint, use "/" for validation
    results_path="$[*]",  # JSON array at root (skip first "legal" entry)
    
    # Pagination
    page_param=None,  # No explicit pagination, returns all results
    page_size_param=None,
    
    # Field mapping
    field_mapping={
        "id": "id",
        "title": "position",
        "company": "company",
        "location": "location",
        "url": "url",
        "description": "description",
        "posted_at": "date",
        "employment_type": "position_type",
        "tags": "tags",
        "salary": "salary",
        "apply_url": "apply_url",
    },
    
    # Detail collection
    detail_strategy="listing_complete",  # All data in listing
    
    # HTTP configuration
    http_method="GET",
    headers={
        "User-Agent": "HiringClub/1.0 Job Aggregator",
    },
    query_params={},
    
    checkpoint_codec=None,
)


# ============================================================================
# USAJOBS Connector Profile
# ============================================================================

USAJOBS_PROFILE = APIConnectorProfile(
    profile_id="profile-usajobs-api-v1",
    source_id="usajobs",
    schema_version="1.0",
    access_method="api",
    pagination_strategy="page",
    base_url="https://data.usajobs.gov/api/search",
    listing_endpoint="/",  # Use "/" for validation
    results_path="$.SearchResult.SearchResultItems[*].MatchedObjectDescriptor",
    
    # Pagination
    page_param="Page",
    page_size_param="ResultsPerPage",
    
    # Field mapping
    field_mapping={
        "id": "PositionID",
        "title": "PositionTitle",
        "organization": "OrganizationName",
        "location": "PositionLocationDisplay",
        "url": "PositionURI",
        "description": "UserArea.Details.JobSummary",
        "posted_at": "PublicationStartDate",
        "close_date": "ApplicationCloseDate",
        "employment_type": "PositionSchedule[0].Name",
        "salary_min": "PositionRemuneration[0].MinimumRange",
        "salary_max": "PositionRemuneration[0].MaximumRange",
        "grade": "JobGrade[0].Code",
        "pay_plan": "PositionRemuneration[0].RateIntervalCode",
        "department": "DepartmentName",
    },
    
    # Detail collection
    detail_strategy="listing_complete",
    
    # HTTP configuration  
    http_method="GET",
    headers={
        "User-Agent": "HiringClub/1.0 Job Aggregator (contact@example.com)",
        "Authorization-Key": "${USAJOBS_API_KEY}",  # Credential binding
    },
    query_params={
        "ResultsPerPage": "500",
        "WhoMayApply": "All",
    },
    
    # Credential bindings
    credential_bindings={
        "api_key": "USAJOBS_API_KEY",
    },
    
    checkpoint_codec="page",
)


# ============================================================================
# ReliefWeb Connector Profile
# ============================================================================

RELIEFWEB_PROFILE = APIConnectorProfile(
    profile_id="profile-reliefweb-api-v1",
    source_id="reliefweb",
    schema_version="1.0",
    access_method="api",
    pagination_strategy="offset",
    base_url="https://api.reliefweb.int/v1",
    listing_endpoint="/jobs",
    results_path="$.data[*]",
    
    # Pagination
    offset_param="offset",
    page_size_param="limit",
    
    # Total count for declared-total pagination
    total_count_path="$.totalCount",
    
    # Field mapping
    field_mapping={
        "id": "id",
        "title": "fields.title",
        "organization": "fields.source[0].name",
        "location": "fields.country[0].name",
        "url": "fields.url",
        "description": "fields.body",
        "posted_at": "fields.date.created",
        "closing_date": "fields.date.closing",
        "employment_type": "fields.type[0].name",
        "experience": "fields.experience[0].name",
        "career_categories": "fields.career_categories[*].name",
        "country": "fields.country[0].name",
        "source": "fields.source[0].name",
    },
    
    # Detail collection
    detail_strategy="listing_complete",
    
    # HTTP configuration
    http_method="GET",
    headers={
        "User-Agent": "HiringClub/1.0 Job Aggregator",
    },
    query_params={
        "appname": "hiring-club",
        "preset": "latest",
        "profile": "full",
        "limit": "1000",
    },
    
    checkpoint_codec="offset",
)


# ============================================================================
# Profile Registry
# ============================================================================

CONNECTOR_PROFILE_REGISTRY = {
    "profile-remote-ok-api-v1": REMOTE_OK_PROFILE,
    "profile-usajobs-api-v1": USAJOBS_PROFILE,
    "profile-reliefweb-api-v1": RELIEFWEB_PROFILE,
}


def get_connector_profile(profile_id: str) -> APIConnectorProfile | None:
    """Get connector profile by ID.
    
    Args:
        profile_id: Profile identifier
    
    Returns:
        Connector profile if found, None otherwise
    """
    return CONNECTOR_PROFILE_REGISTRY.get(profile_id)


def get_profile_for_source(source_id: str) -> APIConnectorProfile | None:
    """Get connector profile for a source.
    
    Args:
        source_id: Source identifier
    
    Returns:
        Connector profile if found, None otherwise
    """
    for profile in CONNECTOR_PROFILE_REGISTRY.values():
        if profile.source_id == source_id:
            return profile
    return None
