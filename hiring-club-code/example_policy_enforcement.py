"""Example usage of the PolicyEnforcementService.

This demonstrates how to use the fail-closed policy enforcement layer
to evaluate sources and get permitted adapter sets.
"""

from datetime import date

from job_aggregator.application import PolicyEnforcementService
from job_aggregator.domain import (
    AccessMethod,
    AccessPolicy,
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


class InMemorySourceRegistry:
    """Example source registry for demonstration."""
    
    def __init__(self):
        self._sources = {
            "daily_api_source": SourceDefinition(
                source_id="daily_api_source",
                adapter_id="api_adapter",
                modes=(CollectionMode.DAILY,),
                enabled=True,
                extraction_profile=None,
            ),
            "monthly_data_source": SourceDefinition(
                source_id="monthly_data_source",
                adapter_id="open_data_adapter",
                modes=(CollectionMode.MONTHLY,),
                enabled=True,
                extraction_profile=None,
            ),
            "disabled_source": SourceDefinition(
                source_id="disabled_source",
                adapter_id="disabled_adapter",
                modes=(CollectionMode.DAILY,),
                enabled=False,
                extraction_profile=None,
            ),
            "linkedin": SourceDefinition(
                source_id="linkedin",
                adapter_id="linkedin_adapter",
                modes=(CollectionMode.DAILY,),
                enabled=True,
                extraction_profile=None,
            ),
        }
    
    def load_sources(self):
        return dict(self._sources)
    
    def get_source(self, source_id: str):
        return self._sources.get(source_id)


class InMemoryPolicyRegistry:
    """Example policy registry for demonstration."""
    
    def __init__(self):
        self._policies = {
            "daily_api_source": AccessPolicy(
                source_id="daily_api_source",
                policy_version="v1",
                classification=PolicyClassification.PERMITTED,
                access_method=AccessMethod.PUBLIC_API,
                automation_permission=AutomationPermission.ALLOWED,
                redistribution=RedistributionPolicy(
                    status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
                    allowed_fields=None,
                    attribution_text="Data from Daily API Source",
                    license="CC-BY-4.0",
                ),
                evidence=PolicyEvidence(
                    url="https://example.com/api/terms",
                    verified_at=date.today(),
                    verified_by="reviewer",
                    notes="Public API with explicit automation permission",
                ),
                operating_limits=OperatingLimits(
                    requests_per_minute=60,
                    max_pages=100,
                    concurrency=2,
                    retry_count=3,
                    backoff_initial_seconds=2.0,
                    backoff_max_seconds=30.0,
                ),
                enabled=True,
            ),
            "monthly_data_source": AccessPolicy(
                source_id="monthly_data_source",
                policy_version="v1",
                classification=PolicyClassification.PERMITTED,
                access_method=AccessMethod.OPEN_DATA,
                automation_permission=AutomationPermission.ALLOWED,
                redistribution=RedistributionPolicy(
                    status=RedistributionStatus.ALLOWED,
                    allowed_fields=None,
                    attribution_text=None,
                    license="Public Domain",
                ),
                evidence=PolicyEvidence(
                    url="https://example.com/data/license",
                    verified_at=date.today(),
                    verified_by="reviewer",
                    notes="Open data with no restrictions",
                ),
                operating_limits=OperatingLimits(
                    requests_per_minute=10,
                    max_pages=1,
                    concurrency=1,
                    retry_count=3,
                    backoff_initial_seconds=5.0,
                    backoff_max_seconds=60.0,
                ),
                enabled=True,
            ),
            # disabled_source has no policy (fail-closed)
            # linkedin will be excluded regardless of policy
            "linkedin": AccessPolicy(
                source_id="linkedin",
                policy_version="v1",
                classification=PolicyClassification.EXCLUDED,
                access_method=AccessMethod.PERMITTED_BROWSER,
                automation_permission=AutomationPermission.DENIED,
                redistribution=RedistributionPolicy(
                    status=RedistributionStatus.NOT_PERMITTED,
                    allowed_fields=None,
                    attribution_text=None,
                    license=None,
                ),
                evidence=PolicyEvidence(
                    url=None,
                    verified_at=None,
                    verified_by=None,
                    notes="Permanently excluded",
                ),
                operating_limits=OperatingLimits(
                    requests_per_minute=0,
                    max_pages=0,
                    concurrency=0,
                    retry_count=0,
                    backoff_initial_seconds=0,
                    backoff_max_seconds=0,
                ),
                enabled=False,
            ),
        }
    
    def load_policies(self):
        return dict(self._policies)
    
    def get_policy(self, source_id: str):
        return self._policies.get(source_id)
    
    def evaluate(self, source_id: str, policy: AccessPolicy):
        """Simplified evaluation."""
        from job_aggregator.domain import PolicyDecision
        from job_aggregator.domain.constants import ReasonCode
        from job_aggregator.domain.validation import is_excluded_source, is_policy_permitted
        
        if is_excluded_source(source_id):
            return PolicyDecision(
                source_id=source_id,
                outcome=PolicyOutcome.EXCLUDE,
                reason_code=ReasonCode.EXCLUDED_SOURCE,
                policy_version=policy.policy_version,
                evidence_reference=None,
            )
        
        if not is_policy_permitted(policy):
            return PolicyDecision(
                source_id=source_id,
                outcome=PolicyOutcome.SKIP,
                reason_code=ReasonCode.POLICY_NOT_PERMITTED,
                policy_version=policy.policy_version,
                evidence_reference=policy.evidence.url,
            )
        
        return PolicyDecision(
            source_id=source_id,
            outcome=PolicyOutcome.PERMIT,
            reason_code=ReasonCode.PERMITTED,
            policy_version=policy.policy_version,
            evidence_reference=policy.evidence.url,
            limits=policy.operating_limits,
            redistribution=policy.redistribution,
        )


def main():
    """Demonstrate policy enforcement service."""
    
    print("=" * 70)
    print("Policy Enforcement Service Example")
    print("=" * 70)
    print()
    
    # Create registries
    source_registry = InMemorySourceRegistry()
    policy_registry = InMemoryPolicyRegistry()
    
    # Create enforcement service
    enforcement = PolicyEnforcementService(source_registry, policy_registry)
    
    print("1. Evaluate individual sources for DAILY mode:")
    print("-" * 70)
    
    sources_to_test = [
        "daily_api_source",
        "monthly_data_source",
        "disabled_source",
        "linkedin",
        "unknown_source",
    ]
    
    for source_id in sources_to_test:
        snapshot = enforcement.evaluate_source(source_id, CollectionMode.DAILY)
        
        print(f"\nSource: {source_id}")
        print(f"  Outcome: {snapshot.decision.outcome.value}")
        print(f"  Reason: {snapshot.decision.reason_code}")
        print(f"  Policy Version: {snapshot.policy_version}")
        
        if snapshot.decision.outcome == PolicyOutcome.PERMIT:
            print(f"  Rate Limit: {snapshot.decision.limits.requests_per_minute} req/min")
            print(f"  Max Pages: {snapshot.decision.limits.max_pages}")
            print(f"  Redistribution: {snapshot.decision.redistribution.status.value}")
    
    print("\n" + "=" * 70)
    print("2. Get all permitted sources by mode:")
    print("-" * 70)
    
    daily_permitted = enforcement.get_permitted_sources(CollectionMode.DAILY)
    monthly_permitted = enforcement.get_permitted_sources(CollectionMode.MONTHLY)
    
    print(f"\nPermitted for DAILY: {daily_permitted}")
    print(f"Permitted for MONTHLY: {monthly_permitted}")
    
    print("\n" + "=" * 70)
    print("3. Batch evaluation:")
    print("-" * 70)
    
    batch_sources = ["daily_api_source", "disabled_source", "linkedin"]
    snapshots = enforcement.evaluate_sources(batch_sources, CollectionMode.DAILY)
    
    for source_id, snapshot in snapshots.items():
        status = "✓ PERMIT" if snapshot.decision.outcome == PolicyOutcome.PERMIT else f"✗ {snapshot.decision.outcome.value.upper()}"
        print(f"{status:15} {source_id:25} ({snapshot.decision.reason_code})")
    
    print("\n" + "=" * 70)
    print("Summary: Fail-Closed Policy Enforcement")
    print("-" * 70)
    print("✓ daily_api_source: Permitted (has valid policy)")
    print("✗ monthly_data_source: Skipped for DAILY (mode incompatible)")
    print("✗ disabled_source: Skipped (disabled in config)")
    print("✗ linkedin: Excluded (permanent exclusion list)")
    print("✗ unknown_source: Skipped (not in registry)")
    print("\nOnly sources passing ALL checks are permitted for collection.")
    print("=" * 70)


if __name__ == "__main__":
    main()
