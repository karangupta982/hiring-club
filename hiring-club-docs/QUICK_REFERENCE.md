# Global Job Board Connectors - Quick Reference

## Implementation Status

✅ **COMPLETE** - All domain models implemented  
📊 **539 tests passing** (90 new + 449 existing)  
📝 **4,273 lines** of domain code  

## Import Everything

```python
from job_aggregator.domain import (
    # Classification (Task 1.1)
    CandidateClassification,
    OwnedSourceCategory,
    SourceOwnership,
    DelegatedSourceReference,
    ExplicitZeroRequestSource,
    HARD_EXCLUSIONS,
    
    # Manifest (Task 1.2)
    CoverageManifest,
    SourceCoverageEntry,
    CANONICAL_SOURCE_IDS,  # frozenset of 53 source IDs
    OperatingLimits as ManifestOperatingLimits,
    CoverageDimension,
    ConnectorCapabilities,
    EvidenceState,
    RedistributionScope,
    ApprovedRemovalRecord,
    
    # Manifest Validation (Task 1.3)
    ManifestComparisonResult,
    ManifestUpdateRequest,
    compare_manifest_versions,
    validate_manifest_history,
    
    # Evidence (Task 2.1-2.3)
    AccessEvidenceRecord,
    SourceContractTestRecord,
    EvidenceEvaluation,
    RedistributionGrant,
    evaluate_evidence,
    compute_effective_limits,
    
    # Connector Profiles (Task 3.1-3.3)
    ConnectorProfile,
    APIConnectorProfile,
    FeedConnectorProfile,
    BrowserConnectorProfile,
    ConnectorProfileRegistry,
    
    # Coverage Reporting (Task 4.1-4.2)
    CoverageReport,
    CoverageRow,
    SourceResultStatus,
    FailureReport,
    FailureRecord,
    project_baseline_coverage,
    overlay_execution_results,
)
```

## Key Enums

### CandidateClassification (5 values)
```python
ENABLED_WITH_VERIFIED_METHOD  # Has evidence + contract test, executable
DELEGATED                     # Owned by another spec, non-executable
PARTNER_ONLY                  # Needs partner credential, non-executable
PROHIBITED_EXCLUDED           # Explicitly excluded, non-executable
EVIDENCE_PENDING_DISABLED     # Lacks evidence, non-executable
```

### OwnedSourceCategory (7 values)
```python
GLOBAL_JOB_BOARD              # Job boards across orgs/regions
AGGREGATOR                    # Republishes from multiple sources
PUBLIC_EMPLOYMENT_API         # Public APIs for external collection
FEED                          # RSS, Atom, documented feeds
FREQUENT_GOVERNMENT_API       # Collected more than monthly
FREELANCE_PROJECT_API         # Discrete public project postings
APPROVED_PUBLIC_BROWSER       # Explicit browser automation permission
```

## The 53 Sources

```python
CANONICAL_SOURCE_IDS = frozenset({
    # 1-20: Primary
    "remote-ok", "remotive", "himalayas", "we-work-remotely",
    "jobicy", "working-nomads", "arbeitnow", "get-on-board",
    "usajobs", "reliefweb", "jooble", "careerjet",
    "infojobs", "reed", "adzuna", "findwork",
    "freelancer-com", "hacker-news-who-is-hiring", "hh-ru", "saramin",
    
    # 21-37: Regional
    "indeed", "glassdoor", "ziprecruiter", "occ-mexico",
    "stepstone", "eures", "welcome-to-the-jungle", "seek",
    "jobstreet", "jobsdb", "zhaopin", "daijob",
    "japan-dev", "computrabajo", "bayt", "pnet", "jobberman",
    
    # 38-49: Startup/Remote/India
    "wellfound", "work-at-a-startup", "hiring-cafe", "remote-co",
    "flexjobs", "foundit", "shine", "timesjobs",
    "internshala", "hirist", "cutshort", "instahyre",
    
    # 50-53: Delegated/Excluded
    "canada-job-bank-monthly-open-data",  # Delegated
    "gupy-ats",                           # Delegated
    "linkedin",                           # Excluded
    "naukri",                             # Excluded
})
```

## Common Patterns

### Create Manifest Entry

```python
entry = SourceCoverageEntry(
    source_id="remote-ok",
    display_name="Remote OK",
    classification=CandidateClassification.ENABLED_WITH_VERIFIED_METHOD,
    owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
    owner_specification=None,
    intended_access_method="api",
    collection_mode="daily",
    evidence_state=EvidenceState(
        has_evidence=True,
        evidence_id="ev-001",
        evidence_status="current",
    ),
    enablement_state="enabled",
    evidence_record_id="ev-001",
    connector_profile_id="remote-ok-api",
    contract_test_record_id="test-001",
)
```

