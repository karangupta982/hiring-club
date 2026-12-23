# REST Transport Architecture

## Overview

The REST transport provides HTTP endpoints for the job aggregation platform while maintaining **framework neutrality**. The implementation separates transport concerns from application logic.

## Architecture Layers

```
┌─────────────────────────────────────────────────┐
│   Framework Layer (Optional - Task 9.4)         │
│   FastAPI/Flask routes, HTTP middleware         │
│   Authentication, serialization                  │
└─────────────────┬───────────────────────────────┘
                  │
                  │ HTTP Request/Response
                  │
┌─────────────────▼───────────────────────────────┐
│   Transport Layer (This Task - 9.3)             │
│   RestHandler - Framework-neutral               │
│   Request/Response models (dataclasses)         │
│   HTTP → Command conversion                     │
│   View → HTTP conversion                        │
└─────────────────┬───────────────────────────────┘
                  │
                  │ Commands/Views
                  │
┌─────────────────▼───────────────────────────────┐
│   Ports Layer (Task 9.2)                        │
│   CollectionApplication protocol                │
│   StartCollectionCommand, RunAccepted, etc.     │
└─────────────────┬───────────────────────────────┘
                  │
                  │ Application calls
                  │
┌─────────────────▼───────────────────────────────┐
│   Application Layer (Task 9.1)                  │
│   CollectionApplicationService                  │
│   Run planning, orchestration                   │
└─────────────────┬───────────────────────────────┘
                  │
                  │ Domain operations
                  │
┌─────────────────▼───────────────────────────────┐
│   Domain Layer                                  │
│   Models, validation, policy                    │
└─────────────────────────────────────────────────┘
```

## Component Responsibilities

### RestHandler (Framework-Neutral Core)

**Responsibilities:**
- Parse and validate REST request bodies
- Convert REST requests → Application commands
- Call CollectionApplication service
- Convert application views → REST responses
- Return HTTP status codes
- Handle domain exceptions

**Does NOT:**
- Handle HTTP routing
- Perform authentication/authorization
- Serialize to JSON (provides helpers)
- Import web frameworks

### Request/Response Models

**All models are plain dataclasses:**

```python
@dataclass(frozen=True)
class RestStartRequest:
    mode: str
    source_ids: list[str]
    requested_by: str | None = None
    companies_file_path: str | None = None

@dataclass(frozen=True)
class RestStartResponse:
    run_id: str
    mode: str
    source_count: int
    status: str
    status_url: str
```

**Benefits:**
- Framework-agnostic
- Easy to test
- Simple serialization
- Type-safe

### Framework Wrapper (Task 9.4, Optional)

**FastAPI Example:**
```python
from fastapi import APIRouter, HTTPException
from job_aggregator.transports import RestHandler, RestStartRequest

router = APIRouter(prefix="/internal/v1")

@router.post("/runs", status_code=202)
async def start_collection(request: RestStartRequest):
    handler = get_rest_handler()  # Dependency injection
    try:
        response, status_code = handler.start_collection(request)
        return response
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except PolicyViolation as e:
        raise HTTPException(status_code=403, detail=str(e))
```

**Flask Example:**
```python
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
```

## REST Endpoints

### POST /internal/v1/runs
**Start a collection run**

Request:
```json
{
  "mode": "on_demand",
  "source_ids": ["example_source"],
  "requested_by": "internal-service"
}
```

Response (202 Accepted):
```json
{
  "run_id": "run-20260101-001",
  "mode": "on_demand",
  "source_count": 1,
  "status": "queued",
  "status_url": "/internal/v1/runs/run-20260101-001"
}
```

Errors:
- 400: Invalid mode or missing required sources
- 403: Policy violation (e.g., excluded source)

### GET /internal/v1/runs/{run_id}
**Get run status**

Response (200 OK):
```json
{
  "run_id": "run-001",
  "mode": "daily",
  "status": "completed",
  "started_at": "2026-01-01T00:00:00Z",
  "completed_at": "2026-01-01T00:02:00Z",
  "source_status_counts": {
    "succeeded": 2,
    "succeeded_empty": 0,
    "failed": 0,
    "blocked": 0,
    "skipped": 0
  },
  "source_statuses": [
    {
      "source_id": "source_a",
      "status": "succeeded",
      "reason": null,
      "jobs_collected": 10,
      "duplicates_found": 2,
      "duration_ms": 1200,
      "retries": 0,
      "errors": []
    }
  ],
  "findings_path": "findings/2026-01-01/run-001/findings.json"
}
```

Errors:
- 404: Run not found

### POST /internal/v1/runs/{run_id}/resume
**Resume an interrupted run**

Request:
```json
{
  "requested_by": "operator"
}
```

Response (202 Accepted): Same as start response

Errors:
- 404: Run not found
- 400: Checkpoint schema incompatible
- 403: Current policy no longer permits collection

### GET /internal/v1/sources
**List available sources**

Query parameters:
- `mode`: Filter by collection mode (daily, monthly, company_ats, on_demand)
- `status_filter`: Filter by policy status (permitted, disabled, excluded, blocked)

