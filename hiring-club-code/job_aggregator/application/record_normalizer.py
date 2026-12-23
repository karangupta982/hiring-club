"""Record normalization, provenance tracking, and redistribution filtering.

This module provides the core record normalizer that:
1. Converts raw source data into normalized JobRecords
2. Adds complete Provenance metadata
3. Filters fields based on RedistributionPolicy permissions
4. Preserves source-specific data when policy allows
5. Never applies AI filtering, ranking, or profile matching

All normalized fields are explicit and nullable. Missing fields are represented as None.
Cross-source records are kept separate to preserve provenance.
"""

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any

from job_aggregator.domain.models import (
    JobRecord,
    PolicyDecision,
    Provenance,
    RedistributionPolicy,
    RedistributionStatus,
)


@dataclass(frozen=True)
class RawJobData:
    """Raw job data collected from a source adapter.
    
    This is the input to the normalizer before policy filtering and provenance.
    All fields are optional as adapters provide varying levels of data completeness.
    """
    
    # Core identity
    source_record_id: str | None = None
    
    # Common fields - all optional in raw form
    title: str | None = None
    organization: str | None = None
    location: str | None = None
    canonical_url: str | None = None
    description: str | None = None
    publication_timestamp: str | None = None  # ISO 8601 format
    employment_type: str | None = None
    compensation: dict[str, Any] | None = None
    experience: dict[str, Any] | str | None = None
    
    # Source-specific data - preserved as-is subject to policy
    source_data: dict[str, Any] = field(default_factory=dict)
    
    # Optional source record URL for provenance
    source_record_url: str | None = None