### Create Evidence Record

```python
evidence = AccessEvidenceRecord(
    evidence_id="ev-001",
    source_id="remote-ok",
    access_method="api",
    automation="allowed",
    redistribution=RedistributionGrant(
        permitted_fields=("title", "company", "location", "url"),
        commercial_use=True,
        aggregation=True,
    ),
    verified_at=datetime.now(),
    reviewer="reviewer@example.com",
    evidence_version="1.0",
    references=("https://remoteok.com/api",),
)
```

### Evaluate Evidence

```python
evaluation = evaluate_evidence(
    evidence=evidence,
    intended_method="api",
    intended_redistribution_fields=("title", "company", "url"),
)

if evaluation.can_enable:
    print("✅ Can enable source")
else:
    print(f"❌ Cannot enable: {evaluation.reason}")
```

### Create API Profile

```python
profile = APIConnectorProfile(
    profile_id="remote-ok-api",
    source_id="remote-ok",
    family="api",
    schema_version="1.0",
    access_method="api",
    pagination_strategy="page",
    base_url="https://remoteok.com",
    listing_endpoint="/api",
    results_path="$",  # JSONPath to results
    field_mapping={
        "position": "title",
        "company": "company",
        "location": "location",
        "url": "canonical_url",
    },
)
```

### Project Coverage Report

```python
# Create baseline from manifest
baseline = project_baseline_coverage(manifest, run_id="run-123")

# After execution, overlay results
results = {
    "remote-ok": SourceResultStatus(
        source_id="remote-ok",
        status="success",
        request_count=5,
        listing_count=100,
        canonical_count=95,
        pagination_completion="complete",
    ),
}

final_report = overlay_execution_results(
    baseline,
    results,
    selected_sources={"remote-ok"},
)

# Always has 53 rows
assert len(final_report.sources) == 53
```

## Validation Rules

### Manifest
- Must have exactly 53 entries
- Unique source IDs
- canada-job-bank-monthly-open-data MUST be DELEGATED to periodic-opportunity-source-coverage
- gupy-ats MUST be DELEGATED to company-career-portal-coverage
- linkedin MUST be PROHIBITED_EXCLUDED with explicit_zero_request=True
- naukri MUST be PROHIBITED_EXCLUDED with explicit_zero_request=True

### Source Coverage Entry
- ENABLED sources MUST have owned_category, evidence/profile/contract IDs
- DELEGATED sources MUST have owner_specification, NO owned_category, disabled
- Explicit zero-request MUST be PROHIBITED_EXCLUDED and disabled

### Evidence
- ENABLED sources need current evidence with matching method
- Evidence must permit intended redistribution fields
- Effective limits = strictest intersection of manifest/evidence/run

## Result Statuses

```python
# Execution results
"success"           # Completed successfully
"limited"           # Stopped at operating limit  
"incomplete"        # Stopped at failure before completion
"failed"            # Collection failed

# Barriers
"blocked"           # Stopped at login/CAPTCHA/paywall/bot challenge

# Policy outcomes
"not_selected"      # Not selected for run
"delegated"         # Delegated to other spec
"partner_only"      # Requires partner credential
"evidence_pending"  # Lacks current evidence
"excluded"          # Explicitly excluded (LinkedIn, Naukri)
"disabled_contract_unverified"  # Contract test not passing
```

## File Structure

```
job_aggregator/domain/
├── source_classification.py      # 36 tests
├── manifest.py                    # 40 tests
├── manifest_validation.py         # 14 tests
├── evidence.py                    # Models
├── connector_profiles.py          # Models
└── coverage_reporting.py          # Models
```

## Test Commands

```bash
# Run all domain tests
pytest tests/domain/ -v

# Run specific test file
pytest tests/domain/test_manifest.py -v

# Run all tests
pytest tests/ -v

# Check imports
python -c "from job_aggregator.domain import *"
```

## Documentation

- `SPEC_COMPLETION_SUMMARY.md` - Complete overview
- `GLOBAL_JOB_BOARD_CONNECTORS_COMPLETE.md` - Detailed spec
- `TASK_1.1_IMPLEMENTATION.md` - Classification implementation
- `TASK_1.2_GLOBAL_JOB_BOARDS.md` - Manifest implementation
- This file - Quick reference

---

**Status:** Specification COMPLETE, ready for implementation work
