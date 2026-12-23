"""Example demonstrating the run planner usage.

This example shows how the run planner resolves different collection modes
and preserves policy decisions in the plan.
"""

from datetime import datetime, timezone

from job_aggregator.application import (
    PolicyEnforcementService,
    RunPlanningService,
)
from job_aggregator.domain import CollectionMode, SourceDefinition
from job_aggregator.ports.commands import StartCollectionCommand
from tests.fakes import (
    FakeClock,
    FakeIdGenerator,
    FakePolicyRegistry,
    FakeSourceRegistry,
    create_permitted_policy,
    create_permitted_source,
)


def main():
    """Demonstrate run planner usage."""
    
    # Set up registries
    source_registry = FakeSourceRegistry()
    policy_registry = FakePolicyRegistry()
    
    # Add some sources
    source_registry.add_source(
        create_permitted_source(
            source_id="daily_api_1",
            modes=(CollectionMode.DAILY,),
            enabled=True,
        )
    )
    source_registry.add_source(
        create_permitted_source(
            source_id="daily_api_2",
            modes=(CollectionMode.DAILY,),
            enabled=True,
        )
    )
    source_registry.add_source(
        create_permitted_source(
            source_id="monthly_dataset",
            modes=(CollectionMode.MONTHLY,),
            enabled=True,
        )
    )
    source_registry.add_source(
        create_permitted_source(
            source_id="on_demand_opportunity",
            modes=(CollectionMode.ON_DEMAND,),
            enabled=True,
        )
    )
    source_registry.add_source(
        create_permitted_source(
            source_id="disabled_source",
            modes=(CollectionMode.DAILY,),
            enabled=False,  # Disabled
        )
    )
    
    # Add policies for enabled sources
    policy_registry.add_policy(create_permitted_policy("daily_api_1"))
    policy_registry.add_policy(create_permitted_policy("daily_api_2"))
    policy_registry.add_policy(create_permitted_policy("monthly_dataset"))
    policy_registry.add_policy(create_permitted_policy("on_demand_opportunity"))
    policy_registry.add_policy(create_permitted_policy("disabled_source"))
    
    # Create services
    policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
    planner = RunPlanningService(
        source_registry=source_registry,
        policy_enforcement=policy_enforcement,
        id_generator=FakeIdGenerator(),
        clock=FakeClock(),
    )
    
    print("=" * 70)
    print("Run Planner Examples")
    print("=" * 70)
    
    # Example 1: Daily mode with auto-selection
    print("\n1. Daily Mode - Auto-select all enabled daily sources")
    print("-" * 70)
    command = StartCollectionCommand(
        mode=CollectionMode.DAILY,
        source_ids=tuple(),  # No explicit sources
        requested_by="scheduler",
    )
    result = planner.plan_run(command)
    
    print(f"Run ID: {result.run.run_id}")
    print(f"Mode: {result.run.mode.value}")
    print(f"Status: {result.run.status.value}")
    print(f"Sources in plan: {len(result.work_items)}")
    for source_id, work_item in result.work_items.items():
        outcome = work_item.policy_snapshot.decision.outcome.value
        print(f"  - {source_id}: {outcome}")
    
    # Example 2: Daily mode with explicit selection
    print("\n2. Daily Mode - Explicit source selection")
    print("-" * 70)
    command = StartCollectionCommand(
        mode=CollectionMode.DAILY,
        source_ids=("daily_api_1",),  # Only one source
        requested_by="operator",
    )
    result = planner.plan_run(command)
    
    print(f"Run ID: {result.run.run_id}")
    print(f"Sources in plan: {len(result.work_items)}")
    for source_id in result.work_items:
        print(f"  - {source_id}")
    
    # Example 3: On-demand mode (requires explicit sources)
    print("\n3. On-Demand Mode - Requires explicit sources")
    print("-" * 70)
    command = StartCollectionCommand(
        mode=CollectionMode.ON_DEMAND,
        source_ids=("on_demand_opportunity",),
        requested_by="operator",
    )
    result = planner.plan_run(command)
    
    print(f"Run ID: {result.run.run_id}")
    print(f"Mode: {result.run.mode.value}")
    print(f"Sources in plan: {len(result.work_items)}")
    for source_id in result.work_items:
        print(f"  - {source_id}")
    
    # Example 4: Preserving rejected sources
    print("\n4. Preserving Rejected Sources")
    print("-" * 70)
    command = StartCollectionCommand(
        mode=CollectionMode.DAILY,
        source_ids=("daily_api_1", "disabled_source"),  # Include disabled
        requested_by="operator",
    )
    result = planner.plan_run(command)
    
    print(f"Run ID: {result.run.run_id}")
    print(f"Sources in plan: {len(result.work_items)}")
    for source_id, work_item in result.work_items.items():
        snapshot = work_item.policy_snapshot
        outcome = snapshot.decision.outcome.value
        reason = snapshot.decision.reason_code
        print(f"  - {source_id}:")
        print(f"      Outcome: {outcome}")
        print(f"      Reason: {reason}")
        print(f"      Policy Version: {snapshot.policy_version}")
    
    # Example 5: Policy snapshot for audit trail
    print("\n5. Policy Snapshot for Audit Trail")
    print("-" * 70)
    command = StartCollectionCommand(
        mode=CollectionMode.DAILY,
        source_ids=("daily_api_1",),
        requested_by="operator",
    )
    result = planner.plan_run(command)
    
    work_item = result.work_items["daily_api_1"]
    snapshot = work_item.policy_snapshot
    
    print(f"Source: {snapshot.source_id}")
    print(f"Policy Version: {snapshot.policy_version}")
    print(f"Decision Outcome: {snapshot.decision.outcome.value}")
    print(f"Evidence Reference: {snapshot.decision.evidence_reference}")
    if snapshot.decision.limits:
        print(f"Rate Limit: {snapshot.decision.limits.requests_per_minute} req/min")
        print(f"Max Pages: {snapshot.decision.limits.max_pages}")
        print(f"Retry Count: {snapshot.decision.limits.retry_count}")
    
    print("\n" + "=" * 70)
    print("Examples completed successfully!")
    print("=" * 70)


if __name__ == "__main__":
    main()
