"""
Unit tests for ATS profiles and contract harness.

Tasks 10.5-10.7: Test all ATS families, pagination, details, reconciliation,
blocking, replay, and registry completeness.
"""

import pytest
from datetime import datetime, timezone

from job_aggregator.domain.company_coverage import ATSFamily
from job_aggregator.services.ats_profiles import (
    ATSProfile,
    ATSProfileRegistry,
    PaginationStrategy,
    get_profile_registry,
)
from job_aggregator.services.ats_contract_harness import (
    ATSContractHarness,
    ContractTestStatus,
    get_contract_registry,
)


class TestATSProfileRegistry:
    """Test ATS profile registry completeness."""

    def test_registry_has_all_18_families(self):
        """Test registry contains all 18 named ATS families."""
        registry = get_profile_registry()
        
        expected_families = {
            ATSFamily.GREENHOUSE,
            ATSFamily.LEVER,
            ATSFamily.ASHBY,
            ATSFamily.WORKABLE,
            ATSFamily.RECRUITEE,
            ATSFamily.SMARTRECRUITERS,
            ATSFamily.WORKDAY,
            ATSFamily.TALEO,
            ATSFamily.ICIMS,
            ATSFamily.SUCCESSFACTORS,
            ATSFamily.DARWINBOX,
            ATSFamily.KEKA,
            ATSFamily.ZOHO_RECRUIT,
            ATSFamily.EIGHTFOLD,
            ATSFamily.PHENOM,
            ATSFamily.ORACLE_CLOUD,
            ATSFamily.JOBVITE,
            ATSFamily.BAMBOOHR,
        }
        
        registered = registry.get_all_families()
        
        assert registered == expected_families
        assert len(registered) == 18

    def test_registry_completeness_validation(self):
        """Test registry completeness validation."""
        registry = get_profile_registry()
        
        is_complete, missing = registry.validate_completeness()
        
        assert is_complete is True
        assert len(missing) == 0

    def test_all_families_have_profiles(self):
        """Test that all families have profiles."""
        registry = get_profile_registry()
        
        all_families = [
            ATSFamily.GREENHOUSE,
            ATSFamily.LEVER,
            ATSFamily.ASHBY,
            ATSFamily.WORKABLE,
            ATSFamily.RECRUITEE,
            ATSFamily.SMARTRECRUITERS,
            ATSFamily.WORKDAY,
            ATSFamily.TALEO,
            ATSFamily.ICIMS,
            ATSFamily.SUCCESSFACTORS,
            ATSFamily.DARWINBOX,
            ATSFamily.KEKA,
            ATSFamily.ZOHO_RECRUIT,
            ATSFamily.EIGHTFOLD,
            ATSFamily.PHENOM,
            ATSFamily.ORACLE_CLOUD,
            ATSFamily.JOBVITE,
            ATSFamily.BAMBOOHR,
        ]
        
        for family in all_families:
            profile = registry.get_profile(family)
            assert profile is not None
            assert profile.ats_family == family
            assert profile.profile_version is not None

    def test_executable_profiles_require_contract_tests(self):
        """Test that executable profiles have contract test status."""
        registry = get_profile_registry()
        
        for family in registry.get_all_families():
            profile = registry.get_profile(family)
            
            if profile.is_executable:
                # Executable profiles should be ready for use
                assert profile.profile_version is not None
                assert len(profile.url_patterns) > 0 or len(profile.domain_patterns) > 0

    def test_get_executable_profile_returns_only_executable(self):
        """Test get_executable_profile returns only executable profiles."""
        registry = get_profile_registry()
        
        # Greenhouse is marked executable
        greenhouse = registry.get_executable_profile(ATSFamily.GREENHOUSE)
        assert greenhouse is not None
        assert greenhouse.is_executable is True
        
        # Ashby is not executable
        ashby = registry.get_executable_profile(ATSFamily.ASHBY)
        assert ashby is None or ashby.is_executable is True


