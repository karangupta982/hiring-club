"""Progress management, checkpointing, and overrides.

Task 6.1-6.3: Transactional progress, resume, overrides.
Requirements: 7.1-7.8, 8.1-8.7

Design principles:
- Durable checkpoints at designed boundaries
- Compatible resume (version checks)
- Identity-idempotent replay
- Reviewed overrides with audit trail
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal
from enum import Enum


# ============================================================================
# Progress Stages
# ============================================================================

class CompanyStage(str, Enum):
    """Processing stage for a company."""
    
    PARSED = "parsed"
    PLANNED = "planned"
    DISCOVERING = "discovering"
    FINGERPRINTED = "fingerprinted"
    VALIDATING = "validating"
    COLLECTING = "collecting"
    RETRYING = "retrying"
    INTEGRATING = "integrating"
    COMPLETED = "completed"
    FAILED = "failed"


# ============================================================================
# Checkpoint Boundaries
# ============================================================================

class CheckpointBoundary(str, Enum):
    """Designed checkpoint boundaries."""
    
    ROW_PLANNING = "row_planning"
    DISCOVERY = "discovery"
    SOURCE_VALIDATION = "source_validation"
    PAGE_ACCEPTED = "page_accepted"
    DETAIL_BATCH_ACCEPTED = "detail_batch_accepted"
    ACCEPTED_LEDGER = "accepted_ledger"
    FINDINGS_INTEGRATION = "findings_integration"
    BIJECTION_VALIDATION = "bijection_validation"
    TERMINAL_CLASSIFICATION = "terminal_classification"


# ============================================================================
# Progress State
# ============================================================================

@dataclass
class CompanyProgressState:
    """Durable progress state for one company."""
    
    # Identity
    run_id: str
    row_id: str
    company_name: str | None
    
    # Stage
    stage: CompanyStage
    last_checkpoint: CheckpointBoundary | None = None
    
    # Attempts and counters
    discovery_attempts: int = 0
    validation_attempts: int = 0
    collection_requests: int = 0
    retry_attempts: int = 0
    
    # Pagination state
    pagination_position: dict[str, any] = field(default_factory=dict)
    completed_details: list[str] = field(default_factory=list)
    
    # Collected identities
    accepted_identities: list[str] = field(default_factory=list)
    
    # Counts
    jobs_discovered: int = 0
    jobs_collected: int = 0
    jobs_accepted: int = 0
    
    # Version inputs (for compatibility checking)
    file_hash: str | None = None
    scanner_version: str | None = None
    policy_version: str | None = None
    override_version: str | None = None
    contract_version: str | None = None
    checkpoint_version: str = "1.0"
    
    # Failure info
    failure_reason: str | None = None
    failure_message: str | None = None
    sanitized_errors: list[str] = field(default_factory=list)
    
    # Timing
    started_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    completed_at: datetime | None = None
    
    # Evidence references
    evidence_refs: list[str] = field(default_factory=list)


# ============================================================================
# Checkpoint Manager
# ============================================================================

@dataclass
class CheckpointCompatibility:
    """Result of checkpoint compatibility check."""
    
    is_compatible: bool
    incompatible_reasons: list[str] = field(default_factory=list)
    can_resume: bool = False
    invalidated_boundaries: list[CheckpointBoundary] = field(default_factory=list)


class CheckpointManager:
    """Manages transactional checkpoints and resume.
    
    Persists state at designed boundaries.
    Validates compatibility before resume.
    """
    
    def __init__(self):
        self._checkpoints: dict[str, CompanyProgressState] = {}
    
    def create_checkpoint(
        self,
        state: CompanyProgressState,
        boundary: CheckpointBoundary,
    ) -> CompanyProgressState:
        """Create checkpoint at boundary.
        
        Returns updated state with checkpoint recorded.
        """
        # Update state
        updated = CompanyProgressState(
            run_id=state.run_id,
            row_id=state.row_id,
            company_name=state.company_name,
            stage=state.stage,
            last_checkpoint=boundary,
            discovery_attempts=state.discovery_attempts,
            validation_attempts=state.validation_attempts,
            collection_requests=state.collection_requests,
            retry_attempts=state.retry_attempts,
            pagination_position=state.pagination_position.copy(),
            completed_details=state.completed_details.copy(),
            accepted_identities=state.accepted_identities.copy(),
            jobs_discovered=state.jobs_discovered,
            jobs_collected=state.jobs_collected,
            jobs_accepted=state.jobs_accepted,
            file_hash=state.file_hash,
            scanner_version=state.scanner_version,
            policy_version=state.policy_version,
            override_version=state.override_version,
            contract_version=state.contract_version,
            checkpoint_version=state.checkpoint_version,
            failure_reason=state.failure_reason,
            failure_message=state.failure_message,
            sanitized_errors=state.sanitized_errors.copy(),
            started_at=state.started_at,
            updated_at=datetime.now(),
            completed_at=state.completed_at,
            evidence_refs=state.evidence_refs.copy(),
        )
        
        # Persist (in-memory for this implementation)
        key = f"{state.run_id}:{state.row_id}"
        self._checkpoints[key] = updated
        
        return updated
    
    def get_checkpoint(self, run_id: str, row_id: str) -> CompanyProgressState | None:
        """Get latest checkpoint for company."""
        key = f"{run_id}:{row_id}"
        return self._checkpoints.get(key)
    
    def check_compatibility(
        self,
        checkpoint: CompanyProgressState,
        current_file_hash: str,
        current_scanner_version: str,
        current_policy_version: str,
        current_override_version: str,
        current_contract_version: str,
    ) -> CheckpointCompatibility:
        """Check if checkpoint is compatible for resume."""
        result = CheckpointCompatibility(is_compatible=True, can_resume=True)
        
        # Check file hash
        if checkpoint.file_hash != current_file_hash:
            result.is_compatible = False
            result.incompatible_reasons.append("file_changed")
            result.invalidated_boundaries = list(CheckpointBoundary)
        
        # Check scanner version
        if checkpoint.scanner_version != current_scanner_version:
            result.is_compatible = False
            result.incompatible_reasons.append("scanner_version_changed")
            # Invalidate from beginning
            result.invalidated_boundaries = list(CheckpointBoundary)
        
        # Check policy version
        if checkpoint.policy_version != current_policy_version:
            result.is_compatible = False
            result.incompatible_reasons.append("policy_version_changed")
            # Invalidate from discovery onwards
            result.invalidated_boundaries = [
                CheckpointBoundary.DISCOVERY,
                CheckpointBoundary.SOURCE_VALIDATION,
                CheckpointBoundary.PAGE_ACCEPTED,
                CheckpointBoundary.DETAIL_BATCH_ACCEPTED,
                CheckpointBoundary.ACCEPTED_LEDGER,
                CheckpointBoundary.FINDINGS_INTEGRATION,
                CheckpointBoundary.BIJECTION_VALIDATION,
                CheckpointBoundary.TERMINAL_CLASSIFICATION,
            ]
        
        # Check override version
        if checkpoint.override_version != current_override_version:
            result.is_compatible = False
            result.incompatible_reasons.append("override_version_changed")
            # Invalidate from discovery onwards
            result.invalidated_boundaries = [
                CheckpointBoundary.DISCOVERY,
                CheckpointBoundary.SOURCE_VALIDATION,
                CheckpointBoundary.PAGE_ACCEPTED,
                CheckpointBoundary.DETAIL_BATCH_ACCEPTED,
                CheckpointBoundary.ACCEPTED_LEDGER,
                CheckpointBoundary.FINDINGS_INTEGRATION,
                CheckpointBoundary.BIJECTION_VALIDATION,
                CheckpointBoundary.TERMINAL_CLASSIFICATION,
            ]
        
        # Check contract version
        if checkpoint.contract_version != current_contract_version:
            result.is_compatible = False
            result.incompatible_reasons.append("contract_version_changed")
            # Invalidate from validation onwards
            result.invalidated_boundaries = [
                CheckpointBoundary.SOURCE_VALIDATION,
                CheckpointBoundary.PAGE_ACCEPTED,
                CheckpointBoundary.DETAIL_BATCH_ACCEPTED,
                CheckpointBoundary.ACCEPTED_LEDGER,
                CheckpointBoundary.FINDINGS_INTEGRATION,
                CheckpointBoundary.BIJECTION_VALIDATION,
                CheckpointBoundary.TERMINAL_CLASSIFICATION,
            ]
        
        # Determine if can resume
        if result.is_compatible:
            result.can_resume = True
        elif checkpoint.last_checkpoint not in result.invalidated_boundaries:
            # Can resume from earlier compatible boundary
            result.can_resume = True
        
        return result
    
    def get_resume_state(
        self,
        checkpoint: CompanyProgressState,
        compatibility: CheckpointCompatibility,
    ) -> CompanyProgressState:
        """Get state for resume after compatibility check.
        
        If incompatible, returns state at last compatible boundary.
        """
        if compatibility.is_compatible:
            return checkpoint
        
        # Find last compatible boundary
        if checkpoint.last_checkpoint in compatibility.invalidated_boundaries:
            # Need to restart from an earlier boundary
            # For simplicity, restart from planning
            return CompanyProgressState(
                run_id=checkpoint.run_id,
                row_id=checkpoint.row_id,
                company_name=checkpoint.company_name,
                stage=CompanyStage.PLANNED,
                last_checkpoint=CheckpointBoundary.ROW_PLANNING,
                file_hash=checkpoint.file_hash,
                scanner_version=checkpoint.scanner_version,
                started_at=checkpoint.started_at,
            )
        
        return checkpoint


# ============================================================================
# Overrides
# ============================================================================

@dataclass(frozen=True)
class Override:
    """Reviewed override for exceptional cases.
    
    Cannot:
    - Suppress rows
    - Bypass access controls
    - Fabricate success
    """
    
    override_id: str
    target_row_id: str | None  # Null = by company identity
    target_company_identity: str | None
    
    # Override field and value
    field: Literal[
        "career_url",
        "ats_family",
        "source_id",
        "endpoint_url",
        "pagination_rule",
        "detail_rule",
        "terminal_classification",
    ]
    replacement_value: str
    
    # Review metadata
    rationale: str
    evidence_ref: str
    reviewer: str
    review_timestamp: datetime
    
    # Enablement
    enabled: bool = True
    override_version: str = "1.0"
    
    # Preserved values
    discovered_value: str | None = None


class OverrideRegistry:
    """Registry of reviewed overrides."""
    
    def __init__(self):
        self._overrides: list[Override] = []
        self._version = "1.0"
    
    def add_override(self, override: Override) -> None:
        """Add override to registry."""
        # Validate override
        self._validate_override(override)
        self._overrides.append(override)
    
    def _validate_override(self, override: Override) -> None:
        """Validate override doesn't violate safety rules."""
        # Cannot suppress row (no field for that)
        
        # Cannot bypass access (terminal_classification requires policy evidence)
        if override.field == "terminal_classification":
            if override.replacement_value in ("covered", "validated_empty"):
                raise ValueError("Cannot override to success without evidence")
        
        # Additional validations would go here
        pass
    
    def get_overrides_for_row(self, row_id: str) -> list[Override]:
        """Get enabled overrides for row."""
        return [
            o for o in self._overrides
            if o.enabled and o.target_row_id == row_id
        ]
    
    def get_overrides_for_company(self, company_identity: str) -> list[Override]:
        """Get enabled overrides for company identity."""
        return [
            o for o in self._overrides
            if o.enabled and o.target_company_identity == company_identity
        ]
    
    def check_conflicts(self, row_id: str) -> list[tuple[Override, Override]]:
        """Check for conflicting overrides."""
        overrides = self.get_overrides_for_row(row_id)
        conflicts = []
        
        # Check for same field, different values
        field_values: dict[str, list[Override]] = {}
        for override in overrides:
            if override.field not in field_values:
                field_values[override.field] = []
            field_values[override.field].append(override)
        
        for field, ovs in field_values.items():
            if len(ovs) > 1:
                # Check if all have same value
                values = set(o.replacement_value for o in ovs)
                if len(values) > 1:
                    # Conflict!
                    for i, o1 in enumerate(ovs):
                        for o2 in ovs[i+1:]:
                            conflicts.append((o1, o2))
        
        return conflicts
    
    def get_version(self) -> str:
        """Get current override version."""
        return self._version
