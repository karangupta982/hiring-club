# Task 1.3 Implementation Summary

## Task Description
Add versioned registry and findings schemas with configuration loaders

**Requirements:** 3.1, 3.6, 9.1, 9.2, 9.4, 9.5

## Implementation Details

### Files Created

1. **`job_aggregator/adapters/yaml_registry.py`** (624 lines)
   - `YamlSourceRegistry`: Loads source configuration from YAML
   - `YamlPolicyRegistry`: Loads access policies from YAML with policy evaluation
   - Both implement the respective Protocol interfaces from `job_aggregator.ports.registry`

2. **`example_sources.yaml`** (45 lines)
   - Example source configuration showing all supported fields
   - Demonstrates daily, monthly, company_ats, on_demand modes
   - Shows extraction profile support

3. **`example_policies.yaml`** (223 lines)
   - Example policy configuration with comprehensive documentation
   - Shows all required and optional fields
   - Includes examples of different policy classifications
   - Documents that all examples are disabled pending real verification

4. **`tests/adapters/test_yaml_registry.py`** (810 lines)
   - Comprehensive test suite with 23 test cases
   - Tests for both source and policy registries
   - Covers validation, error handling, and policy evaluation

### Files Modified

1. **`job_aggregator/adapters/__init__.py`**
   - Exported `YamlSourceRegistry` and `YamlPolicyRegistry`

2. **`job_aggregator/domain/constants.py`**
   - Added missing reason codes: `POLICY_DISABLED`, `EXCLUDED_SOURCE`, `EVIDENCE_INVALID`, `PERMITTED`

3. **`pyproject.toml`**
   - Added `pyyaml>=6.0` as a dependency

## Key Features Implemented

### 1. Source Configuration Loading
- Loads sources from YAML with schema validation
- Validates required fields: `adapter`, `modes`, `enabled`
- Supports optional fields: `extraction_profile`, `metadata`
- Validates collection modes against enum values
- Provides helpful error messages for misconfigurations

### 2. Policy Configuration Loading
- Loads policies from YAML with comprehensive validation
- **Required fields enforced:**
  - `classification` (permitted/disabled/excluded/unverified)
  - `access_method` (public_api/public_rss/open_data/public_ats/permitted_browser)
  - `automation_permission` (allowed/denied/conditional)
  - `redistribution` with status and optional field restrictions
  - `evidence` with `verified_at`, `verified_by` (URL optional but recommended)
  - `operating_limits` (all fields have sensible defaults)
  - `enabled` boolean flag
  - `policy_version` string

### 3. Fixed Excluded Sources
- **LinkedIn and Naukri are automatically added as excluded sources**
- Cannot be overridden by configuration files
- Always return `EXCLUDE` outcome on policy evaluation
- Classification: `EXCLUDED`
- Automation: `DENIED`
- Redistribution: `NOT_PERMITTED`
- Enabled: `False`

### 4. Policy Evaluation
The `evaluate()` method checks policies in this order:
1. **Excluded sources** → `EXCLUDE` outcome
2. **Classification** must be `PERMITTED`
3. **Automation** must be `ALLOWED`
4. **Redistribution** must not be `NOT_PERMITTED`
5. **Enabled** flag must be `True`
6. **Evidence** must be valid (has verified_at and verified_by)

Returns `PolicyDecision` with:
- `outcome`: PERMIT, SKIP, EXCLUDE, or BLOCK
- `reason_code`: Machine-readable reason
- `policy_version`: Policy version used
- `evidence_reference`: URL to evidence (if available)

### 5. Configuration-Driven Extraction Profiles
- Sources can specify an `extraction_profile` field
- Enables adapter registration without code changes
- Supports versioned field mapping configurations
- Profile name stored in `SourceDefinition.extraction_profile`

### 6. Operating Limits with Defaults
Operating limits support:
- `requests_per_minute`: Optional rate limit
- `max_pages`: Optional pagination limit
- `max_records`: Optional record count limit
- `concurrency`: Default 1
- `retry_count`: Default 3
- `backoff_initial_seconds`: Default 2.0
- `backoff_max_seconds`: Default 30.0
- `timeout_seconds`: Default 30.0

