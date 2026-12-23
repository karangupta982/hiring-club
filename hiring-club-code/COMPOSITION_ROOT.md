# Composition Root and Application Setup

This document describes the composition root and application entry points for the job aggregator.

## Overview

The composition root (`job_aggregator/composition.py`) is the ONLY place that knows about concrete implementations. It wires all components together using dependency injection:

- **Domain layer**: Business logic and rules (framework-agnostic)
- **Application layer**: Use cases and orchestration (framework-agnostic)
- **Ports**: Interfaces/protocols for external dependencies
- **Adapters**: Concrete implementations (registries, stores, HTTP clients, source adapters)

All other code depends on abstractions (protocols), not concrete implementations.

## Component Wiring

### Infrastructure Components

```python
# Clock for timestamps
clock = SystemClock()

# ID generator for runs, work items, checkpoints
id_generator = SimpleIdGenerator()

# State store (in-memory or database)
state_store = InMemoryStateStore()

# Findings store (filesystem)
findings_store = FilesystemFindingsStore(base_dir=findings_dir)

# HTTP and browser clients
http_client = PolicyAwareHttpClient()
browser_client = PolicyAwareBrowserClient()
```

### Registries

```python
# Source configuration
source_registry = YamlSourceRegistry(config_path="sources.yaml")

# Access policies
policy_registry = YamlPolicyRegistry(config_path="policies.yaml")

# Extraction profiles (optional)
extraction_registry = YamlExtractionRegistry(config_path="extraction_profiles.yaml")
```

### Source Adapters

The composition root registers all source adapters:

1. **Daily API Adapter** (`example_daily_api`) - Representative daily collection
2. **Monthly Open-Data Adapter** (`monthly_opendata`) - Representative monthly datasets
3. **Company ATS Adapter** (`example_greenhouse_ats`) - Representative Greenhouse ATS
4. **On-Demand Adapter** (`example_ondemand_opportunities`) - Representative on-demand API
5. **Configuration-Driven Adapter** (`config_extraction`) - Uses extraction profiles

Adapters are registered by their `adapter_id` and looked up at runtime.

### Application Services

```python
# Policy enforcement
policy_enforcement = PolicyEnforcement(
    policy_registry=policy_registry,
    clock=clock,
)

# Record processing
normalizer = RecordNormalizer()
deduplicator = RecordDeduplicator()

# Company processing
company_parser = CompanyListParser()
company_resolver = CompanyResolver(
    source_registry=source_registry,
    policy_registry=policy_registry,
    http_client=http_client,
)

# Findings assembly
findings_assembler = FindingsAssembler(
    findings_store=findings_store,
    clock=clock,
)

# Orchestration
orchestrator = SourceOrchestrator(
    adapters=adapters,
    state_store=state_store,
    normalizer=normalizer,
    deduplicator=deduplicator,
    findings_assembler=findings_assembler,
    clock=clock,
    http_client=http_client,
    browser_client=browser_client,
)

# Planning
run_planner = RunPlanningService(
    source_registry=source_registry,
    policy_enforcement=policy_enforcement,
    company_parser=company_parser,
    company_resolver=company_resolver,
    clock=clock,
    id_generator=id_generator,
)

# Main application service
application = CollectionApplicationService(
    source_registry=source_registry,
    policy_registry=policy_registry,
    policy_enforcement=policy_enforcement,
    run_planner=run_planner,
    orchestrator=orchestrator,
    state_store=state_store,
    clock=clock,
)
```

## Factory Functions

The composition module provides three factory functions:

### CLI Application

```python
from job_aggregator.composition import create_cli_application

app = create_cli_application(
    config_dir=Path("./config"),
    findings_dir=Path("./findings"),
)

# Use the application service
result = app.application.start(StartCollectionCommand(...))
```

**Configuration:**
- File-based registries (YAML)
- In-memory state store (default) or provided store
- Filesystem findings store
- All representative adapters registered
- Production HTTP and browser clients

### REST Application

```python
from job_aggregator.composition import create_rest_application

app = create_rest_application(
    config_dir=Path("./config"),
    findings_dir=Path("./findings"),
)

# Same composition as CLI - transport layer differs
# See transports/rest.py for FastAPI integration
```

