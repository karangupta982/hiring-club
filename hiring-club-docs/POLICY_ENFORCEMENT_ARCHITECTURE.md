# Policy Enforcement Architecture

## Component Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                        APPLICATION LAYER                             │
│                                                                       │
│  ┌────────────────────────────────────────────────────────────┐    │
│  │         PolicyEnforcementService (Task 2.1)                 │    │
│  │                                                              │    │
│  │  • evaluate_source(source_id, mode) → PolicySnapshot       │    │
│  │  • evaluate_sources(source_ids, mode) → dict[snapshots]    │    │
│  │  • get_permitted_sources(mode) → list[source_ids]          │    │
│  │                                                              │    │
│  │  Implements: Fail-closed policy enforcement                 │    │
│  │  Returns: Immutable policy snapshots                        │    │
│  └───────────────┬────────────────────────────┬────────────────┘    │
│                  │                             │                      │
└──────────────────┼─────────────────────────────┼──────────────────────┘
                   │                             │
                   ↓                             ↓
         ┌─────────────────┐         ┌─────────────────────┐
         │  SourceRegistry │         │  PolicyRegistry     │
         │                 │         │                     │
         │  Port (Task 1.2)│         │  Port (Task 1.2)    │
         └────────┬────────┘         └─────────┬───────────┘
                  │                             │
                  ↓                             ↓
         ┌─────────────────┐         ┌─────────────────────┐
         │YamlSourceRegistry│         │YamlPolicyRegistry   │
         │                 │         │                     │
         │Adapter (Task 1.3)│         │Adapter (Task 1.3)   │
         │                 │         │• evaluate()         │
         └─────────────────┘         └─────────────────────┘
                  │                             │
                  ↓                             ↓
         ┌─────────────────┐         ┌─────────────────────┐
         │  sources.yaml   │         │  policies.yaml      │
         └─────────────────┘         └─────────────────────┘
```

## Flow Diagram: Source Evaluation

```
Start Evaluation
      │
      ↓
┌─────────────────────┐
│ Load Source Config  │
│ from Registry       │
└──────────┬──────────┘
           │
           ↓
     ┌─────────┐      NO
     │ Exists? ├─────────→ SKIP (source_disabled)
     └────┬────┘
          │ YES
          ↓
     ┌─────────┐      NO
     │Enabled? ├─────────→ SKIP (source_disabled)
     └────┬────┘
          │ YES
          ↓
     ┌─────────┐      NO
     │  Mode   ├─────────→ SKIP (policy_not_permitted)
     │Compatible?
     └────┬────┘
          │ YES
          ↓
┌─────────────────────┐
│   Load Policy       │
│   from Registry     │
└──────────┬──────────┘
           │
           ↓
     ┌─────────┐      NO
     │ Exists? ├─────────→ SKIP (missing_evidence)
     └────┬────┘
          │ YES
          ↓
┌─────────────────────┐
│ Evaluate Policy     │
│ (via Registry)      │
└──────────┬──────────┘
           │
           ↓
     ┌─────────┐
     │Excluded?│───YES──→ EXCLUDE (excluded_source)
     └────┬────┘
          │ NO
          ↓
     ┌─────────┐
     │Permitted?│──NO──→ SKIP (policy_disabled/
     └────┬────┘          automation_denied/
          │ YES           redistribution_denied/
          │               evidence_invalid)
          ↓
┌─────────────────────┐
│  Create Snapshot    │
│  with PERMIT        │
│  + limits           │
│  + redistribution   │
└──────────┬──────────┘
           │
           ↓
     Return Snapshot
```

## Decision Outcomes

```
┌──────────────────────────────────────────────────────────────┐
│                     PolicySnapshot                            │
├──────────────────────────────────────────────────────────────┤
│  source_id: str                                               │
│  policy_version: str                                          │
│  decision: PolicyDecision                                     │
│  policy: AccessPolicy | None                                  │
└──────────────────────────────────────────────────────────────┘
                              │
                              ↓
        ┌─────────────────────────────────────┐
        │       PolicyDecision                 │
        ├─────────────────────────────────────┤
        │  outcome: PolicyOutcome              │
        │  reason_code: str                    │
        │  policy_version: str                 │
        │  evidence_reference: str | None      │
        │  limits: OperatingLimits | None      │
        │  redistribution: Redistribution...   │
        └─────────────────────────────────────┘
                              │
                              ↓
                    ┌─────────────────┐
                    │  PolicyOutcome   │
                    ├─────────────────┤
                    │  PERMIT         │───→ All checks passed
                    │  SKIP           │───→ Policy check failed
                    │  EXCLUDE        │───→ Permanent exclusion
                    │  BLOCK          │───→ Runtime block (future)
                    └─────────────────┘
```

## Reason Codes

### Skip Reasons
- `source_disabled` - Source not configured or disabled
- `policy_not_permitted` - Policy classification not PERMITTED
- `policy_disabled` - Policy explicitly disabled
- `missing_evidence` - No policy entry found
- `evidence_invalid` - Evidence validation failed
- `automation_denied` - Automation not allowed
- `redistribution_denied` - Redistribution not permitted

### Exclude Reasons
- `excluded_source` - Source in permanent exclusion list (LinkedIn, Naukri)

### Permit Reasons
- `permitted` - All checks passed

## Integration Points

### Current (Task 2.1)
```
PolicyEnforcementService
    ↓ depends on
