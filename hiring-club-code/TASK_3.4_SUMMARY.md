# Task 3.4 Implementation Summary

## Overview

Implemented atomic findings allocation and writing functionality that completes the findings persistence layer for the job aggregation platform.

## Components Implemented

### 1. FilesystemFindingsStore (`job_aggregator/adapters/filesystem_findings_store.py`)

A production-ready filesystem-based implementation of the `FindingsStore` port protocol with the following features:

#### Path Allocation
- **Unique path generation**: Allocates paths like `findings/2026-01-01/run-1/findings.json`
- **Thread-safe allocation**: Uses locks to ensure concurrent requests get unique run numbers
- **Automatic directory creation**: Creates date and run directories as needed
- **Sequential run numbering**: Finds the next available run number for each date

#### Atomic Writes
- **Temp file + rename pattern**: Writes to temporary file first, then atomically renames
- **Prevents partial reads**: Ensures no partial files are ever visible to readers
- **Automatic cleanup**: Removes temporary files on write failure
- **Idempotent**: Can safely retry failed writes

#### Validation
- **Schema version checking**: Validates findings schema version matches expected version
- **Structure validation**: Verifies all required top-level and nested fields are present
- **Pre-write validation**: Catches errors before writing to disk
- **Clear error messages**: Provides specific validation failure messages

#### Serialization
- **Complete document conversion**: Converts FindingsDocument to JSON-serializable dict
- **Dataclass handling**: Recursively converts nested dataclasses
- **Enum handling**: Properly serializes enum values
- **Pretty printing**: Outputs indented JSON for human readability
- **UTF-8 encoding**: Ensures proper character encoding

#### Read Operations
- **Document reconstruction**: Converts JSON back to FindingsDocument domain model
- **Missing file handling**: Returns None for non-existent paths
- **JSON validation**: Raises ValueError for invalid JSON content

### 2. Findings Assembler (`job_aggregator/application/findings_assembler.py`)

Application-layer functions for assembling complete FindingsDocuments from run state:

#### Document Assembly
- **`assemble_findings_document()`**: Main assembly function that:
  - Builds RunMetadata from CollectionRun
  - Applies redistribution filtering to all job records
  - Constructs SourceResult entries for every selected source
  - Calculates aggregate source status counts
  - Converts datetime objects to ISO format strings
  - Preserves policy outcomes, errors, metrics, and company results

#### Helper Functions
- **`build_source_result_data()`**: Consolidates source progress and collected data
- **`prepare_retry_state()`**: Prepares state for retry without recollection
- **`_calculate_status_counts()`**: Computes aggregate status counts
- **`_build_reason_dict()`**: Builds reason dictionaries for non-success statuses

#### SourceResultData Class
- Container for all data needed to build a SourceResult
- Separates data collection from document assembly
- Holds jobs before filtering, policy, attribution, metrics, errors

### 3. Redistribution Filtering Integration

The findings assembler integrates with the existing `filter_fields_for_redistribution()` function from Task 3.1 to:
- Apply redistribution policies before output
- Suppress fields not permitted for redistribution
- Preserve provenance information
- Handle both field-level and source-level restrictions

### 4. Comprehensive Test Coverage

#### FindingsStore Tests (`tests/test_findings_store.py`)
- **Path allocation tests**: Unique numbering, sequential allocation, concurrent safety
- **Atomic write tests**: JSON validity, atomic behavior, overwrite handling
- **Validation tests**: Schema version checking, required fields
- **Read operation tests**: Document reconstruction, missing files, invalid JSON
- **Error handling tests**: Temp file cleanup on failure

#### Findings Assembler Tests (`tests/test_findings_assembler.py`)
- **Document assembly tests**: Complete document structure, schema validation
- **Redistribution filtering tests**: Policy application, field suppression
- **Aggregate counting tests**: Status count calculation across sources
- **Error handling tests**: Error record inclusion, reason building
- **Policy preservation tests**: Attribution and policy metadata
- **Helper function tests**: SourceResultData building, retry state preparation

## Key Design Decisions

### Atomic Writes Using Temp + Rename
Used the standard POSIX atomic file replacement pattern:
1. Write to `.findings-*.json.tmp` file in same directory
2. Flush and fsync to ensure data hits disk
3. Atomically rename to target path
4. Clean up temp file on error

This ensures readers never see partial writes.

### Thread-Safe Path Allocation
Used a lock-based approach for allocating unique run numbers:
- Simple to understand and implement
- Prevents race conditions in concurrent scenarios
- Performance adequate for expected allocation frequency

