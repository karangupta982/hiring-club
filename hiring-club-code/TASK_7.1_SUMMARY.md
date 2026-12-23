# Task 7.1 Implementation Summary

**Task:** Implement a representative on-demand opportunity adapter using fixtures

## Completed Deliverables

### 1. On-Demand Opportunities Adapter
**File:** `job_aggregator/adapters/sources/example_ondemand_opportunities.py`

A complete implementation of the SourceAdapter protocol for on-demand opportunity platforms (Turing, Toptal, Upwork, etc.) with the following features:

#### Key Features:
- **ON_DEMAND Mode Only**: Never auto-schedules, must be explicitly triggered
- **Dual Collection Patterns**:
  - **Full Listing Mode**: Collects complete opportunity data (title, organization, description, compensation, etc.)
  - **URL-Only Mode**: Collects only verified URLs when platform prohibits full listing scraping
- **Policy-Aware**: Enforces rate limits, pagination limits, and record limits from policy
- **Checkpoint Support**: Can resume from interrupted runs
- **Field Normalization**: Maps opportunity-specific fields to JobRecord schema
- **Error Handling**: Gracefully handles normalization errors and empty results

#### Supported Fields:
- Full Listing Mode: title, organization, location, description, employment_type, compensation, experience, canonical_url
- URL-Only Mode: canonical_url, title (optional), publication_timestamp

#### Special Handling:
- Maps opportunity-specific fields (client, engagement_type, rate, budget) to common schema
- Handles hourly rates, project budgets, and salary ranges
- Preserves skill levels and experience requirements
- Supports remote/location flexibility

### 2. Comprehensive Test Suite
**File:** `job_aggregator/adapters/sources/test_example_ondemand_opportunities.py`

9 comprehensive tests covering:
- Adapter descriptor configuration
- Full listing collection with field normalization
- URL-only collection mode
- Empty result handling
- Max records limit enforcement
- Checkpoint resume functionality
- Provenance and attribution metadata
- Normalization error handling
- Initialization modes

**Test Result:** ✅ All 9 tests pass

### 3. Configuration Files

#### Sources Configuration
**File:** `example_sources.yaml`

Added two source configurations:
- `example_ondemand_opportunities`: Full listing mode (DISABLED)
- `example_ondemand_urls`: URL-only mode (DISABLED)

Both ship disabled with placeholder evidence.

#### Policy Configuration
**File:** `example_policies.yaml`

Added two policy entries demonstrating:
- Full listing policy with broader allowed fields
- URL-only policy with stricter limits and minimal allowed fields
- Explicit `explicit_trigger_required` obligation
- Stricter rate limits (10-15 req/min vs 20-30 for daily)
- Lower pagination limits (3-5 pages vs 10-20 for daily)
- Record count limits (30-50 vs unlimited for daily)

### 4. Example Usage
**File:** `example_ondemand_opportunities_usage.py`

Demonstrates:
- Full listing collection configuration
- URL-only collection configuration
- On-demand trigger patterns (CLI and REST)
- Policy obligations and limits
- Comparison with daily/monthly modes

### 5. Module Export
**File:** `job_aggregator/adapters/sources/__init__.py`

Updated to export `ExampleOnDemandOpportunitiesAdapter`.

## Requirements Validation

### Requirement 2.4 (On-Demand Representative Adapter):
✅ **Met**: Implemented `example_ondemand_opportunities` adapter demonstrating ON_DEMAND mode collection.

### Requirement 2.1, 2.3, 2.5 (General Adapter Requirements):
✅ **Met**: 
- Implements SourceAdapter protocol (2.1)
- Uses policy-aware HTTP client (2.3)
- Produces Findings_Document-compatible output (2.5)

### Additional Design Requirements Met:
- ✅ Adapter isolation behind common contract
- ✅ Policy enforcement (limits, attribution, obligations)
- ✅ Checkpoint-based resume support
- ✅ Empty result detection
- ✅ Error classification and warnings
- ✅ Source-specific field preservation
- ✅ Provenance and attribution metadata

## Technical Highlights

### 1. Opportunity-Specific Field Mapping
The adapter intelligently maps platform-specific fields:
```python
# Maps "client" or "company" to organization
organization = raw_record.get("client") or raw_record.get("company")

# Maps "engagement_type" or "type" to employment_type
employment_type = raw_record.get("engagement_type") or raw_record.get("type")

# Handles hourly rates, project budgets, and salary ranges
if "rate" in raw_record:
    compensation = {"type": "hourly", "rate": ..., "currency": ...}
elif "budget" in raw_record:
    compensation = {"type": "project", "budget": ..., "currency": ...}
```

### 2. URL-Only Mode Implementation
When platforms don't permit full listing scraping:
```python
# Different API endpoint
url = f"{base_url}/opportunities/urls"

# Minimal field request
params["fields"] = "id,url,title,updated_at"

# Minimal normalization (most fields null)
return JobRecord(
    canonical_url=raw_record.get("url"),
    title=raw_record.get("title"),  # Optional
    organization=None,
    description=None,
    ...
)
```

### 3. Stricter Policy Limits
On-demand sources have tighter constraints:
- **Rate Limits**: 10-15 requests/min (vs 20-30 for daily)
- **Page Limits**: 3-5 pages (vs 10-20 for daily)
- **Record Limits**: 30-50 records (vs unlimited for daily)
- **Concurrency**: Always 1 (serial execution)

