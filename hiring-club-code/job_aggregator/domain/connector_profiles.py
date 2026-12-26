"""Connector profile models for generic connector families.

This module defines connector profiles for the three generic families:
API, Feed, and Permitted Public Browser. Source-specific behavior is
declarative profile data, not source-specific connector classes.
"""

from dataclasses import dataclass, field
from typing import Literal


# ============================================================================
# Common Profile Base
# ============================================================================

@dataclass(frozen=True)
class ConnectorProfile:
    """Base connector profile with common fields."""
    
    profile_id: str
    source_id: str
    family: Literal["api", "feed", "permitted_public_browser"]
    schema_version: str
    access_method: str
    pagination_strategy: str
    
    # Optional fields with defaults
    checkpoint_codec: str | None = None
    detail_strategy: str = "listing_complete"  # or "detail_endpoint", "detail_page"
    field_mapping: dict[str, str] = field(default_factory=dict)
    preserve_source_fields: tuple[str, ...] = field(default_factory=tuple)
    
    def __post_init__(self) -> None:
        """Validate profile completeness."""
        if not self.profile_id:
            raise ValueError("profile_id is required")
        if not self.source_id:
            raise ValueError("source_id is required")
        if not self.schema_version:
            raise ValueError("schema_version is required")


# ============================================================================
# API Connector Family
# ============================================================================

@dataclass(frozen=True)
class APIConnectorProfile(ConnectorProfile):
    """Profile for API-based connectors.
    
    Supports page, offset, cursor, next-link, declared-total, date-window,
    and no-pagination strategies through the core HTTP transport.
    """
    
    # Required fields from base
    base_url: str = ""
    listing_endpoint: str = ""
    results_path: str = ""  # JSONPath to results array
    
    # Family is fixed
    family: Literal["api"] = field(default="api", init=False)
    
    # Optional endpoint configuration
    detail_endpoint: str | None = None
    
    # Pagination parameters
    page_param: str | None = None  # "page", "p", etc.
    page_size_param: str | None = None  # "per_page", "limit", etc.
    offset_param: str | None = None  # "offset", "skip", etc.
    cursor_param: str | None = None  # "cursor", "next_token", etc.
    
    # Response structure
    results_path: str = ""  # JSONPath to results array
    next_link_path: str | None = None  # JSONPath to next page link
    total_count_path: str | None = None  # JSONPath to total count
    
    # Detail configuration
    detail_id_field: str | None = None  # Field containing detail ID
    detail_url_template: str | None = None  # Template for detail URLs
    
    # Credential binding (references only, not values)
    credential_bindings: dict[str, str] = field(default_factory=dict)
    
    # Request configuration
    http_method: Literal["GET", "POST"] = "GET"
    headers: dict[str, str] = field(default_factory=dict)
    query_params: dict[str, str] = field(default_factory=dict)
    
    def __post_init__(self) -> None:
        """Validate API profile."""
        super().__post_init__()
        if not self.base_url:
            raise ValueError("base_url is required for API profile")
        if not self.listing_endpoint:
            raise ValueError("listing_endpoint is required for API profile")
        if not self.results_path:
            raise ValueError("results_path is required for API profile")


# ============================================================================
# Feed Connector Family
# ============================================================================

@dataclass(frozen=True)
class FeedConnectorProfile(ConnectorProfile):
    """Profile for feed-based connectors.
    
    Supports RSS, Atom, and equivalent documented feeds with stable identity,
    canonical URLs, timestamps, and conditional validators.
    """
    
    # Required fields
    feed_url: str = ""
    
    # Family is fixed
    family: Literal["feed"] = field(default="feed", init=False)
    
    # Feed configuration
    feed_format: Literal["rss", "atom", "custom"] = "rss"
    
    # Feed entry mapping
    entry_id_field: str = "id"  # Field for stable entry ID
    entry_title_field: str = "title"
    entry_link_field: str = "link"
    entry_published_field: str = "published"
    entry_updated_field: str | None = None
    entry_description_field: str | None = "description"
    
    # Conditional validation (ETag, Last-Modified)
    supports_conditional: bool = True
    
    # Detail collection from feed entries
    detail_link_field: str | None = None  # Field containing detail URL
    
    # Feed-specific limits
    max_entries_per_fetch: int | None = None
    retention_days: int | None = None  # How far back feed goes
    
    def __post_init__(self) -> None:
        """Validate feed profile."""
        super().__post_init__()
        if not self.feed_url:
            raise ValueError("feed_url is required for feed profile")


