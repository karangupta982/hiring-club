"""Tests for domain validation functions."""

from datetime import date

import pytest

from job_aggregator.domain import (
    AccessMethod,
    AccessPolicy,
    AutomationPermission,
    CollectionMode,
    CompanyEntry,
    InvalidCompanyEntryError,
    InvalidConfigurationError,
    PolicyClassification,
    PolicyEvidence,
    RedistributionPolicy,
    RedistributionStatus,
    SourceDefinition,
    enforce_exclusion,
    is_excluded_source,
    is_mode_compatible,
    is_policy_permitted,
    is_safe_redirect,
    normalize_company_name,
    validate_company_entry,
    validate_source_id,
    ExcludedSourceError,
    OperatingLimits,
)


class TestSourceIdValidation:
    """Test source ID validation."""
    
    def test_valid_source_id(self):
        """Valid source IDs pass validation."""
        validate_source_id("example_source")
        validate_source_id("example-source")
        validate_source_id("example_source_123")
        # No exception raised
        
    def test_empty_source_id(self):
        """Empty source ID raises error."""
        with pytest.raises(InvalidConfigurationError):
            validate_source_id("")
            
    def test_invalid_characters(self):
        """Source ID with special characters raises error."""
        with pytest.raises(InvalidConfigurationError):
            validate_source_id("example@source")


class TestExcludedSources:
    """Test excluded source handling."""
    
    def test_linkedin_is_excluded(self):
        """LinkedIn is in the exclusion list."""
        assert is_excluded_source("linkedin")
        assert is_excluded_source("LinkedIn")
        assert is_excluded_source("LINKEDIN")
        
    def test_naukri_is_excluded(self):
        """Naukri is in the exclusion list."""
        assert is_excluded_source("naukri")
        assert is_excluded_source("Naukri")
        
    def test_normal_source_not_excluded(self):
        """Normal sources are not excluded."""
        assert not is_excluded_source("example_source")
        
    def test_enforce_exclusion_raises_for_linkedin(self):
        """Enforcing exclusion raises for LinkedIn."""
        with pytest.raises(ExcludedSourceError) as exc_info:
            enforce_exclusion("linkedin")
        assert exc_info.value.reason_code == "source_excluded"
        
    def test_enforce_exclusion_passes_for_normal_source(self):
        """Enforcing exclusion passes for normal sources."""
        enforce_exclusion("example_source")
        # No exception


class TestModeCompatibility:
    """Test mode compatibility checking."""
    
    def test_source_supports_mode(self):
        """Source with mode in list is compatible."""
        source = SourceDefinition(
            source_id="test",
            adapter_id="test",
            modes=(CollectionMode.DAILY, CollectionMode.MONTHLY),
            enabled=True
        )
        
        assert is_mode_compatible(source, CollectionMode.DAILY)
        assert is_mode_compatible(source, CollectionMode.MONTHLY)
        
    def test_source_does_not_support_mode(self):
        """Source without mode in list is not compatible."""
        source = SourceDefinition(
            source_id="test",
            adapter_id="test",
            modes=(CollectionMode.DAILY,),
            enabled=True
        )
        
        assert not is_mode_compatible(source, CollectionMode.ON_DEMAND)


class TestPolicyPermission:
    """Test policy permission checking."""
    
    def test_permitted_policy(self):
        """Policy with all permissions is permitted."""
        policy = AccessPolicy(
            source_id="test",
            classification=PolicyClassification.PERMITTED,
            access_method=AccessMethod.PUBLIC_API,
            automation_permission=AutomationPermission.ALLOWED,
            redistribution=RedistributionPolicy(
                status=RedistributionStatus.ALLOWED
            ),
            evidence=PolicyEvidence(
                url="https://example.com",
                verified_at=date(2026, 1, 1),
                verified_by="reviewer"
            ),
            operating_limits=OperatingLimits(),
            enabled=True,
            policy_version="1.0"
        )
        
        assert is_policy_permitted(policy)
        
    def test_disabled_policy_not_permitted(self):
        """Disabled policy is not permitted."""
        policy = AccessPolicy(
            source_id="test",
            classification=PolicyClassification.PERMITTED,
            access_method=AccessMethod.PUBLIC_API,
            automation_permission=AutomationPermission.ALLOWED,
            redistribution=RedistributionPolicy(
                status=RedistributionStatus.ALLOWED
            ),
            evidence=PolicyEvidence(
                url="https://example.com",
                verified_at=date(2026, 1, 1),
                verified_by="reviewer"
            ),
            operating_limits=OperatingLimits(),
            enabled=False,  # Disabled
            policy_version="1.0"
        )
        
        assert not is_policy_permitted(policy)
        
    def test_automation_denied_not_permitted(self):
        """Policy with denied automation is not permitted."""
        policy = AccessPolicy(
            source_id="test",
            classification=PolicyClassification.PERMITTED,
            access_method=AccessMethod.PUBLIC_API,
            automation_permission=AutomationPermission.DENIED,  # Denied
            redistribution=RedistributionPolicy(
                status=RedistributionStatus.ALLOWED
            ),
            evidence=PolicyEvidence(
                url="https://example.com",
                verified_at=date(2026, 1, 1),
                verified_by="reviewer"
            ),
            operating_limits=OperatingLimits(),
            enabled=True,
            policy_version="1.0"
        )
        
        assert not is_policy_permitted(policy)


class TestCompanyValidation:
    """Test company entry validation."""
    
    def test_valid_company_entry(self):
        """Valid company entry passes validation."""
        entry = CompanyEntry(
            company_name="Example Corp",
            careers_url="https://example.com/careers",
            source_hint=None,
            source_line_number=1
        )
        validate_company_entry(entry)
        # No exception
        
    def test_empty_company_name(self):
        """Empty company name raises error."""
        entry = CompanyEntry(
            company_name="",
            careers_url=None,
            source_hint=None,
            source_line_number=1
        )
        with pytest.raises(InvalidCompanyEntryError):
            validate_company_entry(entry)
            
    def test_invalid_careers_url(self):
        """Invalid careers URL raises error."""
        entry = CompanyEntry(
            company_name="Example",
            careers_url="not-a-url",
            source_hint=None,
            source_line_number=1
        )
        with pytest.raises(InvalidCompanyEntryError):
            validate_company_entry(entry)


class TestCompanyNameNormalization:
    """Test company name normalization."""
    
    def test_normalize_strips_and_lowercases(self):
        """Normalize removes whitespace and lowercases."""
        assert normalize_company_name("  Example Corp  ") == "example corp"
        assert normalize_company_name("ACME Inc") == "acme inc"


class TestSafeRedirect:
    """Test redirect safety checking."""
    
    def test_same_domain_is_safe(self):
        """Redirect to same domain is safe."""
        is_safe, reason = is_safe_redirect(
            "https://example.com/careers",
            "https://example.com/jobs"
        )
        assert is_safe
        assert reason is None
        
    def test_different_domain_with_company_identity(self):
        """Redirect to different domain with company name is safe."""
        is_safe, reason = is_safe_redirect(
            "https://example.com/careers",
            "https://jobs.example-corp.com/positions",
            company_name="Example Corp"
        )
        assert is_safe
        assert reason is None
        
    def test_different_domain_without_identity_unsafe(self):
        """Redirect to different domain without identity is unsafe."""
        is_safe, reason = is_safe_redirect(
            "https://example.com/careers",
            "https://totally-different.com/jobs"
        )
        assert not is_safe
        assert reason is not None
        assert "domain boundary" in reason
