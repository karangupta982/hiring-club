"""Test fakes and test doubles for unit tests.

This module provides fake implementations of ports for testing without
external dependencies.
"""

from datetime import date, datetime, timezone, timedelta
from typing import Any

from job_aggregator.domain import (
    AccessMethod,
    AccessPolicy,
    AutomationPermission,
    CollectionMode,
    OperatingLimits,
    PolicyClassification,
    PolicyDecision,
    PolicyEvidence,
    PolicyOutcome,
    RedistributionPolicy,
    RedistributionStatus,
    SourceDefinition,
)
from job_aggregator.domain.constants import ReasonCode
from job_aggregator.domain.validation import (
    is_excluded_source,
    is_policy_permitted,
    validate_policy_evidence,
)
from job_aggregator.ports.clock import Clock
from job_aggregator.ports.id_generator import IdGenerator


class FakeSourceRegistry:
    """Test double for source registry."""
    
    def __init__(self):
        self._sources: dict[str, SourceDefinition] = {}
    
    def add_source(self, source: SourceDefinition) -> None:
        self._sources[source.source_id] = source
    
    def load_sources(self) -> dict[str, SourceDefinition]:
        return dict(self._sources)
    
    def get_source(self, source_id: str) -> SourceDefinition | None:
        return self._sources.get(source_id)


class FakePolicyRegistry:
    """Test double for policy registry."""
    
    def __init__(self):
        self._policies: dict[str, AccessPolicy] = {}
        self._outcome_overrides: dict[str, PolicyOutcome] = {}
    
    def add_policy(self, policy: AccessPolicy) -> None:
        self._policies[policy.source_id] = policy
    
    def load_policies(self) -> dict[str, AccessPolicy]:
        return dict(self._policies)
    
    def get_policy(self, source_id: str) -> AccessPolicy | None:
        return self._policies.get(source_id)
    
    def set_policy_outcome(self, source_id: str, outcome: PolicyOutcome) -> None:
        """Set a policy outcome override for testing."""
        self._outcome_overrides[source_id] = outcome
    
    def evaluate(self, source_id: str, policy: AccessPolicy) -> PolicyDecision:
        """Simplified evaluation for testing."""
        # Check for outcome overrides
        if source_id in self._outcome_overrides:
            override_outcome = self._outcome_overrides[source_id]
            if override_outcome == PolicyOutcome.SKIP:
                return PolicyDecision(
                    source_id=source_id,
                    outcome=PolicyOutcome.SKIP,
                    reason_code=ReasonCode.POLICY_DISABLED,
                    policy_version=policy.policy_version,
                    evidence_reference=policy.evidence.url,
                )
            elif override_outcome == PolicyOutcome.EXCLUDE:
                return PolicyDecision(
                    source_id=source_id,
                    outcome=PolicyOutcome.EXCLUDE,
                    reason_code=ReasonCode.EXCLUDED_SOURCE,
                    policy_version=policy.policy_version,
                    evidence_reference=None,
                )
        
        # Check excluded sources
        if is_excluded_source(source_id):
            return PolicyDecision(
                source_id=source_id,
                outcome=PolicyOutcome.EXCLUDE,
                reason_code=ReasonCode.EXCLUDED_SOURCE,
                policy_version=policy.policy_version,
                evidence_reference=None,
            )
        
        # Check if policy permits
        if not is_policy_permitted(policy):
            if policy.classification != PolicyClassification.PERMITTED:
                reason = ReasonCode.POLICY_NOT_PERMITTED
            elif policy.automation_permission != AutomationPermission.ALLOWED:
                reason = ReasonCode.AUTOMATION_DENIED
            elif policy.redistribution.status == RedistributionStatus.NOT_PERMITTED:
                reason = ReasonCode.REDISTRIBUTION_DENIED
            elif not policy.enabled:
                reason = ReasonCode.POLICY_DISABLED
            else:
                reason = ReasonCode.POLICY_NOT_PERMITTED
            
            return PolicyDecision(
                source_id=source_id,
                outcome=PolicyOutcome.SKIP,
                reason_code=reason,
                policy_version=policy.policy_version,
                evidence_reference=policy.evidence.url,
            )
        
        # Validate evidence
        evidence_errors = validate_policy_evidence(policy)
        if evidence_errors:
            return PolicyDecision(
                source_id=source_id,
                outcome=PolicyOutcome.SKIP,
                reason_code=ReasonCode.EVIDENCE_INVALID,
                policy_version=policy.policy_version,
                evidence_reference=policy.evidence.url,
            )
        
        # Permitted
        return PolicyDecision(
            source_id=source_id,
            outcome=PolicyOutcome.PERMIT,
            reason_code=ReasonCode.PERMITTED,
            policy_version=policy.policy_version,
            evidence_reference=policy.evidence.url,
            limits=policy.operating_limits,
            redistribution=policy.redistribution,
        )


class FakeClock:
    """Test double for clock."""
    
    def __init__(self, fixed_time: datetime | None = None):
        self._fixed_time = fixed_time or datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    
    def now(self) -> datetime:
        return self._fixed_time
    
    def set_time(self, time: datetime) -> None:
        self._fixed_time = time
    
    def set_now(self, time: datetime) -> None:
        """Alias for set_time for compatibility."""
        self._fixed_time = time
    
    def advance(self, delta: timedelta) -> None:
        """Advance the clock by a time delta."""
        self._fixed_time = self._fixed_time + delta


class FakeIdGenerator:
    """Test double for ID generator."""
    
    def __init__(self):
        self._counter = 0
    
    def generate_run_id(self) -> str:
        self._counter += 1
        return f"run-{self._counter:04d}"
    
    def reset(self) -> None:
        self._counter = 0


def create_permitted_source(
    source_id: str = "test_source",
    modes: tuple[CollectionMode, ...] = (CollectionMode.DAILY,),
    enabled: bool = True,
) -> SourceDefinition:
    """Create a permitted source definition for testing."""
    return SourceDefinition(
        source_id=source_id,
        adapter_id=f"{source_id}_adapter",
        modes=modes,
        enabled=enabled,
        extraction_profile=None,
    )


def create_permitted_policy(
    source_id: str = "test_source",
    enabled: bool = True,
    automation: AutomationPermission = AutomationPermission.ALLOWED,
    redistribution_status: RedistributionStatus = RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
) -> AccessPolicy:
    """Create a permitted access policy for testing."""
    return AccessPolicy(
        source_id=source_id,
        policy_version="test-v1",
        classification=PolicyClassification.PERMITTED,
        access_method=AccessMethod.PUBLIC_API,
        automation_permission=automation,
        redistribution=RedistributionPolicy(
            status=redistribution_status,
            allowed_fields=None,
            attribution_text="Test attribution",
            license="test-license",
        ),
        evidence=PolicyEvidence(
            url="https://example.com/terms",
            verified_at=date.today(),
            verified_by="test-reviewer",
            notes=None,
        ),
        operating_limits=OperatingLimits(
            requests_per_minute=30,
            max_pages=10,
            concurrency=1,
            retry_count=3,
            backoff_initial_seconds=2.0,
            backoff_max_seconds=30.0,
        ),
        enabled=enabled,
    )