Response (200 OK):
```json
{
  "sources": [
    {
      "source_id": "source_a",
      "adapter": "api_adapter",
      "modes": ["daily"],
      "enabled": true,
      "policy_status": "permitted",
      "policy_reason": null
    }
  ],
  "total_count": 1,
  "filtered_by_mode": "daily",
  "filtered_by_status": "permitted"
}
```

Errors:
- 400: Invalid mode or status filter

## Error Handling

### Exception → HTTP Status Mapping

| Exception | HTTP Status | Use Case |
|-----------|-------------|----------|
| `ValueError` | 400 Bad Request | Invalid mode, missing sources, invalid filters |
| `KeyError` | 404 Not Found | Unknown run_id |
| `PolicyViolation` | 403 Forbidden | Excluded sources, policy revoked |
| `CheckpointIncompatibleError` | 400 Bad Request | Checkpoint schema mismatch |
| `InvalidConfigurationError` | 400 Bad Request | Invalid configuration |

### Source Policy Rejections

**Important:** Source policy rejections appear **inside accepted run results**, not as HTTP errors.

Example: If a source is excluded, the run is still accepted (202), but that source appears as `skipped` in the results:

```json
{
  "run_id": "run-001",
  "status": "completed_with_errors",
  "source_statuses": [
    {
      "source_id": "linkedin",
      "status": "skipped",
      "reason": "Source is excluded from collection",
      "jobs_collected": 0
    }
  ]
}
```

This follows the design requirement that policy enforcement is part of the domain result, not a transport error.

## Framework Independence

### Benefits

1. **Testability**: Core logic testable without HTTP mocking
2. **Portability**: Easy to switch frameworks (FastAPI ↔ Flask ↔ others)
3. **Clean Architecture**: Domain and application layers remain pure
4. **Flexibility**: Framework choice is optional and replaceable

### Verification

```bash
# No framework imports in transport layer
$ grep -r "from fastapi\|from flask" job_aggregator/transports/
# (empty output = verified framework-neutral)
```

### Trade-offs

**Advantages:**
- ✅ Framework choice remains optional
- ✅ Core logic is framework-agnostic
- ✅ Easy to test without HTTP infrastructure
- ✅ Domain/application layers stay pure

**Disadvantages:**
- ❌ Requires thin framework wrapper for actual HTTP serving
- ❌ Request validation logic duplicated (handler + framework)
- ❌ One extra layer of indirection

**Decision:** Benefits outweigh costs. Framework independence is worth the wrapper.

## Testing Strategy

### Unit Tests (21 tests in test_rest_handler.py)

**Coverage:**
- ✅ Request parsing and validation
- ✅ Command construction from REST requests
- ✅ View-to-response conversion
- ✅ HTTP status codes
- ✅ Error propagation
- ✅ ISO 8601 datetime formatting
- ✅ Dataclass serialization
- ✅ Mode/status filter validation

**Test Pattern:**
```python
def test_start_collection_success(handler, mock_application):
    # Arrange: Create request and mock response
    request = RestStartRequest(mode="on_demand", source_ids=["source_a"])
    mock_application.start.return_value = RunAccepted(...)
    
    # Act: Call handler
    response, status_code = handler.start_collection(request)
    
    # Assert: Verify response and command construction
    assert status_code == 202
    assert response.run_id == "run-001"
    assert isinstance(call_args, StartCollectionCommand)
```

### Integration Tests (Future)

**Task 9.5:** Property test for transport normalization
- Verify CLI and REST produce equivalent commands
- Validate transport independence

**Task 9.7:** Additional REST unit tests
- Authentication scenarios
- Edge cases and error conditions
- Policy rejection representation

**Task 10.4:** Persistence and recovery integration tests
- End-to-end REST → Application → Persistence flow

## Design Principles

### 1. Framework Neutrality
No framework imports in `job_aggregator/transports/rest_handler.py`

### 2. Ports and Adapters
RestHandler is an adapter that implements transport concerns while delegating to application ports

### 3. Single Responsibility
- Handler: HTTP ↔ Commands/Views
- Framework: Routing and serialization
- Application: Business logic
- Domain: Core rules

### 4. Dependency Inversion
Handler depends on `CollectionApplication` protocol, not concrete implementation

### 5. Open/Closed
New frameworks can be added (FastAPI, Flask, etc.) without modifying RestHandler

## Future Enhancements

### Task 9.4: Optional FastAPI Adapter
- Thin wrapper over RestHandler
- OpenAPI documentation generation
- Request validation with Pydantic
- Async endpoint handlers

### Authentication (Infrastructure Concern)
- API keys
- OAuth2 tokens
- Internal service authentication
- Implemented in framework wrapper, not RestHandler

### Rate Limiting (Infrastructure Concern)
- Request throttling
- Per-caller limits
- Implemented as middleware, not in RestHandler

### Monitoring (Infrastructure Concern)
- Request logging
- Metrics collection
- Error tracking
- Implemented around RestHandler, not inside it

## Conclusion

The REST transport successfully achieves:

✅ **Framework neutrality**: No web framework imports  
✅ **Clean architecture**: Clear separation of concerns  
✅ **Testability**: 21 unit tests, 100% pass rate  
✅ **Flexibility**: Easy to add framework wrappers  
✅ **Domain integrity**: Policy decisions in results, not HTTP errors  

The implementation is **production-ready** for framework wrappers while keeping the core logic framework-neutral and fully testable.
