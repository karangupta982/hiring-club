"""Tests for coverage manifest models."""

import pytest
from datetime import date, datetime

from job_aggregator.domain import (
    ApprovedRemovalRecord,
    CANONICAL_SOURCE_IDS,
    CandidateClassification,
    ConnectorCapabilities,
    CoverageManifest,
    CoverageDimension,
    EvidenceState,
    ManifestOperatingLimits,
    OwnedSourceCategory,
    RedistributionScope,
    SourceCoverageEntry,
    validate_manifest_completeness,
)


# ============================================================================
# Operating Limits Tests
# ============================================================================

class TestOperatingLimits:
    """Tests for OperatingLimits model."""
    
    def test_valid_limits_creation(self):
        """Test creating valid operating limits."""
        limits = ManifestOperatingLimits(
            max_requests_per_run=1000,
            max_requests_per_minute=10,
            max_pages_per_run=50,
            max_total_results=5000,
        )
        assert limits.max_requests_per_run == 1000
        assert limits.max_requests_per_minute == 10
    
    def test_zero_limits_allowed(self):
        """Test that zero limits are allowed."""
        limits = ManifestOperatingLimits(max_requests_per_run=0)
        assert limits.max_requests_per_run == 0
    
    def test_negative_limit_rejected(self):
        """Test that negative limits are rejected."""
        with pytest.raises(ValueError, match="must be non-negative"):
            ManifestOperatingLimits(max_requests_per_run=-1)
    
    def test_empty_limits(self):
        """Test creating limits with no restrictions."""
        limits = ManifestOperatingLimits()
        assert limits.max_requests_per_run is None
        assert limits.max_pages_per_run is None


# ============================================================================
# Coverage Dimension Tests
# ============================================================================

class TestCoverageDimension:
    """Tests for CoverageDimension model."""
    
    def test_required_dimension(self):
        """Test creating a required dimension."""
        dim = CoverageDimension(
            dimension_type="page",
            required=True,
            description="Page-based pagination",
        )
        assert dim.dimension_type == "page"
        assert dim.required is True
    
    def test_optional_dimension(self):
        """Test creating an optional dimension."""
        dim = CoverageDimension(
            dimension_type="location",
            required=False,
            description="Optional location filter",
        )
        assert dim.required is False


# ============================================================================
# Connector Capabilities Tests
# ============================================================================

class TestConnectorCapabilities:
    """Tests for ConnectorCapabilities model."""
    
    def test_pagination_capability(self):
        """Test pagination capability requires strategy."""
        caps = ConnectorCapabilities(
            supports_pagination=True,
            pagination_strategy="page",
        )
        assert caps.supports_pagination
        assert caps.pagination_strategy == "page"
    
    def test_pagination_without_strategy_rejected(self):
        """Test pagination without strategy is rejected."""
        with pytest.raises(ValueError, match="requires pagination_strategy"):
            ConnectorCapabilities(
                supports_pagination=True,
                pagination_strategy=None,
            )
    
    def test_incremental_capability(self):
        """Test incremental capability requires strategy."""
        caps = ConnectorCapabilities(
            supports_pagination=True,
            pagination_strategy="cursor",
            supports_incremental=True,
            incremental_strategy="timestamp",
        )
        assert caps.supports_incremental
        assert caps.incremental_strategy == "timestamp"
    
    def test_full_capabilities(self):
        """Test creating capabilities with all features."""
        caps = ConnectorCapabilities(
            supports_pagination=True,
            pagination_strategy="cursor",
            supports_incremental=True,
            incremental_strategy="timestamp",
            supports_detail_collection=True,
            detail_strategy="detail_endpoint",
            supports_checkpoint=True,
            checkpoint_strategy="cursor",
        )
        assert caps.supports_pagination
        assert caps.supports_incremental
        assert caps.supports_detail_collection
        assert caps.supports_checkpoint


# ============================================================================
# Redistribution Scope Tests
# ============================================================================

