"""Application service port.

Defines the main application interface that trigger transports (CLI, REST)
use to initiate and query collection runs.
"""

from typing import Protocol

from .commands import (
    GetStatusCommand,
    ListSourcesCommand,
    ResumeCollectionCommand,
    StartCollectionCommand,
)
from .views import RunAccepted, RunStatusView, SourceListView


class CollectionApplication(Protocol):
    """Port for the collection application service.

    Both CLI and REST transports call this service. The service validates
    requests, reloads current policy, creates or resumes state, and submits
    runs to the orchestrator.

    Returns immediately with a run identifier; collection may execute
    in-process for development or through a worker backend later without
    changing this contract.
    """

    def start(self, command: StartCollectionCommand) -> RunAccepted:
        """Start a new collection run.

        Validates mode and source selection, reloads current policy,
        creates run state, and submits to orchestrator.

        Args:
            command: The collection start command

        Returns:
            RunAccepted with run_id and initial status

        Raises:
            InvalidConfigurationError: For invalid mode or source selection
            PolicyViolation: If no sources are permitted
        """
        ...

    def get_status(self, command: GetStatusCommand) -> RunStatusView:
        """Get current status of a collection run.

        Args:
            command: The status query command

        Returns:
            RunStatusView with run and source statuses

        Raises:
            KeyError: If run_id not found
        """
        ...

    def resume(self, command: ResumeCollectionCommand) -> RunAccepted:
        """Resume an interrupted collection run.

        Validates that run is resumable and current policy still permits
        collection. Does not repeat completed source work.

        Args:
            command: The resume command

        Returns:
            RunAccepted with updated status

        Raises:
            KeyError: If run_id not found
            CheckpointIncompatibleError: If checkpoint schema incompatible
            PolicyViolation: If current policy no longer permits collection
        """
        ...

    def list_sources(self, command: ListSourcesCommand) -> SourceListView:
        """List available sources with optional filtering.

        Args:
            command: The list sources command

        Returns:
            SourceListView with filtered sources
        """
        ...
