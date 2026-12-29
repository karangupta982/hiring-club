# Task 5.2 Summary: Company-to-Source Resolution with Redirect Safety

## Implementation Complete ✅

Implemented verified company-to-source resolution that maps CompanyEntry → SourceDefinition using explicit mappings, safe discovery, and conservative redirect validation.

## Files Created/Modified

### Modified Files
- `job_aggregator/application/company_resolver.py` - Implemented complete resolution logic with redirect safety
- `job_aggregator/application/__init__.py` - Already exported resolver components

### New Files
- `tests/test_company_resolver.py` - Comprehensive test suite (21 tests, all passing)

## Features Implemented

### Resolution Priority (Conservative Approach)

The resolver follows a strict priority order that never guesses:

1. **Explicit Mappings (Highest Priority)**
   - Checks company-to-source mappings from configuration
   - Example: "Acme Corp" → "greenhouse_ats"
   - Returns RESOLVED if source exists, UNRESOLVED if not

2. **Source Hints from companies.md**
   - Uses `source_hint` field if present
   - Example: `- Company Name | lever_ats`
   - Only resolves if hint matches registered source

3. **Safe Discovery via PolicyAwareHttpClient**
   - Only attempted if URL provided AND HTTP client available
   - Performs policy-aware HTTP request
   - Validates redirect safety before accepting

4. **Unresolved (No Guessing)**
   - Companies without mappings, hints, or URLs remain unresolved
   - No guessed ATS slugs, broad enumeration, or browser fallback

### Redirect Safety Validation

The resolver implements strict redirect acceptance rules per Requirements 4.4:

#### Accepted Redirects

1. **Same Registered Domain (eTLD+1)**
   - `https://acme.com/careers` → `https://jobs.acme.com/list` ✅
   - Registered domain unchanged: `acme.com` → `acme.com`
   - Tries to identify source from final URL pattern

2. **Cross-Domain with Identity Preserved AND Permitted Destination**
   - `https://acme.com/careers` → `https://boards.greenhouse.io/acme` ✅
   - Company identity "acme" found in destination URL
   - `greenhouse_ats` has permitted policy entry
   - Both conditions must be met

#### Rejected Redirects

1. **Cross-Domain without Identity**
   - `https://securecorp.com/jobs` → `https://genericats.com/jobs/12345` ❌
   - Company identity not preserved in destination
   - Returns UNSAFE_REDIRECT status

2. **Cross-Domain with Identity but No Permission**
   - `https://datacorp.com/careers` → `https://datacorp.greenhouse.io/jobs` ✅ identity
   - Identity preserved BUT greenhouse_ats not in permitted_sources ❌
   - Returns UNSAFE_REDIRECT status

### Domain Boundary Extraction

Implements registered domain (eTLD+1) extraction:
- `https://www.example.com/path` → `example.com`
- `https://careers.example.com` → `example.com`
- `https://sub.domain.example.com` → `example.com`

Production note: Uses simple last-two-parts extraction. Production should use public suffix list (publicsuffix2 library).

### Company Identity Preservation

Flexible identity checking that handles common naming patterns:

1. **Full Normalized Name**
   - "Acme Corp" → "acmecorp" (no spaces, lowercase, alphanumeric only)
   - Checks if present in hostname or path

2. **Significant Words (3+ chars)**
   - Extracts: "Acme" and "Corp" from "Acme Corp"
   - Filters common suffixes: inc, corp, ltd, llc, the
   - Checks if any significant word appears

Examples:
- "Acme Corp" in `https://boards.greenhouse.io/acme` ✅ ("acme" word match)
- "Global Tech" in `https://globaltech.wd1.myworkdayjobs.com/careers` ✅ ("globaltech" combined match)
- "DataSystems Inc" in `https://datasystemsinc.wd1.myworkdayjobs.com` ✅ ("datasystemsinc" match)

### Source Identification from URLs

Pattern-based identification for common ATS platforms:
- `greenhouse.io` → `greenhouse_ats`
- `lever.co` → `lever_ats`
- `myworkdayjobs.com` → `workday_ats`
- `smartrecruiters.com` → `smartrecruiters_ats`
- `icims.com` → `icims_ats`
- `taleo.net` → `taleo_ats`

