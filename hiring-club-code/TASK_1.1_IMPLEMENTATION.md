# Task 1.1 Implementation Summary: Classification, Ownership, and Delegated-Reference Models

## Overview

Task 1.1 implements the classification, ownership, and delegated-reference models for the Global Job Board Connectors specification. These models establish the foundation for managing the 53-source candidate inventory with explicit classification rules, ownership boundaries, and hard exclusions.

## Implementation Details

### New Module: `job_aggregator/domain/source_classification.py`

This module defines the classification system, ownership boundaries, and delegated references for the tracked source inventory.

### Core Components

#### 1. **CandidateClassification Enum**

Defines exactly five classifications that can be assigned to any tracked source:

- `ENABLED_WITH_VERIFIED_METHOD`: Source has current evidence for automation and redistribution; executable
- `DELEGATED`: Source ownership belongs to another specification; non-executable
- `PARTNER_ONLY`: Requires approved commercial agreement or partner credential; non-executable
- `PROHIBITED_EXCLUDED`: Prohibited by policy, terms, or project decision; non-executable
- `EVIDENCE_PENDING_DISABLED`: Lacks current verified evidence for intended method; non-executable

**Key Properties:**
- Exactly one classification per source
- Classification determines executability
- Disjoint and complete coverage

#### 2. **OwnedSourceCategory Enum**

Defines seven categories for locally owned source candidates:

- `GLOBAL_JOB_BOARD`: Job boards publishing across multiple organizations/regions
- `AGGREGATOR`: Sources republishing jobs from multiple systems
- `PUBLIC_EMPLOYMENT_API`: Public APIs for external collection
- `FEED`: RSS, Atom, or documented public feeds
- `FREQUENT_GOVERNMENT_API`: Government APIs collected more than monthly
- `FREELANCE_PROJECT_API`: APIs with discrete public project postings
- `APPROVED_PUBLIC_BROWSER`: Public boards with explicit browser automation permission

**Key Properties:**
- Only locally owned sources have an owned category
- Delegated sources reference an owner specification instead
- Categories organize implementation but don't determine classification

#### 3. **SourceOwnership Model**

Tracks ownership assignment for each source candidate with built-in validation:

```python
@dataclass(frozen=True)
class SourceOwnership:
    source_id: str
    classification: CandidateClassification
    owned_category: OwnedSourceCategory | None
    owner_specification: str | None
```

**Validation Rules:**
- Delegated sources MUST have `owner_specification` and NO `owned_category`
- Enabled sources MUST have `owned_category` and NO `owner_specification`
- Prohibited/Partner-only sources MAY have neither
- Evidence-pending sources MAY have `owned_category` for future enablement

#### 4. **DelegatedSourceReference Model**

Represents sources managed by other specifications:

```python
@dataclass(frozen=True)
class DelegatedSourceReference:
    source_id: str
    display_name: str
    owner_specification: str
    delegation_rationale: str
    enablement_state: Literal["disabled"] = "disabled"
    explicit_zero_request: bool = False
```

**Key Properties:**
- Always disabled for delegated sources
- Non-executable (no connector profile)
- Reporting metadata, not runtime package dependencies
- Appear in manifest and coverage reports

**Examples:**
- Canada Job Bank monthly open data → `periodic-opportunity-source-coverage`
- Gupy ATS → `company-career-portal-coverage`

#### 5. **ExplicitZeroRequestSource Model**

Fixed exclusions that appear in manifest but never execute:

```python
@dataclass(frozen=True)
class ExplicitZeroRequestSource:
    source_id: str
    display_name: str
    exclusion_rationale: str
    classification: Literal[CandidateClassification.PROHIBITED_EXCLUDED]
    enablement_state: Literal["disabled"] = "disabled"
    explicit_zero_request: Literal[True] = True
```

**Fixed Hard Exclusions:**
- LinkedIn: `LINKEDIN_EXCLUSION`
- Naukri: `NAUKRI_EXCLUSION`

Both are stored in `HARD_EXCLUSIONS` registry and are non-overridable.

### Classification Logic

#### **classify_source_overlap()**

Applies documented overlap precedence rules to determine local ownership:

**Precedence Order:**
1. Company career portals/ATS → delegate to `company-career-portal-coverage`
2. Monthly datasets/periodic platforms → delegate to `periodic-opportunity-source-coverage`
3. Freelance with discrete public API → locally owned as `freelance_project_api`
4. Frequent government API (more than monthly) → locally owned as `frequent_government_api`
5. Otherwise → locally owned under appropriate category

**Returns:** `(is_locally_owned: bool, delegation_target: str | None)`

#### **validate_classification_disjoint()**

Validates that classification and ownership are consistent:
- Checks classification/ownership match
- Enforces delegation invariants
- Ensures enabled sources have categories
- Validates prohibited/excluded sources have neither category nor owner

