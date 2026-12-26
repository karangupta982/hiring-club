"""Tests for evidence evaluation and enablement service."""

import pytest
from datetime import datetime, timedelta

from job_aggregator.services.evidence_service import (
    EvidenceService,
    EnablementDecision,
    PolicyOutcome,
    create_zero_request_outcome,
)
from job_aggregator.domain.source_classification import (
    CandidateClassification,
    OwnedSourceCategory,
)
from job_aggregator.domain.evidence import (
    AccessEvidenceRecord,
    SourceContractTestRecord,
)
from job_aggregator.domain.manifest import (
    SourceCoverageEntry,
    CoverageManifest,
    OperatingLimits,
    ConnectorCapabilities,
    EvidenceState,
    CANONICAL_SOURCE_IDS,
)


class TestEnablementDecision:
    """Test enablement decision model."""
    
    def test_enabled_decision(self):
        """Create enabled decision."""
        decision = EnablementDecision(
            source_id="indeed",
            enabled=True,
            reason="Evidence current and contract test passing",
            has_evidence=True,
            evidence_current=True,
            has_contract_test=True,
            contract_test_passing=True,
            policy_outcome="enabled",
        )
        
        assert decision.enabled is True
        assert decision.policy_outcome == "enabled"
        assert decision.has_evidence is True
    
    def test_evidence_pending_decision(self):
        """Create evidence-pending decision."""
        decision = EnablementDecision(
            source_id="newboard",
            enabled=False,
            reason="Evidence missing",
            has_evidence=False,
            policy_outcome="evidence_pending",
        )
        
        assert decision.enabled is False
        assert decision.policy_outcome == "evidence_pending"


class TestPolicyOutcome:
    """Test policy outcome model."""
    
    def test_zero_request_outcome(self):
        """Policy outcome has zero requests."""
        outcome = PolicyOutcome(
            source_id="linkedin",
            classification=CandidateClassification.PROHIBITED_EXCLUDED,
            outcome="prohibited",
            reason="Terms prohibit automated collection",
            request_count=0,
        )
        
        assert outcome.request_count == 0
        assert outcome.outcome == "prohibited"