**Note:** REST mode uses the same composition as CLI. The difference is in the transport layer (FastAPI vs argparse).

### Test Application

```python
from job_aggregator.composition import create_test_application

app = create_test_application(
    config_dir=Path("./test-fixtures"),
    findings_dir=Path("/tmp/test-findings"),
    adapters=test_adapters,  # Optional: inject test adapters
)

# In-memory stores for fast testing
# Custom adapters can be injected
```

**Configuration:**
- In-memory state store (always)
- Temporary findings directory
- Optional custom adapter registry for testing
- Same registries and services as production

## Entry Points

### CLI Entry Point

**Location:** `job_aggregator/main.py`

**Usage:**
```bash
# Daily collection (all enabled daily sources)
python -m job_aggregator.main collect --mode daily

# Monthly collection with specific sources
python -m job_aggregator.main collect --mode monthly --source example_monthly

# Company ATS collection
python -m job_aggregator.main collect --mode company-ats --companies-file companies.md

# On-demand collection (requires explicit sources)
python -m job_aggregator.main collect --mode on-demand --source example_ondemand

# Check run status
python -m job_aggregator.main status run-abc123

# Resume interrupted run
python -m job_aggregator.main resume run-abc123

# List sources
python -m job_aggregator.main sources --mode daily --status permitted
```

**Commands:**
- `collect` - Start a collection run
- `status` - Check run status
- `resume` - Resume interrupted run
- `sources` - List available sources

### REST Entry Point

**Location:** `job_aggregator/transports/rest.py` (to be implemented)

**Usage:**
```python
from job_aggregator.composition import create_rest_application
from job_aggregator.transports.rest import create_fastapi_app

# Create wired application
app_container = create_rest_application()

# Create FastAPI app with the application service
fastapi_app = create_fastapi_app(app_container.application)

# Run with uvicorn
# uvicorn job_aggregator.transports.rest:app --reload
```

**Endpoints:**
- `POST /internal/v1/runs` - Start a run
- `GET /internal/v1/runs/{run_id}` - Get run status
- `POST /internal/v1/runs/{run_id}/resume` - Resume run
- `GET /internal/v1/sources` - List sources

## Configuration Files

The application requires these configuration files in the config directory:

### sources.yaml

Defines available job sources and their collection modes:

```yaml
sources:
  example_daily_source:
    adapter: example_daily_api
    modes: [daily, on_demand]
    enabled: true
    extraction_profile: null
    metadata:
      description: "Example daily job board API"
```

See `example_sources.yaml` for a complete example.

### policies.yaml

Defines access and redistribution policies:

```yaml
policies:
  example_daily_source:
    classification: permitted
    access_method: public_api
    automation_permission: allowed
    redistribution:
      status: allowed_with_attribution
      allowed_fields: [...]
      attribution_text: "..."
      license: "..."
    evidence:
      url: "https://..."
      verified_at: "YYYY-MM-DD"
      verified_by: "reviewer-id"
    operating_limits:
      concurrency: 2
      retry_count: 3
      timeout_seconds: 30.0
    enabled: true
    policy_version: "v1.0"
```

See `example_policies.yaml` for a complete example.

### extraction_profiles.yaml (optional)

Defines configuration-driven extraction profiles:

```yaml
profiles:
  example_job_board_v1:
    version: "1.0"
    base_url: "https://jobs.example.com"
    list_config:
      url_template: "/api/jobs?page={page}"
      method: "GET"
      pagination:
        style: page_number
        start_page: 1
        page_param: page
        items_per_page: 20
      record_path: "jobs"
    field_mappings:
      source_record_id: "id"
      title: "title"
      organization: "company.name"
      location: "location.full"
      canonical_url: "url"
```

See `example_extraction_profiles.yaml` for a complete example.

### companies.md (for company-ats mode)

Lists companies for ATS collection:

```markdown
# Companies for ATS Collection

Acme Corp | https://careers.acme.com | greenhouse
Example Tech Inc | https://jobs.example-tech.com | greenhouse
```

See `example_companies.md` for a complete example.

## Extending the System

### Adding a New Source Adapter

1. **Implement the adapter:**

