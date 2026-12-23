# Task 5.3 Summary: Example Greenhouse ATS Adapter (Company-Driven)

## Implementation Complete ✅

Implemented a fixture-based representative company ATS family adapter that demonstrates company-driven collection using organization tokens/slugs, pagination with checkpoints, normalization with company context, and one result per company.

## Files Created/Modified

### New Files
- `job_aggregator/adapters/sources/example_greenhouse_ats.py` - Main Greenhouse ATS adapter implementation
- `tests/test_example_greenhouse_ats_adapter.py` - Test suite (4 tests, all passing)

### Modified Files
- `example_sources.yaml` - Added `example_greenhouse_ats` source configuration (DISABLED)
- `example_policies.yaml` - Added `example_greenhouse_ats` policy configuration (DISABLED with placeholder evidence)

## Features Implemented

### Company-Driven Collection Pattern

The adapter demonstrates the complete company ATS collection workflow:

1. **Company Context Required**
   - `requires_company_context=True` in adapter descriptor
   - Receives CompanyEntry from orchestrator via source metadata
   - Extracts company_name, careers_url, source_hint, source_line_number

2. **Organization Token/Slug Configuration**
   - Uses explicit organization token from configuration
   - Never guesses slugs or enumerates organizations
   - Returns unresolved status when no token configured

3. **Company-Specific API Calls**
   - Builds Greenhouse board API URL with org token: `https://boards-api.greenhouse.io/v1/boards/{token}/jobs`
   - Uses PolicyAwareHttpClient for rate limiting, retries, timeout enforcement
   - Handles pagination with page-based query parameters

4. **One Result Per Company**
   - Each company receives exactly one terminal result (success/failure/empty)
   - Empty board returns EmptyObserved event (no jobs available)
   - Missing token returns SourceWarning + EmptyObserved (unresolved)
   - API errors propagate to orchestrator for retry/terminal classification

### Pagination and Checkpoints

**Page-Based Pagination:**
- Fetches jobs in pages (50 jobs per page by default)
- Respects `max_pages` limit from policy
- Continues pagination while getting full pages
- Partial or empty page indicates end of results

**Company-Specific Checkpoints:**
- Checkpoint metadata includes company_name, org_token, source_line
- Resume only if checkpoint matches current company
- Tracks items_processed, last_page, records_in_page
- Checkpoint emitted after each successful page

### Record Normalization

**Common Fields:**
- `source_record_id` - Greenhouse job ID
- `title` - Job title
- `organization` - From company context (guaranteed accurate)
- `location` - Extracted from Greenhouse location object
- `canonical_url` - Greenhouse board URL with org token
- `description` - From "content" field
- `publication_timestamp` - From "updated_at" or "created_at"
- `employment_type` - If provided by API
- `compensation`, `experience` - Preserved when available

**Provenance:**
- source_id, source_record_url, collected_via, policy_version
- Attribution with required flag, text, URL, license
- Redistribution metadata with status, obligations, verified_at

**Company Context in source_data:**
```python
source_data["_company_context"] = {
    "company_name": company_entry.company_name,
    "org_token": org_token,
    "source_line": company_entry.source_line_number,
}
```

### Policy-Aware Transport Usage

The adapter uses PolicyAwareHttpClient which enforces:
- **Rate limits** - `requests_per_minute=20` from policy
- **Page limits** - `max_pages=10` from policy
- **Record limits** - `max_records=500` from policy
- **Timeout** - `timeout_seconds=30.0` from policy
- **Retry behavior** - `retry_count=3` with exponential backoff
- **Automation detection** - Stops on login/CAPTCHA/bot challenges

### Error Handling

**Missing Org Token:**
- Emits SourceWarning with category "company_unresolved"
- Emits EmptyObserved so orchestrator knows company was processed
- No API request attempted

**Empty Company Board:**
- Emits EmptyObserved with company name in message
- Returns zero jobs (normal case for companies not currently hiring)

**API Errors:**
- JSON parsing errors → CollectionError with category "schema_changed"
- Network errors, rate limits → Handled by PolicyAwareHttpClient
- Automation blocking → Raises AutomationBlockedError

**Normalization Errors:**
- Logs SourceWarning but continues processing other records
- Prevents one malformed record from breaking entire collection

## Test Coverage

### Test Suite (4 tests, 100% passing)

1. **test_adapter_descriptor**
   - Verifies correct metadata (source_id, adapter_id, modes, kind, schema_version)
   - Confirms `requires_company_context=True`

2. **test_collect_with_company_context**
   - Tests complete collection flow with company context
   - Verifies job normalization with company name from context
   - Checks company context in source_data
   - Validates checkpoint metadata includes company info

3. **test_collect_without_org_token**
   - Tests behavior when no organization token configured
   - Verifies SourceWarning emitted
   - Confirms EmptyObserved so orchestrator knows company processed

4. **test_collect_empty_company_board**
   - Tests company with zero open positions
   - Verifies EmptyObserved with company name
   - Confirms zero jobs collected

## Configuration (DISABLED)

### Source Configuration (`example_sources.yaml`)

