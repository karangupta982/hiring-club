# Task 1.2 Implementation: Immutable 53-Candidate Manifest and Schemas

## Overview

Task 1.2 implements the immutable versioned manifest containing exactly 53 source candidates for the Global Job Board Connectors specification. Every candidate appears with one classification, evidence state, and complete reporting metadata whether enabled, delegated, or excluded.

## Implementation Details

### New Module: `job_aggregator/domain/manifest.py`

This module defines the data structures for the complete 53-source inventory, including:

### Core Components

#### 1. **OperatingLimits**

Verified source restrictions from evidence or provider terms:
- Request limits (per run, per minute, per hour, per day)
- Result limits (per request, per run, total)
- Time windows (date windows, lookback periods)
- Detail collection limits
- Concurrency limits
- Validation: all limits must be non-negative when present

#### 2. **CoverageDimension**

Source-provided partitions required to reach listings:
- Dimension types: page, cursor, location, category, date_range
- Required/optional flag
- Description

#### 3. **ConnectorCapabilities**

Capabilities supported by a source's connector profile:
- Pagination strategies (page, offset, cursor, next_link)
- Incremental collection (timestamp, checkpoint, feed_conditional)
- Detail collection (detail_endpoint, detail_page, listing_complete)
- Checkpoint/resume (cursor, page, timestamp, etag)
- Validation: strategy required when feature is supported

#### 4. **RedistributionScope**

Permitted redistribution behavior based on evidence review:
- Permitted/prohibited fields
- Attribution requirements
- Commercial use, aggregation, modifications permissions
- Validation: attribution requirement needs attribution text

#### 5. **EvidenceState**

Current evidence status for a source candidate:
- Evidence presence and ID
- Status: current, missing, expired, method_mismatch, redistribution_insufficient, unclear, denied
- Review dates (verified_at, review_due_at, reviewer)
- Version tracking
- Validation: has_evidence requires evidence_id

#### 6. **SourceCoverageEntry**

Single entry for one tracked source candidate containing:

**Identity:**
- source_id, display_name

**Classification and Ownership:**
- classification (one of five CandidateClassification values)
- owned_category (for locally owned sources)
- owner_specification (for delegated sources)

**Access and Collection:**
- intended_access_method (api, feed, permitted_browser)
- collection_mode (daily, on_demand, monthly)

**Evidence and Enablement:**
- evidence_state (EvidenceState)
- enablement_state (enabled/disabled)
- evidence_record_id, connector_profile_id, contract_test_record_id

**Constraints and Capabilities:**
- operating_limits (OperatingLimits)
- coverage_dimensions (tuple of CoverageDimension)
- capabilities (ConnectorCapabilities)
- redistribution_scope (RedistributionScope)

**Metadata:**
- classification_rationale
- evidence_review_date
- explicit_zero_request (for LinkedIn/Naukri)
- reporting_metadata (dict)

**Validation Rules:**
- Delegated sources MUST have owner_specification, NO owned_category, disabled state, NO profile
- Enabled sources MUST have owned_category, NO owner_specification, enabled state, evidence/profile/contract IDs
- Non-enabled sources MUST be disabled, NO profile
- Explicit zero-request sources MUST be PROHIBITED_EXCLUDED and disabled

#### 7. **ApprovedRemovalRecord**

Record of an approved source removal:
- source_id, removal_rationale
- approval_reference (ticket, PR, decision doc)
- effective_version (manifest version where removal takes effect)
- removed_at timestamp
- replacement_owner (if ownership transfers)
- Validation: requires rationale, approval reference, and effective version

#### 8. **CoverageManifest**

Immutable versioned manifest containing exactly 53 source candidates:

**Core Fields:**
- manifest_version
- previous_version
- published_at
- entries (tuple of exactly 53 SourceCoverageEntry)
- removal_records (tuple of ApprovedRemovalRecord)

**Validation Invariants:**
1. Exactly 53 entries
2. Unique source IDs
3. Fixed delegations validated:
   - canada-job-bank-monthly-open-data MUST be DELEGATED to periodic-opportunity-source-coverage
   - gupy-ats MUST be DELEGATED to company-career-portal-coverage
4. Hard exclusions validated:
   - linkedin MUST be PROHIBITED_EXCLUDED with explicit_zero_request=True
   - naukri MUST be PROHIBITED_EXCLUDED with explicit_zero_request=True

**Helper Methods:**
- `get_entry(source_id)` - Get entry by source ID
- `get_enabled_entries()` - Get all enabled entries
- `get_delegated_entries()` - Get all delegated entries
- `get_entries_by_classification(classification)` - Filter by classification

#### 9. **Canonical 53-Source Registry**

Fixed set of 53 source identifiers: `CANONICAL_SOURCE_IDS`

**Primary global, API, feed, and public candidates (1-20):**
remote-ok, remotive, himalayas, we-work-remotely, jobicy, working-nomads, arbeitnow, get-on-board, usajobs, reliefweb, jooble, careerjet, infojobs, reed, adzuna, findwork, freelancer-com, hacker-news-who-is-hiring, hh-ru, saramin

