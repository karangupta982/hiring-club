# Application Ports Architecture

## Port Structure Overview

```
job_aggregator/ports/
├── adapter.py           # Source adapter contract
├── application.py       # Application service interface
├── clock.py            # Time operations
├── commands.py         # Command models (CLI/REST → App)
├── id_generator.py     # ID generation
├── policy_snapshot.py  # Policy state snapshots
├── registry.py         # Source & policy registries
├── scheduler.py        # Calendar-based scheduling
├── storage.py          # State & findings persistence
├── transport.py        # HTTP & browser clients
└── views.py           # View models (App → CLI/REST)
```

## Interaction Flow

### Collection Start Flow

```
┌─────────┐                 ┌─────────────────────┐
│   CLI   │                 │   REST Transport    │
└────┬────┘                 └──────────┬──────────┘
     │                                  │
     │  StartCollectionCommand          │
     └──────────────┬───────────────────┘
                    │
                    ↓
     ┌──────────────────────────────────────┐
     │     CollectionApplication (port)     │
     │  - start(command) → RunAccepted     │
     │  - get_status() → RunStatusView     │
     │  - resume() → RunAccepted           │
     └──────────────┬───────────────────────┘
                    │
                    │ Uses ↓
     ┌──────────────┴──────────────┬──────────────┐
     ↓                              ↓              ↓
┌─────────────┐          ┌────────────────┐  ┌──────────┐
│SourceRegistry│          │PolicyRegistry │  │StateStore│
│  (port)      │          │   (port)      │  │  (port)  │
└──────────────┘          └───────────────┘  └──────────┘
```

### Adapter Execution Flow

```
┌──────────────────────────────────────────────────────┐
│          Orchestrator (Application Layer)            │
└──────────────────┬───────────────────────────────────┘
                   │
                   │ Provides CollectionContext
                   ↓
     ┌─────────────────────────────────────┐
     │      SourceAdapter (port)           │
     │  collect(context) → Iterator[Event] │
     └─────────────────────────────────────┘
                   │
                   │ Uses constrained transports
                   ↓
     ┌─────────────┴──────────────┐
     ↓                             ↓
┌──────────────────────┐  ┌──────────────────────┐
│PolicyAwareHttpClient │  │PermittedBrowserClient│
│      (port)          │  │       (port)         │
│ - enforces limits    │  │ - enforces limits    │
│ - classifies resp    │  │ - detects blocks     │
└──────────────────────┘  └──────────────────────┘
```

## Security Guarantees

### 1. Policy-Constrained Context

```python
@dataclass(frozen=True)
class CollectionContext:
    # Adapters receive ONLY these capabilities:
    run_id: str                              # Read-only run identity
    source: SourceDefinition                  # Read-only source config
    policy: PolicySnapshot                    # Read-only policy snapshot
    checkpoint: Checkpoint | None             # Read-only resume state
    http: PolicyAwareHttpClient              # CONSTRAINED transport
    browser: PermittedBrowserClient | None   # CONSTRAINED transport
    clock: Clock                             # Time operations only
```

**Adapters CANNOT:**
- ❌ Enable/disable themselves
- ❌ Modify policy
- ❌ Access raw HTTP clients
- ❌ Bypass operating limits
- ❌ Switch access methods

### 2. Transport Limits Enforcement

```python
class PolicyAwareHttpClient(Protocol):
    @property
    def limits(self) -> OperatingLimits:  # Enforced by implementation
        ...
    
    def request(self, req: HttpRequest) -> HttpResponse:
        # Implementation enforces:
        # - Rate limits (requests per minute)
        # - Concurrency limits
        # - Maximum pages/records
        # - Retry bounds
        # - Host boundary checks
        # - Timeout enforcement
        ...
```

### 3. No Self-Enablement

```python
class SourceAdapter(Protocol):
    @property
    def descriptor(self) -> AdapterDescriptor:  # Read-only property
        ...
    
    def collect(self, context: CollectionContext) -> Iterator[AdapterEvent]:
        # Adapters can ONLY:
        # ✓ Yield JobCollected events
        # ✓ Yield CheckpointCompleted events
        # ✓ Yield EmptyObserved events
        # ✓ Yield SourceWarning events
        # ✓ Raise exceptions
        ...
    
    # NO methods like:
    # - enable()
    # - disable()
    # - set_policy()
    # - bypass_limits()
```

## Command/View Pattern

### Commands (Inbound)

```python
# CLI and REST both create these
StartCollectionCommand     # → start collection
GetStatusCommand          # → query status
ResumeCollectionCommand   # → resume interrupted
ListSourcesCommand        # → list sources
```

### Views (Outbound)

```python
# Application returns these
RunAccepted              # → run started/resumed
RunStatusView            # → current run state
SourceListView           # → available sources
```

This pattern ensures:
- ✅ Transport independence (CLI and REST use same commands)
- ✅ Testable application logic (mock commands, assert views)
- ✅ Framework neutrality (no FastAPI/Flask types in application)

## Event Streaming

```python
# Adapter yields events during collection
Iterator[AdapterEvent] where AdapterEvent =
    | JobCollected(record: JobRecord)
    | CheckpointCompleted(checkpoint: Checkpoint)
    | EmptyObserved(message: str)
    | SourceWarning(category: str, message: str)
```

**Benefits:**
- Streaming results (don't load all jobs in memory)
- Progress tracking (checkpoints enable resume)
- Error handling (warnings don't stop collection)
- Auditability (events captured in platform state)

## Registry Pattern

```python
SourceRegistry          PolicyRegistry
    ↓                       ↓
load_sources()         load_policies()
get_source(id)         get_policy(id)
                       evaluate(id, policy) → PolicyDecision
```

**Separation enables:**
- Source configuration changes without policy re-verification
- Policy updates without adapter code changes
- Independent testing of source selection vs. policy enforcement

## Storage Pattern

```python
RunStateStore                FindingsStore
    ↓                            ↓
create_run()                 allocate_run_path()
save_checkpoint()            write_atomic()
save_source_progress()       read_findings()
record_duplicate()
load_resumable()
```

**Properties:**
- State enables resume from latest checkpoint
- Findings written atomically (no partial writes visible)
- Duplicates tracked within source for auditability

## Extension Points

To add a new source:

1. ✅ Implement `SourceAdapter` protocol
2. ✅ Register in `SourceRegistry`
3. ✅ Add policy to `PolicyRegistry`
4. ❌ NO changes to orchestration
5. ❌ NO changes to other adapters
6. ❌ NO changes to CLI/REST

This validates **Requirement 1.4**: "Adding adapters without changing unrelated ones"