class TestRedistributionScope:
    """Tests for RedistributionScope model."""
    
    def test_full_permission(self):
        """Test full redistribution permission."""
        scope = RedistributionScope(
            permitted_fields=("title", "company", "location", "url"),
            commercial_use_permitted=True,
            aggregation_permitted=True,
        )
        assert len(scope.permitted_fields) == 4
        assert scope.commercial_use_permitted
    
    def test_attribution_required(self):
        """Test redistribution with attribution."""
        scope = RedistributionScope(
            permitted_fields=("title", "url"),
            requires_attribution=True,
            attribution_text="Powered by ExampleAPI",
        )
        assert scope.requires_attribution
        assert scope.attribution_text == "Powered by ExampleAPI"
    
    def test_attribution_without_text_rejected(self):
        """Test that attribution requirement needs text."""
        with pytest.raises(ValueError, match="needs attribution_text"):
            RedistributionScope(
                requires_attribution=True,
                attribution_text=None,
            )


# ============================================================================
# Evidence State Tests
# ============================================================================

class TestEvidenceState:
    """Tests for EvidenceState model."""
    
    def test_current_evidence(self):
        """Test current evidence state."""
        state = EvidenceState(
            has_evidence=True,
            evidence_id="ev-001",
            evidence_status="current",
            verified_at=datetime.now(),
            reviewer="reviewer@example.com",
        )
        assert state.has_evidence
        assert state.evidence_status == "current"
    
    def test_missing_evidence(self):
        """Test missing evidence state."""
        state = EvidenceState(
            has_evidence=False,
            evidence_status="missing",
        )
        assert not state.has_evidence
        assert state.evidence_status == "missing"
    
    def test_evidence_without_id_rejected(self):
        """Test that has_evidence requires evidence_id."""
        with pytest.raises(ValueError, match="requires evidence_id"):
            EvidenceState(
                has_evidence=True,
                evidence_id=None,
            )
    
    def test_no_evidence_must_be_missing(self):
        """Test that no evidence must have status missing."""
        with pytest.raises(ValueError, match="must have status 'missing'"):
            EvidenceState(
                has_evidence=False,
                evidence_status="current",
            )


# ============================================================================
# Source Coverage Entry Tests
# ============================================================================

