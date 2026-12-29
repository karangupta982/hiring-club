# Run Planner Architecture

## Overview

The run planner sits between command intake and execution orchestration. It resolves a `StartCollectionCommand` into an executable plan with policy-vetted source work items.

## Component Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                     Trigger Layer (CLI/REST)                     │
│                                                                   │
│  Creates StartCollectionCommand from user/scheduler input        │
└─────────────────────────┬───────────────────────────────────────┘
                          │
                          │ StartCollectionCommand
                          │
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                     RunPlanningService                           │
│                                                                   │
│  1. Resolve source selection based on mode                       │
│  2. Evaluate each source against policy                          │
│  3. Create CollectionRun record                                  │
│  4. Build SourceWorkItem for each source                         │
│  5. Preserve policy snapshots                                    │
└──────┬────────────────────────────────────────┬─────────────────┘
       │                                        │
       │ Uses                                   │ Returns
       │                                        │
       ▼                                        ▼
┌────────────────────────────┐    ┌──────────────────────────────┐
│  PolicyEnforcementService  │    │        PlanResult            │
│                            │    │                              │
│  - evaluate_source()       │    │  - CollectionRun             │
│  - evaluate_sources()      │    │  - dict[str, SourceWorkItem] │
│  - get_permitted_sources() │    └──────────────────────────────┘
└────────┬───────────────────┘
         │
         │ Uses
         │
         ▼
┌─────────────────────────────────────┐
│     Source & Policy Registries      │
│                                     │
│  - Load source configurations       │
│  - Load access policies             │
│  - Evaluate policy rules            │
└─────────────────────────────────────┘
```

## Data Flow

### Mode-Aware Selection

```
Input: StartCollectionCommand
  - mode: CollectionMode (DAILY/MONTHLY/COMPANY_ATS/ON_DEMAND)
  - source_ids: tuple[str, ...]
  - requested_by: str | None

                    │
                    ▼
         ┌──────────────────────┐
         │  Resolve Selection   │
         └──────────────────────┘
                    │
         ┌──────────┴───────────┐
         │                      │
    Daily/Monthly          On-Demand
         │                      │
    ┌────┴─────┐          ┌─────┴─────┐
    │ Explicit │          │  Require  │
    │    or    │          │ Explicit  │
    │Auto-select│         │   Only    │
    └──────────┘          └───────────┘
                    │
                    ▼
         Selected Source IDs: list[str]
```

### Policy Evaluation

```
Selected Sources
        │
        ▼
  ┌─────────────────────────────────┐
  │  For each source:               │
  │                                 │
  │  1. Load source config          │
  │  2. Check if enabled            │
  │  3. Check mode compatibility    │
  │  4. Load policy                 │
  │  5. Evaluate policy rules       │
  │  6. Create PolicySnapshot       │
  └─────────────────────────────────┘
        │
        ▼
  Policy Snapshots: dict[str, PolicySnapshot]
```

### Work Item Creation

```
Policy Snapshots
        │
        ▼
  ┌─────────────────────────────────┐
  │  For each source:               │
  │                                 │
  │  1. Determine initial status    │
  │     - QUEUED if permitted       │
  │     - POLICY_REJECTED if not    │
  │                                 │
  │  2. Create SourceWorkItem       │
  │     - source_id                 │
  │     - policy_snapshot           │
  │     - company_entries (if ATS)  │
  │                                 │
  │  3. Create SourceProgress       │
  │     - run_id                    │
  │     - initial status            │
  │     - policy snapshot dict      │
  └─────────────────────────────────┘
        │
        ▼
  Work Items: dict[str, SourceWorkItem]
```

### Final Assembly

```
Work Items + Run Metadata
        │
        ▼
  ┌─────────────────────────────────┐
  │  Create CollectionRun           │
  │                                 │
  │  - run_id (from IdGenerator)    │
  │  - mode                         │
  │  - status: QUEUED               │
  │  - created_at (from Clock)      │
  │  - source_ids                   │
  │  - requested_by                 │
  └─────────────────────────────────┘
        │
        ▼
    PlanResult
```

## Mode-Specific Behavior

### Daily Mode

```python
# No explicit sources → auto-select all enabled daily sources
if not command.source_ids:
    sources = get_all_enabled_sources_for_mode(DAILY)
else:
    sources = command.source_ids

# Example: 3 enabled daily sources
# Result: ["daily_api_1", "daily_api_2", "daily_feed_3"]
```

### Monthly Mode

```python
# No explicit sources → auto-select all enabled monthly sources
if not command.source_ids:
    sources = get_all_enabled_sources_for_mode(MONTHLY)
else:
    sources = command.source_ids

# Example: 2 enabled monthly sources
# Result: ["monthly_dataset_1", "monthly_dataset_2"]
```

### On-Demand Mode

```python
# Requires explicit sources - never auto-expand
if not command.source_ids:
    sources = []  # Empty - should be validated earlier