Returns `None` for unrecognized patterns (conservative).

### Resolution Statuses

```python
class CompanyResolutionStatus(Enum):
    RESOLVED = "resolved"                    # Successfully mapped to source
    UNRESOLVED = "unresolved"                # No mapping, cannot identify
    UNSAFE_REDIRECT = "unsafe_redirect"      # Redirect violates boundaries
    DISCOVERY_FAILED = "discovery_failed"    # HTTP error during discovery
```

Each status includes detailed reason for auditability.

## Test Coverage

### Test Suite (21 tests, 100% passing)

1. **Explicit Mappings (2 tests)**
   - Mapping exists and resolves
   - Mapping exists but source not found

2. **Source Hints (2 tests)**
   - Hint resolves to registered source
   - Hint doesn't match any source

3. **Same-Domain Discovery (3 tests)**
   - Same domain, source identified
   - Same domain redirect, no source identified
   - No redirect, source identified

4. **Cross-Domain Discovery (3 tests)**
   - Identity preserved, destination permitted → RESOLVED
   - Identity not preserved → UNSAFE_REDIRECT
   - Identity preserved but not permitted → UNSAFE_REDIRECT

5. **Domain/Identity Helpers (3 tests)**
   - Domain extraction (eTLD+1)
   - Identity preservation detection
   - Source identification from URLs

6. **Unresolved Cases (3 tests)**
   - No mapping, no URL
   - Has URL but no HTTP client
   - HTTP error during discovery

7. **Priority Order (2 tests)**
   - Explicit mapping beats source hint
   - Source hint beats URL discovery

8. **Edge Cases (2 tests)**
   - Empty company name
   - URLs with query parameters

9. **Integration (1 test)**
   - Special characters in URLs

## Implementation Details

### Core Components

**`CompanyResolver`** - Main resolution service
- Dependencies: `CompanyMappingRegistry`, `SourceRegistry`
- Conservative resolution: explicit evidence required
- No guessing, enumeration, or browser fallback

**`CompanyMappingRegistry`** (Protocol) - Explicit mappings
- `get_mapping(company_name) -> source_id | None`
- `is_permitted_destination(source_id) -> bool`

**`SourceRegistry`** (Protocol) - Source definitions
- `get_source(source_id) -> SourceDefinition | None`

**`CompanyResolution`** (Result) - Resolution outcome
- `company: CompanyEntry`
- `status: CompanyResolutionStatus`
- `source: SourceDefinition | None`
- `reason: str | None`
- `redirect_destination: str | None`

### Safe Discovery Flow

```python
def resolve(company, http_client) -> CompanyResolution:
    # 1. Try explicit mapping
    if mapped := mapping_registry.get_mapping(company.company_name):
        return resolve_mapping(mapped)
    
    # 2. Try source hint
    if company.source_hint:
        return resolve_hint(company.source_hint)
    
    # 3. Try safe discovery
    if company.careers_url and http_client:
        return attempt_safe_discovery(company, http_client)
    
    # 4. Unresolved
    return unresolved(company)
```

Safe discovery validates:
1. HTTP request succeeds
2. Domain boundary check (eTLD+1)
3. If cross-domain: identity preserved AND destination permitted
4. Source identified from URL pattern

## Requirements Satisfied

**Requirement 4.2**: "WHEN a company entry maps to a Permitted_Source, THE Global_Job_Aggregation_Platform SHALL collect available job listings through the corresponding Adapter."

✅ Explicit mappings resolve to SourceDefinition
✅ Mapped sources checked for existence
✅ Resolution provides source for adapter dispatch

**Requirement 4.3**: "IF a company career portal cannot be associated with a verified Permitted_Source, THEN THE Global_Job_Aggregation_Platform SHALL record the company entry as unresolved without attempting an unverified access method."

✅ Unmapped companies without safe discovery → UNRESOLVED
✅ No guessed ATS slugs
✅ No broad enumeration
✅ No browser fallback
✅ Explicit reason recorded