class TestSourceCoverageEntry:
    """Tests for SourceCoverageEntry model."""
    
    def test_enabled_entry(self):
        """Test creating an enabled source entry."""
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
            connector_profile_id="profile-001",
            contract_test_record_id="test-001",
            classification_rationale="Public API with current evidence",
        )
        assert entry.source_id == "remote-ok"
        assert entry.classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD
        assert entry.enablement_state == "enabled"
    
    def test_enabled_without_category_rejected(self):
        """Test that enabled source requires owned_category."""
        with pytest.raises(ValueError, match="must have owned_category"):
            SourceCoverageEntry(
                source_id="test-source",
                display_name="Test",
                classification=CandidateClassification.ENABLED_WITH_VERIFIED_METHOD,
                owned_category=None,
                owner_specification=None,
                intended_access_method="api",
                collection_mode="daily",
                evidence_state=EvidenceState(has_evidence=False),
                enablement_state="enabled",
            )
    
    def test_enabled_without_evidence_rejected(self):
        """Test that enabled source requires evidence_record_id."""
        with pytest.raises(ValueError, match="must have evidence_record_id"):
            SourceCoverageEntry(
                source_id="test-source",
                display_name="Test",
                classification=CandidateClassification.ENABLED_WITH_VERIFIED_METHOD,
                owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
                owner_specification=None,
                intended_access_method="api",
                collection_mode="daily",
                evidence_state=EvidenceState(has_evidence=False),
                enablement_state="enabled",
                evidence_record_id=None,
                connector_profile_id="profile-001",
                contract_test_record_id="test-001",
            )
    
    def test_delegated_entry(self):
        """Test creating a delegated source entry."""
        entry = SourceCoverageEntry(
            source_id="canada-job-bank-monthly-open-data",
            display_name="Canada Job Bank",
            classification=CandidateClassification.DELEGATED,
            owned_category=None,
            owner_specification="periodic-opportunity-source-coverage",
            intended_access_method=None,
            collection_mode="monthly",
            evidence_state=EvidenceState(has_evidence=False),
            enablement_state="disabled",
            classification_rationale="Monthly dataset delegated",
        )
        assert entry.classification == CandidateClassification.DELEGATED
        assert entry.owner_specification == "periodic-opportunity-source-coverage"
        assert entry.enablement_state == "disabled"
    
    def test_delegated_without_owner_rejected(self):
        """Test that delegated source requires owner_specification."""
        with pytest.raises(ValueError, match="must have owner_specification"):
            SourceCoverageEntry(
                source_id="test-source",
                display_name="Test",
                classification=CandidateClassification.DELEGATED,
                owned_category=None,
                owner_specification=None,
                intended_access_method=None,
                collection_mode="monthly",
                evidence_state=EvidenceState(has_evidence=False),
                enablement_state="disabled",
            )
    
    def test_delegated_with_category_rejected(self):
        """Test that delegated source cannot have owned_category."""
        with pytest.raises(ValueError, match="cannot have owned_category"):
            SourceCoverageEntry(
                source_id="test-source",
                display_name="Test",
                classification=CandidateClassification.DELEGATED,
                owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
                owner_specification="other-spec",
                intended_access_method=None,
                collection_mode="monthly",
                evidence_state=EvidenceState(has_evidence=False),
                enablement_state="disabled",
            )
    
    def test_explicit_zero_request_entry(self):
        """Test creating an explicit zero-request entry (LinkedIn/Naukri)."""
        entry = SourceCoverageEntry(
            source_id="linkedin",
            display_name="LinkedIn",
            classification=CandidateClassification.PROHIBITED_EXCLUDED,
            owned_category=None,
            owner_specification=None,
            intended_access_method=None,
            collection_mode="daily",
            evidence_state=EvidenceState(has_evidence=False),
            enablement_state="disabled",
            explicit_zero_request=True,
            classification_rationale="Prohibited by project policy",
        )
        assert entry.explicit_zero_request
        assert entry.classification == CandidateClassification.PROHIBITED_EXCLUDED
    
    def test_explicit_zero_request_must_be_prohibited(self):
        """Test that explicit zero-request must be PROHIBITED_EXCLUDED."""
        with pytest.raises(ValueError, match="must be PROHIBITED_EXCLUDED"):
            SourceCoverageEntry(
                source_id="test-source",
                display_name="Test",
                classification=CandidateClassification.PARTNER_ONLY,
                owned_category=None,
                owner_specification=None,
                intended_access_method=None,
                collection_mode="daily",
                evidence_state=EvidenceState(has_evidence=False),
                enablement_state="disabled",
                explicit_zero_request=True,
            )


# ============================================================================
# Approved Removal Record Tests
# ============================================================================

class TestApprovedRemovalRecord:
    """Tests for ApprovedRemovalRecord model."""
    
    def test_valid_removal(self):
        """Test creating a valid removal record."""
        record = ApprovedRemovalRecord(
            source_id="old-source",
            removal_rationale="Source no longer available",
            approval_reference="TICKET-123",
            effective_version="v2.0.0",
            removed_at=datetime.now(),
        )
        assert record.source_id == "old-source"
        assert record.approval_reference == "TICKET-123"
    
    def test_removal_with_replacement_owner(self):
        """Test removal record with ownership transfer."""
        record = ApprovedRemovalRecord(
            source_id="old-source",
            removal_rationale="Ownership transferred",
            approval_reference="TICKET-456",
            effective_version="v2.0.0",
            removed_at=datetime.now(),
            replacement_owner="new-spec",
        )
        assert record.replacement_owner == "new-spec"
    
    def test_removal_without_rationale_rejected(self):
        """Test that removal requires rationale."""
        with pytest.raises(ValueError, match="removal_rationale is required"):
            ApprovedRemovalRecord(
                source_id="old-source",
                removal_rationale="",
                approval_reference="TICKET-123",
                effective_version="v2.0.0",
                removed_at=datetime.now(),
            )


# ============================================================================
# Coverage Manifest Tests
# ============================================================================

