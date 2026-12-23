"""Company-to-source resolution with verified mappings and redirect safety.

This module implements company resolution that:
1. Maps CompanyEntry → SourceDefinition using explicit mappings
2. For unmapped companies with URLs, performs safe discovery via PolicyAwareHttpClient
3. Validates redirect safety (same domain or explicitly permitted destination)
4. Returns "unresolved" for companies without safe mappings (no guessing)

Redirect acceptance rules:
- Accept if destination stays within registered domain boundary (eTLD+1)
- Accept if normalized company identity is preserved AND destination source is permitted
- Reject all other redirects as unsafe

Requirements: 4.2, 4.3, 4.4
"""

from dataclasses import dataclass
from enum import Enum
from typing import Protocol
from urllib.parse import urlparse

from job_aggregator.domain import (
    CompanyEntry,
    SourceDefinition,
)
from job_aggregator.ports.transport import PolicyAwareHttpClient


class CompanyResolutionStatus(str, Enum):
    """Status of company-to-source resolution."""
    
    RESOLVED = "resolved"
    UNRESOLVED = "unresolved"
    UNSAFE_REDIRECT = "unsafe_redirect"
    DISCOVERY_FAILED = "discovery_failed"


@dataclass(frozen=True)
class CompanyResolution:
    """Result of resolving a company entry to a source."""
    
    company: CompanyEntry
    status: CompanyResolutionStatus
    source: SourceDefinition | None
    reason: str | None = None
    redirect_destination: str | None = None


class CompanyMappingRegistry(Protocol):
    """Port for explicit company-to-source mappings."""
    
    def get_mapping(self, company_name: str) -> str | None:
        """Get explicit source_id mapping for a company name.
        
        Args:
            company_name: Normalized company name
            
        Returns:
            source_id if explicitly mapped, None otherwise
        """
        ...
    
    def is_permitted_destination(self, source_id: str) -> bool:
        """Check if a source has a permitted policy entry.
        
        Args:
            source_id: Source identifier
            
        Returns:
            True if source has permitted policy, False otherwise
        """
        ...


class SourceRegistry(Protocol):
    """Port for retrieving source definitions."""
    
    def get_source(self, source_id: str) -> SourceDefinition | None:
        """Retrieve source definition by ID.
        
        Args:
            source_id: Source identifier
            
        Returns:
            SourceDefinition if found, None otherwise
        """
        ...


