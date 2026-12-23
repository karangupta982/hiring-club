"""Core domain models for the Global Job Aggregation Platform.

This module defines collection modes, source descriptors, policies, operating limits,
redistribution rules, job records, provenance, statuses, checkpoints, and findings models.

All models use immutable dataclasses with explicit type hints. All normalized job fields
are explicitly nullable when unavailable from a source.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from typing import Any, Literal


# ============================================================================
# Collection Modes
# ============================================================================

class CollectionMode(str, Enum):
    """Execution categories for collection runs."""
    
    DAILY = "daily"
    MONTHLY = "monthly"
    COMPANY_ATS = "company_ats"
    ON_DEMAND = "on_demand"


# ============================================================================
# Source and Adapter Descriptors
# ============================================================================

class AdapterKind(str, Enum):
    """Type of adapter implementation."""
    
    PUBLIC_API = "public_api"
    RSS_ATOM = "rss_atom"
    OPEN_DATA = "open_data"
    ATS = "ats"
    PERMITTED_BROWSER = "permitted_browser"
    CONFIG_EXTRACTION = "config_extraction"


@dataclass(frozen=True)
class AdapterDescriptor:
    """Metadata describing an adapter implementation."""
    
    adapter_id: str
    source_id: str
    supported_modes: tuple[CollectionMode, ...]
    adapter_kind: AdapterKind
    schema_version: str
    requires_company_context: bool = False
    description: str | None = None


@dataclass(frozen=True)
class SourceDefinition:
    """Configuration for a source."""
    
    source_id: str
    adapter_id: str
    modes: tuple[CollectionMode, ...]
    enabled: bool
    extraction_profile: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


# ============================================================================
# Access Policies and Operating Limits
# ============================================================================

class AccessMethod(str, Enum):
    """Permitted method for accessing a source."""
    
    PUBLIC_API = "public_api"
    PUBLIC_RSS = "public_rss"
    OPEN_DATA = "open_data"
    PUBLIC_ATS = "public_ats"
    PERMITTED_BROWSER = "permitted_browser"


class AutomationPermission(str, Enum):
    """Whether automated collection is permitted."""
    
    ALLOWED = "allowed"
    DENIED = "denied"
    CONDITIONAL = "conditional"


class RedistributionStatus(str, Enum):
    """Redistribution permission status."""
    
    ALLOWED = "allowed"
    ALLOWED_WITH_ATTRIBUTION = "allowed_with_attribution"
    NOT_PERMITTED = "not_permitted"
    CONDITIONAL = "conditional"


class PolicyClassification(str, Enum):
    """Source classification in the policy registry."""
    
    PERMITTED = "permitted"
    DISABLED = "disabled"
    EXCLUDED = "excluded"
    UNVERIFIED = "unverified"


@dataclass(frozen=True)
class OperatingLimits:
    """Source-specific operating constraints."""
    
    requests_per_minute: int | None = None
    max_pages: int | None = None
    max_records: int | None = None
    concurrency: int = 1
    retry_count: int = 3
    backoff_initial_seconds: float = 2.0
    backoff_max_seconds: float = 30.0
    timeout_seconds: float = 30.0


@dataclass(frozen=True)
class RedistributionPolicy:
    """Rules governing redistribution of collected data."""
    
    status: RedistributionStatus
    allowed_fields: tuple[str, ...] | None = None
    attribution_text: str | None = None
    attribution_url: str | None = None
    license: str | None = None
    obligations: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class PolicyEvidence:
    """Documentation of policy verification."""
    
    url: str | None
    verified_at: date
    verified_by: str
    expiry_date: date | None = None
    notes: str | None = None


@dataclass(frozen=True)
class AccessPolicy:
    """Complete access and redistribution policy for a source."""
    
    source_id: str
    classification: PolicyClassification
    access_method: AccessMethod
    automation_permission: AutomationPermission
    redistribution: RedistributionPolicy
    evidence: PolicyEvidence
    operating_limits: OperatingLimits
    enabled: bool
    policy_version: str


class PolicyOutcome(str, Enum):
    """Result of a policy evaluation."""
    
    PERMIT = "permit"
    SKIP = "skip"
    EXCLUDE = "exclude"
    BLOCK = "block"


@dataclass(frozen=True)
class PolicyDecision:
    """Result of evaluating a source against access policy."""
    
    source_id: str
    outcome: PolicyOutcome
    reason_code: str
    policy_version: str
    evidence_reference: str | None = None
    limits: OperatingLimits | None = None
    redistribution: RedistributionPolicy | None = None


# ============================================================================
# Job Records and Provenance
# ============================================================================

@dataclass(frozen=True)
class Provenance:
    """Source attribution and collection metadata for a job record."""
    
    source_id: str
    source_record_url: str | None
    collected_via: str
    policy_version: str
    attribution: dict[str, Any]
    redistribution: dict[str, Any]


@dataclass(frozen=True)
class JobRecord:
    """Normalized job listing with explicit nullable fields.
    
    All common normalized fields are explicitly present and nullable.
    When a field is unavailable from a source, it is represented as None.
    Source-specific data is preserved in source_data.
    """
    
    # Core identity and metadata
    source_record_id: str | None
    collection_timestamp: str  # ISO 8601 format
    provenance: Provenance
    
    # Common normalized fields - all explicitly nullable
    title: str | None = None
    organization: str | None = None
    location: str | None = None
    canonical_url: str | None = None
    description: str | None = None
    publication_timestamp: str | None = None  # ISO 8601 format
    employment_type: str | None = None
    compensation: dict[str, Any] | None = None
    experience: dict[str, Any] | str | None = None
    
    # Source-specific data preserved as-is
    source_data: dict[str, Any] = field(default_factory=dict)


# ============================================================================
# Statuses
# ============================================================================

class RunStatus(str, Enum):
    """Overall status of a collection run."""
    
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors"
    FAILED = "failed"
    INTERRUPTED = "interrupted"


class SourceStatus(str, Enum):
    """Status of collection from a single source."""
    
    PLANNED = "planned"
    POLICY_REJECTED = "policy_rejected"
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    SUCCEEDED_EMPTY = "succeeded_empty"
    EMPTY_UNVERIFIED = "empty_unverified"
    RETRY_WAIT = "retry_wait"
    BLOCKED = "blocked"
    FAILED = "failed"
    INTERRUPTED = "interrupted"


class CompanyStatus(str, Enum):
    """Status of company-specific collection in Company ATS mode."""
    
    PLANNED = "planned"
    MAPPED = "mapped"
    UNRESOLVED = "unresolved"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    SUCCEEDED_EMPTY = "succeeded_empty"
    FAILED = "failed"
    BLOCKED = "blocked"


# ============================================================================
# Checkpoints
# ============================================================================

@dataclass(frozen=True)
class Checkpoint:
    """Progress marker for resumable collection from a source."""
    
    source_id: str
    checkpoint_type: str  # e.g., "page", "offset", "version", "cursor"
    checkpoint_value: str | int | dict[str, Any]
    schema_version: str
    created_at: datetime
    items_processed: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


# ============================================================================
# Findings and Results
# ============================================================================

@dataclass(frozen=True)
class SourceMetrics:
    """Metrics for a source's collection execution."""
    
    jobs: int = 0
    duplicates: int = 0
    duration_ms: int = 0
    retries: int = 0
    pages_processed: int = 0
    records_examined: int = 0