else:
    sources = command.source_ids

# Example: Explicit request
# Result: ["opportunity_network_1"]
```

### Company ATS Mode

```python
# No explicit sources → auto-select all enabled Company ATS sources
if not command.source_ids:
    sources = get_all_enabled_sources_for_mode(COMPANY_ATS)
else:
    sources = command.source_ids  # Allow narrowing

# Example: 2 enabled ATS sources
# Result: ["greenhouse_ats", "lever_ats"]

# Note: Company entries populated later in Task 5.2
```

## Preservation of Rejections

Unlike many systems that silently drop rejected items, the planner preserves them:

```
Requested Sources: ["source_a", "source_b", "source_c"]

Policy Evaluation:
  - source_a: PERMIT (enabled, valid policy)
  - source_b: SKIP (disabled in config)
  - source_c: EXCLUDE (LinkedIn - excluded source)

Work Items Created:
  {
    "source_a": SourceWorkItem(
      source_id="source_a",
      policy_snapshot=PolicySnapshot(
        decision=PERMIT,
        policy_version="v1.2",
        policy=<full policy>
      )
    ),
    "source_b": SourceWorkItem(
      source_id="source_b",
      policy_snapshot=PolicySnapshot(
        decision=SKIP,
        reason_code="source_disabled",
        policy=None
      )
    ),
    "source_c": SourceWorkItem(
      source_id="source_c",
      policy_snapshot=PolicySnapshot(
        decision=EXCLUDE,
        reason_code="excluded_source",
        policy=None
      )
    )
  }
```

This allows findings to show:
- What was requested
- What was permitted
- Why some were rejected

## Policy Snapshot Immutability

Each work item contains an **immutable** policy snapshot:

```python
@dataclass(frozen=True)
class PolicySnapshot:
    source_id: str
    policy_version: str
    decision: PolicyDecision
    policy: AccessPolicy | None
```

Benefits:
- **Audit trail**: Can verify what policy was used
- **Reproducibility**: Decisions can be explained later
- **Time-travel**: Understand historical decisions
- **Safety**: Policy changes don't affect in-flight runs

Example:
```python
# At planning time (10:00 AM)
snapshot = PolicySnapshot(
    source_id="source_a",
    policy_version="2024-01-15-v1",
    decision=PERMIT,
    policy=<policy at 10:00 AM>
)

# Policy changes at 10:30 AM
# Source disabled in registry

# Snapshot at 10:00 AM unchanged
# Can still see it was permitted with v1 policy
```

## Integration Points

### Upstream (Triggers)

```
CLI Transport ──┐
                ├──> StartCollectionCommand ──> RunPlanningService
REST Transport ─┘
```

### Downstream (Orchestration)

```
RunPlanningService ──> PlanResult ──> Orchestrator
                                        │
                                        ├──> Execute permitted sources
                                        └──> Record rejections in findings
```

### Dependencies (Ports)

```
RunPlanningService requires:
  - SourceRegistry (load sources)
  - PolicyEnforcement (evaluate policies)
  - IdGenerator (unique run IDs)
  - Clock (timestamps)
```

## Key Design Principles

1. **Fail-safe on-demand**: Empty if no sources specified
2. **Preserve visibility**: Rejections remain in plan
3. **Immutable snapshots**: Policy state captured at planning time
4. **Separation of concerns**: Planning doesn't execute
5. **Port-based design**: Testable without infrastructure
6. **Mode-aware logic**: Different rules for different modes
7. **Audit-friendly**: Complete decision trail

## Example Usage

```python
# Set up services
source_registry = YamlSourceRegistry("sources.yaml")
policy_registry = YamlPolicyRegistry("policies.yaml")
policy_enforcement = PolicyEnforcementService(
    source_registry, policy_registry
)
planner = RunPlanningService(
    source_registry=source_registry,
    policy_enforcement=policy_enforcement,
    id_generator=UuidGenerator(),
    clock=SystemClock(),
)

# Plan a daily run
command = StartCollectionCommand(
    mode=CollectionMode.DAILY,
    source_ids=tuple(),  # Auto-select
    requested_by="scheduler",
)
result = planner.plan_run(command)

# Access plan
print(f"Run ID: {result.run.run_id}")
print(f"Status: {result.run.status}")
print(f"Sources: {len(result.work_items)}")

for source_id, work_item in result.work_items.items():
    outcome = work_item.policy_snapshot.decision.outcome
    print(f"  {source_id}: {outcome}")
```

## Next Steps

The planner output flows to:
- **Orchestrator** (Task 7.2): Executes permitted work items
- **State Store** (Task 3.3): Persists CollectionRun and SourceProgress
- **Findings Assembler** (Task 3.4): Includes policy decisions in output