class RecordNormalizer:
    """Normalizes raw job data into policy-compliant JobRecords with provenance.
    
    The normalizer:
    - Maps raw fields to normalized JobRecord schema
    - Adds complete provenance metadata
    - Filters fields based on redistribution policy
    - Preserves permitted source-specific data
    - Never applies AI filtering, ranking, or candidate matching
    - Keeps cross-source records separate to preserve attribution
    """
    
    def __init__(self, clock: Any = None):
        """Initialize the normalizer.
        
        Args:
            clock: Optional clock port for consistent timestamps (defaults to system time)
        """
        self._clock = clock
    
    def normalize(
        self,
        raw_data: RawJobData,
        source_id: str,
        policy_decision: PolicyDecision,
        collected_via: str,
    ) -> JobRecord:
        """Normalize raw job data into a policy-compliant JobRecord.
        
        This method:
        1. Creates normalized fields from raw data (all explicitly nullable)
        2. Builds complete provenance metadata
        3. Applies redistribution policy filtering
        4. Preserves permitted source-specific data
        5. Never filters by experience, seniority, or candidate fit
        
        Args:
            raw_data: Raw job data from adapter
            source_id: Stable source identifier
            policy_decision: Policy decision containing redistribution rules
            collected_via: Access method used (e.g., "public_api", "rss")
        
        Returns:
            Normalized JobRecord with provenance and policy filtering applied
        
        Raises:
            ValueError: If policy decision doesn't permit collection
        """
        if policy_decision.redistribution is None:
            raise ValueError(
                f"Cannot normalize record from {source_id}: "
                f"policy decision lacks redistribution rules"
            )
        
        # Build provenance metadata
        provenance = self._build_provenance(
            source_id=source_id,
            source_record_url=raw_data.source_record_url,
            collected_via=collected_via,
            policy_decision=policy_decision,
        )
        
        # Create collection timestamp
        collection_timestamp = self._get_current_timestamp()
        
        # Normalize common fields (all explicitly nullable)
        normalized_common = self._normalize_common_fields(raw_data)
        
        # Filter source-specific data based on redistribution policy
        filtered_source_data = self._filter_source_data(
            source_data=raw_data.source_data,
            redistribution_policy=policy_decision.redistribution,
        )
        
        # Construct the normalized job record
        return JobRecord(
            source_record_id=normalized_common["source_record_id"],
            collection_timestamp=collection_timestamp,
            provenance=provenance,
            title=normalized_common["title"],
            organization=normalized_common["organization"],
            location=normalized_common["location"],
            canonical_url=normalized_common["canonical_url"],
            description=normalized_common["description"],
            publication_timestamp=normalized_common["publication_timestamp"],
            employment_type=normalized_common["employment_type"],
            compensation=normalized_common["compensation"],
            experience=normalized_common["experience"],
            source_data=filtered_source_data,
        )
    
    def _normalize_common_fields(self, raw_data: RawJobData) -> dict[str, Any]:
        """Normalize common fields from raw data.
        
        All fields are explicitly represented. Missing fields become None.
        No AI filtering or candidate-fit logic is applied.
        
        Args:
            raw_data: Raw job data from adapter
        
        Returns:
            Dictionary of normalized common fields with explicit nulls
        """
        return {
            "source_record_id": raw_data.source_record_id,
            "title": raw_data.title,
            "organization": raw_data.organization,
            "location": raw_data.location,
            "canonical_url": raw_data.canonical_url,
            "description": raw_data.description,
            "publication_timestamp": raw_data.publication_timestamp,
            "employment_type": raw_data.employment_type,
            "compensation": raw_data.compensation,
            "experience": raw_data.experience,
        }
    
    def _build_provenance(
        self,
        source_id: str,
        source_record_url: str | None,
        collected_via: str,
        policy_decision: PolicyDecision,
    ) -> Provenance:
        """Build complete provenance metadata for a job record.
        
        Args:
            source_id: Stable source identifier
            source_record_url: Optional URL to the source record
            collected_via: Access method used
            policy_decision: Policy decision with redistribution rules
        
        Returns:
            Complete Provenance object
        """
        # Build attribution metadata
        attribution = self._build_attribution(policy_decision.redistribution)
        
        # Build redistribution metadata
        redistribution = self._build_redistribution_metadata(
            policy_decision.redistribution
        )
        
        return Provenance(
            source_id=source_id,
            source_record_url=source_record_url,
            collected_via=collected_via,
            policy_version=policy_decision.policy_version,
            attribution=attribution,
            redistribution=redistribution,
        )
    
    def _build_attribution(
        self, redistribution_policy: RedistributionPolicy | None
    ) -> dict[str, Any]:
        """Build attribution metadata from redistribution policy.
        
        Args:
            redistribution_policy: Policy rules for attribution
        
        Returns:
            Attribution metadata dictionary
        """
        if redistribution_policy is None:
            return {"required": False}
        
        attribution: dict[str, Any] = {}
        
        if redistribution_policy.status in (
            RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
        ):
            attribution["required"] = True
            if redistribution_policy.attribution_text:
                attribution["text"] = redistribution_policy.attribution_text
            if redistribution_policy.attribution_url:
                attribution["url"] = redistribution_policy.attribution_url
            if redistribution_policy.license:
                attribution["license"] = redistribution_policy.license
        else:
            attribution["required"] = False
        
        return attribution
    
    def _build_redistribution_metadata(
        self, redistribution_policy: RedistributionPolicy | None
    ) -> dict[str, Any]:
        """Build redistribution metadata from policy.
        
        Args:
            redistribution_policy: Policy rules for redistribution
        
        Returns:
            Redistribution metadata dictionary
        """
        if redistribution_policy is None:
            return {"status": "not_permitted"}
        
        metadata: dict[str, Any] = {
            "status": redistribution_policy.status.value,
        }
        
        if redistribution_policy.obligations:
            metadata["obligations"] = list(redistribution_policy.obligations)
        
        if redistribution_policy.allowed_fields:
            metadata["allowed_fields"] = list(redistribution_policy.allowed_fields)
        
        return metadata
    
    def _filter_source_data(
        self,
        source_data: dict[str, Any],
        redistribution_policy: RedistributionPolicy | None,
    ) -> dict[str, Any]:
        """Filter source-specific data based on redistribution policy.
        
        Only fields explicitly permitted by policy are included.
        If no field restrictions exist, all source data is preserved.
        
        Args:
            source_data: Raw source-specific data
            redistribution_policy: Policy rules for allowed fields
        
        Returns:
            Filtered source data dictionary
        """
        if redistribution_policy is None:
            # No policy means no redistribution permitted
            return {}
        
        if redistribution_policy.status == RedistributionStatus.NOT_PERMITTED:
            # Redistribution not permitted - suppress all source data
            return {}
        
        if redistribution_policy.allowed_fields is None:
            # No field restrictions - preserve all source data
            return dict(source_data)
        
        # Filter to only allowed fields
        allowed_set = set(redistribution_policy.allowed_fields)
        return {
            key: value
            for key, value in source_data.items()
            if key in allowed_set
        }
    
    def _get_current_timestamp(self) -> str:
        """Get current timestamp in ISO 8601 format.
        
        Returns:
            ISO 8601 formatted timestamp string
        """
        if self._clock is not None:
            return self._clock.now().isoformat()
        return datetime.utcnow().isoformat() + "Z"