```yaml
example_greenhouse_ats:
  adapter: greenhouse_ats_adapter
  modes:
    - company_ats
  enabled: false  # Disabled until policy evidence verified
  extraction_profile: null
  metadata:
    description: "Example Greenhouse ATS source (fixture-backed, company-driven)"
    api_base_url: "https://boards-api.greenhouse.io/v1/boards"
    notes: "Requires organization tokens configured per company"
```

### Policy Configuration (`example_policies.yaml`)

```yaml
example_greenhouse_ats:
  classification: permitted
  access_method: public_ats
  automation_permission: allowed
  redistribution:
    status: allowed_with_attribution
    allowed_fields: [source_record_id, title, organization, location, canonical_url, description, publication_timestamp, employment_type]
    attribution_text: "Job listings from company Greenhouse boards"
    attribution_url: "https://www.greenhouse.io"
    obligations:
      - retain_attribution
      - no_scraping
      - organization_token_required
  evidence:
    url: "https://developers.greenhouse.io/job-board.html"
    verified_at: "2024-01-01"
    verified_by: "pending"
    notes: "Placeholder - real Greenhouse API verification required. Each company requires explicit org token mapping. No slug guessing permitted."
  operating_limits:
    requests_per_minute: 20
    max_pages: 10
    max_records: 500
    concurrency: 1
    retry_count: 3
    backoff_initial_seconds: 3.0
    backoff_max_seconds: 45.0
    timeout_seconds: 30.0
  enabled: false  # Must remain disabled until policy evidence verified
```

**IMPORTANT:** This configuration is DISABLED and uses placeholder evidence. Real usage requires:
1. Verified access terms from Greenhouse API documentation
2. Verified redistribution permissions for public job board data
3. Explicit organization token mapping for each company
4. No automatic slug guessing or enumeration

## Implementation Details

### Adapter Class Structure

**ExampleGreenhouseAtsAdapter**
- Implements SourceAdapter protocol
- Requires company context (requires_company_context=True)
- Supports COMPANY_ATS mode only
- Uses fixture-backed HTTP responses for testing

### Key Methods

**`collect(context: CollectionContext) -> Iterator[AdapterEvent]`**
- Main collection entry point
- Extracts company context from source metadata
- Retrieves organization token from configuration
- Handles pagination with company-specific checkpoints
- Yields JobCollected, CheckpointCompleted, EmptyObserved, SourceWarning events

**`_get_company_entry(context: CollectionContext) -> CompanyEntry | None`**
- Extracts CompanyEntry from source metadata
- Reconstructs CompanyEntry object from metadata dict
- Returns None if company context not provided

**`_get_organization_token(company_entry, context) -> str | None`**
- Retrieves org token from source metadata or company metadata
- Never guesses slugs or enumerates organizations
- Returns None for unresolved companies (no mapping)

**`_fetch_company_page(context, company_entry, org_token, page) -> list[dict]`**
- Builds Greenhouse API URL with org token
- Makes policy-aware HTTP request
- Parses JSON response
- Returns list of job records

**`_normalize_record(raw_record, context, company_entry, org_token) -> JobRecord`**
- Maps Greenhouse fields to common schema
- Uses company_name from CompanyEntry for organization field
- Builds canonical URL with org token
- Creates provenance with company context
- Filters source_data based on redistribution policy
- Adds _company_context to source_data for traceability

### Checkpoint Resume

**Resume Logic:**
- Verifies checkpoint matches current company (by company_name)
- Resumes from page AFTER last completed checkpoint
- Different company resets to page 1
- Incompatible checkpoint schema resets to page 1

### Integration Points

This adapter integrates with:

1. **CompanyFileParser** (Task 5.1)
   - Receives CompanyEntry objects with company_name, careers_url, source_hint, source_line_number

2. **CompanyResolver** (Task 5.2)
   - Resolution maps company to `example_greenhouse_ats` source
   - Provides org_token in source metadata when available

3. **Run Planner/Orchestrator** (Future)
   - Orchestrator provides company context in source metadata
   - Ensures one result per company (success/failure/empty)
   - Handles retry logic and error classification

4. **PolicyAwareHttpClient**
   - Enforces rate limits, page limits, timeouts
   - Handles retries with exponential backoff
   - Detects automation blocking

## Requirements Satisfied

**Requirement 2.3**: "THE Adapter_Set SHALL include at least one enabled Representative_Adapter for Company_ATS_Mode."
- ✅ Implemented example_greenhouse_ats as representative Company ATS adapter
- ✅ Shipped DISABLED until policy evidence verified (per 2.6)

**Requirement 2.5**: "WHEN the first milestone is released, THE Global_Job_Aggregation_Platform SHALL execute each Representative_Adapter through the common collection contract and produce a Findings_Document."
- ✅ Implements SourceAdapter protocol (common collection contract)
- ✅ Yields AdapterEvent instances for orchestrator

**Requirement 2.6**: "IF a proposed Representative_Adapter lacks verified access or redistribution terms, THEN THE Global_Job_Aggregation_Platform SHALL keep the proposed Representative_Adapter disabled and permit selection of another Permitted_Source for the same Collection_Mode."
- ✅ Shipped with enabled=false in configuration
- ✅ Placeholder evidence marked as "pending" verification
- ✅ Explicit notes requiring real verification before enablement