### 7. Redistribution Policy
Detailed redistribution control:
- `status`: allowed/allowed_with_attribution/not_permitted/conditional
- `allowed_fields`: Optional tuple of field names (None = all allowed)
- `attribution_text`: Optional attribution message
- `attribution_url`: Optional source URL
- `license`: Optional license identifier
- `obligations`: Optional tuple of downstream obligations

## Test Coverage

**23 tests covering:**

### Source Registry Tests (8 tests)
- Valid source loading
- Get source by ID
- Missing config file error
- Invalid YAML syntax error
- Missing 'sources' key error
- Missing required fields error
- Invalid collection mode error
- Optional fields with defaults

### Policy Registry Tests (15 tests)
- Valid policy loading with all fields
- Excluded sources automatically added (LinkedIn, Naukri)
- Cannot override excluded sources
- Get policy by ID
- Missing required policy fields
- Missing evidence required fields
- Invalid date format in evidence
- Policy evaluation: permitted source
- Policy evaluation: excluded sources
- Policy evaluation: disabled policy
- Policy evaluation: automation denied
- Policy evaluation: redistribution denied
- Policy evaluation: unverified classification
- Optional evidence URL handling
- Operating limits with defaults

## Validation Rules

### Source Configuration
- Source ID must be non-empty and alphanumeric with underscores/hyphens
- Must have `adapter`, `modes`, `enabled` fields
- Modes must be valid `CollectionMode` enum values
- Extraction profile is optional

### Policy Configuration
- Cannot configure LinkedIn or Naukri (raises error)
- Must have all 8 required top-level fields
- Evidence must have `verified_at` (YYYY-MM-DD) and `verified_by`
- Dates can be date objects or YYYY-MM-DD strings
- Operating limits use sensible defaults for missing values
- Redistribution status is required

## Compliance with Requirements

### Requirement 3.1
✅ Access_Policy_Registry records access method, automation permission, redistribution permission, verification evidence, verification date, operating limits, and enablement status

### Requirement 3.6
✅ LinkedIn and Naukri are classified as Excluded_Sources and collection is rejected

### Requirement 9.1
✅ Platform determines enabled Adapter_Set from source configuration and Access_Policy_Registry

### Requirement 9.2
✅ Access_Policy_Registry supports updating affected source without changes to unrelated adapters

### Requirement 9.4
✅ Sources support configuration-defined extraction via extraction_profile field

### Requirement 9.5
✅ New adapters require policy entry and verification evidence before enablement (enforced by validation)

## Usage Example

```python
from pathlib import Path
from job_aggregator.adapters import YamlSourceRegistry, YamlPolicyRegistry

# Load sources
source_registry = YamlSourceRegistry(Path("example_sources.yaml"))
sources = source_registry.load_sources()
daily_source = source_registry.get_source("example_daily_api")

# Load policies
policy_registry = YamlPolicyRegistry(Path("example_policies.yaml"))
policies = policy_registry.load_policies()

# Evaluate a policy
policy = policy_registry.get_policy("example_daily_api")
decision = policy_registry.evaluate("example_daily_api", policy)

if decision.outcome == PolicyOutcome.PERMIT:
    print(f"Collection permitted for {decision.source_id}")
    print(f"Evidence: {decision.evidence_reference}")
else:
    print(f"Collection not permitted: {decision.reason_code}")

# Check excluded sources
linkedin_policy = policy_registry.get_policy("linkedin")
linkedin_decision = policy_registry.evaluate("linkedin", linkedin_policy)
assert linkedin_decision.outcome == PolicyOutcome.EXCLUDE
```

## Next Steps

This implementation provides the foundation for:
1. **Task 2.1**: Policy-gated adapter enablement can now use these registries
2. **Task 2.2**: Mode-aware run planning can load sources by mode
3. **Task 10.1**: Composition root can inject these registries into application services

The registries are production-ready and can be extended with:
- Schema version migration logic
- Policy expiry date enforcement
- Audit logging of policy decisions
- Caching for performance optimization
