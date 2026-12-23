"""Tests for run planning service.

These tests verify that the run planner:
1. Resolves source selections correctly based on mode
2. Evaluates sources against policy
3. Creates CollectionRun and SourceProgress records
4. Preserves rejected sources in the plan
5. Stores immutable policy snapshots
"""

from datetime import datetime, timezone

import pytest

from job_aggregator.application.policy_enforcement import (
    PolicyEnforcementService,
    PolicySnapshot,
)
from job_aggregator.application.run_planner import (
    PlanResult,
    RunPlanningService,
    SourceWorkItem,
)
from job_aggregator.domain import (
    CollectionMode,
    PolicyDecision,
    PolicyOutcome,
    RunStatus,
    SourceDefinition,
    SourceStatus,
)
from job_aggregator.domain.constants import ReasonCode
from job_aggregator.ports.commands import StartCollectionCommand
from tests.fakes import FakeClock, FakeIdGenerator, FakePolicyRegistry, FakeSourceRegistry


class TestRunPlanning:
    """Test suite for run planning service."""
    
    def test_daily_mode_auto_selects_all_enabled_sources(self):
        """Daily mode with no explicit sources selects all enabled daily sources."""
        # Arrange
        source_registry = FakeSourceRegistry()
        source_registry.add_source(
            SourceDefinition(
                source_id="daily_source_1",
                adapter_id="adapter_1",
                modes=(CollectionMode.DAILY,),
                enabled=True,
            )
        )
        source_registry.add_source(
            SourceDefinition(
                source_id="daily_source_2",
                adapter_id="adapter_2",
                modes=(CollectionMode.DAILY,),
                enabled=True,
            )
        )
        source_registry.add_source(
            SourceDefinition(
                source_id="monthly_source",
                adapter_id="adapter_3",
                modes=(CollectionMode.MONTHLY,),
                enabled=True,
            )
        )
        
        policy_registry = FakePolicyRegistry()
        policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
        
        planner = RunPlanningService(
            source_registry=source_registry,
            policy_enforcement=policy_enforcement,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(),
        )
        
        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=tuple(),
        )
        
        # Act
        result = planner.plan_run(command)
        
        # Assert
        assert result.run.mode == CollectionMode.DAILY
        assert result.run.status == RunStatus.QUEUED
        assert len(result.work_items) == 2
        assert "daily_source_1" in result.work_items
        assert "daily_source_2" in result.work_items
        assert "monthly_source" not in result.work_items
    
    def test_daily_mode_uses_explicit_sources_when_provided(self):
        """Daily mode with explicit sources uses only those sources."""
        # Arrange
        source_registry = FakeSourceRegistry()
        source_registry.add_source(
            SourceDefinition(
                source_id="daily_source_1",
                adapter_id="adapter_1",
                modes=(CollectionMode.DAILY,),
                enabled=True,
            )
        )
        source_registry.add_source(
            SourceDefinition(
                source_id="daily_source_2",
                adapter_id="adapter_2",
                modes=(CollectionMode.DAILY,),
                enabled=True,
            )
        )
        
        policy_registry = FakePolicyRegistry()
        policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
        
        planner = RunPlanningService(
            source_registry=source_registry,
            policy_enforcement=policy_enforcement,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(),
        )
        
        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=("daily_source_1",),
        )
        
        # Act
        result = planner.plan_run(command)
        
        # Assert
        assert len(result.work_items) == 1
        assert "daily_source_1" in result.work_items
        assert "daily_source_2" not in result.work_items
    
    def test_monthly_mode_auto_selects_all_enabled_sources(self):
        """Monthly mode with no explicit sources selects all enabled monthly sources."""
        # Arrange
        source_registry = FakeSourceRegistry()
        source_registry.add_source(
            SourceDefinition(
                source_id="monthly_source_1",
                adapter_id="adapter_1",
                modes=(CollectionMode.MONTHLY,),
                enabled=True,
            )
        )
        source_registry.add_source(
            SourceDefinition(
                source_id="monthly_source_2",
                adapter_id="adapter_2",
                modes=(CollectionMode.MONTHLY,),
                enabled=True,
            )
        )
        
        policy_registry = FakePolicyRegistry()
        policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
        
        planner = RunPlanningService(
            source_registry=source_registry,
            policy_enforcement=policy_enforcement,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(),
        )
        
        command = StartCollectionCommand(
            mode=CollectionMode.MONTHLY,
            source_ids=tuple(),
        )
        
        # Act
        result = planner.plan_run(command)
        
        # Assert
        assert result.run.mode == CollectionMode.MONTHLY
        assert len(result.work_items) == 2
        assert "monthly_source_1" in result.work_items
        assert "monthly_source_2" in result.work_items
    
    def test_on_demand_requires_explicit_sources(self):
        """On-demand mode requires explicit sources and never auto-expands."""
        # Arrange
        source_registry = FakeSourceRegistry()
        source_registry.add_source(
            SourceDefinition(
                source_id="on_demand_source",
                adapter_id="adapter_1",
                modes=(CollectionMode.ON_DEMAND,),
                enabled=True,
            )
        )
        
        policy_registry = FakePolicyRegistry()
        policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
        
        planner = RunPlanningService(
            source_registry=source_registry,
            policy_enforcement=policy_enforcement,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(),
        )
        
        # Command with no explicit sources
        command_no_sources = StartCollectionCommand(
            mode=CollectionMode.ON_DEMAND,
            source_ids=tuple(),
        )
        
        # Act
        result_no_sources = planner.plan_run(command_no_sources)
        
        # Assert - should have no work items
        assert len(result_no_sources.work_items) == 0
        
        # Command with explicit source
        command_with_source = StartCollectionCommand(
            mode=CollectionMode.ON_DEMAND,
            source_ids=("on_demand_source",),
        )
        
        # Act
        result_with_source = planner.plan_run(command_with_source)
        
        # Assert - should have the explicit source
        assert len(result_with_source.work_items) == 1
        assert "on_demand_source" in result_with_source.work_items
    
    def test_company_ats_mode_auto_selects_all_enabled_sources(self):
        """Company ATS mode auto-selects all enabled Company ATS sources."""
        # Arrange
        source_registry = FakeSourceRegistry()
        source_registry.add_source(
            SourceDefinition(
                source_id="ats_source_1",
                adapter_id="adapter_1",
                modes=(CollectionMode.COMPANY_ATS,),
                enabled=True,
            )
        )
        source_registry.add_source(
            SourceDefinition(
                source_id="ats_source_2",
                adapter_id="adapter_2",
                modes=(CollectionMode.COMPANY_ATS,),
                enabled=True,
            )
        )
        
        policy_registry = FakePolicyRegistry()
        policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
        
        planner = RunPlanningService(
            source_registry=source_registry,
            policy_enforcement=policy_enforcement,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(),
        )
        
        command = StartCollectionCommand(
            mode=CollectionMode.COMPANY_ATS,
            source_ids=tuple(),
        )
        
        # Act
        result = planner.plan_run(command)
        
        # Assert
        assert result.run.mode == CollectionMode.COMPANY_ATS
        assert len(result.work_items) == 2
        assert "ats_source_1" in result.work_items
        assert "ats_source_2" in result.work_items
    
    def test_preserves_rejected_sources_in_plan(self):
        """Rejected sources are preserved as planned results with policy snapshots."""
        # Arrange
        source_registry = FakeSourceRegistry()
        source_registry.add_source(
            SourceDefinition(
                source_id="enabled_source",
                adapter_id="adapter_1",
                modes=(CollectionMode.DAILY,),
                enabled=True,
            )
        )
        source_registry.add_source(
            SourceDefinition(
                source_id="disabled_source",
                adapter_id="adapter_2",
                modes=(CollectionMode.DAILY,),
                enabled=False,  # Disabled
            )
        )
        
        policy_registry = FakePolicyRegistry()
        policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
        
        planner = RunPlanningService(
            source_registry=source_registry,
            policy_enforcement=policy_enforcement,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(),
        )
        
        # Explicitly request both sources
        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=("enabled_source", "disabled_source"),
        )
        
        # Act
        result = planner.plan_run(command)
        
        # Assert
        assert len(result.work_items) == 2
        
        # Enabled source should be queued
        enabled_work = result.work_items["enabled_source"]
        assert enabled_work.policy_snapshot.source_id == "enabled_source"
        
        # Disabled source should be in work items but marked as rejected
        disabled_work = result.work_items["disabled_source"]
        assert disabled_work.policy_snapshot.source_id == "disabled_source"
        assert disabled_work.policy_snapshot.decision.outcome == PolicyOutcome.SKIP
    
    def test_stores_immutable_policy_snapshots(self):
        """Policy snapshots are stored with each work item for auditability."""
        # Arrange
        source_registry = FakeSourceRegistry()
        source_registry.add_source(
            SourceDefinition(
                source_id="test_source",
                adapter_id="adapter_1",
                modes=(CollectionMode.DAILY,),
                enabled=True,
            )
        )
        
        policy_registry = FakePolicyRegistry()
        policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
        
        planner = RunPlanningService(
            source_registry=source_registry,
            policy_enforcement=policy_enforcement,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(),
        )
        
        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=("test_source",),
        )
        
        # Act
        result = planner.plan_run(command)
        
        # Assert
        work_item = result.work_items["test_source"]
        snapshot = work_item.policy_snapshot
        
        # Snapshot should be immutable and contain policy decision
        assert snapshot.source_id == "test_source"
        assert snapshot.policy_version is not None
        assert snapshot.decision is not None
        assert snapshot.decision.source_id == "test_source"
    
    def test_generates_unique_run_id(self):
        """Each run gets a unique run ID."""
        # Arrange
        source_registry = FakeSourceRegistry()
        source_registry.add_source(
            SourceDefinition(
                source_id="test_source",
                adapter_id="adapter_1",
                modes=(CollectionMode.DAILY,),
                enabled=True,
            )
        )
        
        policy_registry = FakePolicyRegistry()
        policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
        
        id_generator = FakeIdGenerator()
        
        planner = RunPlanningService(
            source_registry=source_registry,
            policy_enforcement=policy_enforcement,
            id_generator=id_generator,
            clock=FakeClock(),
        )
        
        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=("test_source",),
        )
        
        # Act
        result1 = planner.plan_run(command)
        result2 = planner.plan_run(command)
        
        # Assert
        assert result1.run.run_id != result2.run.run_id
        assert result1.run.run_id.startswith("run-")
        assert result2.run.run_id.startswith("run-")
    
    def test_excludes_disabled_sources_from_auto_selection(self):
        """Auto-selection excludes disabled sources."""
        # Arrange
        source_registry = FakeSourceRegistry()
        source_registry.add_source(
            SourceDefinition(
                source_id="enabled_source",
                adapter_id="adapter_1",
                modes=(CollectionMode.DAILY,),
                enabled=True,
            )
        )
        source_registry.add_source(
            SourceDefinition(
                source_id="disabled_source",
                adapter_id="adapter_2",
                modes=(CollectionMode.DAILY,),
                enabled=False,
            )
        )
        
        policy_registry = FakePolicyRegistry()
        policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
        
        planner = RunPlanningService(
            source_registry=source_registry,
            policy_enforcement=policy_enforcement,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(),
        )
        
        # No explicit sources - should auto-select
        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=tuple(),
        )
        
        # Act
        result = planner.plan_run(command)
        
        # Assert - only enabled source should be selected
        assert len(result.work_items) == 1
        assert "enabled_source" in result.work_items
        assert "disabled_source" not in result.work_items
    
    def test_run_includes_command_metadata(self):
        """CollectionRun includes metadata from command."""
        # Arrange
        source_registry = FakeSourceRegistry()
        source_registry.add_source(
            SourceDefinition(
                source_id="test_source",
                adapter_id="adapter_1",
                modes=(CollectionMode.DAILY,),
                enabled=True,
            )
        )
        
        policy_registry = FakePolicyRegistry()
        policy_enforcement = PolicyEnforcementService(source_registry, policy_registry)
        
        planner = RunPlanningService(
            source_registry=source_registry,
            policy_enforcement=policy_enforcement,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(),
        )
        
        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=("test_source",),
            requested_by="test_operator",
        )
        
        # Act
        result = planner.plan_run(command)
        
        # Assert
        assert result.run.mode == CollectionMode.DAILY
        assert result.run.requested_by == "test_operator"
        assert result.run.status == RunStatus.QUEUED
        assert "test_source" in result.run.source_ids