**Broader regional and public candidates (21-37):**
indeed, glassdoor, ziprecruiter, occ-mexico, stepstone, eures, welcome-to-the-jungle, seek, jobstreet, jobsdb, zhaopin, daijob, japan-dev, computrabajo, bayt, pnet, jobberman

**Startup, remote, and India-focused candidates (38-49):**
wellfound, work-at-a-startup, hiring-cafe, remote-co, flexjobs, foundit, shine, timesjobs, internshala, hirist, cutshort, instahyre

**Delegated and hard exclusions (50-53):**
canada-job-bank-monthly-open-data, gupy-ats, linkedin, naukri

**Validation Function:**
- `validate_manifest_completeness(manifest)` - Validates manifest contains exactly the canonical 53 sources

## Testing

### Test Coverage: 40 tests, all passing

**Test Categories:**

1. **OperatingLimits tests** (4 tests)
   - Valid limits creation
   - Zero limits allowed
   - Negative limits rejected
   - Empty limits allowed

2. **CoverageDimension tests** (2 tests)
   - Required dimension
   - Optional dimension

3. **ConnectorCapabilities tests** (4 tests)
   - Pagination capability with strategy
   - Pagination without strategy rejected
   - Incremental capability
   - Full capabilities

4. **RedistributionScope tests** (3 tests)
   - Full permission
   - Attribution required
   - Attribution without text rejected

5. **EvidenceState tests** (4 tests)
   - Current evidence
   - Missing evidence
   - Evidence without ID rejected
   - No evidence must be missing status

6. **SourceCoverageEntry tests** (8 tests)
   - Valid enabled entry
   - Enabled without category rejected
   - Enabled without evidence rejected
   - Valid delegated entry
   - Delegated without owner rejected
   - Delegated with category rejected
   - Explicit zero-request entry (LinkedIn/Naukri)
   - Explicit zero-request must be PROHIBITED_EXCLUDED

7. **ApprovedRemovalRecord tests** (3 tests)
   - Valid removal
   - Removal with replacement owner
   - Removal without rationale rejected

8. **CoverageManifest tests** (7 tests)
   - Valid manifest creation
   - Wrong entry count rejected
   - Duplicate IDs rejected
   - Fixed delegations validated
   - Get entry by ID
   - Get enabled entries
   - Get delegated entries

9. **Canonical Registry tests** (5 tests)
   - Registry has 53 sources
   - Registry includes delegations
   - Registry includes hard exclusions
   - Validate completeness success
   - Validate missing sources fails

## Integration with Domain Module

### Exported from `job_aggregator.domain`:

```python
from job_aggregator.domain import (
    ApprovedRemovalRecord,
    CANONICAL_SOURCE_IDS,
    ConnectorCapabilities,
    CoverageManifest,
    CoverageDimension,
    EvidenceState,
    ManifestOperatingLimits,  # aliased to avoid conflict with existing OperatingLimits
    RedistributionScope,
    SourceCoverageEntry,
    validate_manifest_completeness,
)
```

### Used By:
- Task 1.3: Manifest version and removal validation (builds on CoverageManifest)
- Task 2.1: Evidence-gated enablement (uses EvidenceState, SourceCoverageEntry)
- Task 4.1: Coverage reporting (uses entire manifest structure)

## Design Decisions

1. **Immutable Dataclasses**: All models use `frozen=True` for thread-safety and data integrity
2. **Structural Validation**: All invariants enforced in `__post_init__` at construction time
3. **Fixed Delegations**: Canada Job Bank and Gupy ATS are validated as DELEGATED
4. **Hard Exclusions**: LinkedIn and Naukri are validated as PROHIBITED_EXCLUDED with explicit_zero_request
5. **Canonical Registry**: 53-source set is a module-level constant that cannot be modified
6. **Helper Methods**: Convenience methods for filtering entries by classification
7. **Completeness Validation**: Separate function to validate manifest matches canonical registry

## Requirements Validated

This implementation validates the following requirements from the Global Job Board Connectors specification:

- **Requirement 2.1**: Maintain a versioned Coverage_Manifest
- **Requirement 2.2**: Include all 53 tracked source candidates
- **Requirement 2.3**: Include specific sources (Remote OK through Instahyre)
- **Requirement 2.4**: Include Canada Job Bank, Gupy ATS, LinkedIn, Naukri
- **Requirement 2.5**: Exactly one Source_Coverage_Entry per tracked candidate
- **Requirement 2.6**: Assign exactly one Candidate_Classification
- **Requirement 2.7**: Record all required fields
- **Requirement 2.8**: Delegated sources record owning specification
- **Requirement 2.15**: Delegated sources omit executable connector profile

## Next Steps

Task 1.2 is complete. The implementation provides:
- ✅ Immutable manifest with exactly 53 source candidates
- ✅ Complete coverage entry model with all required fields
- ✅ Fixed delegations (Canada Job Bank, Gupy ATS)
- ✅ Hard exclusions (LinkedIn, Naukri)
- ✅ Canonical 53-source registry
- ✅ Evidence state and redistribution scope models
- ✅ Operating limits and coverage dimensions
- ✅ Connector capabilities
- ✅ Removal record tracking
- ✅ Comprehensive validation
- ✅ 40 tests all passing
- ✅ Full integration with domain module

Ready to proceed to Task 1.3: Implement manifest version and removal validation.
