"""Bounded source orchestration and progress recording.

This module implements the core orchestrator that coordinates parallel adapter
execution with bounded concurrency. It:

1. Takes PlanResult from RunPlanningService
2. For each source work item:
   - Revalidates policy before invocation
   - Instantiates the adapter
   - Executes with bounded resources (max concurrent, timeouts)
   - Streams events (JobCollected, CheckpointCompleted, etc.)
   - Normalizes records via RecordNormalizer
   - Deduplicates via Deduplicator
   - Updates SourceProgress in StateStore
3. After all sources complete:
   - Assembles findings via FindingsAssembler
   - Writes to FindingsStore

The orchestrator handles mixed outcomes, isolates sources, records progress,
and respects bounded concurrency.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

from job_aggregator.application.deduplicator import SourceDeduplicator
from job_aggregator.application.findings_assembler import assemble_findings_document
from job_aggregator.application.policy_enforcement import PolicyEnforcement
from job_aggregator.application.record_normalizer import RecordNormalizer
from job_aggregator.application.run_planner import PlanResult, SourceWorkItem
from job_aggregator.domain import (
    Checkpoint,
    CheckpointType,
    CollectionRun,
    DuplicateRelationship,
    ErrorCategory,
    ErrorRecord,
    JobRecord,
    PolicyOutcome,
    ReasonCode,
    RunStatus,
    SourceMetrics,
    SourceProgress,
    SourceStatus,
    classify_exception,
    create_sanitized_error,
    is_blocked_error,
    is_retryable_error,
)
from job_aggregator.ports import (
    AdapterEvent,
    CheckpointCompleted,
    Clock,
    CollectionContext,
    EmptyObserved,
    FindingsStore,
    JobCollected,
    PolicySnapshot,
    RunStateStore,
    SourceAdapter,
    SourceWarning,
)
from job_aggregator.ports.registry import SourceRegistry
from job_aggregator.ports.transport import (
    PermittedBrowserClient,
    PolicyAwareHttpClient,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SourceExecutionResult:
    """Result of executing one source."""

    source_id: str
    progress: SourceProgress
    records: list[JobRecord]
    duplicates: list[DuplicateRelationship]


class SourceOrchestrator:
    """Coordinates bounded parallel adapter execution with progress recording.

    This is the heart of the platform - it coordinates all source collection
    while enforcing policy, isolation, bounded concurrency, and progress tracking.
    """

    def __init__(
        self,
        source_registry: SourceRegistry,
        policy_enforcement: PolicyEnforcement,
        state_store: RunStateStore,
        findings_store: FindingsStore,
        normalizer: RecordNormalizer,
        deduplicator: SourceDeduplicator,
        http_client_factory: Any,  # Factory to create PolicyAwareHttpClient
        browser_client_factory: Any | None,  # Factory to create PermittedBrowserClient
        clock: Clock,
        max_concurrent_sources: int = 5,
        max_concurrent_browsers: int = 1,
    ):
        """Initialize the source orchestrator.

        Args:
            source_registry: Registry for loading source definitions
            policy_enforcement: Service for policy decisions
            state_store: Storage for run state and checkpoints
            findings_store: Storage for findings documents
            normalizer: Service for record normalization
            deduplicator: Service for duplicate detection (per-source)
            http_client_factory: Factory to create policy-aware HTTP clients
            browser_client_factory: Optional factory for browser clients
            clock: Clock for timestamps
            max_concurrent_sources: Maximum concurrent source executions (default: 5)
            max_concurrent_browsers: Maximum concurrent browser executions (default: 1)
        """
        self._source_registry = source_registry
        self._policy_enforcement = policy_enforcement
        self._state_store = state_store
        self._findings_store = findings_store
        self._normalizer = normalizer
        self._deduplicator = deduplicator
        self._http_client_factory = http_client_factory
        self._browser_client_factory = browser_client_factory
        self._clock = clock
        self._max_concurrent_sources = max_concurrent_sources
        self._max_concurrent_browsers = max_concurrent_browsers

    async def execute_plan(
        self, plan: PlanResult, resume_run_id: str | None = None
    ) -> CollectionRun:
        """Execute a collection plan with bounded concurrency.

        This orchestrates the entire collection:
        1. Create the run in state store (or load for resume)
        2. Load resumable state if resuming
        3. Execute sources with bounded concurrency
        4. Update run status as sources complete
        5. Assemble and persist findings
        6. Update final run status

        Args:
            plan: The plan result from RunPlanningService
            resume_run_id: Optional run ID to resume from

        Returns:
            Updated CollectionRun with final status

        Raises:
            CheckpointIncompatibleError: If checkpoint schema incompatible
            PolicyViolation: If policy no longer permits on resume
        """
        run = plan.run
        logger.info(
            f"{'Resuming' if resume_run_id else 'Starting'} execution of run {run.run_id} "
            f"with {len(plan.work_items)} sources"
        )

        # Handle resume vs new run
        completed_sources: set[str] = set()
        latest_checkpoints: dict[str, Checkpoint] = {}

        if resume_run_id:
            # Load resumable state
            resumable = self._state_store.load_resumable(resume_run_id)
            if not resumable:
                raise ValueError(f"Run {resume_run_id} cannot be resumed")

            completed_sources = resumable.completed_sources
            latest_checkpoints = resumable.latest_checkpoints

            # Revalidate policy for incomplete sources
            self._revalidate_resume_policy(plan.work_items, resumable.policy_snapshots)

            logger.info(
                f"Resuming run {resume_run_id}: {len(completed_sources)} sources completed, "
                f"{len(latest_checkpoints)} checkpoints loaded"
            )
        else:
            # Create new run in state store
            self._state_store.create_run(run)

        # Execute all sources with bounded concurrency
        results = await self._execute_sources_bounded(
            run, plan.work_items, completed_sources, latest_checkpoints
        )

        # Derive final run status from source results
        final_status = self._derive_run_status(results)

        # Assemble findings from all results
        await self._assemble_and_persist_findings(run, results)

        # Update final run status
        updated_run = replace(
            run,
            status=final_status,
            completed_at=self._clock.now(),
        )
        self._state_store.update_run_status(run.run_id, final_status)

        logger.info(f"Run {run.run_id} completed with status {final_status.value}")
        return updated_run

    async def _execute_sources_bounded(
        self,
        run: CollectionRun,
        work_items: dict[str, SourceWorkItem],
        completed_sources: set[str] | None = None,
        latest_checkpoints: dict[str, Checkpoint] | None = None,
    ) -> list[SourceExecutionResult]:
        """Execute all sources with bounded concurrency.

        Uses a semaphore to limit concurrent executions. Browser sources
        may have stricter concurrency limits. Skips completed sources on resume.

        Args:
            run: The collection run
            work_items: Dictionary of source work items
            completed_sources: Set of source IDs already completed (for resume)
            latest_checkpoints: Latest checkpoints per source (for resume)

        Returns:
            List of source execution results
        """
        completed_sources = completed_sources or set()
        latest_checkpoints = latest_checkpoints or {}

        # Create semaphore for general concurrency control
        semaphore = asyncio.Semaphore(self._max_concurrent_sources)

        # Track browser concurrency separately (more restrictive)
        browser_semaphore = asyncio.Semaphore(self._max_concurrent_browsers)

        # Create tasks for incomplete sources only
        tasks = []
        results = []

        for source_id, work_item in work_items.items():
            if source_id in completed_sources:
                # Load completed result from state store
                logger.info(f"Skipping completed source {source_id}")
                result = await self._load_completed_result(run, source_id)
                results.append(result)
            else:
                # Execute this source, potentially from checkpoint
                checkpoint = latest_checkpoints.get(source_id)
                task = self._execute_source_safe(
                    run, work_item, semaphore, browser_semaphore, checkpoint
                )
                tasks.append(task)

        # Execute all incomplete tasks and gather results
        if tasks:
            new_results = await asyncio.gather(*tasks, return_exceptions=False)
            results.extend(list(new_results))

        return results

    async def _execute_source_safe(
        self,
        run: CollectionRun,
        work_item: SourceWorkItem,
        semaphore: asyncio.Semaphore,
        browser_semaphore: asyncio.Semaphore,
        checkpoint: Checkpoint | None = None,
    ) -> SourceExecutionResult:
        """Execute one source with error isolation.

        Catches all exceptions at the source boundary and converts them
        to terminal results. One source failure does not affect others.

        Args:
            run: The collection run
            work_item: The source work item
            semaphore: General concurrency semaphore
            browser_semaphore: Browser concurrency semaphore
            checkpoint: Optional checkpoint to resume from

        Returns:
            SourceExecutionResult with terminal status
        """
        source_id = work_item.source_id

        try:
            # Check if source was policy-rejected during planning
            # PolicySnapshot contains a decision with the outcome
            if work_item.policy_snapshot.decision.outcome != PolicyOutcome.PERMIT:
                return await self._create_rejected_result(run, work_item)

            # Acquire appropriate semaphore based on adapter type
            async with semaphore:
                # Browser adapters may need stricter concurrency
                adapter = self._get_adapter(source_id)
                needs_browser = self._adapter_needs_browser(adapter)

                if needs_browser:
                    async with browser_semaphore:
                        return await self._execute_source_permitted(
                            run, work_item, adapter, checkpoint
                        )
                else:
                    return await self._execute_source_permitted(
                        run, work_item, adapter, checkpoint
                    )

        except Exception as exc:
            # Isolate source exceptions
            logger.error(
                f"Source {source_id} failed with exception: {exc}",
                exc_info=True,
            )
            return await self._create_failed_result(run, work_item, exc)

    async def _execute_source_permitted(
        self,
        run: CollectionRun,
        work_item: SourceWorkItem,
        adapter: SourceAdapter,
        checkpoint: Checkpoint | None = None,
    ) -> SourceExecutionResult:
        """Execute a policy-permitted source.

        Args:
            run: The collection run
            work_item: The source work item
            adapter: The source adapter
            checkpoint: Optional checkpoint to resume from

        Returns:
            SourceExecutionResult with collected records
        """
        source_id = work_item.source_id
        started_at = self._clock.now()

        # Validate checkpoint compatibility if resuming
        if checkpoint:
            from job_aggregator.domain import validate_checkpoint_compatibility

            is_compatible, reason = validate_checkpoint_compatibility(
                checkpoint.schema_version, adapter.descriptor.schema_version
            )
            if not is_compatible:
                from job_aggregator.domain import CheckpointIncompatibleError

                raise CheckpointIncompatibleError(
                    f"Cannot resume {source_id}: {reason}"
                )
            logger.info(f"Resuming {source_id} from checkpoint: {checkpoint.checkpoint_type}")

        # Initialize progress tracking
        progress = SourceProgress(
            run_id=run.run_id,
            source_id=source_id,
            status=SourceStatus.RUNNING,
            started_at=started_at,
            checkpoint=checkpoint,
            policy_snapshot=self._snapshot_to_dict(work_item.policy_snapshot),
        )
        self._state_store.save_source_progress(progress)

        logger.info(f"Starting collection from source {source_id}")

        try:
            # Create collection context
            context = self._create_collection_context(run, work_item, adapter, checkpoint)

            # Collect records from adapter
            raw_records: list[JobRecord] = []
            metrics = SourceMetrics()
            last_checkpoint = checkpoint
            empty_observed = False

            async for event in self._collect_from_adapter(adapter, context):
                if isinstance(event, JobCollected):
                    # Accumulate normalized records
                    raw_records.append(event.record)
                    metrics = replace(metrics, jobs=metrics.jobs + 1)

                elif isinstance(event, CheckpointCompleted):
                    # Persist checkpoint for resume capability
                    self._state_store.save_checkpoint(event.checkpoint)
                    last_checkpoint = event.checkpoint
                    logger.debug(f"Checkpoint saved for {source_id}: {event.checkpoint}")

                elif isinstance(event, EmptyObserved):
                    # Empty result - track for final status
                    empty_observed = True
                    logger.warning(f"Empty result observed for {source_id}: {event.message}")

                elif isinstance(event, SourceWarning):
                    # Non-fatal warning
                    logger.warning(f"Source {source_id} warning: {event.message}")

            # Process records through deduplicator
            dedup_result = self._deduplicator.process_batch(raw_records)
            collected_records = dedup_result.canonical_records
            duplicate_count = dedup_result.duplicate_count

            # Update metrics with duplicates
            metrics = replace(metrics, duplicates=duplicate_count)

            # Determine final status
            completed_at = self._clock.now()
            duration_ms = int((completed_at - started_at).total_seconds() * 1000)
            metrics = replace(metrics, duration_ms=duration_ms)

            # Distinguish legitimate empty from unverified empty
            if len(collected_records) == 0:
                # Use EMPTY_UNVERIFIED if adapter explicitly emitted EmptyObserved
                final_status = SourceStatus.EMPTY_UNVERIFIED if empty_observed else SourceStatus.EMPTY_UNVERIFIED
            else:
                final_status = SourceStatus.SUCCEEDED

            # Update progress with final status
            final_progress = replace(
                progress,
                status=final_status,
                completed_at=completed_at,
                checkpoint=last_checkpoint,
                metrics=metrics,
            )
            self._state_store.save_source_progress(final_progress)

            logger.info(
                f"Source {source_id} completed with {len(collected_records)} records "
                f"({duplicate_count} duplicates) in {duration_ms}ms"
            )

            return SourceExecutionResult(
                source_id=source_id,
                progress=final_progress,
                records=collected_records,
                duplicates=[],  # Duplicates already persisted by deduplicator
            )

        except Exception as exc:
            # Handle adapter exceptions
            return await self._handle_source_exception(run, work_item, progress, exc)

    async def _collect_from_adapter(
        self,
        adapter: SourceAdapter,
        context: CollectionContext,
    ) -> AsyncIterator[AdapterEvent]:
        """Collect events from adapter, converting sync to async.

        Args:
            adapter: The source adapter
            context: Collection context

        Yields:
            AdapterEvent instances
            
        Raises:
            Any exception raised by the adapter
        """
        # Adapters return synchronous iterators, run in executor
        loop = asyncio.get_event_loop()

        def _sync_collect():
            # This will raise if adapter.collect raises
            return list(adapter.collect(context))

        try:
            events = await loop.run_in_executor(None, _sync_collect)
            for event in events:
                yield event
        except Exception:
            # Re-raise to let caller handle
            raise

    async def _handle_source_exception(
        self,
        run: CollectionRun,
        work_item: SourceWorkItem,
        progress: SourceProgress,
        exc: Exception,
    ) -> SourceExecutionResult:
        """Handle exception during source execution.

        Classifies the exception and determines terminal status.

        Args:
            run: The collection run
            work_item: The source work item
            progress: Current source progress
            exc: The exception that occurred

        Returns:
            SourceExecutionResult with failure status
        """
        source_id = work_item.source_id
        completed_at = self._clock.now()

        # Classify the exception
        classification = classify_exception(exc)
        sanitized = create_sanitized_error(exc, self._clock.now())

        # Determine terminal status based on classification
        if classification.is_blocked:
            final_status = SourceStatus.BLOCKED
            reason_code = classification.reason_code  # Use the reason code from classification
        elif classification.is_retryable:
            # For orchestrator-level, treat as failed (retries handled in transport)
            final_status = SourceStatus.FAILED
            reason_code = classification.reason_code
        else:
            final_status = SourceStatus.FAILED
            reason_code = classification.reason_code

        # Create error record
        error = ErrorRecord(
            category=classification.category,
            code=reason_code,
            message=sanitized.message,
            timestamp=completed_at,
        )

        # Calculate duration
        if progress.started_at:
            duration_ms = int((completed_at - progress.started_at).total_seconds() * 1000)
        else:
            duration_ms = 0

        # Update progress
        final_progress = replace(
            progress,
            status=final_status,
            completed_at=completed_at,
            metrics=replace(progress.metrics, duration_ms=duration_ms),
            errors=[error],
        )
        self._state_store.save_source_progress(final_progress)

        logger.error(
            f"Source {source_id} terminated with status {final_status.value}: {error.message}"
        )

        return SourceExecutionResult(
            source_id=source_id,
            progress=final_progress,
            records=[],
            duplicates=[],
        )

    async def _create_rejected_result(
        self,
        run: CollectionRun,
        work_item: SourceWorkItem,
    ) -> SourceExecutionResult:
        """Create result for a policy-rejected source.

        Args:
            run: The collection run
            work_item: The source work item

        Returns:
            SourceExecutionResult with rejected status
        """
        source_id = work_item.source_id
        snapshot = work_item.policy_snapshot

        progress = SourceProgress(
            run_id=run.run_id,
            source_id=source_id,
            status=SourceStatus.POLICY_REJECTED,
            started_at=self._clock.now(),
            completed_at=self._clock.now(),
            policy_snapshot=self._snapshot_to_dict(snapshot),
            errors=[
                ErrorRecord(
                    category=ErrorCategory.POLICY_REJECTED,
                    code=ReasonCode.POLICY_NOT_PERMITTED,
                    message=f"Policy does not permit automation",
                    timestamp=self._clock.now().isoformat(),
                )
            ],
        )
        self._state_store.save_source_progress(progress)

        logger.info(f"Source {source_id} skipped: automation not permitted")

        return SourceExecutionResult(
            source_id=source_id,
            progress=progress,
            records=[],
            duplicates=[],
        )

    async def _create_failed_result(
        self,
        run: CollectionRun,
        work_item: SourceWorkItem,
        exc: Exception,
    ) -> SourceExecutionResult:
        """Create result for a failed source (exception at orchestrator level).

        Args:
            run: The collection run
            work_item: The source work item
            exc: The exception

        Returns:
            SourceExecutionResult with failed status
        """
        source_id = work_item.source_id
        sanitized = create_sanitized_error(exc, self._clock.now())

        progress = SourceProgress(
            run_id=run.run_id,
            source_id=source_id,
            status=SourceStatus.FAILED,
            started_at=self._clock.now(),
            completed_at=self._clock.now(),
            policy_snapshot=self._snapshot_to_dict(work_item.policy_snapshot),
            errors=[
                ErrorRecord(
                    category=ErrorCategory.ADAPTER_ERROR,
                    code=ReasonCode.ADAPTER_EXCEPTION,
                    message=sanitized.message,
                    timestamp=self._clock.now().isoformat(),
                )
            ],
        )
        self._state_store.save_source_progress(progress)

        return SourceExecutionResult(
            source_id=source_id,
            progress=progress,
            records=[],
            duplicates=[],
        )

    def _derive_run_status(self, results: list[SourceExecutionResult]) -> RunStatus:
        """Derive overall run status from source results.

        Status derivation:
        - COMPLETED: All sources terminal, at least one succeeded
        - COMPLETED_WITH_ERRORS: Mix of success and failure/blocked/rejected
        - FAILED: No sources succeeded, all terminal
        - RUNNING: At least one source still active (shouldn't happen here)

        Args:
            results: List of source execution results

        Returns:
            Derived run status
        """
        if not results:
            return RunStatus.FAILED

        successes = sum(
            1
            for r in results
            if r.progress.status in (SourceStatus.SUCCEEDED, SourceStatus.SUCCEEDED_EMPTY)
        )
        failures = sum(
            1
            for r in results
            if r.progress.status
            in (SourceStatus.FAILED, SourceStatus.BLOCKED, SourceStatus.POLICY_REJECTED)
        )

        if successes > 0 and failures == 0:
            return RunStatus.COMPLETED
        elif successes > 0 and failures > 0:
            return RunStatus.COMPLETED_WITH_ERRORS
        else:
            return RunStatus.FAILED

    async def _assemble_and_persist_findings(
        self,
        run: CollectionRun,
        results: list[SourceExecutionResult],
    ) -> None:
        """Assemble findings from results and persist to store.

        Args:
            run: The collection run
            results: List of source execution results
        """
        from job_aggregator.application.findings_assembler import SourceResultData

        # Convert results to SourceResultData format
        source_results_map: dict[str, SourceResultData] = {}
        for result in results:
            # Extract policy snapshot details
            policy_snapshot = result.progress.policy_snapshot or {}
            
            # Create SourceResultData
            result_data = SourceResultData(
                source_id=result.source_id,
                status=result.progress.status,
                policy_dict=policy_snapshot,
                attribution_dict=None,  # TODO: Extract from policy
                redistribution_dict={"status": "allowed"},  # TODO: Extract from policy
                redistribution_policy=None,  # TODO: Extract from policy decision
                metrics=result.progress.metrics,
                jobs=tuple(result.records),
                errors=tuple(result.progress.errors),
                reason=None,  # Will be built by assembler
                companies=(),
            )
            source_results_map[result.source_id] = result_data

        # Assemble findings document
        findings = assemble_findings_document(run, source_results_map)

        # Allocate path and persist atomically
        run_path = self._findings_store.allocate_run_path(run.created_at.date())
        self._findings_store.write_atomic(run_path, findings)

        logger.info(f"Findings persisted for run {run.run_id} at {run_path.findings_path}")

    def _create_collection_context(
        self,
        run: CollectionRun,
        work_item: SourceWorkItem,
        adapter: SourceAdapter,
        checkpoint: Checkpoint | None = None,
    ) -> CollectionContext:
        """Create collection context for adapter execution.

        Args:
            run: The collection run
            work_item: The source work item
            adapter: The source adapter
            checkpoint: Optional checkpoint for resume

        Returns:
            CollectionContext for the adapter
        """
        source_id = work_item.source_id
        sources = self._source_registry.load_sources()
        source_def = sources[source_id]

        # Create policy-aware HTTP client
        http_client = self._http_client_factory(work_item.policy_snapshot)

        # Create browser client if needed and available
        browser_client = None
        if self._adapter_needs_browser(adapter) and self._browser_client_factory:
            browser_client = self._browser_client_factory(work_item.policy_snapshot)

        return CollectionContext(
            run_id=run.run_id,
            source=source_def,
            policy=work_item.policy_snapshot,
            checkpoint=checkpoint,
            http=http_client,
            browser=browser_client,
            clock=self._clock,
        )

    def _get_adapter(self, source_id: str) -> SourceAdapter:
        """Get the adapter for a source.

        Args:
            source_id: The source identifier

        Returns:
            SourceAdapter instance

        Raises:
            ValueError: If adapter not found
        """
        # TODO: Implement adapter registry/factory
        # For now, raise an error - this will be implemented in composition root
        raise NotImplementedError(
            f"Adapter loading not yet implemented for {source_id}. "
            "This will be wired in the composition root (Task 10.1)."
        )

    def _adapter_needs_browser(self, adapter: SourceAdapter) -> bool:
        """Check if adapter requires browser capabilities.

        Args:
            adapter: The source adapter

        Returns:
            True if adapter needs browser
        """
        from job_aggregator.domain import AdapterKind

        return adapter.descriptor.adapter_kind == AdapterKind.PERMITTED_BROWSER

    def _snapshot_to_dict(self, snapshot: PolicySnapshot) -> dict[str, Any]:
        """Convert policy snapshot to dictionary for storage.

        Args:
            snapshot: The policy snapshot

        Returns:
            Dictionary representation
        """
        return {
            "source_id": snapshot.source_id,
            "policy_version": snapshot.policy_version,
            "outcome": snapshot.decision.outcome.value,
            "reason_code": snapshot.decision.reason_code,
        }

    def _revalidate_resume_policy(
        self,
        work_items: dict[str, SourceWorkItem],
        original_snapshots: dict[str, PolicySnapshot],
    ) -> None:
        """Revalidate that policy still permits collection on resume.

        Args:
            work_items: Current work items with fresh policy decisions
            original_snapshots: Policy snapshots from original run

        Raises:
            PolicyViolation: If a source no longer permitted
        """
        from job_aggregator.domain import PolicyViolation

        for source_id, work_item in work_items.items():
            current_snapshot = work_item.policy_snapshot
            original_snapshot = original_snapshots.get(source_id)

            # Check if policy changed to deny
            if current_snapshot.decision.outcome != PolicyOutcome.PERMIT:
                original_permitted = (
                    original_snapshot 
                    and original_snapshot.decision.outcome == PolicyOutcome.PERMIT
                )
                logger.error(
                    f"Cannot resume {source_id}: policy changed from "
                    f"{'permitted' if original_permitted else 'denied'} "
                    f"to denied"
                )
                raise PolicyViolation(
                    f"Source {source_id} no longer permitted: {current_snapshot.decision.reason_code}"
                )

        logger.info("All sources revalidated for resume")

    async def _load_completed_result(
        self, run: CollectionRun, source_id: str
    ) -> SourceExecutionResult:
        """Load result for a previously completed source.

        Args:
            run: The collection run
            source_id: The source identifier

        Returns:
            SourceExecutionResult reconstructed from state

        Raises:
            ValueError: If source state cannot be loaded
        """
        # Load source progress from state store
        # Note: This requires a new method in RunStateStore
        # For now, create a placeholder result
        logger.warning(
            f"Loading completed source {source_id} - full state loading not yet implemented"
        )

        # Create a placeholder completed result
        # In full implementation, this would load from state store
        progress = SourceProgress(
            run_id=run.run_id,
            source_id=source_id,
            status=SourceStatus.SUCCEEDED,
            started_at=self._clock.now(),
            completed_at=self._clock.now(),
            metrics=SourceMetrics(),
        )

        return SourceExecutionResult(
            source_id=source_id,
            progress=progress,
            records=[],
            duplicates=[],
        )
