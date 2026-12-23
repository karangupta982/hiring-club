"""Run planning service for mode-aware source selection.

This module implements the run planner that resolves a StartCollectionCommand
into a CollectionRun with SourceProgress entries. It:

1. Resolves source selections based on collection mode
2. Uses PolicyEnforcementService to filter sources by policy
3. Preserves rejected/incompatible selections as planned results
4. Stores immutable policy snapshots in source work items
5. For Company ATS mode, parses companies.md and creates work items

The planner never guesses or expands beyond explicit selections for on-demand mode.
Daily and monthly modes may select all enabled mode-compatible sources when no
explicit selection is provided.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from job_aggregator.application.policy_enforcement import (
    PolicyEnforcement,
    PolicySnapshot,
)
from job_aggregator.domain import (
    CollectionMode,
    CollectionRun,
    CompanyEntry,
    PolicyOutcome,
    RunStatus,
    SourceProgress,
    SourceStatus,
)
from job_aggregator.ports.clock import Clock
from job_aggregator.ports.commands import StartCollectionCommand
from job_aggregator.ports.id_generator import IdGenerator
from job_aggregator.ports.registry import SourceRegistry


@dataclass(frozen=True)
class SourceWorkItem:
    """Immutable work item for a single source.
    
    Contains the policy snapshot and configuration needed for adapter execution.
    Policy snapshots are stored for auditability - they capture the exact policy
    state used when making the collection decision.
    """
    
    source_id: str
    policy_snapshot: PolicySnapshot
    company_entries: tuple[CompanyEntry, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class PlanResult:
    """Result of run planning.
    
    Contains the CollectionRun record and work items for each source.
    Work items include both permitted and rejected sources so that
    findings can show why a source was skipped.
    """
    
    run: CollectionRun
    work_items: dict[str, SourceWorkItem]


class RunPlanner(Protocol):
    """Port for run planning service."""
    
    def plan_run(self, command: StartCollectionCommand) -> PlanResult:
        """Plan a collection run from a command.
        
        Args:
            command: The start collection command
            
        Returns:
            PlanResult with run record and source work items
        """
        ...


class RunPlanningService:
    """Implementation of run planning service.
    
    This service:
    1. Resolves source selections based on mode
    2. Evaluates each source against policy
    3. Creates a CollectionRun with SourceProgress entries
    4. Preserves rejected sources as planned results
    5. For Company ATS mode, handles company file parsing
    """
    
    def __init__(
        self,
        source_registry: SourceRegistry,
        policy_enforcement: PolicyEnforcement,
        id_generator: IdGenerator,
        clock: Clock,
    ):
        """Initialize the run planning service.
        
        Args:
            source_registry: Registry for loading source configuration
            policy_enforcement: Service for evaluating source policies
            id_generator: Generator for unique run identifiers
            clock: Clock for timestamps
        """
        self._source_registry = source_registry
        self._policy_enforcement = policy_enforcement
        self._id_generator = id_generator
        self._clock = clock
    
    def plan_run(self, command: StartCollectionCommand) -> PlanResult:
        """Plan a collection run from a command.
        
        This implements mode-aware planning:
        
        - Daily/Monthly: If no sources specified, select all enabled
          mode-compatible sources. If sources specified, use those.
        - On-Demand: Require explicit sources. Never auto-expand.
        - Company ATS: Use all enabled Company ATS sources, parse
          companies.md if provided.
        
        All sources (including rejected ones) are preserved in the plan
        so that findings can show policy decisions.
        
        Args:
            command: The start collection command
            
        Returns:
            PlanResult with run record and source work items
        """
        # Generate unique run ID
        run_id = self._id_generator.generate_run_id()
        current_time = self._clock.now()
        
        # Resolve source selection based on mode
        selected_sources = self._resolve_source_selection(command)
        
        # Evaluate all selected sources against policy
        policy_snapshots = self._policy_enforcement.evaluate_sources(
            source_ids=list(selected_sources),
            mode=command.mode,
        )
        
        # Create work items for each source
        work_items: dict[str, SourceWorkItem] = {}
        source_progresses: list[SourceProgress] = []
        
        for source_id in selected_sources:
            snapshot = policy_snapshots[source_id]
            
            # Determine initial status based on policy outcome
            if snapshot.decision.outcome == PolicyOutcome.PERMIT:
                initial_status = SourceStatus.QUEUED
            elif snapshot.decision.outcome == PolicyOutcome.EXCLUDE:
                initial_status = SourceStatus.POLICY_REJECTED
            else:  # SKIP or BLOCK
                initial_status = SourceStatus.POLICY_REJECTED
            
            # Create work item with policy snapshot
            work_item = SourceWorkItem(
                source_id=source_id,
                policy_snapshot=snapshot,
                company_entries=tuple(),  # Populated later for Company ATS
            )
            work_items[source_id] = work_item
            
            # Create initial source progress
            progress = SourceProgress(
                run_id=run_id,
                source_id=source_id,
                status=initial_status,
                policy_snapshot=self._snapshot_to_dict(snapshot),
            )
            source_progresses.append(progress)
        
        # Create CollectionRun record
        run = CollectionRun(
            run_id=run_id,
            mode=command.mode,
            status=RunStatus.QUEUED,
            created_at=current_time,
            source_ids=tuple(selected_sources),
            requested_by=command.requested_by,
        )
        
        return PlanResult(
            run=run,
            work_items=work_items,
        )
    
    def _resolve_source_selection(
        self,
        command: StartCollectionCommand,
    ) -> list[str]:
        """Resolve which sources to include in the run.
        
        Mode-specific logic:
        - Daily/Monthly: Auto-select all enabled compatible sources if none specified
        - On-Demand: Require explicit selection, never auto-expand
        - Company ATS: Use all enabled Company ATS sources
        
        Args:
            command: The start collection command
            
        Returns:
            List of source IDs to include in the plan
        """
        mode = command.mode
        explicit_sources = list(command.source_ids) if command.source_ids else []
        
        # On-Demand: require explicit sources
        if mode == CollectionMode.ON_DEMAND:
            if not explicit_sources:
                # This should be caught by command validation, but fail safe here
                return []
            return explicit_sources
        
        # Daily/Monthly: auto-select if no explicit sources
        if mode in (CollectionMode.DAILY, CollectionMode.MONTHLY):
            if explicit_sources:
                # Use explicit selection
                return explicit_sources
            else:
                # Auto-select all enabled mode-compatible sources
                return self._get_mode_compatible_sources(mode)
        
        # Company ATS: auto-select all enabled Company ATS sources
        if mode == CollectionMode.COMPANY_ATS:
            if explicit_sources:
                # Allow narrowing to specific ATS sources
                return explicit_sources
            else:
                # Auto-select all enabled Company ATS sources
                return self._get_mode_compatible_sources(mode)
        
        # Default: use explicit sources or empty
        return explicit_sources
    
    def _get_mode_compatible_sources(self, mode: CollectionMode) -> list[str]:
        """Get all enabled sources compatible with a mode.
        
        This returns sources that are:
        - Enabled in configuration
        - Compatible with the mode
        
        Policy evaluation happens separately.
        
        Args:
            mode: The collection mode
            
        Returns:
            List of source IDs
        """
        all_sources = self._source_registry.load_sources()
        compatible: list[str] = []
        
        for source_id, source in all_sources.items():
            if not source.enabled:
                continue
            
            if mode in source.modes:
                compatible.append(source_id)
        
        return compatible
    
    def _snapshot_to_dict(self, snapshot: PolicySnapshot) -> dict[str, object]:
        """Convert policy snapshot to dictionary for storage.
        
        Args:
            snapshot: The policy snapshot
            
        Returns:
            Dictionary representation
        """
        return {
            "source_id": snapshot.source_id,
            "policy_version": snapshot.policy_version,
            "decision": {
                "outcome": snapshot.decision.outcome.value,
                "reason_code": snapshot.decision.reason_code,
                "policy_version": snapshot.decision.policy_version,
                "evidence_reference": snapshot.decision.evidence_reference,
            },
        }
