"""Tests for progress management and checkpointing.

Tests Task 6.1-6.3: Checkpointing, resume, overrides.
Requirements: 7.1-7.8, 8.1-8.7
"""

import pytest
from datetime import datetime

from job_aggregator.services.progress_management import (
    CheckpointManager,
    CompanyProgressState,
    CompanyStage,
    CheckpointBoundary,
    Override,
    OverrideRegistry,
)


class TestCheckpointManager:
    """Test checkpoint management."""
    
    def test_create_checkpoint(self):
        """Checkpoint created at boundary."""
        manager = CheckpointManager()
        
        state = CompanyProgressState(
            run_id="run1",
            row_id="row1",
            company_name="Test Co",
            stage=CompanyStage.DISCOVERING,
            discovery_attempts=1,
        )
        
        updated = manager.create_checkpoint(state, CheckpointBoundary.DISCOVERY)
        
        assert updated.last_checkpoint == CheckpointBoundary.DISCOVERY
        assert updated.discovery_attempts == 1
    
    def test_get_checkpoint(self):
        """Checkpoint can be retrieved."""
        manager = CheckpointManager()
        
        state = CompanyProgressState(
            run_id="run1",
            row_id="row1",
            company_name="Test Co",
            stage=CompanyStage.DISCOVERING,
        )
        
        manager.create_checkpoint(state, CheckpointBoundary.DISCOVERY)
        
        retrieved = manager.get_checkpoint("run1", "row1")
        assert retrieved is not None
        assert retrieved.last_checkpoint == CheckpointBoundary.DISCOVERY
    
    def test_compatible_versions_allow_resume(self):
        """Compatible versions allow resume."""
        manager = CheckpointManager()
        
        checkpoint = CompanyProgressState(
            run_id="run1",
            row_id="row1",
            company_name="Test Co",
            stage=CompanyStage.COLLECTING,
            last_checkpoint=CheckpointBoundary.PAGE_ACCEPTED,
            file_hash="abc123",
            scanner_version="1.0",
            policy_version="1.0",
            override_version="1.0",
            contract_version="1.0",
        )
        
        compat = manager.check_compatibility(
            checkpoint,
            current_file_hash="abc123",
            current_scanner_version="1.0",
            current_policy_version="1.0",
            current_override_version="1.0",
            current_contract_version="1.0",
        )
        
        assert compat.is_compatible
        assert compat.can_resume
        assert len(compat.incompatible_reasons) == 0
    
    def test_file_change_invalidates_all(self):
        """File change invalidates all checkpoints."""
        manager = CheckpointManager()
        
        checkpoint = CompanyProgressState(
            run_id="run1",
            row_id="row1",
            company_name="Test Co",
            stage=CompanyStage.COLLECTING,
            file_hash="abc123",
            scanner_version="1.0",
            policy_version="1.0",
            override_version="1.0",
            contract_version="1.0",
        )
        
        compat = manager.check_compatibility(
            checkpoint,
            current_file_hash="xyz789",  # Changed!
            current_scanner_version="1.0",
            current_policy_version="1.0",
            current_override_version="1.0",
            current_contract_version="1.0",
        )
        
        assert not compat.is_compatible
        assert "file_changed" in compat.incompatible_reasons
        assert CheckpointBoundary.ROW_PLANNING in compat.invalidated_boundaries
    
    def test_policy_change_invalidates_discovery_onwards(self):
        """Policy change invalidates from discovery onwards."""
        manager = CheckpointManager()
        
        checkpoint = CompanyProgressState(
            run_id="run1",
            row_id="row1",
            company_name="Test Co",
            stage=CompanyStage.COLLECTING,
            file_hash="abc123",
            scanner_version="1.0",
            policy_version="1.0",
            override_version="1.0",
            contract_version="1.0",
        )
        
        compat = manager.check_compatibility(
            checkpoint,
            current_file_hash="abc123",
            current_scanner_version="1.0",
            current_policy_version="2.0",  # Changed!
            current_override_version="1.0",
            current_contract_version="1.0",
        )
        
        assert not compat.is_compatible
        assert "policy_version_changed" in compat.incompatible_reasons
        assert CheckpointBoundary.DISCOVERY in compat.invalidated_boundaries
        assert CheckpointBoundary.ROW_PLANNING not in compat.invalidated_boundaries
    
    def test_contract_change_invalidates_validation_onwards(self):
        """Contract change invalidates from validation onwards."""
        manager = CheckpointManager()
        
        checkpoint = CompanyProgressState(
            run_id="run1",
            row_id="row1",
            company_name="Test Co",
            stage=CompanyStage.COLLECTING,
            file_hash="abc123",
            scanner_version="1.0",
            policy_version="1.0",
            override_version="1.0",
            contract_version="1.0",
        )
        
        compat = manager.check_compatibility(
            checkpoint,
            current_file_hash="abc123",
            current_scanner_version="1.0",
            current_policy_version="1.0",
            current_override_version="1.0",
            current_contract_version="2.0",  # Changed!
        )
        
        assert not compat.is_compatible
        assert "contract_version_changed" in compat.incompatible_reasons
        assert CheckpointBoundary.SOURCE_VALIDATION in compat.invalidated_boundaries
        assert CheckpointBoundary.DISCOVERY not in compat.invalidated_boundaries
    
    def test_get_resume_state_compatible(self):
        """Resume state is checkpoint when compatible."""
        manager = CheckpointManager()
        
        checkpoint = CompanyProgressState(
            run_id="run1",
            row_id="row1",
            company_name="Test Co",
            stage=CompanyStage.COLLECTING,
            jobs_collected=50,
        )
        
        from job_aggregator.services.progress_management import CheckpointCompatibility
        
        compat = CheckpointCompatibility(
            is_compatible=True,
            can_resume=True,
        )
        
        resume_state = manager.get_resume_state(checkpoint, compat)
        
        assert resume_state == checkpoint
        assert resume_state.jobs_collected == 50