class DeduplicationIdentifier:
    """Generates stable identities for duplicate detection within a source.
    
    Identity is based on:
    1. (source_id, source_record_id) when available (preferred)
    2. Deterministic hash of stable fields as documented fallback
    
    Cross-source records are never collapsed - each retains its own provenance.
    """
    
    def compute_identity(
        self, source_id: str, job_record: JobRecord
    ) -> str:
        """Compute stable identity for a job record within its source.
        
        Preferred identity is (source_id, source_record_id).
        If source_record_id is unavailable, uses deterministic fallback.
        
        Args:
            source_id: Stable source identifier
            job_record: Normalized job record
        
        Returns:
            Stable identity string for duplicate detection
        """
        # Preferred: stable source record ID
        if job_record.source_record_id:
            return f"{source_id}:{job_record.source_record_id}"
        
        # Fallback: deterministic identity from stable fields
        return self._compute_deterministic_identity(source_id, job_record)
    
    def _compute_deterministic_identity(
        self, source_id: str, job_record: JobRecord
    ) -> str:
        """Compute deterministic identity from stable fields.
        
        Uses canonical_url as primary fallback, then title+organization+location.
        This is documented behavior for sources without stable IDs.
        
        Args:
            source_id: Stable source identifier
            job_record: Normalized job record
        
        Returns:
            Deterministic identity string
        """
        # Primary fallback: canonical URL
        if job_record.canonical_url:
            return f"{source_id}:url:{job_record.canonical_url}"
        
        # Secondary fallback: combination of stable fields
        identity_parts = [
            source_id,
            "composite",
            job_record.title or "",
            job_record.organization or "",
            job_record.location or "",
        ]
        
        # Create deterministic identity
        combined = "|".join(identity_parts)
        
        # Use Python's built-in hash for determinism within a run
        # Note: Python 3.3+ hash is stable within a process but not across processes
        # For cross-process stability, we'd need a stable hash function
        return f"{source_id}:hash:{abs(hash(combined))}"


def filter_fields_for_redistribution(
    job_record: JobRecord,
    redistribution_policy: RedistributionPolicy | None,
) -> JobRecord:
    """Filter a JobRecord's fields based on redistribution policy.
    
    This is a utility function for post-processing records to enforce
    redistribution restrictions. It's typically used during findings assembly.
    
    Args:
        job_record: Original job record
        redistribution_policy: Policy rules for allowed fields
    
    Returns:
        New JobRecord with only permitted fields
    """
    if redistribution_policy is None:
        # No policy means suppress everything except provenance
        return replace(
            job_record,
            source_record_id=None,
            title=None,
            organization=None,
            location=None,
            canonical_url=None,
            description=None,
            publication_timestamp=None,
            employment_type=None,
            compensation=None,
            experience=None,
            source_data={},
        )
    
    if redistribution_policy.status == RedistributionStatus.NOT_PERMITTED:
        # Redistribution not permitted - suppress all fields except provenance
        return replace(
            job_record,
            source_record_id=None,
            title=None,
            organization=None,
            location=None,
            canonical_url=None,
            description=None,
            publication_timestamp=None,
            employment_type=None,
            compensation=None,
            experience=None,
            source_data={},
        )
    
    # Map common field names
    common_fields = {
        "source_record_id",
        "title",
        "organization",
        "location",
        "canonical_url",
        "description",
        "publication_timestamp",
        "employment_type",
        "compensation",
        "experience",
    }
    
    if redistribution_policy.allowed_fields is None:
        # No restrictions - preserve all fields
        return job_record
    
    # Filter common fields
    allowed_set = set(redistribution_policy.allowed_fields)
    updates: dict[str, Any] = {}
    
    for field_name in common_fields:
        if field_name not in allowed_set:
            updates[field_name] = None
    
    # Filter source_data
    filtered_source_data = {
        key: value
        for key, value in job_record.source_data.items()
        if key in allowed_set
    }
    updates["source_data"] = filtered_source_data
    
    return replace(job_record, **updates)
