"""Tests for domain models to verify structure and immutability."""

from datetime import datetime, date

import pytest

from job_aggregator.domain import (
    AccessMethod,
    AccessPolicy,
    AdapterDescriptor,
    AdapterKind,
    AutomationPermission,
    CollectionMode,
    CollectionRun,
    JobRecord,
    OperatingLimits,
    PolicyClassification,
    PolicyEvidence,
    Provenance,
    RedistributionPolicy,
    RedistributionStatus,
    RunStatus,
    SourceDefinition,
)


class TestCollectionMode:
    """Test collection mode enum."""
    
    def test_collection_mode_values(self):
        """Collection modes have expected values."""
        assert CollectionMode.DAILY.value == "daily"
        assert CollectionMode.MONTHLY.value == "monthly"
        assert CollectionMode.COMPANY_ATS.value == "company_ats"
        assert CollectionMode.ON_DEMAND.value == "on_demand"


class TestAdapterDescriptor:
    """Test adapter descriptor model."""
    
    def test_adapter_descriptor_creation(self):
        """Adapter descriptor can be created with all fields."""
        descriptor = AdapterDescriptor(
            adapter_id="test_adapter",
            source_id="test_source",
            supported_modes=(CollectionMode.DAILY,),
            adapter_kind=AdapterKind.PUBLIC_API,
            schema_version="1.0",
            requires_company_context=False,
            description="Test adapter"
        )
        
        assert descriptor.adapter_id == "test_adapter"
        assert descriptor.source_id == "test_source"
        assert CollectionMode.DAILY in descriptor.supported_modes
        assert descriptor.adapter_kind == AdapterKind.PUBLIC_API
        
    def test_adapter_descriptor_is_immutable(self):
        """Adapter descriptor is frozen."""
        descriptor = AdapterDescriptor(
            adapter_id="test",
            source_id="test",
            supported_modes=(CollectionMode.DAILY,),
            adapter_kind=AdapterKind.PUBLIC_API,
            schema_version="1.0"
        )
        
        with pytest.raises(Exception):  # FrozenInstanceError
            descriptor.adapter_id = "changed"


class TestSourceDefinition:
    """Test source definition model."""
    
    def test_source_definition_creation(self):
        """Source definition can be created."""
        source = SourceDefinition(
            source_id="example_source",
            adapter_id="example_adapter",
            modes=(CollectionMode.DAILY, CollectionMode.MONTHLY),
            enabled=True
        )
        
        assert source.source_id == "example_source"
        assert source.enabled is True
        assert len(source.modes) == 2


class TestAccessPolicy:
    """Test access policy model."""
    
    def test_access_policy_creation(self):
        """Access policy can be created with all required fields."""
        evidence = PolicyEvidence(
            url="https://example.com/terms",
            verified_at=date(2026, 1, 1),
            verified_by="reviewer"
        )
        
        redistribution = RedistributionPolicy(
            status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
            attribution_text="Example Source",
            license="MIT"
        )
        
        limits = OperatingLimits(
            requests_per_minute=30,
            concurrency=1
        )
        
        policy = AccessPolicy(
            source_id="example",
            classification=PolicyClassification.PERMITTED,
            access_method=AccessMethod.PUBLIC_API,
            automation_permission=AutomationPermission.ALLOWED,
            redistribution=redistribution,
            evidence=evidence,
            operating_limits=limits,
            enabled=True,
            policy_version="1.0"
        )
        
        assert policy.source_id == "example"
        assert policy.classification == PolicyClassification.PERMITTED
        assert policy.enabled is True


class TestJobRecord:
    """Test job record model."""
    
    def test_job_record_all_fields_nullable(self):
        """Job record can be created with minimal fields, others None."""
        provenance = Provenance(
            source_id="test",
            source_record_url=None,
            collected_via="test",
            policy_version="1.0",
            attribution={},
            redistribution={}
        )
        
        job = JobRecord(
            source_record_id="123",
            collection_timestamp="2026-01-01T00:00:00Z",
            provenance=provenance,
            # All other fields should default to None
        )
        
        assert job.source_record_id == "123"
        assert job.title is None
        assert job.organization is None
        assert job.location is None
        assert job.canonical_url is None
        assert job.description is None
        assert job.publication_timestamp is None
        assert job.employment_type is None
        assert job.compensation is None
        assert job.experience is None
        
    def test_job_record_with_full_data(self):
        """Job record can be created with all fields populated."""
        provenance = Provenance(
            source_id="test",
            source_record_url="https://example.com/job/123",
            collected_via="api",
            policy_version="1.0",
            attribution={"text": "Example Source"},
            redistribution={"status": "allowed"}
        )
        
        job = JobRecord(
            source_record_id="123",
            collection_timestamp="2026-01-01T00:00:00Z",
            provenance=provenance,
            title="Software Engineer",
            organization="Example Corp",
            location="Remote",
            canonical_url="https://example.com/job/123",
            description="Job description",
            publication_timestamp="2026-01-01T00:00:00Z",
            employment_type="full_time",
            compensation={"min": 100000, "max": 150000, "currency": "USD"},
            experience={"min_years": 3, "max_years": 5},
            source_data={"custom_field": "value"}
        )
        
        assert job.title == "Software Engineer"
        assert job.organization == "Example Corp"
        assert job.source_data["custom_field"] == "value"


class TestCollectionRun:
    """Test collection run model."""
    
    def test_collection_run_creation(self):
        """Collection run can be created."""
        run = CollectionRun(
            run_id="run-1",
            mode=CollectionMode.DAILY,
            status=RunStatus.QUEUED,
            created_at=datetime.now(),
            source_ids=("source1", "source2")
        )
        
        assert run.run_id == "run-1"
        assert run.mode == CollectionMode.DAILY
        assert run.status == RunStatus.QUEUED
        assert len(run.source_ids) == 2
        assert run.started_at is None