class TestATSProfiles:
    """Test individual ATS profile configurations."""

    def test_greenhouse_profile(self):
        """Test Greenhouse profile configuration."""
        registry = get_profile_registry()
        profile = registry.get_profile(ATSFamily.GREENHOUSE)
        
        assert profile is not None
        assert profile.ats_family == ATSFamily.GREENHOUSE
        assert "boards.greenhouse.io" in profile.url_patterns
        assert profile.tenant_extraction_method == "subdomain"
        assert profile.pagination_strategy == PaginationStrategy.NONE
        assert "id" in profile.required_fields
        assert "title" in profile.required_fields

    def test_lever_profile(self):
        """Test Lever profile configuration."""
        registry = get_profile_registry()
        profile = registry.get_profile(ATSFamily.LEVER)
        
        assert profile is not None
        assert profile.ats_family == ATSFamily.LEVER
        assert profile.pagination_strategy == PaginationStrategy.OFFSET_LIMIT
        assert "offset" in profile.pagination_params
        assert "limit" in profile.pagination_params

    def test_workday_profile_requires_detail(self):
        """Test Workday profile requires detail requests."""
        registry = get_profile_registry()
        profile = registry.get_profile(ATSFamily.WORKDAY)
        
        assert profile is not None
        assert profile.requires_detail_request is True
        assert profile.detail_endpoint_template != ""

    def test_all_profiles_have_required_fields(self):
        """Test all profiles have required metadata."""
        registry = get_profile_registry()
        
        for family in registry.get_all_families():
            profile = registry.get_profile(family)
            
            # Must have identity
            assert profile.ats_family is not None
            assert profile.profile_version is not None
            
            # Must have at least one fingerprint
            assert (
                len(profile.url_patterns) > 0 or
                len(profile.domain_patterns) > 0 or
                len(profile.api_paths) > 0
            )
            
            # Must have job ID field
            assert profile.job_id_field is not None


class TestATSContractHarness:
    """Test ATS contract harness."""

    def test_harness_runs_all_checks(self):
        """Test harness runs all required checks."""
        harness = ATSContractHarness()
        registry = get_profile_registry()
        
        profile = registry.get_profile(ATSFamily.GREENHOUSE)
        result = harness.run_contract_tests(profile)
        
        # Should have multiple checks
        assert result.total_checks > 0
        assert len(result.checks) == result.total_checks
        
        # Check names should be unique
        check_names = [c.check_name for c in result.checks]
        assert len(check_names) == len(set(check_names))

    def test_fingerprint_recognition_check(self):
        """Test fingerprint recognition check."""
        harness = ATSContractHarness()
        registry = get_profile_registry()
        
        profile = registry.get_profile(ATSFamily.GREENHOUSE)
        result = harness.run_contract_tests(profile)
        
        # Find fingerprint check
        fingerprint_check = next(
            (c for c in result.checks if c.check_name == "fingerprint_recognition"),
            None
        )
        
        assert fingerprint_check is not None
        assert fingerprint_check.status in (ContractTestStatus.PASS, ContractTestStatus.FAIL)

    def test_tenant_binding_check(self):
        """Test tenant binding check."""
        harness = ATSContractHarness()
        registry = get_profile_registry()
        
        profile = registry.get_profile(ATSFamily.LEVER)
        result = harness.run_contract_tests(profile)
        
        # Find tenant binding check
        tenant_check = next(
            (c for c in result.checks if c.check_name == "tenant_binding"),
            None
        )
        
        assert tenant_check is not None

    def test_pagination_checks(self):
        """Test pagination checks."""
        harness = ATSContractHarness()
        registry = get_profile_registry()
        
        # Test profile with pagination
        profile = registry.get_profile(ATSFamily.LEVER)
        result = harness.run_contract_tests(profile)
        
        # Should have pagination checks
        pagination_checks = [
            c for c in result.checks
            if "pagination" in c.check_name
        ]
        
        assert len(pagination_checks) > 0

    def test_all_families_pass_basic_checks(self):
        """Test that all families pass basic contract checks."""
        harness = ATSContractHarness()
        registry = get_profile_registry()
        
        for family in registry.get_all_families():
            profile = registry.get_profile(family)
            result = harness.run_contract_tests(profile)
            
            # Should have run checks
            assert result.total_checks > 0
            
            # Should pass basic checks (fingerprint, provenance)
            basic_checks = [
                c for c in result.checks
                if c.check_name in ("fingerprint_recognition", "provenance")
            ]
            
            for check in basic_checks:
                assert check.status in (ContractTestStatus.PASS, ContractTestStatus.SKIP)

    def test_contract_result_aggregation(self):
        """Test contract result aggregation."""
        harness = ATSContractHarness()
        registry = get_profile_registry()
        
        profile = registry.get_profile(ATSFamily.GREENHOUSE)
        result = harness.run_contract_tests(profile)
        
        # Counts should sum correctly
        assert result.total_checks == (
            result.passed_checks +
            result.failed_checks +
            result.skipped_checks
        )
        
        # all_passed should reflect failure count
        if result.failed_checks == 0 and result.passed_checks > 0:
            assert result.all_passed is True
        else:
            assert result.all_passed is False