# ============================================================================
# Permitted Public Browser Connector Family
# ============================================================================

@dataclass(frozen=True)
class BrowserConnectorProfile(ConnectorProfile):
    """Profile for permitted public browser connectors.
    
    Runs only through the core permitted-browser transport for
    evidence-approved public pages. Collection stops at login,
    CAPTCHA, paywall, or bot challenge.
    """
    
    # Required fields
    listing_url: str = ""
    listing_item_selector: str = ""  # CSS selector for individual listings
    
    # Family is fixed
    family: Literal["permitted_public_browser"] = field(default="permitted_public_browser", init=False)
    
    # Page configuration
    allowed_hosts: tuple[str, ...] = field(default_factory=tuple)
    
    # Page structure
    listing_container_selector: str = ""  # CSS selector for job listing container
    
    # Field selectors (CSS selectors within listing item)
    field_selectors: dict[str, str] = field(default_factory=dict)
    
    # Pagination
    next_page_selector: str | None = None  # Selector for next page link
    page_url_template: str | None = None  # Template for page URLs
    
    # Detail pages
    detail_link_selector: str | None = None  # Selector for detail page link
    detail_field_selectors: dict[str, str] = field(default_factory=dict)
    
    # Navigation limits
    max_pages: int = 50
    max_detail_pages: int | None = None
    
    # Concurrency
    max_concurrent_pages: int = 1  # Usually 1 for browser
    page_load_timeout_seconds: int = 30
    
    # Barrier detection configured separately (not in profile)
    
    def __post_init__(self) -> None:
        """Validate browser profile."""
        super().__post_init__()
        if not self.listing_url:
            raise ValueError("listing_url is required for browser profile")
        if not self.allowed_hosts:
            raise ValueError("allowed_hosts is required for browser profile")
        if not self.listing_item_selector:
            raise ValueError("listing_item_selector is required for browser profile")


# ============================================================================
# Profile Registry
# ============================================================================

@dataclass(frozen=True)
class ConnectorProfileRegistry:
    """Registry of all connector profiles.
    
    Provides lookup and validation of profiles.
    """
    
    profiles: dict[str, ConnectorProfile] = field(default_factory=dict)
    
    def get_profile(self, profile_id: str) -> ConnectorProfile | None:
        """Get profile by ID.
        
        Args:
            profile_id: Profile identifier
        
        Returns:
            ConnectorProfile if found, None otherwise
        """
        return self.profiles.get(profile_id)
    
    def get_profiles_for_source(self, source_id: str) -> list[ConnectorProfile]:
        """Get all profiles for a source.
        
        Args:
            source_id: Source identifier
        
        Returns:
            List of profiles for the source
        """
        return [
            profile for profile in self.profiles.values()
            if profile.source_id == source_id
        ]
    
    def get_profiles_by_family(
        self,
        family: Literal["api", "feed", "permitted_public_browser"],
    ) -> list[ConnectorProfile]:
        """Get all profiles for a connector family.
        
        Args:
            family: Connector family
        
        Returns:
            List of profiles in that family
        """
        return [
            profile for profile in self.profiles.values()
            if profile.family == family
        ]
    
    def register_profile(self, profile: ConnectorProfile) -> None:
        """Register a new profile.
        
        Args:
            profile: Profile to register
        
        Raises:
            ValueError: If profile_id already exists
        """
        if profile.profile_id in self.profiles:
            raise ValueError(f"Profile {profile.profile_id} already registered")
        
        # Validate profile type matches family
        if profile.family == "api" and not isinstance(profile, APIConnectorProfile):
            raise ValueError("API family requires APIConnectorProfile")
        elif profile.family == "feed" and not isinstance(profile, FeedConnectorProfile):
            raise ValueError("Feed family requires FeedConnectorProfile")
        elif profile.family == "permitted_public_browser" and not isinstance(profile, BrowserConnectorProfile):
            raise ValueError("Browser family requires BrowserConnectorProfile")
        
        # This would work if profiles was mutable, but it's frozen
        # In practice, registry construction would happen differently
        # For now, this shows the interface
        object.__setattr__(
            self,
            'profiles',
            {**self.profiles, profile.profile_id: profile}
        )
