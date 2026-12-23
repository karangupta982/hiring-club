"""Tests for policy enforcement service.

These tests verify the fail-closed policy enforcement layer that evaluates
sources against policy and returns machine-readable decisions.
"""

import pytest
from datetime import date

from job_aggregator.application.policy_enforcement import (
    PolicyEnforcementService,
    PolicySnapshot,
)
from job_aggregator.domain import (
    AccessMethod,
    AccessPolicy,
    AdapterKind,
    AutomationPermission,
    CollectionMode,
    OperatingLimits,
    PolicyClassification,
    PolicyEvidence,
    PolicyOutcome,
    RedistributionPolicy,
    RedistributionStatus,
    SourceDefinition,
)
from job_aggregator.domain.constants import ReasonCode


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
        self._evaluator = None  # Will use real evaluator logic
    
    def add_policy(self, policy: AccessPolicy) -> None:
        self._policies[policy.source_id] = policy
    
    def load_policies(self) -> dict[str, AccessPolicy]:
        return dict(self._policies)
    
    def get_policy(self, source_id: str) -> AccessPolicy | None:
        return self._policies.get(source_id)
    
    def evaluate(self, source_id: str, policy: AccessPolicy):
        """Simplified evaluation for testing."""
        from job_aggregator.domain.constants import ReasonCode
        from job_aggregator.domain.models import PolicyDecision, PolicyOutcome
        from job_aggregator.domain.validation import (
            is_excluded_source,
            is_policy_permitted,
            validate_policy_evidence,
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


class TestPolicyEnforcementService:
    """Tests for PolicyEnforcementService."""
    
    def test_evaluate_source_permits_valid_source(self):
        """Test that a fully valid source is permitted."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        source = create_permitted_source("test_source")
        policy = create_permitted_policy("test_source")
        
        source_registry.add_source(source)
        policy_registry.add_policy(policy)
        
        service = PolicyEnforcementService(source_registry, policy_registry)
        
        # Act
        snapshot = service.evaluate_source("test_source", CollectionMode.DAILY)
        
        # Assert
        assert snapshot.source_id == "test_source"
        assert snapshot.decision.outcome == PolicyOutcome.PERMIT
        assert snapshot.decision.reason_code == ReasonCode.PERMITTED
        assert snapshot.policy is not None
        assert snapshot.policy.source_id == "test_source"
        assert snapshot.decision.limits is not None
        assert snapshot.decision.redistribution is not None
    
    def test_evaluate_source_skips_missing_source(self):
        """Test that a source not in registry is skipped."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        service = PolicyEnforcementService(source_registry, policy_registry)
        
        # Act
        snapshot = service.evaluate_source("missing_source", CollectionMode.DAILY)
        
        # Assert
        assert snapshot.source_id == "missing_source"
        assert snapshot.decision.outcome == PolicyOutcome.SKIP
        assert snapshot.decision.reason_code == ReasonCode.SOURCE_DISABLED
        assert snapshot.policy is None
    
    def test_evaluate_source_skips_disabled_source(self):
        """Test that a disabled source is skipped."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        source = create_permitted_source("test_source", enabled=False)
        source_registry.add_source(source)
        
        service = PolicyEnforcementService(source_registry, policy_registry)
        
        # Act
        snapshot = service.evaluate_source("test_source", CollectionMode.DAILY)
        
        # Assert
        assert snapshot.decision.outcome == PolicyOutcome.SKIP
        assert snapshot.decision.reason_code == ReasonCode.SOURCE_DISABLED
        assert snapshot.policy is None
    
    def test_evaluate_source_skips_mode_incompatible(self):
        """Test that a source incompatible with mode is skipped."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        # Source only supports MONTHLY
        source = create_permitted_source("test_source", modes=(CollectionMode.MONTHLY,))
        source_registry.add_source(source)
        
        service = PolicyEnforcementService(source_registry, policy_registry)
        
        # Act - request DAILY mode
        snapshot = service.evaluate_source("test_source", CollectionMode.DAILY)
        
        # Assert
        assert snapshot.decision.outcome == PolicyOutcome.SKIP
        assert snapshot.decision.reason_code == ReasonCode.POLICY_NOT_PERMITTED
        assert snapshot.policy is None
    
    def test_evaluate_source_skips_missing_policy(self):
        """Test that a source without policy is skipped."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        source = create_permitted_source("test_source")
        source_registry.add_source(source)
        # No policy added
        
        service = PolicyEnforcementService(source_registry, policy_registry)
        
        # Act
        snapshot = service.evaluate_source("test_source", CollectionMode.DAILY)
        
        # Assert
        assert snapshot.decision.outcome == PolicyOutcome.SKIP
        assert snapshot.decision.reason_code == ReasonCode.MISSING_EVIDENCE
        assert snapshot.policy is None
    
    def test_evaluate_source_skips_disabled_policy(self):
        """Test that a source with disabled policy is skipped."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        source = create_permitted_source("test_source")
        policy = create_permitted_policy("test_source", enabled=False)
        
        source_registry.add_source(source)
        policy_registry.add_policy(policy)
        
        service = PolicyEnforcementService(source_registry, policy_registry)
        
        # Act
        snapshot = service.evaluate_source("test_source", CollectionMode.DAILY)
        
        # Assert
        assert snapshot.decision.outcome == PolicyOutcome.SKIP
        assert snapshot.decision.reason_code == ReasonCode.POLICY_DISABLED
        assert snapshot.policy is None
    
    def test_evaluate_source_skips_automation_denied(self):
        """Test that a source with denied automation is skipped."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        source = create_permitted_source("test_source")
        policy = create_permitted_policy(
            "test_source",
            automation=AutomationPermission.DENIED,
        )
        
        source_registry.add_source(source)
        policy_registry.add_policy(policy)
        
        service = PolicyEnforcementService(source_registry, policy_registry)
        
        # Act
        snapshot = service.evaluate_source("test_source", CollectionMode.DAILY)
        
        # Assert
        assert snapshot.decision.outcome == PolicyOutcome.SKIP
        assert snapshot.decision.reason_code == ReasonCode.AUTOMATION_DENIED
        assert snapshot.policy is None
    
    def test_evaluate_source_skips_redistribution_denied(self):
        """Test that a source with denied redistribution is skipped."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        source = create_permitted_source("test_source")
        policy = create_permitted_policy(
            "test_source",
            redistribution_status=RedistributionStatus.NOT_PERMITTED,
        )
        
        source_registry.add_source(source)
        policy_registry.add_policy(policy)
        
        service = PolicyEnforcementService(source_registry, policy_registry)
        
        # Act
        snapshot = service.evaluate_source("test_source", CollectionMode.DAILY)
        
        # Assert
        assert snapshot.decision.outcome == PolicyOutcome.SKIP
        assert snapshot.decision.reason_code == ReasonCode.REDISTRIBUTION_DENIED
        assert snapshot.policy is None
    
    def test_evaluate_source_excludes_linkedin(self):
        """Test that LinkedIn is always excluded."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        source = create_permitted_source("linkedin")
        policy = create_permitted_policy("linkedin")
        
        source_registry.add_source(source)
        policy_registry.add_policy(policy)
        
        service = PolicyEnforcementService(source_registry, policy_registry)
        
        # Act
        snapshot = service.evaluate_source("linkedin", CollectionMode.DAILY)
        
        # Assert
        assert snapshot.decision.outcome == PolicyOutcome.EXCLUDE
        assert snapshot.decision.reason_code == ReasonCode.EXCLUDED_SOURCE
        assert snapshot.policy is None
    
    def test_evaluate_source_excludes_naukri(self):
        """Test that Naukri is always excluded."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        source = create_permitted_source("naukri")
        policy = create_permitted_policy("naukri")
        
        source_registry.add_source(source)
        policy_registry.add_policy(policy)
        
        service = PolicyEnforcementService(source_registry, policy_registry)
        
        # Act
        snapshot = service.evaluate_source("naukri", CollectionMode.DAILY)
        
        # Assert
        assert snapshot.decision.outcome == PolicyOutcome.EXCLUDE
        assert snapshot.decision.reason_code == ReasonCode.EXCLUDED_SOURCE
    
    def test_evaluate_sources_returns_all_snapshots(self):
        """Test that evaluate_sources returns a snapshot for each source."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        # Add valid source
        source1 = create_permitted_source("source1")
        policy1 = create_permitted_policy("source1")
        source_registry.add_source(source1)
        policy_registry.add_policy(policy1)
        
        # Add disabled source
        source2 = create_permitted_source("source2", enabled=False)
        source_registry.add_source(source2)
        
        service = PolicyEnforcementService(source_registry, policy_registry)
        
        # Act
        snapshots = service.evaluate_sources(
            ["source1", "source2"],
            CollectionMode.DAILY,
        )
        
        # Assert
        assert len(snapshots) == 2
        assert snapshots["source1"].decision.outcome == PolicyOutcome.PERMIT
        assert snapshots["source2"].decision.outcome == PolicyOutcome.SKIP
    
    def test_get_permitted_sources_returns_only_permitted(self):
        """Test that get_permitted_sources returns only permitted sources."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        # Add valid daily source
        source1 = create_permitted_source("daily_source", modes=(CollectionMode.DAILY,))
        policy1 = create_permitted_policy("daily_source")
        source_registry.add_source(source1)
        policy_registry.add_policy(policy1)
        
        # Add disabled source
        source2 = create_permitted_source("disabled_source", enabled=False)
        policy2 = create_permitted_policy("disabled_source")
        source_registry.add_source(source2)
        policy_registry.add_policy(policy2)
        
        # Add monthly source (incompatible with DAILY mode)
        source3 = create_permitted_source("monthly_source", modes=(CollectionMode.MONTHLY,))
        policy3 = create_permitted_policy("monthly_source")
        source_registry.add_source(source3)
        policy_registry.add_policy(policy3)
        
        # Add source without policy
        source4 = create_permitted_source("no_policy_source")
        source_registry.add_source(source4)
        
        service = PolicyEnforcementService(source_registry, policy_registry)
        
        # Act
        permitted = service.get_permitted_sources(CollectionMode.DAILY)
        
        # Assert
        assert len(permitted) == 1
        assert "daily_source" in permitted
        assert "disabled_source" not in permitted
        assert "monthly_source" not in permitted
        assert "no_policy_source" not in permitted
    
    def test_get_permitted_sources_respects_mode(self):
        """Test that get_permitted_sources filters by collection mode."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        # Add source supporting both DAILY and MONTHLY
        source1 = create_permitted_source(
            "multi_mode_source",
            modes=(CollectionMode.DAILY, CollectionMode.MONTHLY),
        )
        policy1 = create_permitted_policy("multi_mode_source")
        source_registry.add_source(source1)
        policy_registry.add_policy(policy1)
        
        # Add DAILY-only source
        source2 = create_permitted_source("daily_source", modes=(CollectionMode.DAILY,))
        policy2 = create_permitted_policy("daily_source")
        source_registry.add_source(source2)
        policy_registry.add_policy(policy2)
        
        # Add MONTHLY-only source
        source3 = create_permitted_source("monthly_source", modes=(CollectionMode.MONTHLY,))
        policy3 = create_permitted_policy("monthly_source")
        source_registry.add_source(source3)
        policy_registry.add_policy(policy3)
        
        service = PolicyEnforcementService(source_registry, policy_registry)
        
        # Act
        daily_permitted = service.get_permitted_sources(CollectionMode.DAILY)
        monthly_permitted = service.get_permitted_sources(CollectionMode.MONTHLY)
        
        # Assert
        assert len(daily_permitted) == 2
        assert "multi_mode_source" in daily_permitted
        assert "daily_source" in daily_permitted
        
        assert len(monthly_permitted) == 2
        assert "multi_mode_source" in monthly_permitted
        assert "monthly_source" in monthly_permitted
    
    def test_policy_snapshot_is_immutable(self):
        """Test that PolicySnapshot captures immutable state."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        source = create_permitted_source("test_source")
        policy = create_permitted_policy("test_source")
        
        source_registry.add_source(source)
        policy_registry.add_policy(policy)
        
        service = PolicyEnforcementService(source_registry, policy_registry)
        
        # Act - get snapshot
        snapshot1 = service.evaluate_source("test_source", CollectionMode.DAILY)
        
        # Modify policy registry (simulate policy change)
        updated_policy = create_permitted_policy("test_source", enabled=False)
        updated_policy = AccessPolicy(
            source_id=updated_policy.source_id,
            policy_version="test-v2",  # Different version
            classification=updated_policy.classification,
            access_method=updated_policy.access_method,
            automation_permission=updated_policy.automation_permission,
            redistribution=updated_policy.redistribution,
            evidence=updated_policy.evidence,
            operating_limits=updated_policy.operating_limits,
            enabled=False,
        )
        policy_registry.add_policy(updated_policy)
        
        # Get new snapshot
        snapshot2 = service.evaluate_source("test_source", CollectionMode.DAILY)
        
        # Assert - snapshots are independent
        assert snapshot1.policy_version == "test-v1"
        assert snapshot1.decision.outcome == PolicyOutcome.PERMIT
        
        assert snapshot2.policy_version == "test-v2"
        assert snapshot2.decision.outcome == PolicyOutcome.SKIP
        
        # Original snapshot unchanged
        assert snapshot1.decision.outcome == PolicyOutcome.PERMIT
    
    def test_fail_closed_on_invalid_evidence(self):
        """Test that invalid evidence causes skip decision."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        source = create_permitted_source("test_source")
        
        # Create policy with missing verification date
        policy = AccessPolicy(
            source_id="test_source",
            policy_version="test-v1",
            classification=PolicyClassification.PERMITTED,
            access_method=AccessMethod.PUBLIC_API,
            automation_permission=AutomationPermission.ALLOWED,
            redistribution=RedistributionPolicy(
                status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
                allowed_fields=None,
                attribution_text="Test",
                license="test",
            ),
            evidence=PolicyEvidence(
                url="https://example.com/terms",
                verified_at=None,  # Missing!
                verified_by="test",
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
            enabled=True,
        )
        
        source_registry.add_source(source)
        policy_registry.add_policy(policy)
        
        service = PolicyEnforcementService(source_registry, policy_registry)
        
        # Act
        snapshot = service.evaluate_source("test_source", CollectionMode.DAILY)
        
        # Assert
        assert snapshot.decision.outcome == PolicyOutcome.SKIP
        assert snapshot.decision.reason_code == ReasonCode.EVIDENCE_INVALID
        assert snapshot.policy is None