@dataclass(frozen=True)
class ErrorRecord:
    """Sanitized error information."""
    
    code: str
    message: str
    category: str
    timestamp: str  # ISO 8601 format
    retry_attempt: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CompanyResult:
    """Result for a single company in Company ATS mode."""
    
    company_name: str
    status: CompanyStatus
    careers_url: str | None = None
    resolved_source: str | None = None
    reason: str | None = None
    jobs_collected: int = 0
    errors: tuple[ErrorRecord, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class SourceResult:
    """Complete result for a single source in a collection run."""
    
    source_id: str
    status: SourceStatus
    policy: dict[str, Any]
    attribution: dict[str, Any] | None
    redistribution: dict[str, Any]
    metrics: SourceMetrics
    jobs: tuple[JobRecord, ...]
    errors: tuple[ErrorRecord, ...]
    reason: dict[str, Any] | None = None
    companies: tuple[CompanyResult, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class RunMetadata:
    """Metadata about a collection run."""
    
    run_id: str
    mode: CollectionMode
    started_at: str  # ISO 8601 format
    completed_at: str | None
    status: RunStatus
    source_status_counts: dict[str, int]
    requested_by: str | None = None


@dataclass(frozen=True)
class FindingsDocument:
    """Complete JSON output for a collection run."""
    
    schema_version: str
    run: RunMetadata
    sources: dict[str, SourceResult]


# ============================================================================
# Platform State
# ============================================================================

@dataclass(frozen=True)
class DuplicateRelationship:
    """Record of duplicate job records within a source."""
    
    source_id: str
    canonical_record_id: str
    duplicate_record_id: str
    detected_at: datetime
    identity_basis: str  # What fields were used for identity


@dataclass(frozen=True)
class SourceProgress:
    """Progress tracking for a source during collection."""
    
    run_id: str
    source_id: str
    status: SourceStatus
    started_at: datetime | None = None
    completed_at: datetime | None = None
    checkpoint: Checkpoint | None = None
    metrics: SourceMetrics = field(default_factory=SourceMetrics)
    policy_snapshot: dict[str, Any] = field(default_factory=dict)
    errors: list[ErrorRecord] = field(default_factory=list)


@dataclass(frozen=True)
class CollectionRun:
    """State record for a collection run."""
    
    run_id: str
    mode: CollectionMode
    status: RunStatus
    created_at: datetime
    source_ids: tuple[str, ...]
    started_at: datetime | None = None
    completed_at: datetime | None = None
    requested_by: str | None = None
    schedule_key: str | None = None  # For scheduled runs
    metadata: dict[str, Any] = field(default_factory=dict)


# ============================================================================
# Company Parsing
# ============================================================================

@dataclass(frozen=True)
class CompanyEntry:
    """Normalized company entry from companies.md."""
    
    company_name: str
    careers_url: str | None
    source_hint: str | None
    source_line_number: int
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CompanyParseResult:
    """Result of parsing companies.md."""
    
    eligible_entries: tuple[CompanyEntry, ...]
    validation_errors: tuple[str, ...]
    parse_timestamp: datetime