### Helper Functions

- `is_hard_exclusion(source_id: str) -> bool`: Check if source is LinkedIn or Naukri
- `get_hard_exclusion(source_id: str) -> ExplicitZeroRequestSource | None`: Get hard exclusion record

## Testing

### Test Coverage: 36 tests, all passing

**Test Categories:**
1. **CandidateClassification tests** (2 tests)
   - All five classifications exist
   - String values match expected format

2. **OwnedSourceCategory tests** (1 test)
   - All seven categories exist

3. **SourceOwnership tests** (8 tests)
   - Enabled sources require owned_category
   - Enabled sources reject owner_specification
   - Delegated sources require owner_specification
   - Delegated sources reject owned_category
   - Prohibited sources can have no category
   - Evidence-pending can have category

4. **DelegatedSourceReference tests** (2 tests)
   - Valid reference creation
   - Always disabled state

5. **ExplicitZeroRequestSource tests** (4 tests)
   - Valid creation
   - LinkedIn hard exclusion exists
   - Naukri hard exclusion exists
   - Hard exclusions registry complete

6. **classify_source_overlap tests** (8 tests)
   - Company portal delegation
   - Monthly dataset delegation
   - Periodic platform delegation
   - Freelance with discrete API local ownership
   - Frequent government API local ownership
   - Precedence rules (portal > monthly > freelance)
   - Default local ownership

7. **validate_classification_disjoint tests** (5 tests)
   - Valid enabled source validation
   - Valid delegated source validation
   - Mismatched classification detection
   - Prohibited source validation
   - Partner-only source validation

8. **Helper function tests** (6 tests)
   - LinkedIn/Naukri identification
   - Other sources not identified
   - Hard exclusion retrieval
   - None for non-excluded sources

## Integration with Core Platform

### Exported from `job_aggregator.domain`:

```python
from job_aggregator.domain import (
    CandidateClassification,
    DelegatedSourceReference,
    ExplicitZeroRequestSource,
    HARD_EXCLUSIONS,
    LINKEDIN_EXCLUSION,
    NAUKRI_EXCLUSION,
    OwnedSourceCategory,
    SourceOwnership,
    classify_source_overlap,
    get_hard_exclusion,
    is_hard_exclusion,
    validate_classification_disjoint,
)
```

### Used By:
- Task 1.2: Immutable 53-candidate manifest (requires classification and ownership models)
- Task 2.1: Evidence-gated enablement (uses classification for policy decisions)
- Task 4.1: Coverage reporting (uses ownership and delegated references)

## Design Decisions

1. **Immutable Dataclasses**: All models use `frozen=True` for thread-safety and immutability
2. **Validation in `__post_init__`**: Structural invariants enforced at construction time
3. **Type Literals**: Use `Literal` types for fixed values (e.g., `enablement_state: Literal["disabled"]`)
4. **Explicit Enums**: String enums for clear serialization and debugging
5. **Separation of Concerns**: Classification logic separate from models for testability
6. **Non-Overridable Exclusions**: LinkedIn and Naukri defined as module-level constants

## Requirements Validated

This implementation validates the following requirements from the Global Job Board Connectors specification:

- **Requirement 1.1**: Connector subsystem owns connector requirements for named owned source candidates
- **Requirement 1.2**: Canada Job Bank classified as Delegated to periodic-opportunity-source-coverage
- **Requirement 1.3**: Gupy ATS classified as Delegated to company-career-portal-coverage
- **Requirement 1.4**: Company career portals assign ownership to company-career-portal-coverage
- **Requirement 1.5**: Monthly datasets assign ownership to periodic-opportunity-source-coverage
- **Requirement 1.6**: Periodic platforms assign ownership to periodic-opportunity-source-coverage
- **Requirement 1.7**: Delegated sources as non-executable entries
- **Requirement 1.8**: Freelance/periodic overlap classification
- **Requirement 1.9**: Government API/monthly dataset overlap classification
- **Requirement 4.1**: LinkedIn classified as Prohibited_Excluded
- **Requirement 4.2**: LinkedIn as Explicit_Zero_Request_Source
- **Requirement 4.3**: Naukri classified as Prohibited_Excluded
- **Requirement 4.4**: Naukri as Explicit_Zero_Request_Source

## Next Steps

Task 1.1 is complete. The implementation provides:
- ✅ All five candidate classifications
- ✅ Seven owned source categories
- ✅ Ownership model with validation
- ✅ Delegated reference model
- ✅ Explicit zero-request exclusions (LinkedIn, Naukri)
- ✅ Classification logic with overlap precedence
- ✅ Validation functions
- ✅ Comprehensive test coverage (36 tests)
- ✅ Full integration with domain module

Ready to proceed to Task 1.2: Implement the immutable 53-candidate manifest and schemas.