SourceRegistry + PolicyRegistry
    ↓ implemented by
YamlSourceRegistry + YamlPolicyRegistry
    ↓ loads from
sources.yaml + policies.yaml
```

### Future (Task 2.2 - Run Planner)
```
RunPlanner
    ↓ uses
PolicyEnforcementService.evaluate_sources()
    ↓ returns
dict[source_id → PolicySnapshot]
    ↓ filters to
Only PERMIT outcomes with limits
    ↓ creates
SourceWorkItem with policy snapshot
```

### Future (Task 7.2 - Orchestrator)
```
Orchestrator
    ↓ receives
SourceWorkItem with policy snapshot
    ↓ verifies
Policy still permits (reevaluation)
    ↓ if permitted
Invokes adapter with limits
    ↓ if rejected
Records blocked status
```

## Fail-Closed Principle

```
Default State: DENY
     ↓
All Checks Pass? → YES → PERMIT
     │
     NO
     ↓
  SKIP/EXCLUDE
```

**Philosophy:**
- Missing data → Denial
- Invalid data → Denial
- Ambiguous data → Denial
- Explicit permission required → Permit

**Benefits:**
- Safe by default
- Misconfiguration caught early
- No implicit assumptions
- Clear audit trail

## Example Usage

```python
# Initialize service
enforcement = PolicyEnforcementService(
    source_registry=YamlSourceRegistry("sources.yaml"),
    policy_registry=YamlPolicyRegistry("policies.yaml")
)

# Single source evaluation
snapshot = enforcement.evaluate_source("my_source", CollectionMode.DAILY)

if snapshot.decision.outcome == PolicyOutcome.PERMIT:
    # Proceed with collection
    limits = snapshot.decision.limits
    redis = snapshot.decision.redistribution
else:
    # Log rejection
    logger.warning(
        f"Source {snapshot.source_id} rejected: "
        f"{snapshot.decision.reason_code}"
    )

# Get all permitted sources for a mode
permitted = enforcement.get_permitted_sources(CollectionMode.DAILY)
# Returns: ["source1", "source2", ...]

# Batch evaluation
snapshots = enforcement.evaluate_sources(
    ["source1", "source2", "source3"],
    CollectionMode.MONTHLY
)
# Returns: {"source1": snapshot1, "source2": snapshot2, ...}
```

## Testing Strategy

### Unit Tests (15 tests)
- ✅ Valid source permissions
- ✅ Missing/disabled sources
- ✅ Mode compatibility
- ✅ Policy presence/absence
- ✅ Automation permission
- ✅ Redistribution permission
- ✅ Evidence validation
- ✅ Excluded sources (LinkedIn, Naukri)
- ✅ Batch operations
- ✅ Mode filtering
- ✅ Snapshot immutability

### Test Doubles
- `FakeSourceRegistry` - In-memory source config
- `FakePolicyRegistry` - In-memory policy config
- Simplified `evaluate()` for predictable testing

### Integration Tests (Future)
- End-to-end with real YAML files
- Policy update scenarios
- Concurrent evaluation safety
- Performance under load

## Architecture Principles

### 1. Ports and Adapters (Hexagonal)
- Core logic independent of infrastructure
- Clean interfaces (Protocol)
- Swappable implementations

### 2. Dependency Inversion
- Service depends on abstractions (Protocols)
- Not on concrete implementations

### 3. Single Responsibility
- Service orchestrates evaluation
- Registry implements policy logic
- Domain provides validation rules

### 4. Open/Closed
- Open for extension (new reason codes)
- Closed for modification (evaluation flow)

### 5. Interface Segregation
- Small, focused protocols
- Clients use only what they need

## Security Considerations

### Fail-Closed Design
- Secure by default
- Explicit permission required
- No implicit trust

### Immutability
- Snapshots cannot be modified
- Policy state captured at evaluation
- Audit trail preserved

### Evidence Requirements
- Verification date required
- Verifier identity required
- Evidence URL or notes required
- Stale evidence rejected

### Separation of Concerns
- Policy logic isolated
- Transport decisions separate
- Runtime blocks separate from planning

## Performance Characteristics

### Time Complexity
- `evaluate_source()`: O(1) - constant lookups
- `evaluate_sources()`: O(n) - linear in source count
- `get_permitted_sources()`: O(n) - iterate all sources

### Space Complexity
- O(n) for snapshots (one per source)
- O(1) for single evaluation

### Optimization Opportunities (Future)
- Parallel evaluation for large source sets
- Caching for read-heavy workloads (with TTL)
- Lazy loading of policies

### Current Performance
- 15 tests run in 0.21s
- No significant bottlenecks
- Suitable for hundreds of sources

## Summary

The Policy Enforcement Service provides:

✅ **Fail-closed security** - Deny by default  
✅ **Machine-readable decisions** - Structured outcomes  
✅ **Immutable snapshots** - Audit trail  
✅ **Clean architecture** - Ports and adapters  
✅ **Full test coverage** - 15/15 tests passing  
✅ **Clear integration** - Ready for run planner  

This forms the foundation for safe, auditable, policy-compliant adapter enablement throughout the platform.
