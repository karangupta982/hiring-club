"""Example: Framework-neutral REST transport usage.

This example demonstrates:
1. Creating a REST handler with the application service
2. Handling REST requests without framework dependencies
3. Converting responses to JSON
4. Error handling patterns

The REST handler is framework-neutral - no FastAPI/Flask imports.
A framework wrapper (Task 9.4) would handle HTTP routing and call these methods.
"""

from datetime import datetime, timezone
from unittest.mock import Mock

from job_aggregator.domain import CollectionMode, RunStatus, SourceStatus, SourceStatusCounts
from job_aggregator.ports.views import RunAccepted, RunStatusView, SourceStatusView
from job_aggregator.transports import (
    RestHandler,
    RestResumeRequest,
    RestStartRequest,
)


def example_rest_start_collection():
    """Example: Start a collection run via REST."""
    print("\n=== Example: Start Collection Run ===\n")

    # Create mock application (in real use, inject actual service)
    app = Mock()
    app.start.return_value = RunAccepted(
        run_id="run-20260101-001",
        mode=CollectionMode.ON_DEMAND,
        source_count=1,
        status=RunStatus.QUEUED,
    )

    # Create REST handler
    handler = RestHandler(application=app, base_url="/internal/v1")

    # Example REST request (would come from HTTP POST body)
    request = RestStartRequest(
        mode="on_demand",
        source_ids=["example_opportunity_source"],
        requested_by="internal-service",
    )

    # Handle request
    response, status_code = handler.start_collection(request)

    # Convert to JSON (framework wrapper would serialize this)
    response_json = RestHandler.to_dict(response)

    print(f"Status Code: {status_code}")
    print(f"Response Body:")
    import json

    print(json.dumps(response_json, indent=2))

    # Output:
    # Status Code: 202
    # Response Body:
    # {
    #   "run_id": "run-20260101-001",
    #   "mode": "on_demand",
    #   "source_count": 1,
    #   "status": "queued",
    #   "status_url": "/internal/v1/runs/run-20260101-001"
    # }


def example_rest_get_status():
    """Example: Get run status via REST."""
    print("\n=== Example: Get Run Status ===\n")

    # Create mock application
    app = Mock()
    app.get_status.return_value = RunStatusView(
        run_id="run-001",
        mode=CollectionMode.DAILY,
        status=RunStatus.COMPLETED,
        started_at=datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
        completed_at=datetime(2026, 1, 1, 0, 2, 0, tzinfo=timezone.utc),
        source_status_counts=SourceStatusCounts(
            succeeded=2,
            succeeded_empty=0,
            failed=0,
            blocked=0,
            skipped=0,
        ),
        source_statuses=[
            SourceStatusView(
                source_id="source_a",
                status=SourceStatus.SUCCEEDED,
                reason=None,
                jobs_collected=10,
                duplicates_found=2,
                duration_ms=1200,
                retries=0,
                errors=[],
            ),
        ],
        findings_path="findings/2026-01-01/run-001/findings.json",
    )

    handler = RestHandler(application=app)

    # Handle GET /internal/v1/runs/run-001
    response, status_code = handler.get_run_status("run-001")

    response_json = RestHandler.to_dict(response)

    print(f"Status Code: {status_code}")
    print(f"Response Body:")
    import json

    print(json.dumps(response_json, indent=2))


def example_rest_resume():
    """Example: Resume a collection run via REST."""
    print("\n=== Example: Resume Collection Run ===\n")

    # Create mock application
    app = Mock()
    app.resume.return_value = RunAccepted(
        run_id="run-001",
        mode=CollectionMode.MONTHLY,
        source_count=3,
        status=RunStatus.RUNNING,
    )

    handler = RestHandler(application=app)

    # Example resume request
    request = RestResumeRequest(requested_by="operator")

    # Handle POST /internal/v1/runs/run-001/resume
    response, status_code = handler.resume_collection("run-001", request)

    response_json = RestHandler.to_dict(response)

    print(f"Status Code: {status_code}")
    print(f"Response Body:")
    import json

    print(json.dumps(response_json, indent=2))


