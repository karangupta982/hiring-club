# Task 10.2: Add Static Boundary and Policy Checks - COMPLETE

## Overview

Successfully implemented a comprehensive configuration validation script (`validate_config.py`) that performs pre-flight validation to catch configuration errors before runtime.

## Implementation

### Core Script: `validate_config.py`

A standalone Python script that validates configuration correctness with the following capabilities:

#### 1. Policy Validation
- ✅ All enabled sources have complete policies
- ✅ Required evidence fields present (verified_at, verified_by)
- ✅ LinkedIn/Naukri permanently excluded
- ✅ Redistribution permissions specified
- ✅ All required policy fields validated
- ✅ Evidence expiry dates checked
- ✅ Valid enum values enforced

#### 2. Configuration Validation
- ✅ YAML syntax correctness
- ✅ Required fields present (adapter, modes, enabled)
- ✅ Valid collection modes (daily, monthly, company_ats, on_demand)
- ✅ No orphaned references
- ✅ Type validation (booleans, lists, strings)
- ✅ Extraction profile format validation

#### 3. Boundary Validation
- ✅ No policy bypass mechanisms
- ✅ Excluded sources cannot be configured
- ✅ Enabled sources must have permissive policies
- ✅ Policy gate integrity verified
- ✅ Operating limits within bounds

#### 4. Operating Limits Validation
- ✅ Numeric type checks
- ✅ Reasonable bounds enforcement
  - requests_per_minute: 1-1000
  - max_pages: 1-10000
  - max_records: 1-1000000
  - concurrency: 1-100
  - retry_count: 0-10
  - backoff: 0.1-3600 seconds
  - timeout: 1-3600 seconds
- ✅ Backoff relationship validation (initial ≤ max)

#### 5. Cross-Validation
- ✅ Enabled sources have policies
- ✅ Policy-source consistency
- ✅ Orphaned policy detection
- ✅ Classification/permission alignment

## Features

### CLI Interface
```bash
# Default validation
python validate_config.py

# Custom paths
python validate_config.py --sources config/sources.yaml --policies config/policies.yaml

# Help
python validate_config.py --help
```

### Exit Codes
- **0**: All checks passed
- **1**: One or more validation failures

### Output Format
- Human-readable report
- Three sections: Sources Errors, Policies Errors, Warnings
- Clear error messages with context
- Summary status

### Standalone Operation
- Works with or without job_aggregator imports
- Fallback definitions for standalone execution
- Suitable for CI/CD pipelines

## Test Coverage

### Test Suite: `test_validate_config.py`

14 comprehensive tests covering:

1. ✅ Valid configuration acceptance
2. ✅ Missing files detection
3. ✅ Invalid YAML syntax detection
4. ✅ LinkedIn exclusion enforcement
5. ✅ Naukri exclusion enforcement
6. ✅ Missing required source fields
7. ✅ Invalid collection modes
8. ✅ Missing required policy fields
9. ✅ Enabled source without policy
10. ✅ Policy bypass detection
11. ✅ Operating limits bounds
12. ✅ Invalid backoff relationship
13. ✅ Evidence date format validation
14. ✅ Redistribution status validation

**All 14 tests pass** ✅

## Documentation

### VALIDATION_README.md

Complete documentation including:
- Overview of validation system
- Detailed validation rules
- Usage examples
- Exit codes and output format
- CI/CD integration examples
- Common validation errors and solutions
- Testing instructions
- Design principles
- Maintenance guidelines

## Validation Against Requirements

### Requirement 3.6
✅ **LinkedIn/Naukri Exclusion**: The script enforces that LinkedIn and Naukri:
- Cannot be configured in sources.yaml
- Cannot have policies in policies.yaml (or must be properly excluded)
- Are detected and rejected with clear error messages
- Cannot bypass exclusion through any configuration mechanism

### Requirement 9.1
✅ **Adapter Enablement**: The script validates that:
- Enabled sources have corresponding policies
- Policies have required fields (classification, automation, redistribution)
- Policy gate integrity is maintained
- No policy bypass mechanisms exist

### Requirement 9.5
✅ **New Adapter Requirements**: The script enforces that:
- All enabled sources must have policy entries
- Policy entries must include evidence (url, verified_at, verified_by)
- Evidence verification dates are valid
- Redistribution permissions are specified

## Example Validation Output

### Successful Validation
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

### Failed Validation
The script provides detailed error messages for:
- Excluded source configuration attempts
- Missing required fields
- Invalid enum values
- Policy bypass attempts
- Out-of-bounds operating limits
- Invalid date formats
- Cross-validation failures

## CI/CD Integration

The script is designed for automated pipeline use:

```yaml
# Example GitHub Actions
- name: Validate Configuration
  run: python validate_config.py
  working-directory: ./hiring-club-code

# Example GitLab CI
validate_config:
  script:
    - cd hiring-club-code
    - python validate_config.py
```

## Key Design Decisions

1. **Standalone Script**: Can run with or without full platform imports
2. **Clear Exit Codes**: 0 for success, 1 for failure (CI/CD friendly)
3. **Graduated Severity**: Errors (must fix) vs Warnings (should review)
4. **Comprehensive Validation**: Syntax, semantics, boundaries, and cross-validation
5. **Actionable Messages**: Each error explains what's wrong and how to fix it
6. **Policy First**: Enforces that policy gates cannot be bypassed
7. **Test Coverage**: 14 tests ensure validation logic is correct

## Files Created

1. **validate_config.py** (495 lines)
   - ConfigValidator class
   - ValidationResult and ValidationReport dataclasses
   - Comprehensive validation methods
   - CLI interface with argparse
   - Fallback definitions for standalone use

2. **test_validate_config.py** (636 lines)
   - 14 test cases covering all validation scenarios
   - Uses pytest framework
   - Temporary file handling with tempfile
   - 100% test pass rate

3. **VALIDATION_README.md** (267 lines)
   - Complete documentation
   - Usage examples
   - Common errors and solutions
   - CI/CD integration guide
   - Maintenance guidelines

## Verification

### Manual Testing
✅ Script runs successfully on valid configuration
✅ Script detects and reports all categories of errors
✅ Script generates appropriate exit codes
✅ Help output displays correctly

### Automated Testing
✅ All 14 test cases pass
✅ Test coverage includes all major validation paths
✅ Tests use temporary files for isolation
✅ Tests verify both errors and warnings

## Summary

Task 10.2 is **COMPLETE**. The validation script successfully:

- ✅ Validates YAML syntax correctness
- ✅ Enforces policy completeness for all enabled sources
- ✅ Prevents LinkedIn/Naukri configuration
- ✅ Detects policy bypass attempts
- ✅ Validates operating limits within bounds
- ✅ Performs cross-validation between sources and policies
- ✅ Provides clear, actionable error messages
- ✅ Exits with appropriate codes for CI/CD
- ✅ Has comprehensive test coverage
- ✅ Includes complete documentation

The script is ready for integration into CI/CD pipelines and development workflows to catch configuration errors before runtime.
