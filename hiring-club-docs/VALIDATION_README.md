# Configuration Validation

This document describes the configuration validation system for the Global Job Aggregation Platform.

## Overview

The `validate_config.py` script performs static validation of configuration files before runtime, catching configuration errors early in the development and deployment pipeline.

## What It Validates

### 1. YAML Syntax
- Verifies both `sources.yaml` and `policies.yaml` are valid YAML
- Checks for basic structural requirements (must be dictionaries)
- Provides clear error messages for syntax issues

### 2. Source Configuration
- **Required fields**: `adapter`, `modes`, `enabled`
- **Valid modes**: `daily`, `monthly`, `company_ats`, `on_demand`
- **Excluded sources**: LinkedIn and Naukri cannot be configured
- **Field types**: Validates boolean for `enabled`, list for `modes`, etc.
- **Extraction profiles**: Validates format when specified

### 3. Policy Configuration
- **Required fields**: All eight required policy fields must be present
  - `classification`
  - `access_method`
  - `automation_permission`
  - `redistribution`
  - `evidence`
  - `operating_limits`
  - `enabled`
  - `policy_version`

- **Valid enum values**: 
  - classification: `permitted`, `disabled`, `excluded`, `unverified`
  - access_method: `public_api`, `public_rss`, `open_data`, `public_ats`, `permitted_browser`
  - automation_permission: `allowed`, `denied`, `conditional`
  - redistribution.status: `allowed`, `allowed_with_attribution`, `not_permitted`, `conditional`

- **Evidence requirements**:
  - `verified_at` must be valid YYYY-MM-DD date
  - `verified_by` must be non-empty string
  - Warns if `expiry_date` has passed
  - Warns if no URL reference provided

- **Operating limits validation**:
  - Checks numeric types and reasonable bounds
  - `requests_per_minute`: 1-1000
  - `max_pages`: 1-10000
  - `max_records`: 1-1000000
  - `concurrency`: 1-100
  - `retry_count`: 0-10
  - `backoff_initial_seconds`: 0.1-300
  - `backoff_max_seconds`: 1-3600
  - `timeout_seconds`: 1-3600
  - Validates `backoff_initial_seconds` ≤ `backoff_max_seconds`

### 4. Cross-Validation
- **Enabled sources must have policies**: Every source with `enabled: true` must have a corresponding policy entry
- **Policy-source consistency**: Warns when source is enabled but policy settings don't permit collection
- **Orphaned policies**: Warns about policy entries without corresponding sources

### 5. Boundary Enforcement
- **Excluded sources**: LinkedIn and Naukri are permanently excluded and cannot be configured
- **No policy bypasses**: Enabled sources must have properly configured policies that permit collection
- **Policy gate integrity**: Verifies no source can bypass policy enforcement

## Usage

### Basic Usage

```bash
# Validate default configuration files
python validate_config.py

# Validate specific configuration files
python validate_config.py --sources config/sources.yaml --policies config/policies.yaml

# Show help
python validate_config.py --help
```

### Exit Codes

- **0**: All validation checks passed
- **1**: One or more validation checks failed

### Output Format

The script produces a human-readable report with three sections:

1. **Sources Configuration Errors**: Issues with `sources.yaml`
2. **Policies Configuration Errors**: Issues with `policies.yaml`
3. **Warnings**: Non-critical issues that should be reviewed

Example output:

```
======================================================================
Configuration Validation Report
======================================================================

✓ All validation checks passed

✓ Sources configuration is valid

✓ Policies configuration is valid

Warnings (2):
----------------------------------------------------------------------
  ⚠ Policy 'example_daily_source' evidence has expired (expiry_date: 2025-01-15)
  ⚠ Policy 'example_greenhouse_company' evidence has expired (expiry_date: 2025-01-20)

======================================================================
Summary: PASSED
======================================================================
```

## Integration with CI/CD

The validation script is designed to run in CI/CD pipelines:

```yaml
# Example GitHub Actions workflow
- name: Validate Configuration
  run: python validate_config.py
  working-directory: ./hiring-club-code

# Example GitLab CI
validate_config:
  script:
    - cd hiring-club-code
    - python validate_config.py
  rules:
    - changes:
        - hiring-club-code/sources.yaml
        - hiring-club-code/policies.yaml
```

The script will:
- Exit with code 0 if validation passes
- Exit with code 1 if validation fails
- Print clear error messages to stdout

## Common Validation Errors

### LinkedIn/Naukri Configuration
```
✗ Source 'linkedin' is excluded and cannot be configured 
  (LinkedIn and Naukri are permanently excluded)
```
**Solution**: Remove LinkedIn and Naukri from configuration files. These sources are excluded by policy and cannot be overridden.

### Missing Required Fields
```
✗ Policy 'example_source' missing required field: evidence
```
**Solution**: Add all required policy fields. See the requirements section above.

### Policy Bypass Detected
```
✗ Policy bypass detected: Source 'test_source' is enabled but policy 
  does not fully permit collection
```
**Solution**: Ensure the policy has:
- `classification: permitted`
- `automation_permission: allowed`
- `redistribution.status` ≠ `not_permitted`
- `enabled: true`

### Invalid Date Format
```
✗ Policy 'example_source' evidence.verified_at has invalid date format: 2024/01/01
```
**Solution**: Use YYYY-MM-DD format: `2024-01-01`

### Enabled Source Without Policy
```
✗ Enabled source 'new_source' has no corresponding policy entry
```
**Solution**: Add a policy entry for the source or disable it in `sources.yaml`.

### Operating Limits Out of Bounds
```
⚠ Policy 'example_source' operating_limits.concurrency = 500 
  is outside recommended range [1, 100]
```
**Solution**: Review and adjust the operating limit to a reasonable value.

## Testing

Run the test suite to verify validation logic:

```bash
# Run all validation tests
python -m pytest test_validate_config.py -v

# Run specific test
python -m pytest test_validate_config.py::TestConfigValidator::test_linkedin_excluded -v
```

The test suite covers:
- Valid configuration acceptance
- YAML syntax error detection
- LinkedIn/Naukri exclusion enforcement
- Missing required field detection
- Invalid enum value detection
- Cross-validation checks
- Boundary enforcement
- Operating limits validation
- Evidence date validation
- Policy bypass detection

## Design Principles

1. **Fail Early**: Catch configuration errors before runtime
2. **Clear Messages**: Provide actionable error messages
3. **Graduated Severity**: Distinguish between errors (must fix) and warnings (should review)
4. **Policy First**: Enforce that policy gates cannot be bypassed
5. **Boundary Protection**: Ensure excluded sources remain excluded
6. **CI/CD Ready**: Exit codes and output format suitable for automation

## Related Requirements

This validation script implements checks for:

- **Requirement 3.6**: LinkedIn/Naukri exclusion enforcement
- **Requirement 9.1**: Enabled adapter set determined by configuration and policy
- **Requirement 9.5**: New adapters require policy entry and verification evidence

## Maintenance

When adding new configuration fields:

1. Add validation logic to the appropriate `_validate_*` method in `validate_config.py`
2. Add test cases to `test_validate_config.py`
3. Update this README with the new validation rules
4. Update example configuration files

When adding new enum values:

1. Update the enum class in `job_aggregator/domain/models.py`
2. Update the validation constants in `validate_config.py`
3. Add test cases for the new values
4. Update documentation