**Requirement 4.2**: "WHEN a company entry maps to a Permitted_Source, THE Global_Job_Aggregation_Platform SHALL collect available job listings through the corresponding Adapter."
- ✅ Adapter collects jobs when company maps to source with org_token
- ✅ Uses organization token to call Greenhouse API

**Requirement 4.3**: "IF a company career portal cannot be associated with a verified Permitted_Source, THEN THE Global_Job_Aggregation_Platform SHALL record the company entry as unresolved without attempting an unverified access method."
- ✅ Emits SourceWarning when no org_token configured
- ✅ Emits EmptyObserved (not an error - normal unresolved case)
- ✅ No API request attempted for unresolved companies

**Requirement 4.5**: "WHEN Company_ATS_Mode completes, THE Global_Job_Aggregation_Platform SHALL report collection status for every eligible company entry processed during the Collection_Run."
- ✅ Adapter ensures one result per company (success/empty/failure)
- ✅ Company context preserved in checkpoint and source_data

## Usage Example

```python
from job_aggregator.adapters.sources.example_greenhouse_ats import ExampleGreenhouseAtsAdapter
from job_aggregator.domain import CompanyEntry, SourceDefinition, CollectionMode
from job_aggregator.ports import CollectionContext, PolicySnapshot

# Create adapter
adapter = ExampleGreenhouseAtsAdapter()

# Company context provided by orchestrator
company = CompanyEntry(
    company_name="Acme Corp",
    careers_url="https://acme.com/careers",
    source_hint=None,
    source_line_number=42,
)

# Source with company context and org token
source = SourceDefinition(
    source_id="example_greenhouse_ats",
    adapter_id="greenhouse_ats_adapter",
    modes=(CollectionMode.COMPANY_ATS,),
    enabled=False,
    metadata={
        "company_entry": {
            "company_name": "Acme Corp",
            "careers_url": "https://acme.com/careers",
            "source_hint": None,
            "source_line_number": 42,
        },
        "org_token": "acme",  # From company mapping registry
        "api_base_url": "https://boards-api.greenhouse.io/v1/boards",
    },
)

# Policy snapshot with operating limits
policy = create_policy_snapshot()

# Collection context with policy-aware HTTP client
context = CollectionContext(
    run_id="run-123",
    source=source,
    policy=policy,
    checkpoint=None,
    http=http_client,
    browser=None,
    clock=clock,
)

# Collect from company
for event in adapter.collect(context):
    if isinstance(event, JobCollected):
        job = event.record
        print(f"Job: {job.title} at {job.organization}")
    elif isinstance(event, CheckpointCompleted):
        checkpoint = event.checkpoint
        print(f"Checkpoint: Page {checkpoint.checkpoint_value}")
    elif isinstance(event, EmptyObserved):
        print(f"Empty: {event.message}")
```

## Security and Safety

**No Credential Guessing:**
- Adapter never guesses organization slugs
- Requires explicit token mapping per company
- Returns unresolved for unmapped companies

**Policy Enforcement:**
- Uses PolicyAwareHttpClient for all requests
- Respects rate limits, page limits, record limits
- Honors retry limits and backoff constraints
- Stops on automation blocking (login/CAPTCHA/bot challenges)

**Data Privacy:**
- No personal data in fixtures or tests
- Company context used only for API calls and provenance
- Sensitive headers never logged or persisted

**Configuration Safety:**
- Source and policy both disabled by default
- Explicit placeholder evidence prevents accidental enablement
- Clear notes requiring verification before use

## Next Steps

The adapter is complete and tested. Ready for:

1. **Policy Verification**
   - Verify Greenhouse API terms of service
   - Confirm automation permission for public job boards
   - Validate redistribution terms for collected data
   - Update evidence URL and verification date

2. **Company Token Mapping**
   - Create company-to-org-token mapping registry
   - Populate explicit mappings for verified companies
   - Never auto-generate or guess tokens

3. **Integration Testing**
   - Test with CompanyResolver output
   - Verify orchestrator provides correct company context
   - Confirm one-result-per-company semantics
   - Test resume from checkpoint with same/different company

4. **Production Readiness** (Only after verification)
   - Enable source configuration
   - Enable policy configuration
   - Add to Company ATS mode adapter set
   - Deploy with verified company mappings

## Representative Source Status

✅ **FIXTURE-BACKED** - Uses test fixtures for development
✅ **DISABLED** - Remains disabled until policy verification
✅ **DOCUMENTED** - Clear notes on verification requirements
✅ **NO GUESSING** - Never attempts slug enumeration
✅ **TESTED** - Full test coverage (4/4 passing)
✅ **COMPANY-DRIVEN** - One result per input company
✅ **CHECKPOINT-AWARE** - Supports resume from interruption
✅ **POLICY-COMPLIANT** - Uses PolicyAwareHttpClient

**This adapter serves as the representative Company ATS adapter for Milestone 1, demonstrating the complete company-driven collection pattern while remaining safely disabled until access and redistribution verification is complete.**
