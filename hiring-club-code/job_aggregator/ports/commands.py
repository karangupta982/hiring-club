"""Application command models.

Commands represent requests to the application service. Both CLI and
REST transports normalize their inputs into these command objects.
"""

from dataclasses import dataclass

from job_aggregator.domain import CollectionMode


@dataclass(frozen=True)
class StartCollectionCommand:
    """Command to start a new collection run.

    Both CLI and REST transports create this command from their inputs.
    The application validates mode and selection, reloads current policy,
    creates or resumes state, and submits the run to the orchestrator.
    """

    mode: CollectionMode
    source_ids: tuple[str, ...]
    resume_run_id: str | None = None
    requested_by: str | None = None
    companies_file_path: str | None = None  # For company ATS mode


@dataclass(frozen=True)
class GetStatusCommand:
    """Command to retrieve collection run status."""

    run_id: str


@dataclass(frozen=True)
class ResumeCollectionCommand:
    """Command to resume an interrupted collection run."""

    run_id: str
    requested_by: str | None = None


@dataclass(frozen=True)
class ListSourcesCommand:
    """Command to list available sources with optional filtering."""

    mode: CollectionMode | None = None
    status_filter: str | None = None  # permitted, disabled, excluded