class TestOverrideRegistry:
    """Test override registry."""
    
    def test_add_override(self):
        """Override can be added."""
        registry = OverrideRegistry()
        
        override = Override(
            override_id="ovr1",
            target_row_id="row1",
            target_company_identity=None,
            field="career_url",
            replacement_value="https://new-url.com",
            rationale="URL changed",
            evidence_ref="email:2024-12-25",
            reviewer="admin",
            review_timestamp=datetime.now(),
        )
        
        registry.add_override(override)
        
        overrides = registry.get_overrides_for_row("row1")
        assert len(overrides) == 1
        assert overrides[0].replacement_value == "https://new-url.com"
    
    def test_disabled_override_not_returned(self):
        """Disabled overrides not returned."""
        registry = OverrideRegistry()
        
        override = Override(
            override_id="ovr1",
            target_row_id="row1",
            target_company_identity=None,
            field="career_url",
            replacement_value="https://new-url.com",
            rationale="Test",
            evidence_ref="test",
            reviewer="admin",
            review_timestamp=datetime.now(),
            enabled=False,
        )
        
        registry.add_override(override)
        
        overrides = registry.get_overrides_for_row("row1")
        assert len(overrides) == 0
    
    def test_conflict_detection(self):
        """Conflicting overrides detected."""
        registry = OverrideRegistry()
        
        override1 = Override(
            override_id="ovr1",
            target_row_id="row1",
            target_company_identity=None,
            field="career_url",
            replacement_value="https://url1.com",
            rationale="Test",
            evidence_ref="test",
            reviewer="admin",
            review_timestamp=datetime.now(),
        )
        
        override2 = Override(
            override_id="ovr2",
            target_row_id="row1",
            target_company_identity=None,
            field="career_url",
            replacement_value="https://url2.com",  # Conflict!
            rationale="Test",
            evidence_ref="test",
            reviewer="admin",
            review_timestamp=datetime.now(),
        )
        
        registry.add_override(override1)
        registry.add_override(override2)
        
        conflicts = registry.check_conflicts("row1")
        assert len(conflicts) > 0
    
    def test_no_conflict_different_fields(self):
        """No conflict for different fields."""
        registry = OverrideRegistry()
        
        override1 = Override(
            override_id="ovr1",
            target_row_id="row1",
            target_company_identity=None,
            field="career_url",
            replacement_value="https://url1.com",
            rationale="Test",
            evidence_ref="test",
            reviewer="admin",
            review_timestamp=datetime.now(),
        )
        
        override2 = Override(
            override_id="ovr2",
            target_row_id="row1",
            target_company_identity=None,
            field="ats_family",
            replacement_value="Greenhouse",
            rationale="Test",
            evidence_ref="test",
            reviewer="admin",
            review_timestamp=datetime.now(),
        )
        
        registry.add_override(override1)
        registry.add_override(override2)
        
        conflicts = registry.check_conflicts("row1")
        assert len(conflicts) == 0
    
    def test_cannot_override_to_success_without_evidence(self):
        """Cannot override terminal classification to success."""
        registry = OverrideRegistry()
        
        override = Override(
            override_id="ovr1",
            target_row_id="row1",
            target_company_identity=None,
            field="terminal_classification",
            replacement_value="covered",  # Cannot fabricate success
            rationale="Test",
            evidence_ref="test",
            reviewer="admin",
            review_timestamp=datetime.now(),
        )
        
        with pytest.raises(ValueError, match="Cannot override to success"):
            registry.add_override(override)