class TestEvidenceService:
    """Test evidence service enablement logic."""
    
    def create_test_manifest(
        self,
        source_configs: dict[str, tuple[CandidateClassification, str]] | None = None,
    ) -> CoverageManifest:
        """
        Create a test manifest with exactly 53 entries.
        
        source_configs: dict of source_id -> (classification, profile_id)
        Default classification is EVIDENCE_PENDING_DISABLED for unspecified sources.
        """
        entries = []
        source_configs = source_configs or {}
        
        for source_id in CANONICAL_SOURCE_IDS:
            # Special cases per spec
            if source_id in ["canada-job-bank-monthly-open-data", "gupy-ats"]:
                classification = CandidateClassification.DELEGATED
                profile_id = "api-v1"
            elif source_id in ["linkedin", "naukri"]:
                # Hard exclusions must be PROHIBITED
                classification = CandidateClassification.PROHIBITED_EXCLUDED
                profile_id = "api-v1"
            else:
                classification, profile_id = source_configs.get(
                    source_id,
                    (CandidateClassification.EVIDENCE_PENDING_DISABLED, "api-v1")
                )
            entries.append(self.create_manifest_entry(source_id, classification, profile_id))
        
        return CoverageManifest(
            manifest_version="v1.0",
            previous_version=None,
            published_at=datetime.now(),
            entries=tuple(entries),
        )
    
    def create_manifest_entry(
        self,
        source_id: str,
        classification: CandidateClassification,
        profile_id: str = "api-v1",
    ) -> SourceCoverageEntry:
        """Helper to create manifest entry."""
        owned_category = None if classification == CandidateClassification.DELEGATED else OwnedSourceCategory.GLOBAL_JOB_BOARD
        
        # Determine owner_specification for delegated sources
        owner_spec = None
        if classification == CandidateClassification.DELEGATED:
            if "canada-job-bank" in source_id:
                owner_spec = "periodic-opportunity-source-coverage"
            elif "gupy" in source_id:
                owner_spec = "company-career-portal-coverage"
            else:
                owner_spec = "periodic-sources"  # Default for delegated
        
        return SourceCoverageEntry(
            source_id=source_id,
            display_name=source_id.title(),
            classification=classification,
            owned_category=owned_category,
            owner_specification=owner_spec,
            intended_access_method="api" if classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD else None,
            collection_mode="daily",
            evidence_state=EvidenceState(
                has_evidence=True if classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD else False,
                evidence_id=f"{source_id}-evidence-v1" if classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD else None,
                evidence_status="current" if classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD else "missing",
            ),
            enablement_state="enabled" if classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD else "disabled",
            evidence_record_id=f"{source_id}-evidence-v1" if classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD else None,
            connector_profile_id=profile_id if classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD else None,
            contract_test_record_id=f"{source_id}-test-v1" if classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD else None,
            operating_limits=OperatingLimits(
                max_requests_per_day=1000,
                max_concurrent_requests=5,
            ),
            capabilities=ConnectorCapabilities(
                supports_pagination=True,
                pagination_strategy="page",
                supports_detail_collection=False,
                supports_checkpoint=False,
            ) if classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD else None,
            explicit_zero_request=True if source_id in ["linkedin", "naukri"] else False,
        )
    
    def create_evidence(
        self,
        source_id: str,
        days_ago: int = 0,
        review_period_days: int = 90,
    ) -> AccessEvidenceRecord:
        """Helper to create evidence record."""
        verified_date = datetime.now() - timedelta(days=days_ago)
        review_due = verified_date + timedelta(days=review_period_days)
        from job_aggregator.domain.evidence import RedistributionGrant
        
        return AccessEvidenceRecord(
            evidence_id=f"{source_id}-evidence-v1",
            source_id=source_id,
            access_method="api",
            automation="allowed",
            redistribution=RedistributionGrant(
                permitted_fields=("title", "location", "url", "description"),
                commercial_use=True,
                aggregation=True,
            ),
            verified_at=verified_date,
            review_due_at=review_due,
            reviewer="policy-team",
            evidence_version="v1.0",
            references=("https://example.com/terms",),
            operating_limits=OperatingLimits(
                max_requests_per_day=500,
                max_concurrent_requests=3,
            ),
            content_hash="abc123",
        )
    
    def create_contract_test(
        self,
        source_id: str,
        profile_id: str,
        passed: bool = True,
    ) -> SourceContractTestRecord:
        """Helper to create contract test record."""
        return SourceContractTestRecord(
            record_id=f"{source_id}-test-v1",
            source_id=source_id,
            connector_profile_id=profile_id,
            connector_family="api",
            profile_schema_version="v1.0",
            core_contract_version="v1.0",
            evidence_version="v1.0",
            fixture_set_id="test-fixtures-v1",
            fixture_digest="abc123",
            passed=passed,
            tested_at=datetime.now(),
            failure_summary=None if passed else "Response schema mismatch",
        )
    
    def test_fully_enabled_source(self):
        """Source with current evidence and passing test is enabled."""
        manifest = self.create_test_manifest({
            "indeed": (CandidateClassification.ENABLED_WITH_VERIFIED_METHOD, "api-v1"),
        })
        
        evidence = self.create_evidence("indeed", days_ago=10)
        contract_test = self.create_contract_test("indeed", "api-v1", passed=True)
        
        service = EvidenceService(
            manifest=manifest,
            evidence_records={"indeed": evidence},
            contract_tests={"indeed:api-v1": contract_test},
        )
        
        decision = service.evaluate_enablement("indeed")
        
        assert decision.enabled is True
        assert decision.has_evidence is True
        assert decision.evidence_current is True
        assert decision.has_contract_test is True
        assert decision.contract_test_passing is True
        assert decision.policy_outcome == "enabled"
        assert decision.effective_limits is not None
    
    def test_partner_only_not_enabled(self):
        """Partner-only source cannot be enabled."""
        manifest = self.create_test_manifest({
            "ziprecruiter": (CandidateClassification.PARTNER_ONLY, "api-v1"),
        })
        
        service = EvidenceService(
            manifest=manifest,
            evidence_records={},
            contract_tests={},
        )
        
        decision = service.evaluate_enablement("ziprecruiter")
        
        assert decision.enabled is False
        assert decision.policy_outcome == "partner_only"
        assert "commercial agreement" in decision.reason.lower()
    
    def test_prohibited_not_enabled(self):
        """Prohibited source cannot be enabled."""
        manifest = self.create_test_manifest({
            "linkedin": (CandidateClassification.PROHIBITED_EXCLUDED, "api-v1"),
        })
        
        service = EvidenceService(
            manifest=manifest,
            evidence_records={},
            contract_tests={},
        )
        
        decision = service.evaluate_enablement("linkedin")
        
        assert decision.enabled is False
        assert decision.policy_outcome == "prohibited"
    
    def test_delegated_not_enabled(self):
        """Delegated source cannot be enabled."""
        # canada-job-bank-monthly-open-data is auto-set to DELEGATED in create_test_manifest
        manifest = self.create_test_manifest()
        
        service = EvidenceService(
            manifest=manifest,
            evidence_records={},
            contract_tests={},
        )
        
        decision = service.evaluate_enablement("canada-job-bank-monthly-open-data")
        
        assert decision.enabled is False
        assert decision.policy_outcome == "delegated"
    
    def test_evidence_pending_not_enabled(self):
        """Evidence-pending source cannot be enabled."""
        manifest = self.create_test_manifest({
            "newboard": (CandidateClassification.EVIDENCE_PENDING_DISABLED, "api-v1"),
        })
        
        service = EvidenceService(
            manifest=manifest,
            evidence_records={},
            contract_tests={},
        )
        
        decision = service.evaluate_enablement("newboard")
        
        assert decision.enabled is False
        assert decision.policy_outcome == "evidence_pending"
    
    def test_missing_evidence_not_enabled(self):
        """Source without evidence record cannot be enabled."""
        manifest = self.create_test_manifest({
            "indeed": (CandidateClassification.ENABLED_WITH_VERIFIED_METHOD, "api-v1"),
        })
        
        service = EvidenceService(
            manifest=manifest,
            evidence_records={},  # No evidence
            contract_tests={},
        )
        
        decision = service.evaluate_enablement("indeed")
        
        assert decision.enabled is False
        assert decision.has_evidence is False
        assert decision.policy_outcome == "evidence_pending"
    
    def test_expired_evidence_not_enabled(self):
        """Source with expired evidence cannot be enabled."""
        manifest = self.create_test_manifest({
            "indeed": (CandidateClassification.ENABLED_WITH_VERIFIED_METHOD, "api-v1"),
        })
        
        # Evidence verified 100 days ago with 90-day review period
        evidence = self.create_evidence("indeed", days_ago=100, review_period_days=90)
        
        service = EvidenceService(
            manifest=manifest,
            evidence_records={"indeed": evidence},
            contract_tests={},
        )
        
        decision = service.evaluate_enablement("indeed")
        
        assert decision.enabled is False
        assert decision.has_evidence is True
        assert decision.evidence_current is False
        assert decision.policy_outcome == "evidence_expired"
    
    def test_missing_contract_test_not_enabled(self):
        """Source without contract test cannot be enabled."""
        manifest = self.create_test_manifest({
            "indeed": (CandidateClassification.ENABLED_WITH_VERIFIED_METHOD, "api-v1"),
        })
        
        evidence = self.create_evidence("indeed", days_ago=10)
        
        service = EvidenceService(
            manifest=manifest,
            evidence_records={"indeed": evidence},
            contract_tests={},  # No contract test
        )
        
        decision = service.evaluate_enablement("indeed")
        
        assert decision.enabled is False
        assert decision.has_evidence is True
        assert decision.evidence_current is True
        assert decision.has_contract_test is False
        assert decision.policy_outcome == "contract_failed"
    
    def test_failed_contract_test_not_enabled(self):
        """Source with failing contract test cannot be enabled."""
        manifest = self.create_test_manifest({
            "indeed": (CandidateClassification.ENABLED_WITH_VERIFIED_METHOD, "api-v1"),
        })
        
        evidence = self.create_evidence("indeed", days_ago=10)
        contract_test = self.create_contract_test("indeed", "api-v1", passed=False)
        
        service = EvidenceService(
            manifest=manifest,
            evidence_records={"indeed": evidence},
            contract_tests={"indeed:api-v1": contract_test},
        )
        
        decision = service.evaluate_enablement("indeed")
        
        assert decision.enabled is False
        assert decision.has_contract_test is True
        assert decision.contract_test_passing is False
        assert decision.policy_outcome == "contract_failed"
        assert "schema mismatch" in decision.reason.lower()
    
    def test_effective_limits_computed(self):
        """Enabled source gets effective limits computed."""
        manifest = self.create_test_manifest({
            "indeed": (CandidateClassification.ENABLED_WITH_VERIFIED_METHOD, "api-v1"),
        })
        
        evidence = self.create_evidence("indeed", days_ago=10)
        contract_test = self.create_contract_test("indeed", "api-v1")
        
        service = EvidenceService(
            manifest=manifest,
            evidence_records={"indeed": evidence},
            contract_tests={"indeed:api-v1": contract_test},
        )
        
        decision = service.evaluate_enablement("indeed")
        
        assert decision.enabled is True
        assert decision.effective_limits is not None
        # Should take strictest: manifest=1000, evidence=500 -> 500
        assert decision.effective_limits.max_requests_per_day == 500
        # Should take strictest: manifest=5, evidence=3 -> 3
        assert decision.effective_limits.max_concurrent_requests == 3
    
    def test_get_policy_outcome_for_partner_only(self):
        """Get zero-request policy outcome for partner-only source."""
        manifest = self.create_test_manifest({
            "ziprecruiter": (CandidateClassification.PARTNER_ONLY, "api-v1"),
        })
        
        service = EvidenceService(
            manifest=manifest,
            evidence_records={},
            contract_tests={},
        )
        
        outcome = service.get_policy_outcome("ziprecruiter")
        
        assert outcome.classification == CandidateClassification.PARTNER_ONLY
        assert outcome.outcome == "partner_only"
        assert outcome.request_count == 0
    
    def test_reevaluate_before_collection(self):
        """Reevaluate evidence immediately before collection."""
        manifest = self.create_test_manifest({
            "indeed": (CandidateClassification.ENABLED_WITH_VERIFIED_METHOD, "api-v1"),
        })
        
        evidence = self.create_evidence("indeed", days_ago=10)
        contract_test = self.create_contract_test("indeed", "api-v1")
        
        service = EvidenceService(
            manifest=manifest,
            evidence_records={"indeed": evidence},
            contract_tests={"indeed:api-v1": contract_test},
        )
        
        # Should evaluate as of "now"
        decision = service.reevaluate_before_collection("indeed")
        
        assert decision.enabled is True
    
    def test_invalidate_on_any_change(self):
        """Any critical change invalidates prior enablement."""
        manifest = self.create_test_manifest({
            "indeed": (CandidateClassification.ENABLED_WITH_VERIFIED_METHOD, "api-v1"),
        })
        
        service = EvidenceService(
            manifest=manifest,
            evidence_records={},
            contract_tests={},
        )
        
        # All change types should invalidate
        assert service.invalidate_on_change("indeed", "terms_changed")
        assert service.invalidate_on_change("indeed", "method_changed")
        assert service.invalidate_on_change("indeed", "redistribution_changed")
        assert service.invalidate_on_change("indeed", "profile_version_changed")
        assert service.invalidate_on_change("indeed", "evidence_version_changed")


