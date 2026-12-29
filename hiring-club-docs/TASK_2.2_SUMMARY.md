# Task 2.2: Mode-Aware Run Planning - Implementation Summary

## Overview

Implemented the run planning service that resolves `StartCollectionCommand` into a `CollectionRun` with `SourceProgress` entries. The planner handles different collection modes (Daily, Monthly, Company ATS, On-Demand) and preserves policy snapshots for audit trail.

## Implementation

### Core Components

#### `RunPlanningService` (`job_aggregator/application/run_planner.py`)

The main service that implements mode-aware planning:

**Key Features:**
- **Mode-aware source selection**: Different behavior for each collection mode
- **Policy evaluation**: Uses `PolicyEnforcementService` to check each source
- **Preserves rejections**: Keeps rejected sources in the plan with policy decisions
- **Immutable snapshots**: Stores policy snapshots for audit trail
- **Unique run IDs**: Generates unique identifiers for each run

**Mode-specific behavior:**
- **Daily/Monthly**: Auto-selects all enabled mode-compatible sources when no explicit sources provided
- **On-Demand**: Requires explicit sources, never auto-expands
- **Company ATS**: Auto-selects all enabled Company ATS sources

#### Data Models

**`SourceWorkItem`**: Immutable work item containing:
- Source ID
- Policy snapshot (decision, version, evidence)
- Company entries (for Company ATS mode)

**`PlanResult`**: Result containing:
- `CollectionRun` record
- Dictionary of `SourceWorkItem` objects

### Mode Selection Logic

```python
# Daily/Monthly with no explicit sources → auto-select all enabled
command = StartCollectionCommand(mode=DAILY, source_ids=())
# Result: All enabled daily sources

# Daily/Monthly with explicit sources → use those
command = StartCollectionCommand(mode=DAILY, source_ids=("source1",))
# Result: Only source1

# On-Demand with no sources → empty
command = StartCollectionCommand(mode=ON_DEMAND, source_ids=())
# Result: No sources (should be validated earlier)

# On-Demand with explicit sources → use those
command = StartCollectionCommand(mode=ON_DEMAND, source_ids=("source1",))
# Result: Only source1

# Company ATS → auto-select all Company ATS sources
command = StartCollectionCommand(mode=COMPANY_ATS, source_ids=())
# Result: All enabled Company ATS sources
```

### Policy Snapshot Storage

Each `SourceWorkItem` contains an immutable `PolicySnapshot`:
- Source ID
- Policy version (for audit trail)
- Policy decision (permit/skip/exclude/block)
- Policy object (when permitted)

This allows:
- Audit trail of what policy was used
- Verification of decisions
- Understanding why a source was rejected

### Preserved Rejections

Unlike many systems that silently drop rejected items, this planner preserves them:

```python
# Source "disabled_source" is disabled in config
# It still appears in work_items with POLICY_REJECTED status
result = planner.plan_run(command)
assert "disabled_source" in result.work_items
assert result.work_items["disabled_source"].policy_snapshot.decision.outcome == SKIP
```

This ensures findings can show *why* a source wasn't collected.

## Testing

Created comprehensive unit tests in `tests/application/test_run_planner.py`:

✅ **10 tests covering:**
- Daily mode auto-selection
- Daily mode explicit selection
- Monthly mode auto-selection
- On-demand explicit-only requirement
- Company ATS auto-selection
- Preservation of rejected sources
- Immutable policy snapshots
- Unique run ID generation
- Exclusion of disabled sources from auto-selection
- Command metadata inclusion

Also created shared test fakes in `tests/fakes.py`:
- `FakeSourceRegistry`
- `FakePolicyRegistry`
- `FakeClock`
- `FakeIdGenerator`
- Helper functions for creating test sources and policies

## Integration with Task 2.1

The run planner builds on the `PolicyEnforcementService` from Task 2.1:

```python
# 1. Planner resolves source selection based on mode
selected_sources = self._resolve_source_selection(command)

# 2. Policy enforcement evaluates all selected sources
policy_snapshots = self._policy_enforcement.evaluate_sources(
    source_ids=list(selected_sources),
    mode=command.mode,
)

# 3. Create work items with policy snapshots
for source_id in selected_sources:
    snapshot = policy_snapshots[source_id]
    work_item = SourceWorkItem(
        source_id=source_id,
        policy_snapshot=snapshot,
    )
```

## Requirements Validation

This implementation satisfies the requirements specified in the task:

✅ **Requirement 3.2**: Policy evaluation before adapter invocation (via PolicyEnforcementService)
✅ **Requirement 5.1**: Daily mode dispatches enabled daily sources
✅ **Requirement 5.2**: Monthly mode dispatches enabled monthly sources
✅ **Requirement 5.3**: On-demand requires explicit sources
✅ **Requirement 5.4**: Company ATS processes eligible company entries
✅ **Requirement 9.1**: Enabled adapter set determined from config and policy

## Key Design Decisions

1. **Fail-safe on-demand**: Returns empty list if no sources specified rather than auto-expanding
2. **Preserves all selections**: Even rejected sources remain visible in the plan
3. **Immutable snapshots**: Policy state captured at planning time for auditability
4. **Separation of concerns**: Planning doesn't execute, just prepares work items
5. **Port-based design**: Depends on ports (Clock, IdGenerator) not concrete implementations

## Next Steps

The run planner is ready for:
- Task 2.3: Policy-aware transport implementation
- Task 5.2: Company ATS resolution (will populate `company_entries` in work items)
- Task 7.2: Orchestration (will execute the work items)

## Files Modified/Created

**Created:**
- `job_aggregator/application/run_planner.py` - Main implementation
- `tests/application/test_run_planner.py` - Unit tests
- `tests/fakes.py` - Shared test doubles
- `TASK_2.2_SUMMARY.md` - This document

**Modified:**
- `job_aggregator/application/__init__.py` - Added exports

## Test Results

```
tests/application/test_run_planner.py::TestRunPlanning::test_daily_mode_auto_selects_all_enabled_sources PASSED
tests/application/test_run_planner.py::TestRunPlanning::test_daily_mode_uses_explicit_sources_when_provided PASSED
tests/application/test_run_planner.py::TestRunPlanning::test_monthly_mode_auto_selects_all_enabled_sources PASSED
tests/application/test_run_planner.py::TestRunPlanning::test_on_demand_requires_explicit_sources PASSED
tests/application/test_run_planner.py::TestRunPlanning::test_company_ats_mode_auto_selects_all_enabled_sources PASSED
tests/application/test_run_planner.py::TestRunPlanning::test_preserves_rejected_sources_in_plan PASSED
tests/application/test_run_planner.py::TestRunPlanning::test_stores_immutable_policy_snapshots PASSED
tests/application/test_run_planner.py::TestRunPlanning::test_generates_unique_run_id PASSED
tests/application/test_run_planner.py::TestRunPlanning::test_excludes_disabled_sources_from_auto_selection PASSED
tests/application/test_run_planner.py::TestRunPlanning::test_run_includes_command_metadata PASSED

======================== 10 passed in 0.20s =========================
```

All tests pass successfully! ✅
