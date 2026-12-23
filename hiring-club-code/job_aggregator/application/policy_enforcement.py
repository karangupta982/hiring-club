"""Policy enforcement service for adapter enablement.

This module implements the fail-closed policy enforcement layer that sits between
run planning and adapter invocation. It evaluates each requested source against
current policy and returns machine-readable permit, skip, exclude, and block
decisions with policy versions and applicable limits.

The key principle is fail-closed: if any check fails (missing policy, stale
evidence, disabled source, etc.), the source is not permitted.
"""

from dataclasses import dataclass
from typing import Protocol

from job_aggregator.domain import (
    AccessPolicy,
    CollectionMode,
    PolicyDecision,
    PolicyOutcome,
    SourceDefinition,
)
from job_aggregator.domain.constants import ReasonCode
from job_aggregator.domain.validation import is_mode_compatible
from job_aggregator.ports.registry import PolicyRegistry, SourceRegistry


@dataclass(frozen=True)
class PolicySnapshot:
    """Immutable policy snapshot for a source at a point in time.
    
    This captures the policy state used for a specific run decision,
    allowing audit trail and verification that the decision was made
    with specific policy version and evidence.
    """
    
    source_id: str
    policy_version: str
    decision: PolicyDecision
    policy: AccessPolicy | None  # None if policy missing or excluded


class PolicyEnforcement(Protocol):
    """Port for policy enforcement service.
    
    This service evaluates sources against policy and returns decisions
    with immutable snapshots for audit trail.
    """
    
    def evaluate_source(
        self,
        source_id: str,
        mode: CollectionMode,
    ) -> PolicySnapshot:
        """Evaluate a single source for a given collection mode.
        
        Args:
            source_id: The source identifier
            mode: The collection mode being executed
            
        Returns:
            PolicySnapshot with decision and policy metadata
        """
        ...
    
    def evaluate_sources(
        self,
        source_ids: list[str],
        mode: CollectionMode,
    ) -> dict[str, PolicySnapshot]:
        """Evaluate multiple sources for a given collection mode.
        
        Args:
            source_ids: List of source identifiers to evaluate
            mode: The collection mode being executed
            
        Returns:
            Dictionary mapping source_id to PolicySnapshot
        """
        ...
    
    def get_permitted_sources(
        self,
        mode: CollectionMode,
    ) -> list[str]:
        """Get all sources permitted for a collection mode.
        
        This returns the enabled adapter set as the intersection of:
        - Compatible configuration
        - Current verified policy
        - Automation permission
        - Redistribution permission
        - Valid evidence
        
        Args:
            mode: The collection mode
            
        Returns:
            List of source IDs that are permitted for the mode
        """
        ...