class TestZeroRequestOutcome:
    """Test zero-request outcome creation."""
    
    def test_create_evidence_pending_outcome(self):
        """Create evidence-pending zero-request outcome."""
        outcome = create_zero_request_outcome(
            source_id="newboard",
            classification=CandidateClassification.EVIDENCE_PENDING_DISABLED,
            reason="Evidence review not completed",
        )
        
        assert outcome.outcome == "evidence_pending"
        assert outcome.request_count == 0
    
    def test_create_partner_only_outcome(self):
        """Create partner-only zero-request outcome."""
        outcome = create_zero_request_outcome(
            source_id="ziprecruiter",
            classification=CandidateClassification.PARTNER_ONLY,
            reason="Requires partner agreement",
        )
        
        assert outcome.outcome == "partner_only"
        assert outcome.request_count == 0
    
    def test_create_prohibited_outcome(self):
        """Create prohibited zero-request outcome."""
        outcome = create_zero_request_outcome(
            source_id="linkedin",
            classification=CandidateClassification.PROHIBITED_EXCLUDED,
            reason="Terms prohibit scraping",
        )
        
        assert outcome.outcome == "prohibited"
        assert outcome.request_count == 0
    
    def test_create_delegated_outcome(self):
        """Create delegated zero-request outcome."""
        outcome = create_zero_request_outcome(
            source_id="canada-job-bank",
            classification=CandidateClassification.DELEGATED,
            reason="Owned by periodic-sources spec",
        )
        
        assert outcome.outcome == "delegated"
        assert outcome.request_count == 0