class CompanyResolver:
    """Resolves company entries to verified source definitions.
    
    Resolution order:
    1. Check explicit company-to-source mappings first
    2. For unmapped companies with URLs, attempt safe discovery
    3. Validate all redirects against identity/domain boundaries
    4. Return unresolved for companies without verified mappings
    
    Conservative principle: only resolve companies with explicit policy evidence
    or safe discovery. Never guess ATS slugs, enumerate broadly, or use browser fallback.
    """
    
    def __init__(
        self,
        mapping_registry: CompanyMappingRegistry,
        source_registry: SourceRegistry,
    ):
        """Initialize the company resolver.
        
        Args:
            mapping_registry: Registry of explicit company-to-source mappings
            source_registry: Registry of source definitions
        """
        self._mapping_registry = mapping_registry
        self._source_registry = source_registry
    
    def resolve(
        self,
        company: CompanyEntry,
        http_client: PolicyAwareHttpClient | None = None,
    ) -> CompanyResolution:
        """Resolve a company entry to a source definition.
        
        Args:
            company: Parsed company entry
            http_client: Optional policy-aware HTTP client for discovery
            
        Returns:
            CompanyResolution with status and optional source
        """
        # Step 1: Try explicit mapping first
        mapped_source_id = self._mapping_registry.get_mapping(company.company_name)
        if mapped_source_id:
            source = self._source_registry.get_source(mapped_source_id)
            if source:
                return CompanyResolution(
                    company=company,
                    status=CompanyResolutionStatus.RESOLVED,
                    source=source,
                    reason=f"Explicit mapping to {mapped_source_id}",
                )
            else:
                return CompanyResolution(
                    company=company,
                    status=CompanyResolutionStatus.UNRESOLVED,
                    source=None,
                    reason=f"Mapped source {mapped_source_id} not found",
                )
        
        # Step 2: Try source hint if present
        if company.source_hint:
            source = self._source_registry.get_source(company.source_hint)
            if source:
                return CompanyResolution(
                    company=company,
                    status=CompanyResolutionStatus.RESOLVED,
                    source=source,
                    reason=f"Source hint resolved to {company.source_hint}",
                )
            else:
                return CompanyResolution(
                    company=company,
                    status=CompanyResolutionStatus.UNRESOLVED,
                    source=None,
                    reason=f"Source hint {company.source_hint} not found",
                )
        
        # Step 3: Attempt safe discovery if URL provided and HTTP client available
        if company.careers_url and http_client:
            try:
                discovery_result = self._attempt_safe_discovery(
                    company,
                    http_client,
                )
                return discovery_result
            except Exception as e:
                return CompanyResolution(
                    company=company,
                    status=CompanyResolutionStatus.DISCOVERY_FAILED,
                    source=None,
                    reason=f"Discovery failed: {str(e)}",
                )
        
        # Step 4: No mapping, no hint, no URL or no HTTP client = unresolved
        reason = "No explicit mapping"
        if not company.careers_url:
            reason += " and no careers URL"
        elif not http_client:
            reason += " and discovery not available"
        
        return CompanyResolution(
            company=company,
            status=CompanyResolutionStatus.UNRESOLVED,
            source=None,
            reason=reason,
        )
    
    def _attempt_safe_discovery(
        self,
        company: CompanyEntry,
        http_client: PolicyAwareHttpClient,
    ) -> CompanyResolution:
        """Attempt to discover source via safe HTTP request.
        
        Only accepts redirects that:
        1. Stay within registered domain boundary (eTLD+1), OR
        2. Preserve company identity AND destination has permitted source
        
        Args:
            company: Company entry with careers_url
            http_client: Policy-aware HTTP client
            
        Returns:
            CompanyResolution with discovered source or unresolved status
        """
        assert company.careers_url is not None
        
        # Parse original URL for domain boundary check
        original_domain = self._extract_registered_domain(company.careers_url)
        
        # Make the discovery request
        # The PolicyAwareHttpClient will follow redirects automatically
        # and validate each hop according to policy
        try:
            response = http_client.get(company.careers_url)
        except Exception as e:
            # Discovery failed - return unresolved
            return CompanyResolution(
                company=company,
                status=CompanyResolutionStatus.DISCOVERY_FAILED,
                source=None,
                reason=f"HTTP request failed: {str(e)}",
            )
        
        # Check if we were redirected
        final_url = response.url
        final_domain = self._extract_registered_domain(final_url)
        
        # Case 1: No redirect or same domain redirect - safe
        if final_domain == original_domain:
            # Try to identify source from final URL
            source_id = self._identify_source_from_url(final_url)
            if source_id:
                source = self._source_registry.get_source(source_id)
                if source:
                    return CompanyResolution(
                        company=company,
                        status=CompanyResolutionStatus.RESOLVED,
                        source=source,
                        reason=f"Discovered via safe same-domain access to {source_id}",
                        redirect_destination=final_url if final_url != company.careers_url else None,
                    )
            
            # Domain is safe but couldn't identify source
            return CompanyResolution(
                company=company,
                status=CompanyResolutionStatus.UNRESOLVED,
                source=None,
                reason=f"Same-domain destination but no source identified",
                redirect_destination=final_url if final_url != company.careers_url else None,
            )
        
        # Case 2: Cross-domain redirect - check if identity preserved and destination permitted
        if self._company_identity_preserved(company.company_name, final_url):
            source_id = self._identify_source_from_url(final_url)
            if source_id and self._mapping_registry.is_permitted_destination(source_id):
                source = self._source_registry.get_source(source_id)
                if source:
                    return CompanyResolution(
                        company=company,
                        status=CompanyResolutionStatus.RESOLVED,
                        source=source,
                        reason=f"Cross-domain redirect with preserved identity to permitted {source_id}",
                        redirect_destination=final_url,
                    )
        
        # Unsafe redirect - company identity not preserved or destination not permitted
        # Return UNSAFE_REDIRECT status instead of raising exception
        return CompanyResolution(
            company=company,
            status=CompanyResolutionStatus.UNSAFE_REDIRECT,
            source=None,
            reason=f"Unsafe redirect from {original_domain} to {final_domain}: "
                   f"company identity not preserved or destination not permitted",
            redirect_destination=final_url,
        )
    
    def _extract_registered_domain(self, url: str) -> str:
        """Extract registered domain (eTLD+1) from URL.
        
        For simplicity, this uses a basic implementation that extracts
        the last two parts of the hostname (e.g., example.com from www.example.com).
        A production implementation would use a proper public suffix list.
        
        Args:
            url: Full URL
            
        Returns:
            Registered domain (e.g., "example.com")
        """
        parsed = urlparse(url)
        hostname = parsed.hostname or ""
        
        # Simple eTLD+1 extraction (last two parts)
        # This handles common cases like www.example.com -> example.com
        # Production would use publicsuffix2 or similar library
        parts = hostname.split(".")
        if len(parts) >= 2:
            return f"{parts[-2]}.{parts[-1]}"
        return hostname
    
    def _company_identity_preserved(self, company_name: str, url: str) -> bool:
        """Check if company identity is preserved in destination URL.
        
        Normalizes company name and checks if it appears in the destination
        hostname or path. Also checks individual words from the company name
        to handle cases like "Acme Corp" -> "acme" in URL.
        
        Args:
            company_name: Original company name
            url: Destination URL
            
        Returns:
            True if company identity is preserved
        """
        # Normalize company name: lowercase, remove special chars, replace spaces
        normalized_full = "".join(
            c if c.isalnum() else "" for c in company_name.lower()
        )
        
        # Also get individual significant words (3+ chars) from company name
        words = [
            word.lower() for word in company_name.split()
            if len(word) >= 3 and word.lower() not in {'inc', 'corp', 'ltd', 'llc', 'the'}
        ]
        
        # Parse URL and normalize host/path
        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()
        path = parsed.path.lower()
        combined = hostname + path
        
        # Check if full normalized name appears
        if normalized_full in combined:
            return True
        
        # Check if any significant word appears
        for word in words:
            if word in combined:
                return True
        
        return False
    
    def _identify_source_from_url(self, url: str) -> str | None:
        """Identify source_id from URL patterns.
        
        This is a simple pattern-based identification. In production,
        this would use a more sophisticated registry of URL patterns
        mapped to source identifiers.
        
        Args:
            url: URL to identify
            
        Returns:
            source_id if identified, None otherwise
        """
        # Parse the URL
        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()
        path = parsed.path.lower()
        
        # Common ATS patterns
        # These are examples - actual mappings would come from configuration
        if "greenhouse.io" in hostname:
            return "greenhouse_ats"
        elif "lever.co" in hostname:
            return "lever_ats"
        elif "workday.com" in hostname:
            return "workday_ats"
        elif "smartrecruiters.com" in hostname:
            return "smartrecruiters_ats"
        elif "myworkdayjobs.com" in hostname:
            return "workday_ats"
        elif "icims.com" in hostname:
            return "icims_ats"
        elif "taleo.net" in hostname:
            return "taleo_ats"
        
        # No recognized pattern
        return None