class PolicyEnforcementService:
    """Implementation of policy enforcement service.
    
    This service loads current policy at evaluation time (fail-closed by default),
    evaluates each source against policy requirements, and returns immutable
    snapshots suitable for audit trail.
    """
    
    def __init__(
        self,
        source_registry: SourceRegistry,
        policy_registry: PolicyRegistry,
    ):
        """Initialize the policy enforcement service.
        
        Args:
            source_registry: Registry for loading source configuration
            policy_registry: Registry for loading and evaluating policies
        """
        self._source_registry = source_registry
        self._policy_registry = policy_registry
    
    def evaluate_source(
        self,
        source_id: str,
        mode: CollectionMode,
    ) -> PolicySnapshot:
        """Evaluate a single source for a given collection mode.
        
        This implements fail-closed evaluation:
        1. Load current source configuration (fail if missing)
        2. Check mode compatibility (skip if incompatible)
        3. Load current policy (fail if missing)
        4. Evaluate policy (permit only if all checks pass)
        
        Args:
            source_id: The source identifier
            mode: The collection mode being executed
            
        Returns:
            PolicySnapshot with decision and policy metadata
        """
        # Load source configuration
        source = self._source_registry.get_source(source_id)
        
        if source is None:
            # Source not configured - skip with reason
            return PolicySnapshot(
                source_id=source_id,
                policy_version="unknown",
                decision=PolicyDecision(
                    source_id=source_id,
                    outcome=PolicyOutcome.SKIP,
                    reason_code=ReasonCode.SOURCE_DISABLED,
                    policy_version="unknown",
                    evidence_reference=None,
                    limits=None,
                    redistribution=None,
                ),
                policy=None,
            )
        
        # Check source is enabled in configuration
        if not source.enabled:
            return PolicySnapshot(
                source_id=source_id,
                policy_version="unknown",
                decision=PolicyDecision(
                    source_id=source_id,
                    outcome=PolicyOutcome.SKIP,
                    reason_code=ReasonCode.SOURCE_DISABLED,
                    policy_version="unknown",
                    evidence_reference=None,
                    limits=None,
                    redistribution=None,
                ),
                policy=None,
            )
        
        # Check mode compatibility
        if not is_mode_compatible(source, mode):
            return PolicySnapshot(
                source_id=source_id,
                policy_version="unknown",
                decision=PolicyDecision(
                    source_id=source_id,
                    outcome=PolicyOutcome.SKIP,
                    reason_code=ReasonCode.POLICY_NOT_PERMITTED,
                    policy_version="unknown",
                    evidence_reference=None,
                    limits=None,
                    redistribution=None,
                ),
                policy=None,
            )
        
        # Load current policy (reload for each evaluation - never cached)
        policy = self._policy_registry.get_policy(source_id)
        
        if policy is None:
            # Policy missing - fail closed
            return PolicySnapshot(
                source_id=source_id,
                policy_version="unknown",
                decision=PolicyDecision(
                    source_id=source_id,
                    outcome=PolicyOutcome.SKIP,
                    reason_code=ReasonCode.MISSING_EVIDENCE,
                    policy_version="unknown",
                    evidence_reference=None,
                    limits=None,
                    redistribution=None,
                ),
                policy=None,
            )
        
        # Evaluate policy through registry
        decision = self._policy_registry.evaluate(source_id, policy)
        
        # Create immutable snapshot
        return PolicySnapshot(
            source_id=source_id,
            policy_version=policy.policy_version,
            decision=decision,
            policy=policy if decision.outcome == PolicyOutcome.PERMIT else None,
        )
    
    def evaluate_sources(
        self,
        source_ids: list[str],
        mode: CollectionMode,
    ) -> dict[str, PolicySnapshot]:
        """Evaluate multiple sources for a given collection mode.
        
        Args:
            source_ids: List of source identifiers to evaluate
            mode: The collection mode being executed
            
        Returns:
            Dictionary mapping source_id to PolicySnapshot
        """
        results: dict[str, PolicySnapshot] = {}
        
        for source_id in source_ids:
            snapshot = self.evaluate_source(source_id, mode)
            results[source_id] = snapshot
        
        return results
    
    def get_permitted_sources(
        self,
        mode: CollectionMode,
    ) -> list[str]:
        """Get all sources permitted for a collection mode.
        
        This returns the enabled adapter set as the intersection of:
        - Compatible configuration
        - Current verified policy
        - Automation permission
        - Redistribution permission
        - Valid evidence
        
        Args:
            mode: The collection mode
            
        Returns:
            List of source IDs that are permitted for the mode
        """
        # Load all sources
        all_sources = self._source_registry.load_sources()
        
        permitted: list[str] = []
        
        for source_id, source in all_sources.items():
            # Quick filter: must be enabled and mode-compatible
            if not source.enabled:
                continue
            
            if not is_mode_compatible(source, mode):
                continue
            
            # Evaluate policy
            snapshot = self.evaluate_source(source_id, mode)
            
            if snapshot.decision.outcome == PolicyOutcome.PERMIT:
                permitted.append(source_id)
        
        return permitted