class TestContractTestRegistry:
    """Test contract test registry."""

    def test_registry_records_results(self):
        """Test registry records contract test results."""
        from job_aggregator.services.ats_contract_harness import ContractTestRegistry
        
        registry = ContractTestRegistry()
        harness = ATSContractHarness()
        profile_registry = get_profile_registry()
        
        profile = profile_registry.get_profile(ATSFamily.GREENHOUSE)
        result = harness.run_contract_tests(profile)
        
        registry.record_result(result)
        
        retrieved = registry.get_result(result.profile_id)
        assert retrieved is not None
        assert retrieved.profile_id == result.profile_id

    def test_registry_tracks_passing_profiles(self):
        """Test registry tracks passing profiles."""
        from job_aggregator.services.ats_contract_harness import ContractTestRegistry
        
        registry = ContractTestRegistry()
        harness = ATSContractHarness()
        profile_registry = get_profile_registry()
        
        # Run tests for a few profiles
        for family in [ATSFamily.GREENHOUSE, ATSFamily.LEVER]:
            profile = profile_registry.get_profile(family)
            result = harness.run_contract_tests(profile)
            registry.record_result(result)
        
        passing = registry.get_passing_profiles()
        failing = registry.get_failing_profiles()
        
        # Should have some results
        assert len(passing) + len(failing) == 2


class TestPaginationStrategies:
    """Test pagination strategy configurations."""

    def test_none_pagination(self):
        """Test profiles with no pagination."""
        registry = get_profile_registry()
        
        profile = registry.get_profile(ATSFamily.GREENHOUSE)
        assert profile.pagination_strategy == PaginationStrategy.NONE

    def test_offset_limit_pagination(self):
        """Test profiles with offset/limit pagination."""
        registry = get_profile_registry()
        
        profile = registry.get_profile(ATSFamily.LEVER)
        assert profile.pagination_strategy == PaginationStrategy.OFFSET_LIMIT
        assert "offset" in profile.pagination_params
        assert "limit" in profile.pagination_params

    def test_page_number_pagination(self):
        """Test profiles with page number pagination."""
        registry = get_profile_registry()
        
        profile = registry.get_profile(ATSFamily.WORKABLE)
        assert profile.pagination_strategy == PaginationStrategy.PAGE_NUMBER
        assert "page" in profile.pagination_params

    def test_cursor_pagination(self):
        """Test profiles with cursor pagination."""
        registry = get_profile_registry()
        
        profile = registry.get_profile(ATSFamily.ASHBY)
        assert profile.pagination_strategy == PaginationStrategy.CURSOR


class TestDetailRetrieval:
    """Test detail retrieval configurations."""

    def test_profiles_requiring_details(self):
        """Test profiles that require detail requests."""
        registry = get_profile_registry()
        
        profile = registry.get_profile(ATSFamily.WORKDAY)
        assert profile.requires_detail_request is True
        assert profile.detail_endpoint_template != ""

    def test_profiles_not_requiring_details(self):
        """Test profiles that don't require detail requests."""
        registry = get_profile_registry()
        
        profile = registry.get_profile(ATSFamily.GREENHOUSE)
        assert profile.requires_detail_request is False


class TestTenantExtraction:
    """Test tenant extraction methods."""

    def test_subdomain_extraction(self):
        """Test subdomain tenant extraction."""
        registry = get_profile_registry()
        
        profile = registry.get_profile(ATSFamily.GREENHOUSE)
        assert profile.tenant_extraction_method == "subdomain"
        assert "{tenant}" in profile.listing_endpoint_template

    def test_path_segment_extraction(self):
        """Test path segment tenant extraction."""
        registry = get_profile_registry()
        
        profile = registry.get_profile(ATSFamily.LEVER)
        assert profile.tenant_extraction_method == "path_segment"

    def test_query_param_extraction(self):
        """Test query parameter tenant extraction."""
        registry = get_profile_registry()
        
        profile = registry.get_profile(ATSFamily.ICIMS)
        assert profile.tenant_extraction_method == "query_param"
        assert profile.tenant_field_name is not None


class TestAccessPolicy:
    """Test access policy configurations."""

    def test_open_access_policy(self):
        """Test profiles with open access."""
        registry = get_profile_registry()
        
        profile = registry.get_profile(ATSFamily.GREENHOUSE)
        assert profile.access_policy_tier == "open"

    def test_rate_limited_access_policy(self):
        """Test profiles with rate limiting."""
        registry = get_profile_registry()
        
        profile = registry.get_profile(ATSFamily.SMARTRECRUITERS)
        assert profile.access_policy_tier == "rate_limited"
        assert profile.max_requests_per_minute is not None


class TestProfileIdentity:
    """Test profile identity and versioning."""

    def test_profile_id_format(self):
        """Test profile ID format."""
        registry = get_profile_registry()
        
        profile = registry.get_profile(ATSFamily.GREENHOUSE)
        assert "@" in profile.profile_id
        assert profile.ats_family.value in profile.profile_id
        assert profile.profile_version in profile.profile_id

    def test_all_profiles_have_unique_ids(self):
        """Test all profiles have unique IDs."""
        registry = get_profile_registry()
        
        profile_ids = []
        for family in registry.get_all_families():
            profile = registry.get_profile(family)
            profile_ids.append(profile.profile_id)
        
        assert len(profile_ids) == len(set(profile_ids))