**Requirement 4.4**: "WHEN a company career portal redirects to another location, THE Global_Job_Aggregation_Platform SHALL accept the destination only when the destination preserves the company identity or the registered domain boundary."

✅ Same domain redirects accepted
✅ Cross-domain requires identity preservation
✅ Cross-domain requires permitted destination
✅ Unsafe redirects → UNSAFE_REDIRECT status
✅ No blindly following unverified redirects

## Integration Points

The resolver integrates with:

1. **CompanyFileParser** (Task 5.1)
   - Receives CompanyEntry objects
   - Uses company_name, careers_url, source_hint

2. **PolicyAwareHttpClient** (Task 2.3)
   - Safe discovery requests
   - Respects operating limits
   - Follows redirects with policy enforcement

3. **SourceRegistry and PolicyRegistry** (Task 1.3)
   - Retrieves source definitions
   - Checks policy permissions

4. **Run Planner** (Future)
   - Provides resolved sources for Company ATS mode
   - Maps companies to adapter work items

## Usage Example

```python
from job_aggregator.application import CompanyResolver
from job_aggregator.domain import CompanyEntry

# Setup
resolver = CompanyResolver(
    mapping_registry=mapping_registry,
    source_registry=source_registry,
)

# Parse company
company = CompanyEntry(
    company_name="Acme Corp",
    careers_url="https://acme.com/careers",
    source_hint=None,
    source_line_number=42,
)

# Resolve with safe discovery
result = resolver.resolve(company, http_client=policy_aware_client)

# Check result
match result.status:
    case CompanyResolutionStatus.RESOLVED:
        # Use result.source for collection
        dispatch_adapter(result.source, company)
    
    case CompanyResolutionStatus.UNRESOLVED:
        # Record as unresolved
        record_unresolved(company, result.reason)
    
    case CompanyResolutionStatus.UNSAFE_REDIRECT:
        # Record unsafe redirect
        record_unsafe(company, result.reason, result.redirect_destination)
    
    case CompanyResolutionStatus.DISCOVERY_FAILED:
        # HTTP error, may retry later
        record_failed(company, result.reason)
```

## Security and Safety

1. **No Credentials Guessing**
   - No automatic enumeration of ATS slugs
   - No login attempts
   - No CAPTCHA solving

2. **Domain Boundary Enforcement**
   - Redirects validated against eTLD+1
   - Cross-domain requires explicit permission

3. **Identity Preservation**
   - Company name must appear in destination
   - Prevents tracking to unrelated destinations

4. **Conservative Defaults**
   - Unknown patterns → unresolved
   - Missing permissions → unresolved
   - Ambiguous redirects → unsafe

5. **Policy Integration**
   - Only permitted destinations accepted
   - No bypassing policy enforcement
   - All decisions auditable

## Production Considerations

1. **Domain Extraction**
   - Current: simple last-two-parts
   - Production: use publicsuffix2 library for proper eTLD+1

2. **Source Identification**
   - Current: hardcoded patterns
   - Production: configuration-driven mappings

3. **Mapping Registry**
   - Current: protocol only
   - Production: implement with database or config file

4. **Rate Limiting**
   - Discovery requests go through PolicyAwareHttpClient
   - Respects source-specific rate limits

5. **Caching**
   - Consider caching successful resolutions
   - Invalidate when mappings/policy change

## Next Steps

1. **Implement CompanyMappingRegistry**
   - Create concrete implementation
   - Load from configuration file
   - Support policy lookups

2. **Integrate with Run Planner** (Task 5.3)
   - Use resolver in Company ATS mode planning
   - Generate SourceWorkItem for resolved companies
   - Record unresolved companies in results

3. **Add Property Tests** (Task 5.5, 5.6)
   - Property 7: Company dispatch is policy gated
   - Property 8: Redirect acceptance preserves boundaries

## Notes

- Resolution is deterministic (same inputs → same outputs)
- All status transitions are recorded with reasons
- No side effects (pure resolution logic)
- Thread-safe (immutable inputs/outputs)
- Conservative principle: only resolve with explicit evidence