```python
from job_aggregator.ports.adapter import SourceAdapter, AdapterDescriptor
from job_aggregator.domain import CollectionMode

class MyNewAdapter:
    def __init__(self, http_client: HttpClient):
        self.http_client = http_client
        self.descriptor = AdapterDescriptor(
            adapter_id="my_new_adapter",
            source_id=None,  # Set at collection time
            supported_modes=(CollectionMode.DAILY,),
            adapter_kind="api",
            schema_version="1.0",
            requires_company_context=False,
        )
    
    def collect(self, context: CollectionContext) -> Iterator[AdapterEvent]:
        # Implementation...
        pass
```

2. **Register in composition root:**

```python
# In _create_adapter_registry()
my_adapter = MyNewAdapter(http_client=http_client)
adapters[my_adapter.descriptor.adapter_id] = my_adapter
```

3. **Add source configuration:**

```yaml
# In sources.yaml
my_new_source:
  adapter: my_new_adapter
  modes: [daily]
  enabled: true
```

4. **Add policy configuration:**

```yaml
# In policies.yaml
my_new_source:
  classification: permitted
  access_method: public_api
  # ... rest of policy
```

### Adding a New Transport

1. **Implement the transport (e.g., GraphQL, gRPC):**

```python
def create_graphql_transport(app: CollectionApplicationService):
    # Map GraphQL schema to application commands
    # Return configured transport
    pass
```

2. **Use the same application service:**

```python
from job_aggregator.composition import create_rest_application

app_container = create_rest_application()
transport = create_graphql_transport(app_container.application)
```

The application service is framework-neutral and can be used by any transport.

## Testing

### Unit Tests

Test individual components in isolation:

```python
from job_aggregator.application.policy_enforcement import PolicyEnforcement

def test_policy_enforcement():
    policy_registry = MockPolicyRegistry()
    clock = MockClock()
    service = PolicyEnforcement(policy_registry, clock)
    # Test...
```

### Integration Tests

Use the test application factory:

```python
from job_aggregator.composition import create_test_application

def test_full_collection():
    app = create_test_application(
        config_dir=Path("test-fixtures"),
        adapters={"test_adapter": TestAdapter()},
    )
    
    result = app.application.start(StartCollectionCommand(...))
    # Assert...
```

### Property-Based Tests

Test correctness properties across component boundaries:

```python
from hypothesis import given
from job_aggregator.composition import create_test_application

@given(collection_requests())
def test_property_trigger_normalization(request):
    app = create_test_application()
    # Test that CLI and REST produce equivalent commands
    # Property 11: Trigger normalization is transport independent
```

## Deployment

### Development

```bash
# Run CLI directly
python -m job_aggregator.main collect --mode daily

# Run REST with hot reload
uvicorn job_aggregator.transports.rest:app --reload
```

### Production

```bash
# CLI as cron job
0 2 * * * cd /app && python -m job_aggregator.main collect --mode daily

# REST with production ASGI server
gunicorn job_aggregator.transports.rest:app \
  -w 4 \
  -k uvicorn.workers.UvicornWorker \
  --bind 0.0.0.0:8000
```

### Docker

```dockerfile
FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# CLI mode
CMD ["python", "-m", "job_aggregator.main", "collect", "--mode", "daily"]

# Or REST mode
# CMD ["uvicorn", "job_aggregator.transports.rest:app", "--host", "0.0.0.0", "--port", "8000"]
```

## Architecture Benefits

The composition root pattern provides several benefits:

1. **Separation of concerns**: Domain logic is isolated from infrastructure
2. **Testability**: Components can be tested in isolation with mock dependencies
3. **Flexibility**: Transport layer can be swapped without changing business logic
4. **Extensibility**: New adapters and sources can be added without modifying existing code
5. **Configuration-driven**: Behavior is controlled by external configuration files
6. **Dependency injection**: All dependencies are explicit and injected via constructors

## References

- Design Document: `.kiro/specs/global-job-aggregation-platform/design.md`
- Requirements: `.kiro/specs/global-job-aggregation-platform/requirements.md`
- Tasks: `.kiro/specs/global-job-aggregation-platform/tasks.md`
- Example Usage: `example_*.py` files in project root
