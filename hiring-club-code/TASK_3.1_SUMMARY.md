# Task 3.1 Implementation Summary

## Task Description
Implement record normalization, provenance, and redistribution filtering

## Implementation Overview

Task 3.1 implemented the core record normalizer that transforms raw job data from adapters into policy-compliant `JobRecord` objects with complete provenance and redistribution filtering.

### Files Created

1. **`job_aggregator/application/record_normalizer.py`** - Core normalization logic
   - `RawJobData`: Input dataclass for raw adapter output
   - `RecordNormalizer`: Main normalizer class
   - `DeduplicationIdentifier`: Stable identity computation for duplicate detection
   - `filter_fields_for_redistribution()`: Post-processing utility

2. **`tests/application/test_record_normalizer.py`** - Comprehensive test suite
   - 20 tests covering all normalization scenarios
   - Tests for provenance metadata generation
   - Tests for redistribution policy filtering
   - Tests verifying NO AI filtering or candidate matching

## Key Design Decisions

### 1. Explicit Nullable Fields
All common normalized fields are explicitly present in `JobRecord` and use `None` when unavailable from the source. This follows the design requirement that every common field must be represented.

```python
# Example: All fields explicit, missing ones are None
JobRecord(
    source_record_id=None,  # Explicit null
    title="Engineer",
    organization=None,  # Explicit null
    ...
)
```

### 2. No AI Filtering or Ranking
The normalizer **never** applies:
- AI filtering or classification
- Candidate profile matching
- Experience requirements
- Seniority filtering
- Role categorization
- Record ranking or scoring

This is validated by specific tests that ensure all records are accepted regardless of content.

### 3. Provenance Preservation
Every `JobRecord` includes complete `Provenance` metadata:
- Source identifier
- Source record URL (when available)
- Collection method (e.g., "public_api", "rss")
- Policy version used
- Attribution requirements and metadata
- Redistribution status and obligations

### 4. Cross-Source Record Separation
Records from different sources are **never** collapsed. Each maintains its own:
- Source attribution
- Provenance metadata
- Policy snapshot
- Collection timestamp

This ensures downstream consumers can always trace record origins.

### 5. Policy-Based Field Filtering
The normalizer respects `RedistributionPolicy` rules:

- **`NOT_PERMITTED`**: Suppress all data fields (keep only provenance)
- **`ALLOWED_WITH_ATTRIBUTION`**: Include only `allowed_fields`
- **`ALLOWED` with `allowed_fields=None`**: Include all fields (unrestricted)

Source-specific data is filtered the same way - only permitted fields are retained.

### 6. Deduplication Identity Strategy
Within a source, duplicate detection uses:
1. **Preferred**: `(source_id, source_record_id)` when available
2. **Fallback 1**: `canonical_url` when source ID unavailable
3. **Fallback 2**: Deterministic hash of `title|organization|location`

The strategy is **documented** and **deterministic** within a run.

## Requirements Validated

This implementation validates the following requirements:

- **6.2**: Jobs grouped under `sources.<source>.jobs[]`
- **6.3**: Source identifier used as key
- **6.4**: Common fields preserved when available, explicit null when not
- **6.5**: Source-specific data preserved in separate container
- **6.6**: Missing fields represented as null (not omitted)
- **7.1**: No AI filtering applied
- **7.2**: No experience requirements enforced
- **7.3**: Explicit experience preserved when provided
- **7.5**: Cross-source records keep separate provenance

## Test Coverage

The implementation includes 20 tests covering:

### Normalization Tests
- All fields present scenario
- All fields missing scenario  
- Partial field coverage
- Experience preservation (dict and string formats)

### Provenance Tests
- Attribution metadata generation
- Redistribution metadata generation
- Policy version tracking
- Source URL preservation

### Redistribution Filtering Tests
- Field suppression when not permitted
- Selective field inclusion per policy
- Unrestricted preservation
- Source data filtering

### Identity Tests
- Preferred identity with source_record_id
- Fallback to canonical_url
- Fallback to composite hash
- Cross-source identity separation

### Anti-Pattern Tests
- Verify NO AI filtering applied
- Verify NO experience requirements
- Verify ALL records accepted

## Integration Points

The normalizer integrates with:

1. **Adapter Contract** (Task 1.2): Accepts raw data from adapters
2. **Policy Enforcement** (Task 2.1): Uses `PolicyDecision` with redistribution rules
3. **Domain Models** (Task 1.1): Uses `JobRecord`, `Provenance`, `RedistributionPolicy`
4. **Deduplication** (Task 3.2): Provides `DeduplicationIdentifier` for duplicate detection
5. **Findings Assembly** (Task 3.4): `filter_fields_for_redistribution()` utility for output filtering

## Usage Example

```python
from job_aggregator.application.record_normalizer import (
    RecordNormalizer,
    RawJobData,
)

# Create normalizer
normalizer = RecordNormalizer(clock=clock_port)

# Normalize raw adapter output
raw_data = RawJobData(
    source_record_id="job-123",
    title="Software Engineer",
    organization="Example Corp",
    location="San Francisco",
    canonical_url="https://example.com/jobs/123",
    source_data={"source_category": "engineering"},
)

# Apply policy and generate provenance
job_record = normalizer.normalize(
    raw_data=raw_data,
    source_id="example_source",
    policy_decision=policy_decision,  # From PolicyEnforcementService
    collected_via="public_api",
)

# Result: JobRecord with:
# - All common fields (explicit nulls for missing)
# - Complete provenance metadata
# - Policy-filtered source_data
# - Attribution and redistribution metadata
```

## Next Steps

This implementation completes Task 3.1. The next tasks are:

- **Task 3.2**: Within-source identity and deduplication state
- **Task 3.3**: Transactional run state and checkpoint persistence
- **Task 3.4**: Atomic findings allocation and writing

The normalizer is ready to be integrated into the adapter processing pipeline once the orchestration components are implemented.

## Test Results

```
tests/application/test_record_normalizer.py::TestRecordNormalizer ... 10/10 PASSED
tests/application/test_record_normalizer.py::TestDeduplicationIdentifier ... 4/4 PASSED
tests/application/test_record_normalizer.py::TestFilterFieldsForRedistribution ... 4/4 PASSED
tests/application/test_record_normalizer.py::TestNoAIFilteringOrRanking ... 2/2 PASSED

Total: 20/20 tests passed
All existing tests (190 total) continue to pass
```

## Notes

- The normalizer uses a clock port for deterministic timestamps in testing
- Python's built-in `hash()` is used for composite identity (deterministic within a process)
- For cross-process stability, a stable hash function (e.g., SHA256) could be substituted
- The implementation maintains strict separation from FastAPI, AI libraries, and transport frameworks
- All domain/application boundaries are respected per the architecture
