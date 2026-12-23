"""Domain value objects and helper types.

This module contains small value objects and helper types used across the domain.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class RunPath:
    """Path information for a collection run's output."""
    
    date_path: str  # e.g., "2026-01-01"
    run_number: int
    full_path: str  # e.g., "findings/2026-01-01/run-1/findings.json"


@dataclass(frozen=True)
class PolicySnapshot:
    """Immutable snapshot of policy state at collection time."""
    
    policy_version: str
    access_method: str
    automation_permission: str
    redistribution_status: str
    captured_at: datetime
    limits: dict[str, Any]
    evidence_reference: str | None = None


@dataclass(frozen=True)
class Attribution:
    """Source attribution information."""
    
    text: str | None
    url: str | None
    license: str | None
    required: bool


@dataclass(frozen=True)
class RedistributionMetadata:
    """Redistribution metadata for output."""
    
    status: str
    obligations: tuple[str, ...]
    verified_at: str
    allowed_fields: tuple[str, ...] | None = None


@dataclass(frozen=True)
class SourceStatusCounts:
    """Aggregate counts of source statuses."""
    
    succeeded: int = 0
    succeeded_empty: int = 0
    failed: int = 0
    blocked: int = 0
    skipped: int = 0
    
    @property
    def total(self) -> int:
        """Total number of sources."""
        return (
            self.succeeded + self.succeeded_empty + self.failed + 
            self.blocked + self.skipped
        )
    
    @property
    def has_success(self) -> bool:
        """Whether any sources succeeded."""
        return self.succeeded > 0 or self.succeeded_empty > 0
    
    @property
    def has_failures(self) -> bool:
        """Whether any sources failed or were blocked."""
        return self.failed > 0 or self.blocked > 0


@dataclass(frozen=True)
class RecordIdentity:
    """Identity of a job record for deduplication."""
    
    source_id: str
    record_key: str  # Derived from source_record_id or stable fields
    identity_basis: str  # Description of how identity was determined
    
    def to_string(self) -> str:
        """Convert to a unique string representation."""
        return f"{self.source_id}::{self.record_key}"


@dataclass(frozen=True)
class RequestMetadata:
    """Metadata about a source request."""
    
    attempt_number: int
    timestamp: datetime
    endpoint: str | None = None
    page_number: int | None = None
    offset: int | None = None


@dataclass(frozen=True)
class ResponseClassification:
    """Classification of a source response."""
    
    is_success: bool
    is_retryable: bool
    is_terminal: bool
    is_blocked: bool
    is_empty_candidate: bool
    reason_code: str
    message: str | None = None