def example_rest_error_handling():
    """Example: Error handling in REST transport."""
    print("\n=== Example: Error Handling ===\n")

    # Create mock application
    app = Mock()
    handler = RestHandler(application=app)

    # Example 1: Invalid mode
    try:
        request = RestStartRequest(
            mode="invalid_mode",
            source_ids=["source_a"],
        )
        handler.start_collection(request)
    except ValueError as e:
        print(f"Caught ValueError: {e}")
        print("Framework wrapper would return: 400 Bad Request\n")

    # Example 2: On-demand without sources
    try:
        request = RestStartRequest(
            mode="on_demand",
            source_ids=[],
        )
        handler.start_collection(request)
    except ValueError as e:
        print(f"Caught ValueError: {e}")
        print("Framework wrapper would return: 400 Bad Request\n")

    # Example 3: Run not found
    app.get_status.side_effect = KeyError("Run not found")
    try:
        handler.get_run_status("unknown-run")
    except KeyError as e:
        print(f"Caught KeyError: {e}")
        print("Framework wrapper would return: 404 Not Found\n")

    # Example 4: Policy violation
    from job_aggregator.domain import PolicyViolation

    app.start.side_effect = PolicyViolation("Source is excluded")
    try:
        request = RestStartRequest(
            mode="daily",
            source_ids=["linkedin"],
        )
        handler.start_collection(request)
    except PolicyViolation as e:
        print(f"Caught PolicyViolation: {e}")
        print("Framework wrapper would return: 403 Forbidden\n")


def example_framework_wrapper_pattern():
    """Example: How a framework (FastAPI/Flask) would wrap the handler.

    This shows the pattern without importing the framework.
    """
    print("\n=== Example: Framework Wrapper Pattern ===\n")

    print("FastAPI wrapper would look like:")
    print(
        """
    # fastapi_routes.py (Task 9.4, optional)
    from fastapi import APIRouter, HTTPException, status
    from job_aggregator.transports import RestHandler, RestStartRequest
    
    router = APIRouter(prefix="/internal/v1")
    
    @router.post("/runs", status_code=status.HTTP_202_ACCEPTED)
    async def start_collection(request: RestStartRequest):
        handler = get_rest_handler()  # Inject from composition root
        try:
            response, status_code = handler.start_collection(request)
            return response
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except PolicyViolation as e:
            raise HTTPException(status_code=403, detail=str(e))
    
    @router.get("/runs/{run_id}")
    async def get_run_status(run_id: str):
        handler = get_rest_handler()
        try:
            response, status_code = handler.get_run_status(run_id)
            return response
        except KeyError:
            raise HTTPException(status_code=404, detail="Run not found")
    """
    )

    print("\nFlask wrapper would look like:")
    print(
        """
    # flask_routes.py
    from flask import Blueprint, jsonify, request
    from job_aggregator.transports import RestHandler, RestStartRequest
    
    bp = Blueprint('internal', __name__, url_prefix='/internal/v1')
    
    @bp.route('/runs', methods=['POST'])
    def start_collection():
        handler = get_rest_handler()
        try:
            request_data = RestStartRequest(**request.json)
            response, status_code = handler.start_collection(request_data)
            return jsonify(RestHandler.to_dict(response)), status_code
        except ValueError as e:
            return jsonify({'error': str(e)}), 400
        except PolicyViolation as e:
            return jsonify({'error': str(e)}), 403
    """
    )


def example_rest_endpoints():
    """Summary of REST endpoints."""
    print("\n=== REST Endpoints Summary ===\n")

    endpoints = [
        {
            "method": "POST",
            "path": "/internal/v1/runs",
            "handler": "handler.start_collection(request)",
            "success": "202 Accepted",
            "errors": ["400: Invalid mode/sources", "403: Policy violation"],
        },
        {
            "method": "GET",
            "path": "/internal/v1/runs/{run_id}",
            "handler": "handler.get_run_status(run_id)",
            "success": "200 OK",
            "errors": ["404: Run not found"],
        },
        {
            "method": "POST",
            "path": "/internal/v1/runs/{run_id}/resume",
            "handler": "handler.resume_collection(run_id, request)",
            "success": "202 Accepted",
            "errors": [
                "404: Run not found",
                "400: Checkpoint incompatible",
                "403: Policy revoked",
            ],
        },
        {
            "method": "GET",
            "path": "/internal/v1/sources",
            "handler": "handler.list_sources(mode, status_filter)",
            "success": "200 OK",
            "errors": ["400: Invalid mode/status filter"],
        },
    ]

    for ep in endpoints:
        print(f"{ep['method']} {ep['path']}")
        print(f"  Handler: {ep['handler']}")
        print(f"  Success: {ep['success']}")
        print(f"  Errors:  {', '.join(ep['errors'])}")
        print()


if __name__ == "__main__":
    example_rest_start_collection()
    example_rest_get_status()
    example_rest_resume()
    example_rest_error_handling()
    example_framework_wrapper_pattern()
    example_rest_endpoints()

    print("\n=== Key Design Points ===\n")
    print("1. Handler is framework-neutral (no FastAPI/Flask imports)")
    print("2. Request/response models are plain dataclasses")
    print("3. Handler converts HTTP -> Command -> View -> HTTP")
    print("4. Framework wrapper handles routing and serialization")
    print("5. Source policy rejections appear in run results, not HTTP errors")
    print("6. Authentication is framework/infrastructure concern")
    print("7. Application exceptions map to HTTP status codes")
    print()
