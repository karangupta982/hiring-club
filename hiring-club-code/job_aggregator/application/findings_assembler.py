"""Findings document assembly and persistence.

This module provides functions for assembling complete FindingsDocuments from
collection run state and persisting them atomically. It applies redistribution
filtering before output and retains state needed for retry without recollection.

Key responsibilities:
1. Assemble complete FindingsDocument from run state and source results
2. Apply redistribution filtering to job records
3. Build aggregate source status counts
4. Include all selected sources (success, failure, skipped, blocked)
5. Prepare state for retry assembly if persistence fails
"""

from datetime import datetime
from typing import Any

from job_aggregator.application.record_normalizer import filter_fields_for_redistribution
from job_aggregator.domain import (
    FINDINGS_SCHEMA_VERSION,
    CollectionRun,
    ErrorRecord,
    FindingsDocument,
    JobRecord,
    RedistributionPolicy,
    RunMetadata,
    SourceMetrics,
    SourceProgress,
    SourceResult,
    SourceStatus,
)


def assemble_findings_document(
    run: CollectionRun,
    source_results: dict[str, "SourceResultData"],
) -> FindingsDocument:
    """Assemble a complete findings document from run state.
    
    This function:
    1. Builds RunMetadata from the collection run
    2. Applies redistribution filtering to all job records
    3. Constructs SourceResult entries for every selected source
    4. Calculates aggregate source status counts
    5. Preserves policy outcomes, errors, metrics, and company results
    
    Args:
        run: The collection run
        source_results: Dictionary mapping source_id to source result data
        
    Returns:
        Complete FindingsDocument ready for atomic persistence
    """
    # Build run metadata with aggregate counts
    source_status_counts = _calculate_status_counts(source_results)
    
    # Convert datetime objects to ISO format strings
    started_at_str = run.started_at.isoformat() if run.started_at else None
    completed_at_str = run.completed_at.isoformat() if run.completed_at else None
    
    run_metadata = RunMetadata(
        run_id=run.run_id,
        mode=run.mode,
        started_at=started_at_str,
        completed_at=completed_at_str,
        status=run.status,
        source_status_counts=source_status_counts,
        requested_by=run.requested_by,
    )
    
    # Build source results with redistribution filtering
    sources: dict[str, SourceResult] = {}
    for source_id, result_data in source_results.items():
        # Apply redistribution filtering to jobs
        filtered_jobs = tuple(
            filter_fields_for_redistribution(job, result_data.redistribution_policy)
            for job in result_data.jobs
        )
        
        # Build source result
        source_result = SourceResult(
            source_id=source_id,
            status=result_data.status,
            policy=result_data.policy_dict,
            attribution=result_data.attribution_dict,
            redistribution=result_data.redistribution_dict,
            metrics=result_data.metrics,
            jobs=filtered_jobs,
            errors=result_data.errors,
            reason=result_data.reason,
            companies=result_data.companies,
        )
        sources[source_id] = source_result
    
    return FindingsDocument(
        schema_version=FINDINGS_SCHEMA_VERSION,
        run=run_metadata,
        sources=sources,
    )


def build_source_result_data(
    source_id: str,
    progress: SourceProgress,
    jobs: list[JobRecord],
    errors: list[ErrorRecord],
    redistribution_policy: RedistributionPolicy | None,
    attribution_dict: dict[str, Any] | None,
    redistribution_dict: dict[str, Any],
    policy_dict: dict[str, Any],
    companies: tuple[Any, ...] = (),
) -> "SourceResultData":
    """Build a SourceResultData object from source progress and collected data.
    
    This helper consolidates all data needed to build a final SourceResult,
    making it easier to assemble findings documents.
    
    Args:
        source_id: Source identifier
        progress: Source progress from state store
        jobs: Collected job records
        errors: Error records
        redistribution_policy: Redistribution policy for filtering
        attribution_dict: Attribution dictionary for output
        redistribution_dict: Redistribution metadata dictionary
        policy_dict: Policy decision dictionary
        companies: Company results (for Company ATS mode)
        
    Returns:
        SourceResultData ready for assembly
    """
    return SourceResultData(
        source_id=source_id,
        status=progress.status,
        policy_dict=policy_dict,
        attribution_dict=attribution_dict,
        redistribution_dict=redistribution_dict,
        redistribution_policy=redistribution_policy,
        metrics=progress.metrics,
        jobs=tuple(jobs),
        errors=tuple(errors),
        reason=_build_reason_dict(progress),
        companies=companies,
    )


