# Task 2.1 Implementation Summary: Policy Enforcement Service

## Overview

Implemented the **fail-closed policy enforcement layer** that sits between run planning and adapter invocation. This service evaluates sources against current policy and returns machine-readable permit, skip, exclude, and block decisions with policy versions and applicable limits.

## Key Principle: Fail-Closed

If any check fails (missing policy, stale evidence, disabled source, etc.), the source is **not permitted**. The system never assumes permission by default.

## Implementation

### Core Components

1. **PolicySnapshot** (`policy_enforcement.py`)
   - Immutable snapshot capturing policy state at evaluation time
   - Includes source_id, policy_version, decision, and optional policy details
   - Provides audit trail for why a source was permitted/rejected

2. **PolicyEnforcement Protocol** (`policy_enforcement.py`)
   - Port defining the policy enforcement contract
   - Methods:
     - `evaluate_source()` - Evaluate single source for a mode
     - `evaluate_sources()` - Evaluate multiple sources
     - `get_permitted_sources()` - Get all permitted sources for a mode

3. **PolicyEnforcementService** (`policy_enforcement.py`)
   - Implementation of the fail-closed enforcement logic
   - Evaluates sources through multi-step process:
     1. Load source configuration (fail if missing)
     2. Check source is enabled (skip if disabled)
     3. Check mode compatibility (skip if incompatible)
     4. Load current policy (fail if missing)
     5. Evaluate policy through registry (permit only if all checks pass)
   - Never caches policy - always reloads for each evaluation

### Fail-Closed Evaluation Flow

```
Request source → Load config → Enabled? → Mode compatible? → Load policy → Evaluate policy → Decision
                      ↓            ↓             ↓                ↓              ↓
                    SKIP         SKIP          SKIP            SKIP      PERMIT/SKIP/EXCLUDE/BLOCK
```

### Decision Outcomes

- **PERMIT**: All checks passed - source ready for collection
- **SKIP**: Policy check failed (disabled, denied automation/redistribution, invalid evidence)
- **EXCLUDE**: Source is in permanent exclusion list (LinkedIn, Naukri)
- **BLOCK**: Runtime blocking condition (login, CAPTCHA, bot challenge) - not used at planning time

### Key Features

1. **Immutable Snapshots**: Each evaluation creates an immutable snapshot capturing the exact policy state used for the decision
2. **Policy Reevaluation**: Policy is reloaded on every evaluation - never cached between runs
3. **Intersection Logic**: `get_permitted_sources()` returns only sources that are:
   - Enabled in configuration
   - Mode-compatible
   - Have valid policy
   - Permit automation
   - Permit redistribution
   - Have valid evidence

4. **Machine-Readable Decisions**: Every decision includes:
   - Outcome (permit/skip/exclude/block)
   - Reason code (e.g., `policy_disabled`, `automation_denied`)
   - Policy version
   - Evidence reference
   - Operating limits (if permitted)
   - Redistribution policy (if permitted)

## Tests

Created comprehensive test suite with **15 tests** covering:

- ✅ Valid source is permitted with limits and redistribution
- ✅ Missing source is skipped
- ✅ Disabled source is skipped
- ✅ Mode-incompatible source is skipped
- ✅ Missing policy is skipped
- ✅ Disabled policy is skipped
- ✅ Automation denied is skipped
- ✅ Redistribution denied is skipped
- ✅ LinkedIn is always excluded
- ✅ Naukri is always excluded
- ✅ Batch evaluation returns all snapshots
- ✅ Get permitted sources filters correctly
- ✅ Mode filtering works correctly
- ✅ Policy snapshots are immutable
- ✅ Invalid evidence causes skip decision

All tests pass: **15/15** ✓

## Integration Points

### Used By (Future)
- Run Planner (Task 2.2) - to determine which sources to execute
- Orchestrator - to verify policy before adapter invocation
- Status views - to show policy decisions in findings

### Depends On
- `SourceRegistry` - for loading source configuration
- `PolicyRegistry` - for loading and evaluating policies
- Domain validation functions - for excluded sources, mode compatibility, policy checks

## Files Created/Modified

### Created
- `job_aggregator/application/policy_enforcement.py` - Core service implementation
- `tests/application/test_policy_enforcement.py` - Comprehensive test suite
- `tests/application/__init__.py` - Test module marker

### Modified
- `job_aggregator/application/__init__.py` - Export PolicyEnforcement, PolicyEnforcementService, PolicySnapshot

## Requirements Satisfied

This implementation satisfies the following requirements from the specification:

- **Requirement 2.6**: First-milestone flow coverage with policy gating
- **Requirement 3.2**: Policy evaluation before adapter invocation
- **Requirement 3.3**: Skip non-permitted sources with machine-readable reason
- **Requirement 3.6**: LinkedIn and Naukri classified as excluded
- **Requirement 3.7**: Rejected sources recorded in findings (preparation for)
- **Requirement 9.1**: Enabled adapter set determined from policy
- **Requirement 9.2**: Policy updates affect only updated source
- **Requirement 9.3**: Revoked permission prevents collection
- **Requirement 9.5**: Adapters require policy entry and evidence

## Design Principles Applied

1. **Ports and Adapters**: PolicyEnforcement is a protocol; PolicyEnforcementService is the implementation
2. **Fail-Closed Security**: Missing or invalid data results in denial, never implicit permission
3. **Immutability**: Snapshots are frozen dataclasses capturing state at evaluation time
4. **Separation of Concerns**: Service orchestrates but delegates actual policy logic to registry
5. **Testability**: Clean dependency injection allows easy testing with fake registries

## Usage Example

```python
from job_aggregator.application import PolicyEnforcementService
from job_aggregator.adapters import YamlSourceRegistry, YamlPolicyRegistry
from job_aggregator.domain import CollectionMode

# Initialize registries
source_registry = YamlSourceRegistry("sources.yaml")
policy_registry = YamlPolicyRegistry("policies.yaml")

# Create enforcement service
enforcement = PolicyEnforcementService(source_registry, policy_registry)

# Evaluate a single source
snapshot = enforcement.evaluate_source("example_source", CollectionMode.DAILY)

if snapshot.decision.outcome == PolicyOutcome.PERMIT:
    # Source is ready for collection
    limits = snapshot.decision.limits
    redistribution = snapshot.decision.redistribution
    # ... proceed with collection
else:
    # Source rejected - log reason
    print(f"Skipped: {snapshot.decision.reason_code}")

# Get all permitted sources for a mode
permitted = enforcement.get_permitted_sources(CollectionMode.DAILY)
# Returns: ["source1", "source2", ...]
```

## Next Steps

Task 2.2 will build on this by implementing the **mode-aware run planning** that:
- Uses PolicyEnforcementService to evaluate sources
- Resolves daily/monthly selections from enabled mode-compatible sources
- Requires explicit on-demand sources
- Prepares company ATS work
- Preserves rejected sources as planned results (not dropped)
- Stores immutable policy snapshots in source work items

The policy enforcement service is now ready to be integrated into the run planner.
