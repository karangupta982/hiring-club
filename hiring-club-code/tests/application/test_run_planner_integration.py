"""Integration tests for run planner with policy enforcement.

These tests verify the complete flow from command to plan result,
including policy evaluation and snapshot preservation.
"""

import pytest

from job_aggregator.application import (
    PolicyEnforcementService,
    RunPlanningService,
)
from job_aggregator.domain import (
    AutomationPermission,
    CollectionMode,
    PolicyOutcome,
    RedistributionStatus,
    RunStatus,
    SourceStatus,
)
from job_aggregator.ports.commands import StartCollectionCommand
from tests.fakes import (
    FakeClock,
    FakeIdGenerator,
    FakePolicyRegistry,
    FakeSourceRegistry,
    create_permitted_policy,
    create_permitted_source,
)


class TestRunPlannerIntegration:
    """Integration tests for complete planning flow."""
    
    def test_complete_daily_run_planning_flow(self):
        """Test complete flow from command to plan with mixed source states."""
        # Arrange - Create a realistic scenario
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        # Valid permitted daily source
        source_registry.add_source(
            create_permitted_source(
                "api_source_1",
                modes=(CollectionMode.DAILY,),
                enabled=True,
            )
        )
        policy_registry.add_policy(create_permitted_policy("api_source_1"))
        
        # Another valid daily source
        source_registry.add_source(
            create_permitted_source(
                "feed_source_2",
                modes=(CollectionMode.DAILY,),
                enabled=True,
            )
        )
        policy_registry.add_policy(create_permitted_policy("feed_source_2"))
        
        # Disabled source
        source_registry.add_source(
            create_permitted_source(
                "disabled_source",
                modes=(CollectionMode.DAILY,),
                enabled=False,
            )
        )
        policy_registry.add_policy(create_permitted_policy("disabled_source"))
        
        # Source with denied automation
        source_registry.add_source(
            create_permitted_source(
                "denied_automation",
                modes=(CollectionMode.DAILY,),
                enabled=True,
            )
        )
        policy_registry.add_policy(
            create_permitted_policy(
                "denied_automation",
                automation=AutomationPermission.DENIED,
            )
        )
        
        # Monthly source (incompatible with DAILY)
        source_registry.add_source(
            create_permitted_source(
                "monthly_source",
                modes=(CollectionMode.MONTHLY,),
                enabled=True,
            )
        )
        policy_registry.add_policy(create_permitted_policy("monthly_source"))
        
        # Create services
        policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
        planner = RunPlanningService(
            source_registry=source_registry,
            policy_enforcement=policy_enforcement,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(),
        )
        
        # Act - Request daily run with auto-selection
        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=tuple(),  # Auto-select
            requested_by="integration_test",
        )
        result = planner.plan_run(command)
        
        # Assert - Verify run metadata
        assert result.run.run_id == "run-0001"
        assert result.run.mode == CollectionMode.DAILY
        assert result.run.status == RunStatus.QUEUED
        assert result.run.requested_by == "integration_test"
        
        # Assert - Should include all enabled daily sources
        # (api_source_1, feed_source_2, denied_automation - all enabled)
        # But denied_automation will be rejected by policy
        assert len(result.work_items) == 3
        assert "api_source_1" in result.work_items
        assert "feed_source_2" in result.work_items
        assert "denied_automation" in result.work_items
        
        # Verify permitted sources have correct policy snapshots
        api_work = result.work_items["api_source_1"]
        assert api_work.policy_snapshot.decision.outcome == PolicyOutcome.PERMIT
        assert api_work.policy_snapshot.policy is not None
        assert api_work.policy_snapshot.decision.limits is not None
        assert api_work.policy_snapshot.decision.redistribution is not None
        
        feed_work = result.work_items["feed_source_2"]
        assert feed_work.policy_snapshot.decision.outcome == PolicyOutcome.PERMIT
        
        # Verify denied_automation is rejected but preserved
        denied_work = result.work_items["denied_automation"]
        assert denied_work.policy_snapshot.decision.outcome == PolicyOutcome.SKIP
        assert denied_work.policy_snapshot.policy is None
    
    def test_explicit_selection_includes_rejected_sources(self):
        """Test that explicitly requested rejected sources appear in plan."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        # Valid source
        source_registry.add_source(
            create_permitted_source("valid_source", enabled=True)
        )
        policy_registry.add_policy(create_permitted_policy("valid_source"))
        
        # Disabled source
        source_registry.add_source(
            create_permitted_source("disabled_source", enabled=False)
        )
        
        policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
        planner = RunPlanningService(
            source_registry=source_registry,
            policy_enforcement=policy_enforcement,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(),
        )
        
        # Act - Explicitly request both sources
        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=("valid_source", "disabled_source"),
            requested_by="test",
        )
        result = planner.plan_run(command)
        
        # Assert - Both sources in plan
        assert len(result.work_items) == 2
        
        # Valid source is permitted
        assert result.work_items["valid_source"].policy_snapshot.decision.outcome == PolicyOutcome.PERMIT
        
        # Disabled source is rejected but preserved
        disabled_snapshot = result.work_items["disabled_source"].policy_snapshot
        assert disabled_snapshot.decision.outcome == PolicyOutcome.SKIP
        assert disabled_snapshot.policy is None  # No policy for rejected
    
    def test_policy_snapshot_captures_decision_context(self):
        """Test that policy snapshots preserve complete decision context."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        source_registry.add_source(create_permitted_source("test_source"))
        policy_registry.add_policy(create_permitted_policy("test_source"))
        
        policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
        planner = RunPlanningService(
            source_registry=source_registry,
            policy_enforcement=policy_enforcement,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(),
        )
        
        # Act
        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=("test_source",),
        )
        result = planner.plan_run(command)
        
        # Assert - Verify complete snapshot
        snapshot = result.work_items["test_source"].policy_snapshot
        
        assert snapshot.source_id == "test_source"
        assert snapshot.policy_version == "test-v1"
        assert snapshot.decision.outcome == PolicyOutcome.PERMIT
        assert snapshot.decision.reason_code == "permitted"
        assert snapshot.decision.policy_version == "test-v1"
        assert snapshot.decision.evidence_reference == "https://example.com/terms"
        
        # Verify limits preserved
        limits = snapshot.decision.limits
        assert limits is not None
        assert limits.requests_per_minute == 30
        assert limits.max_pages == 10
        assert limits.retry_count == 3
        
        # Verify redistribution preserved
        redist = snapshot.decision.redistribution
        assert redist is not None
        assert redist.status == RedistributionStatus.ALLOWED_WITH_ATTRIBUTION
        assert redist.attribution_text == "Test attribution"
    
    def test_multiple_modes_select_different_sources(self):
        """Test that different modes select appropriate sources."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        # Daily-only source
        source_registry.add_source(
            create_permitted_source(
                "daily_only",
                modes=(CollectionMode.DAILY,),
                enabled=True,
            )
        )
        policy_registry.add_policy(create_permitted_policy("daily_only"))
        
        # Monthly-only source
        source_registry.add_source(
            create_permitted_source(
                "monthly_only",
                modes=(CollectionMode.MONTHLY,),
                enabled=True,
            )
        )
        policy_registry.add_policy(create_permitted_policy("monthly_only"))
        
        # Multi-mode source
        source_registry.add_source(
            create_permitted_source(
                "multi_mode",
                modes=(CollectionMode.DAILY, CollectionMode.MONTHLY),
                enabled=True,
            )
        )
        policy_registry.add_policy(create_permitted_policy("multi_mode"))
        
        policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
        planner = RunPlanningService(
            source_registry=source_registry,
            policy_enforcement=policy_enforcement,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(),
        )
        
        # Act - Daily run
        daily_command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=tuple(),
        )
        daily_result = planner.plan_run(daily_command)
        
        # Act - Monthly run
        monthly_command = StartCollectionCommand(
            mode=CollectionMode.MONTHLY,
            source_ids=tuple(),
        )
        monthly_result = planner.plan_run(monthly_command)
        
        # Assert - Daily includes daily-only and multi-mode
        assert len(daily_result.work_items) == 2
        assert "daily_only" in daily_result.work_items
        assert "multi_mode" in daily_result.work_items
        assert "monthly_only" not in daily_result.work_items
        
        # Assert - Monthly includes monthly-only and multi-mode
        assert len(monthly_result.work_items) == 2
        assert "monthly_only" in monthly_result.work_items
        assert "multi_mode" in monthly_result.work_items
        assert "daily_only" not in monthly_result.work_items
    
    def test_on_demand_never_auto_expands(self):
        """Test that on-demand mode never auto-selects sources."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        # Multiple on-demand sources
        for i in range(3):
            source_id = f"on_demand_{i}"
            source_registry.add_source(
                create_permitted_source(
                    source_id,
                    modes=(CollectionMode.ON_DEMAND,),
                    enabled=True,
                )
            )
            policy_registry.add_policy(create_permitted_policy(source_id))
        
        policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
        planner = RunPlanningService(
            source_registry=source_registry,
            policy_enforcement=policy_enforcement,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(),
        )
        
        # Act - On-demand with no explicit sources
        command = StartCollectionCommand(
            mode=CollectionMode.ON_DEMAND,
            source_ids=tuple(),
        )
        result = planner.plan_run(command)
        
        # Assert - Should have zero sources (not auto-expanded)
        assert len(result.work_items) == 0
        
        # Act - On-demand with explicit source
        explicit_command = StartCollectionCommand(
            mode=CollectionMode.ON_DEMAND,
            source_ids=("on_demand_1",),
        )
        explicit_result = planner.plan_run(explicit_command)
        
        # Assert - Should have only the explicit source
        assert len(explicit_result.work_items) == 1
        assert "on_demand_1" in explicit_result.work_items
    
    def test_run_ids_are_unique_across_plans(self):
        """Test that each plan gets a unique run ID."""
        # Arrange
        source_registry = FakeSourceRegistry()
        policy_registry = FakePolicyRegistry()
        
        source_registry.add_source(create_permitted_source("test_source"))
        policy_registry.add_policy(create_permitted_policy("test_source"))
        
        policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
        planner = RunPlanningService(
            source_registry=source_registry,
            policy_enforcement=policy_enforcement,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(),
        )
        
        # Act - Create multiple plans
        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=("test_source",),
        )
        
        results = [planner.plan_run(command) for _ in range(5)]
        
        # Assert - All run IDs are unique
        run_ids = [r.run.run_id for r in results]
        assert len(set(run_ids)) == 5
        assert run_ids == ["run-0001", "run-0002", "run-0003", "run-0004", "run-0005"]