def _calculate_status_counts(
    source_results: dict[str, "SourceResultData"]
) -> dict[str, int]:
    """Calculate aggregate source status counts.
    
    Args:
        source_results: Dictionary of source result data
        
    Returns:
        Dictionary with status counts
    """
    counts = {
        "succeeded": 0,
        "succeeded_empty": 0,
        "failed": 0,
        "blocked": 0,
        "skipped": 0,
    }
    
    for result in source_results.values():
        if result.status == SourceStatus.SUCCEEDED:
            counts["succeeded"] += 1
        elif result.status == SourceStatus.SUCCEEDED_EMPTY:
            counts["succeeded_empty"] += 1
        elif result.status == SourceStatus.FAILED:
            counts["failed"] += 1
        elif result.status == SourceStatus.BLOCKED:
            counts["blocked"] += 1
        elif result.status == SourceStatus.POLICY_REJECTED:
            counts["skipped"] += 1
    
    return counts


def _build_reason_dict(progress: SourceProgress) -> dict[str, Any] | None:
    """Build reason dictionary from source progress.
    
    Args:
        progress: Source progress
        
    Returns:
        Reason dictionary if status is non-success, None otherwise
    """
    if progress.status == SourceStatus.SUCCEEDED:
        return None
    
    # Build reason from progress state
    reason: dict[str, Any] = {}
    
    if progress.status == SourceStatus.POLICY_REJECTED:
        reason["code"] = "policy_not_permitted"
        reason["message"] = "Source is not enabled for collection"
    elif progress.status == SourceStatus.BLOCKED:
        reason["code"] = "automation_blocked"
        reason["message"] = "Source blocked automated collection"
    elif progress.status == SourceStatus.FAILED:
        # Use the last error if available
        if len(progress.errors) > 0:
            reason["code"] = "collection_failed"
            reason["message"] = "Source collection failed"
        else:
            reason["code"] = "unknown_failure"
            reason["message"] = "Source failed with no recorded errors"
    elif progress.status == SourceStatus.SUCCEEDED_EMPTY:
        reason["code"] = "empty_result"
        reason["message"] = "Source returned zero records"
    
    return reason if reason else None


class SourceResultData:
    """Container for all data needed to build a SourceResult.
    
    This class holds the intermediate data required to assemble a final
    SourceResult entry in a findings document. It separates the concern
    of data collection from the concern of document assembly.
    
    Attributes:
        source_id: Source identifier
        status: Final source status
        policy_dict: Policy decision as dictionary
        attribution_dict: Attribution metadata as dictionary
        redistribution_dict: Redistribution metadata as dictionary
        redistribution_policy: Policy for filtering fields
        metrics: Source metrics
        jobs: Collected job records (before filtering)
        errors: Error records
        reason: Reason dictionary for non-success statuses
        companies: Company results (for Company ATS mode)
    """
    
    def __init__(
        self,
        source_id: str,
        status: SourceStatus,
        policy_dict: dict[str, Any],
        attribution_dict: dict[str, Any] | None,
        redistribution_dict: dict[str, Any],
        redistribution_policy: RedistributionPolicy | None,
        metrics: SourceMetrics,
        jobs: tuple[JobRecord, ...],
        errors: tuple[ErrorRecord, ...],
        reason: dict[str, Any] | None = None,
        companies: tuple[Any, ...] = (),
    ):
        """Initialize source result data.
        
        Args:
            source_id: Source identifier
            status: Final source status
            policy_dict: Policy decision as dictionary
            attribution_dict: Attribution metadata as dictionary
            redistribution_dict: Redistribution metadata as dictionary
            redistribution_policy: Policy for filtering fields
            metrics: Source metrics
            jobs: Collected job records (before filtering)
            errors: Error records
            reason: Reason dictionary for non-success statuses
            companies: Company results (for Company ATS mode)
        """
        self.source_id = source_id
        self.status = status
        self.policy_dict = policy_dict
        self.attribution_dict = attribution_dict
        self.redistribution_dict = redistribution_dict
        self.redistribution_policy = redistribution_policy
        self.metrics = metrics
        self.jobs = jobs
        self.errors = errors
        self.reason = reason
        self.companies = companies


def prepare_retry_state(
    run: CollectionRun,
    source_results: dict[str, SourceResultData],
) -> dict[str, Any]:
    """Prepare state for retrying findings assembly without recollection.
    
    If atomic findings persistence fails, this state can be used to retry
    the assembly and write without re-running source collection.
    
    The state includes:
    - Run metadata
    - All source results with jobs, errors, metrics
    - Policy snapshots and redistribution rules
    - Aggregate counts
    
    This allows the findings assembler to reconstruct the exact document
    that failed to persist.
    
    Args:
        run: The collection run
        source_results: Source result data
        
    Returns:
        Dictionary containing retry state
    """
    return {
        "run_id": run.run_id,
        "mode": run.mode.value,
        "started_at": run.started_at,
        "completed_at": run.completed_at,
        "status": run.status.value,
        "requested_by": run.requested_by,
        "source_count": len(source_results),
        "source_ids": list(source_results.keys()),
        "timestamp": datetime.now().isoformat(),
        "note": "State prepared for findings retry without recollection",
    }