class TestCoverageManifest:
    """Tests for CoverageManifest model."""
    
    def create_minimal_entry(
        self,
        source_id: str,
        classification: CandidateClassification = CandidateClassification.EVIDENCE_PENDING_DISABLED,
    ) -> SourceCoverageEntry:
        """Helper to create minimal valid entry."""
        return SourceCoverageEntry(
            source_id=source_id,
            display_name=source_id.replace("-", " ").title(),
            classification=classification,
            owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD if classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD else None,
            owner_specification="other-spec" if classification == CandidateClassification.DELEGATED else None,
            intended_access_method="api" if classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD else None,
            collection_mode="daily",
            evidence_state=EvidenceState(
                has_evidence=classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD,
                evidence_id="ev-001" if classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD else None,
                evidence_status="current" if classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD else "missing",
            ),
            enablement_state="enabled" if classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD else "disabled",
            evidence_record_id="ev-001" if classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD else None,
            connector_profile_id="profile-001" if classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD else None,
            contract_test_record_id="test-001" if classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD else None,
        )
    
    def create_full_manifest(self) -> CoverageManifest:
        """Helper to create a valid 53-source manifest."""
        entries = []
        
        # Create entries for all 53 canonical sources
        for source_id in sorted(CANONICAL_SOURCE_IDS):
            # Fixed delegations
            if source_id == "canada-job-bank-monthly-open-data":
                entry = SourceCoverageEntry(
                    source_id=source_id,
                    display_name="Canada Job Bank",
                    classification=CandidateClassification.DELEGATED,
                    owned_category=None,
                    owner_specification="periodic-opportunity-source-coverage",
                    intended_access_method=None,
                    collection_mode="monthly",
                    evidence_state=EvidenceState(has_evidence=False),
                    enablement_state="disabled",
                )
            elif source_id == "gupy-ats":
                entry = SourceCoverageEntry(
                    source_id=source_id,
                    display_name="Gupy ATS",
                    classification=CandidateClassification.DELEGATED,
                    owned_category=None,
                    owner_specification="company-career-portal-coverage",
                    intended_access_method=None,
                    collection_mode="daily",
                    evidence_state=EvidenceState(has_evidence=False),
                    enablement_state="disabled",
                )
            # Hard exclusions
            elif source_id in {"linkedin", "naukri"}:
                entry = SourceCoverageEntry(
                    source_id=source_id,
                    display_name=source_id.capitalize(),
                    classification=CandidateClassification.PROHIBITED_EXCLUDED,
                    owned_category=None,
                    owner_specification=None,
                    intended_access_method=None,
                    collection_mode="daily",
                    evidence_state=EvidenceState(has_evidence=False),
                    enablement_state="disabled",
                    explicit_zero_request=True,
                )
            else:
                # Regular entry
                entry = self.create_minimal_entry(source_id)
            
            entries.append(entry)
        
        return CoverageManifest(
            manifest_version="v1.0.0",
            previous_version=None,
            published_at=datetime.now(),
            entries=tuple(entries),
        )
    
    def test_valid_manifest(self):
        """Test creating a valid 53-source manifest."""
        manifest = self.create_full_manifest()
        assert len(manifest.entries) == 53
        assert manifest.manifest_version == "v1.0.0"
    
    def test_manifest_wrong_count_rejected(self):
        """Test that manifest must have exactly 53 entries."""
        entries = [self.create_minimal_entry(f"source-{i}") for i in range(10)]
        with pytest.raises(ValueError, match="exactly 53 entries"):
            CoverageManifest(
                manifest_version="v1.0.0",
                previous_version=None,
                published_at=datetime.now(),
                entries=tuple(entries),
            )
    
    def test_manifest_duplicate_ids_rejected(self):
        """Test that manifest rejects duplicate source IDs."""
        entries = [self.create_minimal_entry("source-1") for _ in range(53)]
        with pytest.raises(ValueError, match="Duplicate source IDs"):
            CoverageManifest(
                manifest_version="v1.0.0",
                previous_version=None,
                published_at=datetime.now(),
                entries=tuple(entries),
            )
    
    def test_manifest_validates_delegations(self):
        """Test that manifest validates fixed delegations."""
        # Create manifest missing Canada Job Bank
        entries = []
        for source_id in sorted(CANONICAL_SOURCE_IDS):
            if source_id == "canada-job-bank-monthly-open-data":
                continue  # Skip this one
            elif source_id == "gupy-ats":
                entry = SourceCoverageEntry(
                    source_id=source_id,
                    display_name="Gupy ATS",
                    classification=CandidateClassification.DELEGATED,
                    owned_category=None,
                    owner_specification="company-career-portal-coverage",
                    intended_access_method=None,
                    collection_mode="daily",
                    evidence_state=EvidenceState(has_evidence=False),
                    enablement_state="disabled",
                )
            elif source_id in {"linkedin", "naukri"}:
                entry = SourceCoverageEntry(
                    source_id=source_id,
                    display_name=source_id.capitalize(),
                    classification=CandidateClassification.PROHIBITED_EXCLUDED,
                    owned_category=None,
                    owner_specification=None,
                    intended_access_method=None,
                    collection_mode="daily",
                    evidence_state=EvidenceState(has_evidence=False),
                    enablement_state="disabled",
                    explicit_zero_request=True,
                )
            else:
                entry = self.create_minimal_entry(source_id)
            entries.append(entry)
        
        # Add a different source to get back to 53
        entries.append(self.create_minimal_entry("extra-source"))
        
        with pytest.raises(ValueError, match="missing canada-job-bank"):
            CoverageManifest(
                manifest_version="v1.0.0",
                previous_version=None,
                published_at=datetime.now(),
                entries=tuple(entries),
            )
    
    def test_manifest_get_entry(self):
        """Test getting entry by source ID."""
        manifest = self.create_full_manifest()
        entry = manifest.get_entry("remote-ok")
        assert entry is not None
        assert entry.source_id == "remote-ok"
        
        missing = manifest.get_entry("nonexistent")
        assert missing is None
    
    def test_manifest_get_enabled_entries(self):
        """Test filtering enabled entries."""
        manifest = self.create_full_manifest()
        enabled = manifest.get_enabled_entries()
        assert isinstance(enabled, tuple)
        # In our minimal manifest, no sources are enabled
        assert len(enabled) == 0
    
    def test_manifest_get_delegated_entries(self):
        """Test filtering delegated entries."""
        manifest = self.create_full_manifest()
        delegated = manifest.get_delegated_entries()
        assert len(delegated) == 2  # Canada Job Bank and Gupy ATS
        source_ids = {e.source_id for e in delegated}
        assert "canada-job-bank-monthly-open-data" in source_ids
        assert "gupy-ats" in source_ids