### Validation Before Writing
Validate complete document structure before writing:
- Catches errors early
- Avoids partial writes
- Provides clear validation feedback
- Ensures only valid documents are persisted

### Separation of Concerns
- **FilesystemFindingsStore**: Pure infrastructure - handles I/O and serialization
- **Findings Assembler**: Application logic - builds documents from domain state
- **Record Normalizer**: Domain logic - applies redistribution rules

This maintains clean hexagonal architecture boundaries.

### Retry State Preparation
The `prepare_retry_state()` function captures:
- Run identification and metadata
- Source count and identifiers
- Timestamp of state capture
- Note indicating purpose

This enables retry of findings assembly without re-running source collection if the atomic write fails.

## Requirements Satisfied

### Requirement 6.1: JSON Output Under Unique Paths
✅ Allocates unique `findings/<date>/run-<number>/findings.json` paths
✅ Handles date boundaries and sequential numbering
✅ Thread-safe concurrent allocation

### Requirement 6.2: Jobs Grouped Under sources.<source>.jobs[]
✅ Assembler builds correct SourceResult structures
✅ All jobs grouped by source_id
✅ Preserves source-specific data

### Requirement 6.7: Mixed Source Outcomes Preserved
✅ Includes every selected source in output
✅ Records policy rejections, successes, failures, blocks
✅ Machine-readable reason codes for non-success statuses

### Requirement 6.8: Run Metadata and Aggregate Counts
✅ Complete RunMetadata with mode, timestamps, status
✅ Accurate aggregate source status counts
✅ Requested_by attribution preserved

### Requirement 8.5: State for Retry Without Recollection
✅ `prepare_retry_state()` captures necessary state
✅ Atomic writes ensure no partial persistence
✅ Failed writes can be retried safely

## Integration Points

### With Existing Components
- **Domain models**: Uses FindingsDocument, RunMetadata, SourceResult, JobRecord
- **Record normalizer**: Calls `filter_fields_for_redistribution()`
- **Port protocols**: Implements FindingsStore protocol
- **State store**: Will be called by orchestrator with run state

### For Future Integration
- **Orchestrator**: Will call findings assembler after run completion
- **Application service**: Will inject FindingsStore implementation
- **CLI/REST**: Can expose findings path for download

## Test Results

All tests passing:
- **14/14** FilesystemFindingsStore tests ✅
- **8/8** Findings Assembler tests ✅

Coverage includes:
- Happy path scenarios
- Error conditions
- Edge cases (concurrent access, retries, missing data)
- Validation failures
- Redistribution filtering

## Files Created/Modified

### New Files
- `job_aggregator/adapters/filesystem_findings_store.py` (540 lines)
- `job_aggregator/application/findings_assembler.py` (280 lines)
- `tests/test_findings_store.py` (314 lines)
- `tests/test_findings_assembler.py` (396 lines)

### Modified Files
- `job_aggregator/adapters/__init__.py` - Added FilesystemFindingsStore export
- `job_aggregator/application/__init__.py` - Added assembler function exports

## Usage Example

```python
from datetime import date
from job_aggregator.adapters import FilesystemFindingsStore
from job_aggregator.application import (
    assemble_findings_document,
    build_source_result_data,
    prepare_retry_state,
)

# Initialize store
findings_store = FilesystemFindingsStore(base_path="findings")

# Allocate path for today's run
run_date = date.today()
path = findings_store.allocate_run_path(run_date)
# path.full_path = "findings/2026-01-15/run-1/findings.json"

# Build source result data from progress
source_results = {
    "example_source": build_source_result_data(
        source_id="example_source",
        progress=source_progress,
        jobs=collected_jobs,
        errors=collected_errors,
        redistribution_policy=policy,
        attribution_dict=attribution,
        redistribution_dict=redistribution_meta,
        policy_dict=policy_decision,
    )
}

# Assemble complete findings document
document = assemble_findings_document(run, source_results)

# Write atomically
try:
    findings_store.write_atomic(path, document)
except OSError as e:
    # Prepare retry state if write fails
    retry_state = prepare_retry_state(run, source_results)
    # Store retry_state and retry later without recollecting
```

## Next Steps

This completes Task 3.4. The findings persistence layer is now ready for integration with:

1. **Task 7.2**: Orchestrator will use findings assembler to build documents
2. **Task 9.1**: Application service will inject FindingsStore
3. **Task 10.3**: Integration tests will verify end-to-end findings flow

The implementation satisfies all requirements and is production-ready with comprehensive test coverage.
