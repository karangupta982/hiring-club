"""Collection application service implementation.

This is the main application service that coordinates collection runs.
It implements the CollectionApplication protocol and provides a framework-neutral
interface for both CLI and REST transports.

The service:
1. Accepts StartCollectionCommand from any transport (CLI, REST)
2. Uses RunPlanningService to plan execution
3. Delegates to SourceOrchestrator for execution
4. Supports resume from checkpoint
5. Returns transport-agnostic views (RunStatusView, etc.)
"""

import asyncio
import logging
from datetime import datetime

from job_aggregator.application.orchestrator import SourceOrchestrator
from job_aggregator.application.run_planner import RunPlanningService
from job_aggregator.domain import (
    CheckpointIncompatibleError,
    InvalidConfigurationError,
    PolicyViolation,
    RunStatus,
    SourceStatusCounts,
)
from job_aggregator.ports import (
    GetStatusCommand,
    ListSourcesCommand,
    ResumeCollectionCommand,
    RunAccepted,
    RunStatusView,
    SourceListItem,
    SourceListView,
    StartCollectionCommand,
)
from job_aggregator.ports.clock import Clock
from job_aggregator.ports.registry import PolicyRegistry, SourceRegistry
from job_aggregator.ports.storage import RunStateStore

from .policy_enforcement import PolicyEnforcement

logger = logging.getLogger(__name__)