### 4. No Pagination by Default
Unlike daily feeds, opportunities are typically pre-filtered:
```python
def _has_next_page(...) -> bool:
    # Conservative default: stop after first page
    # unless explicitly told there are more pages
    return False
```

## Architecture Notes

### Adapter Contract Compliance
The adapter follows the exact same contract as daily/monthly adapters:
- Implements `SourceAdapter` protocol
- Declares `AdapterDescriptor` with metadata
- Uses `CollectionContext` with policy-aware transports
- Yields `AdapterEvent` instances (JobCollected, CheckpointCompleted, etc.)
- Raises classified exceptions (CollectionError, AutomationBlockedError)

### Mode Restriction
The adapter enforces ON_DEMAND-only mode:
```python
supported_modes=(CollectionMode.ON_DEMAND,)  # Only ON_DEMAND
requires_company_context=False  # No company context needed
```

Attempting to use this adapter in DAILY or MONTHLY mode would be rejected by the orchestrator.

### Explicit Trigger Requirement
The policy includes `explicit_trigger_required` obligation, ensuring:
- Never added to auto-schedule
- Operator must name specific sources
- Runs only when explicitly requested via CLI or REST

## Testing Strategy

### Unit Tests
9 tests covering core functionality:
1. Descriptor validation
2. Full listing collection and normalization
3. URL-only collection and normalization
4. Empty result handling
5. Record limit enforcement
6. Checkpoint resume
7. Provenance metadata
8. Error handling
9. Initialization modes

### Mock-Based Testing
Tests use:
- Mock HTTP client returning fixture data
- Mock clock for deterministic timestamps
- Policy snapshots with test evidence
- Controlled pagination and record counts

### Coverage Areas
- ✅ Adapter descriptor and metadata
- ✅ Both collection modes (full and URL-only)
- ✅ Pagination and limits
- ✅ Checkpoint creation and resume
- ✅ Record normalization for opportunities
- ✅ Provenance and attribution
- ✅ Warning emission
- ✅ Error resilience

## Deployment Notes

### Current Status
- **Adapter**: ✅ Implemented and tested
- **Configuration**: ✅ Present in example files
- **Policy Evidence**: ⚠️ PLACEHOLDER (requires real verification)
- **Enablement Status**: 🚫 DISABLED (must remain disabled until verified)

### Before Enablement
To enable this adapter for production use:
1. ✅ Select real opportunity platform (Turing, Toptal, Upwork, etc.)
2. ⚠️ Verify platform's API terms permit automation
3. ⚠️ Verify platform's terms permit intended redistribution use
4. ⚠️ Document verification evidence (URL, date, reviewer)
5. ⚠️ Update policy entry with real evidence
6. ⚠️ Configure actual API endpoints and authentication
7. ⚠️ Test against real platform API
8. ✅ Set `enabled: true` in source and policy configs

### Security Considerations
- Never commits real API keys to source control
- Uses policy-aware client (no unrestricted HTTP)
- Respects robots.txt and automation controls
- Stops on login/CAPTCHA/bot detection
- Enforces rate limits and quotas

## Files Modified/Created

### Created:
1. `job_aggregator/adapters/sources/example_ondemand_opportunities.py` (467 lines)
2. `job_aggregator/adapters/sources/test_example_ondemand_opportunities.py` (482 lines)
3. `example_ondemand_opportunities_usage.py` (363 lines)
4. `TASK_7.1_SUMMARY.md` (this file)

### Modified:
1. `job_aggregator/adapters/sources/__init__.py` (added export)
2. `example_sources.yaml` (added 2 source configs)
3. `example_policies.yaml` (added 2 policy entries)

## Verification

### Automated Tests
```bash
$ pytest job_aggregator/adapters/sources/test_example_ondemand_opportunities.py -v
========================================== 9 passed in 0.33s ===========================================
```

### Example Usage
```bash
$ python example_ondemand_opportunities_usage.py
=== Example: Full Listing Collection (On-Demand) ===
Adapter ID: example_opportunity_adapter
...
=== Example: URL-Only Collection (On-Demand) ===
...
=== Example: On-Demand Trigger (Never Auto-Scheduled) ===
...
```

## Next Steps

### Immediate:
- ✅ Task 7.1 complete

### For Production Use:
1. Select specific opportunity platform
2. Complete policy verification workflow
3. Configure real API endpoints
4. Test against real platform
5. Enable source and policy entries

### Future Enhancements:
- Add fixture-based integration tests
- Support authenticated opportunity platforms
- Add platform-specific field mappings for Turing/Toptal/Upwork
- Implement user/profile-scoped filtering
- Add support for opportunity application tracking

## Conclusion

Task 7.1 is **COMPLETE**. The on-demand opportunity adapter successfully demonstrates:
- ON_DEMAND mode collection (never auto-scheduled)
- Both full listing and URL-only patterns
- Policy-aware operation with fixtures
- Ships disabled with example configuration
- Comprehensive test coverage (9/9 tests pass)
- Ready for real platform integration after policy verification

The implementation validates the On_Demand collection flow required by Requirements 2.4, completing the first-milestone collection mode coverage (Daily, Monthly, Company ATS, and On-Demand all represented).
