"""Tests for source classification and ownership models."""

import pytest

from job_aggregator.domain.source_classification import (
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


class TestCandidateClassification:
    """Test CandidateClassification enum."""
    
    def test_has_all_required_classifications(self):
        """Verify all five required classifications exist."""
        assert len(CandidateClassification) == 5
        assert CandidateClassification.ENABLED_WITH_VERIFIED_METHOD
        assert CandidateClassification.DELEGATED
        assert CandidateClassification.PARTNER_ONLY
        assert CandidateClassification.PROHIBITED_EXCLUDED
        assert CandidateClassification.EVIDENCE_PENDING_DISABLED
    
    def test_classification_values(self):
        """Verify classification string values match expected format."""
        assert CandidateClassification.ENABLED_WITH_VERIFIED_METHOD.value == "Enabled_With_Verified_Method"
        assert CandidateClassification.DELEGATED.value == "Delegated"
        assert CandidateClassification.PARTNER_ONLY.value == "Partner_Only"
        assert CandidateClassification.PROHIBITED_EXCLUDED.value == "Prohibited_Excluded"
        assert CandidateClassification.EVIDENCE_PENDING_DISABLED.value == "Evidence_Pending_Disabled"


class TestOwnedSourceCategory:
    """Test OwnedSourceCategory enum."""
    
    def test_has_all_required_categories(self):
        """Verify all seven required categories exist."""
        assert len(OwnedSourceCategory) == 7
        assert OwnedSourceCategory.GLOBAL_JOB_BOARD
        assert OwnedSourceCategory.AGGREGATOR
        assert OwnedSourceCategory.PUBLIC_EMPLOYMENT_API
        assert OwnedSourceCategory.FEED
        assert OwnedSourceCategory.FREQUENT_GOVERNMENT_API
        assert OwnedSourceCategory.FREELANCE_PROJECT_API
        assert OwnedSourceCategory.APPROVED_PUBLIC_BROWSER


class TestSourceOwnership:
    """Test SourceOwnership model."""
    
    def test_enabled_source_requires_owned_category(self):
        """Enabled sources must have owned_category."""
        ownership = SourceOwnership(
            source_id="test-source",
            classification=CandidateClassification.ENABLED_WITH_VERIFIED_METHOD,
            owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
            owner_specification=None,
        )
        assert ownership.owned_category == OwnedSourceCategory.GLOBAL_JOB_BOARD
        assert ownership.owner_specification is None
    
    def test_enabled_source_without_category_raises_error(self):
        """Enabled source without owned_category raises ValueError."""
        with pytest.raises(ValueError, match="must have owned_category"):
            SourceOwnership(
                source_id="test-source",
                classification=CandidateClassification.ENABLED_WITH_VERIFIED_METHOD,
                owned_category=None,
                owner_specification=None,
            )
    
    def test_enabled_source_with_owner_spec_raises_error(self):
        """Enabled source with owner_specification raises ValueError."""
        with pytest.raises(ValueError, match="cannot have owner_specification"):
            SourceOwnership(
                source_id="test-source",
                classification=CandidateClassification.ENABLED_WITH_VERIFIED_METHOD,
                owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
                owner_specification="other-spec",
            )
    
    def test_delegated_source_requires_owner_specification(self):
        """Delegated sources must have owner_specification."""
        ownership = SourceOwnership(
            source_id="canada-job-bank",
            classification=CandidateClassification.DELEGATED,
            owned_category=None,
            owner_specification="periodic-opportunity-source-coverage",
        )
        assert ownership.owner_specification == "periodic-opportunity-source-coverage"
        assert ownership.owned_category is None
    
    def test_delegated_source_without_owner_spec_raises_error(self):
        """Delegated source without owner_specification raises ValueError."""
        with pytest.raises(ValueError, match="must have owner_specification"):
            SourceOwnership(
                source_id="test-source",
                classification=CandidateClassification.DELEGATED,
                owned_category=None,
                owner_specification=None,
            )
    
    def test_delegated_source_with_owned_category_raises_error(self):
        """Delegated source with owned_category raises ValueError."""
        with pytest.raises(ValueError, match="cannot have owned_category"):
            SourceOwnership(
                source_id="test-source",
                classification=CandidateClassification.DELEGATED,
                owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
                owner_specification="other-spec",
            )
    
    def test_prohibited_source_can_have_no_category(self):
        """Prohibited sources may have no owned_category or owner_specification."""
        ownership = SourceOwnership(
            source_id="linkedin",
            classification=CandidateClassification.PROHIBITED_EXCLUDED,
            owned_category=None,
            owner_specification=None,
        )
        assert ownership.owned_category is None
        assert ownership.owner_specification is None
    
    def test_evidence_pending_can_have_category(self):
        """Evidence-pending sources may have owned_category for future enablement."""
        ownership = SourceOwnership(
            source_id="test-source",
            classification=CandidateClassification.EVIDENCE_PENDING_DISABLED,
            owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
            owner_specification=None,
        )
        assert ownership.owned_category == OwnedSourceCategory.GLOBAL_JOB_BOARD


class TestDelegatedSourceReference:
    """Test DelegatedSourceReference model."""
    
    def test_valid_delegated_reference(self):
        """Create valid delegated source reference."""
        ref = DelegatedSourceReference(
            source_id="canada-job-bank-monthly-open-data",
            display_name="Canada Job Bank monthly open data",
            owner_specification="periodic-opportunity-source-coverage",
            delegation_rationale="Monthly dataset owned by periodic-opportunity-source-coverage",
        )
        assert ref.source_id == "canada-job-bank-monthly-open-data"
        assert ref.owner_specification == "periodic-opportunity-source-coverage"
        assert ref.enablement_state == "disabled"
        assert ref.explicit_zero_request is False
    
    def test_delegated_reference_always_disabled(self):
        """Delegated references must be disabled."""
        ref = DelegatedSourceReference(
            source_id="gupy-ats",
            display_name="Gupy ATS",
            owner_specification="company-career-portal-coverage",
            delegation_rationale="ATS owned by company-career-portal-coverage",
        )
        assert ref.enablement_state == "disabled"


class TestExplicitZeroRequestSource:
    """Test ExplicitZeroRequestSource model."""
    
    def test_valid_explicit_zero_request_source(self):
        """Create valid explicit zero-request source."""
        exclusion = ExplicitZeroRequestSource(
            source_id="linkedin",
            display_name="LinkedIn",
            exclusion_rationale="Prohibited by project policy",
        )
        assert exclusion.source_id == "linkedin"
        assert exclusion.classification == CandidateClassification.PROHIBITED_EXCLUDED
        assert exclusion.enablement_state == "disabled"
        assert exclusion.explicit_zero_request is True
    
    def test_linkedin_hard_exclusion_exists(self):
        """LinkedIn hard exclusion is defined."""
        assert LINKEDIN_EXCLUSION.source_id == "linkedin"
        assert LINKEDIN_EXCLUSION.classification == CandidateClassification.PROHIBITED_EXCLUDED
        assert LINKEDIN_EXCLUSION.enablement_state == "disabled"
        assert LINKEDIN_EXCLUSION.explicit_zero_request is True
    
    def test_naukri_hard_exclusion_exists(self):
        """Naukri hard exclusion is defined."""
        assert NAUKRI_EXCLUSION.source_id == "naukri"
        assert NAUKRI_EXCLUSION.classification == CandidateClassification.PROHIBITED_EXCLUDED
        assert NAUKRI_EXCLUSION.enablement_state == "disabled"
        assert NAUKRI_EXCLUSION.explicit_zero_request is True
    
    def test_hard_exclusions_registry(self):
        """Hard exclusions registry contains exactly LinkedIn and Naukri."""
        assert len(HARD_EXCLUSIONS) == 2
        assert "linkedin" in HARD_EXCLUSIONS
        assert "naukri" in HARD_EXCLUSIONS
        assert HARD_EXCLUSIONS["linkedin"] == LINKEDIN_EXCLUSION
        assert HARD_EXCLUSIONS["naukri"] == NAUKRI_EXCLUSION


class TestClassifySourceOverlap:
    """Test classify_source_overlap precedence logic."""
    
    def test_company_career_portal_delegates(self):
        """Company career portals delegate to company-career-portal-coverage."""
        is_owned, delegation_target = classify_source_overlap(
            is_company_career_portal=True
        )
        assert not is_owned
        assert delegation_target == "company-career-portal-coverage"
    
    def test_monthly_dataset_delegates(self):
        """Monthly datasets delegate to periodic-opportunity-source-coverage."""
        is_owned, delegation_target = classify_source_overlap(
            is_monthly_dataset=True
        )
        assert not is_owned
        assert delegation_target == "periodic-opportunity-source-coverage"
    
    def test_periodic_platform_delegates(self):
        """Periodic opportunity platforms delegate to periodic-opportunity-source-coverage."""
        is_owned, delegation_target = classify_source_overlap(
            is_periodic_opportunity_platform=True
        )
        assert not is_owned
        assert delegation_target == "periodic-opportunity-source-coverage"
    
    def test_freelance_with_discrete_api_locally_owned(self):
        """Freelance with discrete public API is locally owned."""
        is_owned, delegation_target = classify_source_overlap(
            is_freelance_with_discrete_api=True
        )
        assert is_owned
        assert delegation_target is None
    
    def test_frequent_government_api_locally_owned(self):
        """Frequent government APIs are locally owned."""
        is_owned, delegation_target = classify_source_overlap(
            is_frequent_government_api=True
        )
        assert is_owned
        assert delegation_target is None
    
    def test_company_portal_precedence_over_monthly(self):
        """Company portal classification takes precedence over monthly dataset."""
        is_owned, delegation_target = classify_source_overlap(
            is_company_career_portal=True,
            is_monthly_dataset=True,
        )
        assert not is_owned
        assert delegation_target == "company-career-portal-coverage"
    
    def test_monthly_dataset_precedence_over_freelance(self):
        """Monthly dataset classification takes precedence over freelance."""
        is_owned, delegation_target = classify_source_overlap(
            is_monthly_dataset=True,
            is_freelance_with_discrete_api=True,
        )
        assert not is_owned
        assert delegation_target == "periodic-opportunity-source-coverage"
    
    def test_default_locally_owned(self):
        """Sources with no special flags are locally owned."""
        is_owned, delegation_target = classify_source_overlap()
        assert is_owned
        assert delegation_target is None


class TestValidateClassificationDisjoint:
    """Test validate_classification_disjoint function."""
    
    def test_valid_enabled_source(self):
        """Valid enabled source passes validation."""
        ownership = SourceOwnership(
            source_id="test-source",
            classification=CandidateClassification.ENABLED_WITH_VERIFIED_METHOD,
            owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
            owner_specification=None,
        )
        # Should not raise
        validate_classification_disjoint(
            "test-source",
            CandidateClassification.ENABLED_WITH_VERIFIED_METHOD,
            ownership,
        )
    
    def test_valid_delegated_source(self):
        """Valid delegated source passes validation."""
        ownership = SourceOwnership(
            source_id="canada-job-bank",
            classification=CandidateClassification.DELEGATED,
            owned_category=None,
            owner_specification="periodic-opportunity-source-coverage",
        )
        # Should not raise
        validate_classification_disjoint(
            "canada-job-bank",
            CandidateClassification.DELEGATED,
            ownership,
        )
    
    def test_mismatched_classification_raises_error(self):
        """Mismatched classification and ownership raises ValueError."""
        ownership = SourceOwnership(
            source_id="test-source",
            classification=CandidateClassification.DELEGATED,
            owned_category=None,
            owner_specification="other-spec",
        )
        with pytest.raises(ValueError, match="classification mismatch"):
            validate_classification_disjoint(
                "test-source",
                CandidateClassification.ENABLED_WITH_VERIFIED_METHOD,
                ownership,
            )
    
    def test_prohibited_source_validation(self):
        """Prohibited sources pass validation without category or owner."""
        ownership = SourceOwnership(
            source_id="linkedin",
            classification=CandidateClassification.PROHIBITED_EXCLUDED,
            owned_category=None,
            owner_specification=None,
        )
        # Should not raise
        validate_classification_disjoint(
            "linkedin",
            CandidateClassification.PROHIBITED_EXCLUDED,
            ownership,
        )
    
    def test_partner_only_source_validation(self):
        """Partner-only sources pass validation without category or owner."""
        ownership = SourceOwnership(
            source_id="test-source",
            classification=CandidateClassification.PARTNER_ONLY,
            owned_category=None,
            owner_specification=None,
        )
        # Should not raise
        validate_classification_disjoint(
            "test-source",
            CandidateClassification.PARTNER_ONLY,
            ownership,
        )


class TestHardExclusionHelpers:
    """Test hard exclusion helper functions."""
    
    def test_is_hard_exclusion_linkedin(self):
        """LinkedIn is identified as hard exclusion."""
        assert is_hard_exclusion("linkedin")
    
    def test_is_hard_exclusion_naukri(self):
        """Naukri is identified as hard exclusion."""
        assert is_hard_exclusion("naukri")
    
    def test_is_hard_exclusion_other_source(self):
        """Other sources are not hard exclusions."""
        assert not is_hard_exclusion("remote-ok")
        assert not is_hard_exclusion("indeed")
    
    def test_get_hard_exclusion_linkedin(self):
        """Get LinkedIn hard exclusion record."""
        exclusion = get_hard_exclusion("linkedin")
        assert exclusion is not None
        assert exclusion.source_id == "linkedin"
        assert exclusion.classification == CandidateClassification.PROHIBITED_EXCLUDED
    
    def test_get_hard_exclusion_naukri(self):
        """Get Naukri hard exclusion record."""
        exclusion = get_hard_exclusion("naukri")
        assert exclusion is not None
        assert exclusion.source_id == "naukri"
        assert exclusion.classification == CandidateClassification.PROHIBITED_EXCLUDED
    
    def test_get_hard_exclusion_none_for_other_source(self):
        """Get None for non-hard-exclusion sources."""
        assert get_hard_exclusion("remote-ok") is None
        assert get_hard_exclusion("indeed") is None