class CollectionApplicationService:
    """Main application service for collection runs.

    This service is the entry point from trigger transports (CLI, REST).
    It validates commands, plans runs, delegates execution to the orchestrator,
    and returns transport-agnostic views.

    The service is thin - it's primarily coordinating existing components:
    - RunPlanningService for planning
    - SourceOrchestrator for execution
    - StateStore for status queries
    """

    def __init__(
        self,
        source_registry: SourceRegistry,
        policy_registry: PolicyRegistry,
        policy_enforcement: PolicyEnforcement,
        run_planner: RunPlanningService,
        orchestrator: SourceOrchestrator,
        state_store: RunStateStore,
        clock: Clock,
    ):
        """Initialize the collection application service.

        Args:
            source_registry: Registry for loading source configuration
            policy_registry: Registry for loading policy configuration
            policy_enforcement: Service for policy decisions
            run_planner: Service for planning runs
            orchestrator: Service for executing runs
            state_store: Store for run state and progress
            clock: Clock for timestamps
        """
        self._source_registry = source_registry
        self._policy_registry = policy_registry
        self._policy_enforcement = policy_enforcement
        self._run_planner = run_planner
        self._orchestrator = orchestrator
        self._state_store = state_store
        self._clock = clock

    def start(self, command: StartCollectionCommand) -> RunAccepted:
        """Start a new collection run.

        This method:
        1. Validates the command (mode, source selection)
        2. Reloads current policy
        3. Plans the run via RunPlanningService
        4. Delegates execution to SourceOrchestrator (async)
        5. Returns immediately with run_id and initial status

        Args:
            command: The collection start command

        Returns:
            RunAccepted with run_id and initial status

        Raises:
            InvalidConfigurationError: For invalid mode or source selection
            PolicyViolation: If no sources are permitted
        """
        logger.info(
            f"Starting collection run: mode={command.mode.value}, "
            f"sources={command.source_ids or 'auto-select'}, "
            f"requested_by={command.requested_by}"
        )

        # Validate command
        self._validate_start_command(command)

        # Plan the run (includes policy evaluation)
        plan = self._run_planner.plan_run(command)

        # Check if any sources are permitted
        permitted_count = sum(
            1
            for work_item in plan.work_items.values()
            if work_item.policy_snapshot.decision.outcome.value == "permit"
        )

        if permitted_count == 0:
            raise PolicyViolation(
                f"No sources are permitted for collection in mode {command.mode.value}",
                reason_code="no_permitted_sources",
            )

        # Store the run in state
        self._state_store.create_run(plan.run)

        # Execute the plan asynchronously (fire and forget for now)
        # In production, this would be submitted to a worker queue
        # For testing, this can be patched to avoid event loop requirements
        try:
            asyncio.create_task(self._execute_run_async(plan))
        except RuntimeError:
            # No running event loop (likely in tests) - skip async execution
            # In production, this would use a background worker instead
            logger.warning(
                f"No event loop available for async execution of run {plan.run.run_id}. "
                "Execution must be triggered separately."
            )

        logger.info(
            f"Run {plan.run.run_id} accepted with {len(plan.work_items)} sources "
            f"({permitted_count} permitted)"
        )

        # Return acceptance immediately
        return RunAccepted(
            run_id=plan.run.run_id,
            mode=plan.run.mode,
            source_count=len(plan.work_items),
            status=RunStatus.QUEUED,
            status_url=f"/runs/{plan.run.run_id}",  # For REST transport
        )

    def get_status(self, command: GetStatusCommand) -> RunStatusView:
        """Get current status of a collection run.

        Args:
            command: The status query command

        Returns:
            RunStatusView with run and source statuses

        Raises:
            KeyError: If run_id not found
        """
        run_id = command.run_id
        logger.debug(f"Getting status for run {run_id}")

        # Load run from state store
        run = self._state_store.load_run(run_id)
        if not run:
            raise KeyError(f"Run {run_id} not found")

        # Load source progress for all sources
        source_progresses = self._state_store.load_source_progresses(run_id)

        # Build source status views
        from job_aggregator.ports import SourceStatusView

        source_views = [
            SourceStatusView(
                source_id=progress.source_id,
                status=progress.status,
                reason=progress.errors[0].message if progress.errors else None,
                jobs_collected=progress.metrics.jobs,
                duplicates_found=progress.metrics.duplicates,
                duration_ms=progress.metrics.duration_ms,
                retries=progress.metrics.retries,
                errors=[err.message for err in progress.errors],
            )
            for progress in source_progresses
        ]

        # Calculate status counts
        from job_aggregator.domain import SourceStatus

        status_counts = SourceStatusCounts(
            succeeded=sum(
                1 for p in source_progresses if p.status == SourceStatus.SUCCEEDED
            ),
            failed=sum(1 for p in source_progresses if p.status == SourceStatus.FAILED),
            blocked=sum(
                1 for p in source_progresses if p.status == SourceStatus.BLOCKED
            ),
            skipped=sum(
                1
                for p in source_progresses
                if p.status == SourceStatus.POLICY_REJECTED
            ),
        )

        # Determine findings path if run completed
        findings_path = None
        if run.status in (RunStatus.COMPLETED, RunStatus.COMPLETED_WITH_ERRORS):
            # Construct expected findings path
            run_date = run.created_at.date()
            findings_path = f"findings/{run_date.isoformat()}/run-{run_id}/findings.json"

        return RunStatusView(
            run_id=run.run_id,
            mode=run.mode,
            status=run.status,
            started_at=run.created_at,
            completed_at=run.completed_at,
            source_status_counts=status_counts,
            source_statuses=source_views,
            findings_path=findings_path,
        )

    def resume(self, command: ResumeCollectionCommand) -> RunAccepted:
        """Resume an interrupted collection run.

        This method:
        1. Loads the interrupted run
        2. Validates that it can be resumed (status == INTERRUPTED)
        3. Reloads current policy and validates it still permits collection
        4. Creates a new plan based on the original command
        5. Delegates to orchestrator with resume_run_id
        6. Returns updated acceptance

        Args:
            command: The resume command

        Returns:
            RunAccepted with updated status

        Raises:
            KeyError: If run_id not found
            CheckpointIncompatibleError: If checkpoint schema incompatible
            PolicyViolation: If current policy no longer permits collection
        """
        run_id = command.run_id
        logger.info(f"Resuming run {run_id}, requested_by={command.requested_by}")

        # Load the run from state store
        run = self._state_store.load_run(run_id)
        if not run:
            raise KeyError(f"Run {run_id} not found")

        # Validate that run can be resumed
        if run.status != RunStatus.INTERRUPTED:
            raise InvalidConfigurationError(
                f"Run {run_id} cannot be resumed: status is {run.status.value}, "
                f"expected {RunStatus.INTERRUPTED.value}",
                reason_code="cannot_resume",
            )

        # Reconstruct the original command
        original_command = StartCollectionCommand(
            mode=run.mode,
            source_ids=run.source_ids,
            resume_run_id=run_id,
            requested_by=command.requested_by,
        )

        # Plan the run again (this reloads current policy)
        plan = self._run_planner.plan_run(original_command)

        # Check if any incomplete sources are still permitted
        # Load resumable state to identify completed sources
        resumable = self._state_store.load_resumable(run_id)
        incomplete_sources = set(plan.work_items.keys()) - resumable.completed_sources

        permitted_incomplete = sum(
            1
            for source_id in incomplete_sources
            if plan.work_items[source_id].policy_snapshot.decision.outcome.value
            == "permit"
        )

        if permitted_incomplete == 0 and len(incomplete_sources) > 0:
            raise PolicyViolation(
                f"Cannot resume run {run_id}: current policy no longer permits "
                f"collection for remaining sources",
                reason_code="policy_changed",
            )

        # Update run status to QUEUED for resume
        self._state_store.update_run_status(run_id, RunStatus.QUEUED)

        # Execute resume asynchronously
        try:
            asyncio.create_task(self._execute_run_async(plan, resume_run_id=run_id))
        except RuntimeError:
            # No running event loop (likely in tests) - skip async execution
            logger.warning(
                f"No event loop available for async execution of run {run_id}. "
                "Execution must be triggered separately."
            )

        logger.info(
            f"Run {run_id} resume accepted: {len(resumable.completed_sources)} sources "
            f"completed, {len(incomplete_sources)} to resume"
        )

        return RunAccepted(
            run_id=run_id,
            mode=run.mode,
            source_count=len(plan.work_items),
            status=RunStatus.QUEUED,
            status_url=f"/runs/{run_id}",
        )

    def list_sources(self, command: ListSourcesCommand) -> SourceListView:
        """List available sources with optional filtering.

        Args:
            command: The list sources command

        Returns:
            SourceListView with filtered sources
        """
        logger.debug(
            f"Listing sources: mode={command.mode}, status_filter={command.status_filter}"
        )

        # Load all sources from registry
        all_sources = self._source_registry.load_sources()

        # Filter by mode if specified
        filtered_sources = {}
        for source_id, source_def in all_sources.items():
            if command.mode and command.mode not in source_def.modes:
                continue
            filtered_sources[source_id] = source_def

        # Evaluate policy for all filtered sources
        # Each source is evaluated with one of its supported modes
        policy_snapshots = {}
        for source_id, source_def in filtered_sources.items():
            # Use the command mode if specified and compatible, otherwise use first supported mode
            if command.mode and command.mode in source_def.modes:
                eval_mode = command.mode
            else:
                eval_mode = list(source_def.modes)[0]
            
            snapshot = self._policy_enforcement.evaluate_source(
                source_id=source_id,
                mode=eval_mode,
            )
            policy_snapshots[source_id] = snapshot

        # Build source list items
        items: list[SourceListItem] = []
        for source_id, source_def in filtered_sources.items():
            snapshot = policy_snapshots[source_id]

            # Map policy outcome to status
            outcome = snapshot.decision.outcome.value
            if outcome == "permit":
                policy_status = "permitted"
            elif outcome == "exclude":
                policy_status = "excluded"
            elif outcome == "block":
                policy_status = "blocked"
            else:
                policy_status = "disabled"

            # Apply status filter if specified
            if command.status_filter and policy_status != command.status_filter:
                continue

            item = SourceListItem(
                source_id=source_id,
                adapter=source_def.adapter_id,
                modes=tuple(source_def.modes),
                enabled=source_def.enabled,
                policy_status=policy_status,
                policy_reason=snapshot.decision.reason_code if outcome != "permit" else None,
            )
            items.append(item)

        return SourceListView(
            sources=items,
            total_count=len(items),
            filtered_by_mode=command.mode,
            filtered_by_status=command.status_filter,
        )

    def _validate_start_command(self, command: StartCollectionCommand) -> None:
        """Validate a start collection command.

        Args:
            command: The command to validate

        Raises:
            InvalidConfigurationError: If command is invalid
        """
        from job_aggregator.domain import CollectionMode

        # On-demand mode requires explicit sources
        if command.mode == CollectionMode.ON_DEMAND:
            if not command.source_ids:
                raise InvalidConfigurationError(
                    "On-demand mode requires explicit source selection",
                    reason_code="on_demand_requires_sources",
                )

        # Validate that source IDs are not empty strings
        if command.source_ids:
            for source_id in command.source_ids:
                if not source_id or not source_id.strip():
                    raise InvalidConfigurationError(
                        "Source IDs cannot be empty",
                        reason_code="invalid_source_id",
                    )

    async def _execute_run_async(
        self, plan, resume_run_id: str | None = None
    ) -> None:
        """Execute a run asynchronously via the orchestrator.

        This is an internal async helper that delegates to the orchestrator.
        In production, this would be submitted to a worker queue instead.

        Args:
            plan: The plan result from RunPlanningService
            resume_run_id: Optional run ID to resume from
        """
        try:
            await self._orchestrator.execute_plan(plan, resume_run_id=resume_run_id)
        except Exception as exc:
            logger.error(
                f"Run {plan.run.run_id} failed with exception: {exc}",
                exc_info=True,
            )
            # Update run status to FAILED
            self._state_store.update_run_status(plan.run.run_id, RunStatus.FAILED)
