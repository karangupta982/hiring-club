"""Framework-neutral REST transport handler.

This module implements the HTTP REST interface logic without framework
dependencies. It defines request/response schemas, converts HTTP inputs
to application commands, calls the CollectionApplication service, and
converts views to JSON-serializable responses.

A framework adapter (e.g., FastAPI) wraps this handler with actual HTTP
routing and authentication. This module has no FastAPI/Flask imports.
"""

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from job_aggregator.domain import CollectionMode, RunStatus, SourceStatus
from job_aggregator.ports.application import CollectionApplication
from job_aggregator.ports.commands import (
    GetStatusCommand,
    ListSourcesCommand,
    ResumeCollectionCommand,
    StartCollectionCommand,
)


# ============================================================================
# Request Models
# ============================================================================


@dataclass(frozen=True)
class RestStartRequest:
    """Request body for POST /internal/v1/runs.

    Example:
        {
            "mode": "on_demand",
            "source_ids": ["example_opportunity_source"],
            "requested_by": "internal-service"
        }
    """

    mode: str
    source_ids: list[str]
    requested_by: str | None = None
    companies_file_path: str | None = None


@dataclass(frozen=True)
class RestResumeRequest:
    """Request body for POST /internal/v1/runs/{run_id}/resume.

    Example:
        {
            "requested_by": "internal-service"
        }
    """

    requested_by: str | None = None


# ============================================================================
# Response Models
# ============================================================================


@dataclass(frozen=True)
class RestStartResponse:
    """Response for POST /internal/v1/runs (202 Accepted).

    Example:
        {
            "run_id": "run-20260101-001",
            "mode": "on_demand",
            "source_count": 1,
            "status": "queued",
            "status_url": "/internal/v1/runs/run-20260101-001"
        }
    """

    run_id: str
    mode: str
    source_count: int
    status: str
    status_url: str


@dataclass(frozen=True)
class RestSourceStatusItem:
    """Source status within run status response."""

    source_id: str
    status: str
    reason: str | None
    jobs_collected: int
    duplicates_found: int
    duration_ms: int
    retries: int
    errors: list[str]


@dataclass(frozen=True)
class RestRunStatusResponse:
    """Response for GET /internal/v1/runs/{run_id}.

    Example:
        {
            "run_id": "run-20260101-001",
            "mode": "on_demand",
            "status": "completed",
            "started_at": "2026-01-01T00:00:00Z",
            "completed_at": "2026-01-01T00:02:00Z",
            "source_status_counts": {
                "succeeded": 1,
                "failed": 0,
                "blocked": 0,
                "skipped": 0
            },
            "source_statuses": [...],
            "findings_path": "findings/2026-01-01/run-001/findings.json"
        }
    """

    run_id: str
    mode: str
    status: str
    started_at: str  # ISO 8601
    completed_at: str | None  # ISO 8601
    source_status_counts: dict[str, int]
    source_statuses: list[RestSourceStatusItem]
    findings_path: str | None


@dataclass(frozen=True)
class RestSourceItem:
    """Source item in sources list response."""

    source_id: str
    adapter: str
    modes: list[str]
    enabled: bool
    policy_status: str
    policy_reason: str | None


@dataclass(frozen=True)
class RestSourcesResponse:
    """Response for GET /internal/v1/sources.

    Example:
        {
            "sources": [...],
            "total_count": 10,
            "filtered_by_mode": "daily",
            "filtered_by_status": "permitted"
        }
    """

    sources: list[RestSourceItem]
    total_count: int
    filtered_by_mode: str | None
    filtered_by_status: str | None


# ============================================================================
# Error Response Models
# ============================================================================


@dataclass(frozen=True)
class RestErrorResponse:
    """Standard error response for all endpoints.

    Example:
        {
            "error": {
                "code": "invalid_mode",
                "message": "Invalid collection mode: unknown",
                "details": {"allowed_modes": ["daily", "monthly", ...]}
            }
        }
    """

    error: dict[str, Any]


# ============================================================================
# Framework-Neutral REST Handler
# ============================================================================