# ============================================================================
# Canonical Registry Tests
# ============================================================================

class TestCanonicalRegistry:
    """Tests for the canonical 53-source registry."""
    
    def test_registry_has_53_sources(self):
        """Test that canonical registry has exactly 53 sources."""
        assert len(CANONICAL_SOURCE_IDS) == 53
    
    def test_registry_has_delegations(self):
        """Test that registry includes delegated sources."""
        assert "canada-job-bank-monthly-open-data" in CANONICAL_SOURCE_IDS
        assert "gupy-ats" in CANONICAL_SOURCE_IDS
    
    def test_registry_has_hard_exclusions(self):
        """Test that registry includes hard exclusions."""
        assert "linkedin" in CANONICAL_SOURCE_IDS
        assert "naukri" in CANONICAL_SOURCE_IDS
    
    def test_validate_manifest_completeness_success(self):
        """Test successful manifest completeness validation."""
        entries = []
        for source_id in CANONICAL_SOURCE_IDS:
            # Create minimal valid entries for each
            if source_id == "canada-job-bank-monthly-open-data":
                entry = SourceCoverageEntry(
                    source_id=source_id,
                    display_name="Canada Job Bank",
                    classification=CandidateClassification.DELEGATED,
                    owned_category=None,
                    owner_specification="periodic-opportunity-source-coverage",
                    intended_access_method=None,
                    collection_mode="monthly",
                    evidence_state=EvidenceState(has_evidence=False),
                    enablement_state="disabled",
                )
            elif source_id == "gupy-ats":
                entry = SourceCoverageEntry(
                    source_id=source_id,
                    display_name="Gupy ATS",
                    classification=CandidateClassification.DELEGATED,
                    owned_category=None,
                    owner_specification="company-career-portal-coverage",
                    intended_access_method=None,
                    collection_mode="daily",
                    evidence_state=EvidenceState(has_evidence=False),
                    enablement_state="disabled",
                )
            elif source_id in {"linkedin", "naukri"}:
                entry = SourceCoverageEntry(
                    source_id=source_id,
                    display_name=source_id.capitalize(),
                    classification=CandidateClassification.PROHIBITED_EXCLUDED,
                    owned_category=None,
                    owner_specification=None,
                    intended_access_method=None,
                    collection_mode="daily",
                    evidence_state=EvidenceState(has_evidence=False),
                    enablement_state="disabled",
                    explicit_zero_request=True,
                )
            else:
                entry = SourceCoverageEntry(
                    source_id=source_id,
                    display_name=source_id.replace("-", " ").title(),
                    classification=CandidateClassification.EVIDENCE_PENDING_DISABLED,
                    owned_category=None,
                    owner_specification=None,
                    intended_access_method=None,
                    collection_mode="daily",
                    evidence_state=EvidenceState(has_evidence=False),
                    enablement_state="disabled",
                )
            entries.append(entry)
        
        manifest = CoverageManifest(
            manifest_version="v1.0.0",
            previous_version=None,
            published_at=datetime.now(),
            entries=tuple(entries),
        )
        
        # Should not raise
        validate_manifest_completeness(manifest)
    
    def test_validate_manifest_missing_sources(self):
        """Test validation fails with missing sources."""
        # Create manifest with fixed delegations/exclusions but replace others with fake sources
        entries = []
        
        # Add required fixed entries
        entries.append(SourceCoverageEntry(
            source_id="canada-job-bank-monthly-open-data",
            display_name="Canada Job Bank",
            classification=CandidateClassification.DELEGATED,
            owned_category=None,
            owner_specification="periodic-opportunity-source-coverage",
            intended_access_method=None,
            collection_mode="monthly",
            evidence_state=EvidenceState(has_evidence=False),
            enablement_state="disabled",
        ))
        entries.append(SourceCoverageEntry(
            source_id="gupy-ats",
            display_name="Gupy ATS",
            classification=CandidateClassification.DELEGATED,
            owned_category=None,
            owner_specification="company-career-portal-coverage",
            intended_access_method=None,
            collection_mode="daily",
            evidence_state=EvidenceState(has_evidence=False),
            enablement_state="disabled",
        ))
        entries.append(SourceCoverageEntry(
            source_id="linkedin",
            display_name="LinkedIn",
            classification=CandidateClassification.PROHIBITED_EXCLUDED,
            owned_category=None,
            owner_specification=None,
            intended_access_method=None,
            collection_mode="daily",
            evidence_state=EvidenceState(has_evidence=False),
            enablement_state="disabled",
            explicit_zero_request=True,
        ))
        entries.append(SourceCoverageEntry(
            source_id="naukri",
            display_name="Naukri",
            classification=CandidateClassification.PROHIBITED_EXCLUDED,
            owned_category=None,
            owner_specification=None,
            intended_access_method=None,
            collection_mode="daily",
            evidence_state=EvidenceState(has_evidence=False),
            enablement_state="disabled",
            explicit_zero_request=True,
        ))
        
        # Add 10 real canonical sources
        real_sources = [s for s in sorted(CANONICAL_SOURCE_IDS) 
                       if s not in {"canada-job-bank-monthly-open-data", "gupy-ats", "linkedin", "naukri"}][:10]
        for source_id in real_sources:
            entries.append(SourceCoverageEntry(
                source_id=source_id,
                display_name=source_id.replace("-", " ").title(),
                classification=CandidateClassification.EVIDENCE_PENDING_DISABLED,
                owned_category=None,
                owner_specification=None,
                intended_access_method=None,
                collection_mode="daily",
                evidence_state=EvidenceState(has_evidence=False),
                enablement_state="disabled",
            ))
        
        # Pad to 53 with non-canonical sources
        for i in range(53 - len(entries)):
            entries.append(SourceCoverageEntry(
                source_id=f"fake-source-{i}",
                display_name=f"Fake {i}",
                classification=CandidateClassification.EVIDENCE_PENDING_DISABLED,
                owned_category=None,
                owner_specification=None,
                intended_access_method=None,
                collection_mode="daily",
                evidence_state=EvidenceState(has_evidence=False),
                enablement_state="disabled",
            ))
        
        manifest = CoverageManifest(
            manifest_version="v1.0.0",
            previous_version=None,
            published_at=datetime.now(),
            entries=tuple(entries),
        )
        
        with pytest.raises(ValueError, match="missing canonical sources"):
            validate_manifest_completeness(manifest)
