"""Domain validation rules and business logic.

This module contains pure validation functions that implement domain rules
without depending on infrastructure or application concerns.
"""

from typing import Any
from urllib.parse import urlparse

from .constants import EXCLUDED_SOURCES, NORMALIZED_FIELDS
from .exceptions import (
    ExcludedSourceError,
    InvalidCompanyEntryError,
    InvalidConfigurationError,
    UnsafeRedirectError,
)
from .models import (
    AccessPolicy,
    AutomationPermission,
    CollectionMode,
    CompanyEntry,
    PolicyClassification,
    RedistributionStatus,
    SourceDefinition,
)


def validate_source_id(source_id: str) -> None:
    """Validate that a source ID is well-formed.
    
    Args:
        source_id: The source identifier to validate
        
    Raises:
        InvalidConfigurationError: If the source ID is invalid
    """
    if not source_id:
        raise InvalidConfigurationError("Source ID cannot be empty")
    
    if not source_id.replace("_", "").replace("-", "").isalnum():
        raise InvalidConfigurationError(
            f"Source ID must be alphanumeric with underscores/hyphens: {source_id}"
        )


def is_excluded_source(source_id: str) -> bool:
    """Check if a source is in the fixed exclusion list.
    
    Args:
        source_id: The source identifier to check
        
    Returns:
        True if the source is excluded, False otherwise
    """
    return source_id.lower() in EXCLUDED_SOURCES


def enforce_exclusion(source_id: str) -> None:
    """Raise an exception if the source is excluded.
    
    Args:
        source_id: The source identifier to check
        
    Raises:
        ExcludedSourceError: If the source is in the exclusion list
    """
    if is_excluded_source(source_id):
        raise ExcludedSourceError(
            f"Source '{source_id}' is permanently excluded from collection",
            reason_code="source_excluded"
        )


def is_mode_compatible(source: SourceDefinition, mode: CollectionMode) -> bool:
    """Check if a source supports a given collection mode.
    
    Args:
        source: The source definition
        mode: The collection mode to check
        
    Returns:
        True if the source supports the mode, False otherwise
    """
    return mode in source.modes


def is_policy_permitted(policy: AccessPolicy) -> bool:
    """Determine if a policy permits collection.
    
    Args:
        policy: The access policy to evaluate
        
    Returns:
        True if collection is permitted, False otherwise
    """
    if not policy.enabled:
        return False
    
    if policy.classification != PolicyClassification.PERMITTED:
        return False
    
    if policy.automation_permission != AutomationPermission.ALLOWED:
        return False
    
    if policy.redistribution.status == RedistributionStatus.NOT_PERMITTED:
        return False
    
    return True


def validate_policy_evidence(policy: AccessPolicy) -> list[str]:
    """Validate that policy has sufficient evidence.
    
    Args:
        policy: The access policy to validate
        
    Returns:
        List of validation error messages (empty if valid)
    """
    errors = []
    
    if not policy.evidence.verified_at:
        errors.append(f"Policy for {policy.source_id} missing verification date")
    
    if not policy.evidence.verified_by:
        errors.append(f"Policy for {policy.source_id} missing verifier")
    
    if policy.classification == PolicyClassification.PERMITTED:
        if not policy.evidence.url and not policy.evidence.notes:
            errors.append(
                f"Policy for {policy.source_id} missing evidence URL or notes"
            )
    
    return errors


def validate_job_record_fields(record_dict: dict[str, Any]) -> list[str]:
    """Validate that a job record has all required fields.
    
    Args:
        record_dict: Job record as a dictionary
        
    Returns:
        List of validation error messages (empty if valid)
    """
    errors = []
    
    # Required fields that cannot be None
    required_fields = ["collection_timestamp", "provenance"]
    
    for field in required_fields:
        if field not in record_dict:
            errors.append(f"Missing required field: {field}")
        elif record_dict[field] is None:
            errors.append(f"Required field cannot be None: {field}")
    
    # All normalized fields must be present (but can be None)
    for field in NORMALIZED_FIELDS:
        if field not in record_dict:
            errors.append(f"Missing normalized field: {field}")
    
    return errors


def normalize_company_name(name: str) -> str:
    """Normalize a company name for identity comparison.
    
    Args:
        name: Raw company name
        
    Returns:
        Normalized company name
    """
    return name.strip().lower()


def validate_company_entry(entry: CompanyEntry) -> None:
    """Validate a company entry.
    
    Args:
        entry: The company entry to validate
        
    Raises:
        InvalidCompanyEntryError: If the entry is invalid
    """
    if not entry.company_name or not entry.company_name.strip():
        raise InvalidCompanyEntryError(
            "Company name cannot be empty",
            reason_code="invalid_company_entry",
            line_number=entry.source_line_number
        )
    
    if entry.careers_url:
        try:
            parsed = urlparse(entry.careers_url)
            if not parsed.scheme or not parsed.netloc:
                raise InvalidCompanyEntryError(
                    f"Invalid careers URL: {entry.careers_url}",
                    reason_code="invalid_company_entry",
                    line_number=entry.source_line_number
                )
        except Exception as e:
            raise InvalidCompanyEntryError(
                f"Malformed careers URL: {entry.careers_url}",
                reason_code="invalid_company_entry",
                line_number=entry.source_line_number
            ) from e


def is_safe_redirect(
    original_url: str,
    redirect_url: str,
    company_name: str | None = None
) -> tuple[bool, str | None]:
    """Check if a redirect preserves identity boundaries.
    
    Args:
        original_url: The original URL
        redirect_url: The redirect destination URL
        company_name: Optional company name for identity verification
        
    Returns:
        Tuple of (is_safe, reason) where reason is None if safe
    """
    try:
        original = urlparse(original_url)
        redirect = urlparse(redirect_url)
        
        # Same domain is always safe
        if original.netloc == redirect.netloc:
            return True, None
        
        # Check if company identity is preserved in destination
        if company_name:
            normalized_name = normalize_company_name(company_name)
            redirect_lower = redirect_url.lower()
            
            # Simple check: company name parts appear in destination
            # Split on spaces and check if any significant part appears
            name_parts = [part for part in normalized_name.split() if len(part) > 2]
            if any(part in redirect_lower for part in name_parts):
                return True, None
        
        # Different domain without identity preservation
        return False, f"Redirect crosses domain boundary: {original.netloc} -> {redirect.netloc}"
        
    except Exception as e:
        return False, f"Invalid URL in redirect check: {str(e)}"


def should_field_be_redistributed(
    field_name: str,
    policy: AccessPolicy
) -> bool:
    """Check if a field can be included in redistributed output.
    
    Args:
        field_name: Name of the field to check
        policy: The access policy with redistribution rules
        
    Returns:
        True if the field can be redistributed, False otherwise
    """
    redistribution = policy.redistribution
    
    if redistribution.status == RedistributionStatus.NOT_PERMITTED:
        return False
    
    if redistribution.allowed_fields is None:
        # No explicit field list means all fields allowed
        return True
    
    return field_name in redistribution.allowed_fields


def validate_checkpoint_compatibility(
    stored_schema: str,
    adapter_schema: str
) -> tuple[bool, str | None]:
    """Check if a stored checkpoint is compatible with current adapter.
    
    Args:
        stored_schema: Schema version from stored checkpoint
        adapter_schema: Current adapter schema version
        
    Returns:
        Tuple of (is_compatible, reason) where reason is None if compatible
    """
    if stored_schema == adapter_schema:
        return True, None
    
    # For now, exact match required. Future: add version compatibility rules
    return False, f"Schema version mismatch: stored={stored_schema}, adapter={adapter_schema}"