class RestHandler:
    """Framework-neutral REST transport handler.

    This class implements the REST interface logic without framework
    dependencies. It converts HTTP requests to application commands,
    calls the CollectionApplication service, and converts views to
    JSON-serializable responses.

    A framework wrapper (FastAPI, Flask, etc.) handles HTTP routing,
    authentication, and serialization, then delegates to this handler.

    Authentication/authorization is performed by the framework wrapper
    before calling these methods. Source-access authorization remains
    in the application policy layer.
    """

    def __init__(
        self,
        application: CollectionApplication,
        base_url: str = "/internal/v1",
    ) -> None:
        """Initialize REST handler.

        Args:
            application: The collection application service
            base_url: Base URL for constructing status URLs (default: /internal/v1)
        """
        self.application = application
        self.base_url = base_url.rstrip("/")

    # ========================================================================
    # POST /internal/v1/runs - Start Collection Run
    # ========================================================================

    def start_collection(
        self,
        request: RestStartRequest,
    ) -> tuple[RestStartResponse, int]:
        """Start a new collection run.

        Maps HTTP request -> StartCollectionCommand -> RunAccepted -> HTTP response.

        Args:
            request: The start collection request

        Returns:
            Tuple of (response, status_code)
            - On success: (RestStartResponse, 202)
            - On invalid input: raises ValueError
            - On policy violation: raises ValueError

        Raises:
            ValueError: For invalid mode, source selection, or policy violation
            KeyError: For unknown source IDs
        """
        # Parse and validate mode
        try:
            mode = CollectionMode(request.mode)
        except ValueError as e:
            raise ValueError(
                f"Invalid collection mode: {request.mode}. "
                f"Allowed modes: daily, monthly, company_ats, on_demand"
            ) from e

        # Validate source selection for on-demand mode
        if mode == CollectionMode.ON_DEMAND and not request.source_ids:
            raise ValueError("On-demand mode requires explicit source selection")

        # Build application command
        command = StartCollectionCommand(
            mode=mode,
            source_ids=tuple(request.source_ids),
            requested_by=request.requested_by,
            companies_file_path=request.companies_file_path,
        )

        # Call application service
        # Policy violations and invalid configuration raise exceptions
        # that the framework wrapper converts to 400/403 responses
        result = self.application.start(command)

        # Build REST response
        response = RestStartResponse(
            run_id=result.run_id,
            mode=result.mode.value,
            source_count=result.source_count,
            status=result.status.value,
            status_url=f"{self.base_url}/runs/{result.run_id}",
        )

        return response, 202

    # ========================================================================
    # GET /internal/v1/runs/{run_id} - Get Run Status
    # ========================================================================

    def get_run_status(
        self,
        run_id: str,
    ) -> tuple[RestRunStatusResponse, int]:
        """Get current status of a collection run.

        Maps run_id -> GetStatusCommand -> RunStatusView -> HTTP response.

        Args:
            run_id: The run identifier

        Returns:
            Tuple of (response, status_code)
            - On success: (RestRunStatusResponse, 200)
            - On not found: raises KeyError

        Raises:
            KeyError: If run_id not found
        """
        # Build application command
        command = GetStatusCommand(run_id=run_id)

        # Call application service
        result = self.application.get_status(command)

        # Convert source statuses
        source_statuses = [
            RestSourceStatusItem(
                source_id=s.source_id,
                status=s.status.value,
                reason=s.reason,
                jobs_collected=s.jobs_collected,
                duplicates_found=s.duplicates_found,
                duration_ms=s.duration_ms,
                retries=s.retries,
                errors=s.errors,
            )
            for s in result.source_statuses
        ]

        # Build REST response
        response = RestRunStatusResponse(
            run_id=result.run_id,
            mode=result.mode.value,
            status=result.status.value,
            started_at=self._format_datetime(result.started_at),
            completed_at=(
                self._format_datetime(result.completed_at)
                if result.completed_at
                else None
            ),
            source_status_counts=asdict(result.source_status_counts),
            source_statuses=source_statuses,
            findings_path=result.findings_path,
        )

        return response, 200

    # ========================================================================
    # POST /internal/v1/runs/{run_id}/resume - Resume Collection Run
    # ========================================================================

    def resume_collection(
        self,
        run_id: str,
        request: RestResumeRequest | None = None,
    ) -> tuple[RestStartResponse, int]:
        """Resume an interrupted collection run.

        Maps run_id + request -> ResumeCollectionCommand -> RunAccepted -> HTTP response.

        Args:
            run_id: The run identifier to resume
            request: Optional resume request with metadata

        Returns:
            Tuple of (response, status_code)
            - On success: (RestStartResponse, 202)
            - On not found: raises KeyError
            - On incompatible checkpoint: raises ValueError
            - On policy violation: raises ValueError

        Raises:
            KeyError: If run_id not found
            ValueError: For checkpoint incompatibility or policy violation
        """
        # Build application command
        command = ResumeCollectionCommand(
            run_id=run_id,
            requested_by=request.requested_by if request else None,
        )

        # Call application service
        result = self.application.resume(command)

        # Build REST response (same shape as start)
        response = RestStartResponse(
            run_id=result.run_id,
            mode=result.mode.value,
            source_count=result.source_count,
            status=result.status.value,
            status_url=f"{self.base_url}/runs/{result.run_id}",
        )

        return response, 202

    # ========================================================================
    # GET /internal/v1/sources - List Sources
    # ========================================================================

    def list_sources(
        self,
        mode: str | None = None,
        status_filter: str | None = None,
    ) -> tuple[RestSourcesResponse, int]:
        """List available sources with optional filtering.

        Maps query params -> ListSourcesCommand -> SourceListView -> HTTP response.

        Args:
            mode: Optional collection mode filter (daily, monthly, etc.)
            status_filter: Optional policy status filter (permitted, disabled, excluded)

        Returns:
            Tuple of (response, status_code)
            - On success: (RestSourcesResponse, 200)
            - On invalid mode: raises ValueError

        Raises:
            ValueError: For invalid mode value
        """
        # Parse mode if provided
        parsed_mode = None
        if mode:
            try:
                parsed_mode = CollectionMode(mode)
            except ValueError as e:
                raise ValueError(
                    f"Invalid collection mode: {mode}. "
                    f"Allowed modes: daily, monthly, company_ats, on_demand"
                ) from e

        # Validate status filter
        if status_filter and status_filter not in {
            "permitted",
            "disabled",
            "excluded",
            "blocked",
        }:
            raise ValueError(
                f"Invalid status filter: {status_filter}. "
                f"Allowed: permitted, disabled, excluded, blocked"
            )

        # Build application command
        command = ListSourcesCommand(
            mode=parsed_mode,
            status_filter=status_filter,
        )

        # Call application service
        result = self.application.list_sources(command)

        # Convert source items
        sources = [
            RestSourceItem(
                source_id=s.source_id,
                adapter=s.adapter,
                modes=[m.value for m in s.modes],
                enabled=s.enabled,
                policy_status=s.policy_status,
                policy_reason=s.policy_reason,
            )
            for s in result.sources
        ]

        # Build REST response
        response = RestSourcesResponse(
            sources=sources,
            total_count=result.total_count,
            filtered_by_mode=result.filtered_by_mode.value if result.filtered_by_mode else None,
            filtered_by_status=result.filtered_by_status,
        )

        return response, 200

    # ========================================================================
    # Helpers
    # ========================================================================

    @staticmethod
    def _format_datetime(dt: datetime) -> str:
        """Format datetime as ISO 8601 string with Z suffix.

        Args:
            dt: Datetime to format

        Returns:
            ISO 8601 string (e.g., "2026-01-01T00:00:00Z")
        """
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    # ========================================================================
    # Serialization Helpers
    # ========================================================================

    @staticmethod
    def to_dict(response: Any) -> dict[str, Any]:
        """Convert response dataclass to dictionary for JSON serialization.

        Args:
            response: Response dataclass instance

        Returns:
            Dictionary representation suitable for JSON serialization
        """
        if hasattr(response, "__dataclass_fields__"):
            return _dataclass_to_dict(response)
        return response


def _dataclass_to_dict(obj: Any) -> dict[str, Any]:
    """Recursively convert dataclass to dictionary.

    Args:
        obj: Dataclass instance

    Returns:
        Dictionary with nested dataclasses also converted
    """
    if not hasattr(obj, "__dataclass_fields__"):
        return obj

    result = {}
    for field_name, field_value in asdict(obj).items():
        if isinstance(field_value, list):
            result[field_name] = [
                _dataclass_to_dict(item) if hasattr(item, "__dataclass_fields__") else item
                for item in field_value
            ]
        elif hasattr(field_value, "__dataclass_fields__"):
            result[field_name] = _dataclass_to_dict(field_value)
        else:
            result[field_name] = field_value

    return result
