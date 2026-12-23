"""Tests for record normalization, provenance, and redistribution filtering.

These tests verify that the record normalizer:
- Normalizes all common fields explicitly (with nulls for missing data)
- Adds complete provenance metadata
- Filters fields based on redistribution policy
- Preserves permitted source-specific data
- Never applies AI filtering or candidate matching
- Keeps cross-source records separate
"""

import pytest
from datetime import datetime

from job_aggregator.application.record_normalizer import (
    DeduplicationIdentifier,
    RawJobData,
    RecordNormalizer,
    filter_fields_for_redistribution,
)
from job_aggregator.domain.models import (
    AccessMethod,
    JobRecord,
    PolicyDecision,
    PolicyOutcome,
    Provenance,
    RedistributionPolicy,
    RedistributionStatus,
    OperatingLimits,
)


class FakeClock:
    """Fake clock for deterministic timestamps."""
    
    def __init__(self, timestamp: str = "2026-01-01T00:00:00Z"):
        self.timestamp = timestamp
        self._dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    
    def now(self):
        """Return a fake datetime with custom isoformat that returns Z suffix."""
        # Return a wrapper that provides isoformat with Z suffix
        class FakeDatetime:
            def __init__(self, dt):
                self._dt = dt
            
            def isoformat(self):
                # Return ISO format with Z suffix for UTC
                return self._dt.isoformat().replace("+00:00", "Z")
        
        return FakeDatetime(self._dt)


@pytest.fixture
def fake_clock():
    """Provide a fake clock for testing."""
    return FakeClock()


@pytest.fixture
def normalizer(fake_clock):
    """Provide a record normalizer with fake clock."""
    return RecordNormalizer(clock=fake_clock)


@pytest.fixture
def permitted_policy_decision():
    """Provide a policy decision that permits collection and redistribution."""
    return PolicyDecision(
        source_id="example_source",
        outcome=PolicyOutcome.PERMIT,
        reason_code="verified_permitted",
        policy_version="policy-v1",
        evidence_reference="https://example.com/terms",
        limits=OperatingLimits(),
        redistribution=RedistributionPolicy(
            status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
            allowed_fields=(
                "source_record_id",
                "title",
                "organization",
                "location",
                "canonical_url",
            ),
            attribution_text="Provided by Example Source",
            attribution_url="https://example.com",
            license="example-license",
            obligations=("retain_attribution",),
        ),
    )


@pytest.fixture
def unrestricted_policy_decision():
    """Provide a policy decision with no field restrictions."""
    return PolicyDecision(
        source_id="example_source",
        outcome=PolicyOutcome.PERMIT,
        reason_code="verified_permitted",
        policy_version="policy-v1",
        evidence_reference="https://example.com/terms",
        limits=OperatingLimits(),
        redistribution=RedistributionPolicy(
            status=RedistributionStatus.ALLOWED,
            allowed_fields=None,  # No restrictions
        ),
    )


@pytest.fixture
def not_permitted_policy_decision():
    """Provide a policy decision that does not permit redistribution."""
    return PolicyDecision(
        source_id="example_source",
        outcome=PolicyOutcome.PERMIT,
        reason_code="collection_only",
        policy_version="policy-v1",
        evidence_reference=None,
        limits=OperatingLimits(),
        redistribution=RedistributionPolicy(
            status=RedistributionStatus.NOT_PERMITTED,
        ),
    )


class TestRecordNormalizer:
    """Test suite for RecordNormalizer."""
    
    def test_normalize_all_fields_present(
        self, normalizer, permitted_policy_decision
    ):
        """Test normalization when all fields are present."""
        raw_data = RawJobData(
            source_record_id="job-123",
            title="Software Engineer",
            organization="Example Corp",
            location="San Francisco, CA",
            canonical_url="https://example.com/jobs/123",
            description="Build great software",
            publication_timestamp="2026-01-01T10:00:00Z",
            employment_type="full_time",
            compensation={"min": 100000, "max": 150000, "currency": "USD"},
            experience={"min_years": 2, "max_years": 5},
            source_data={"source_category": "engineering"},
            source_record_url="https://example.com/jobs/123",
        )
        
        result = normalizer.normalize(
            raw_data=raw_data,
            source_id="example_source",
            policy_decision=permitted_policy_decision,
            collected_via="public_api",
        )
        
        # Verify all common fields are present
        assert result.source_record_id == "job-123"
        assert result.title == "Software Engineer"
        assert result.organization == "Example Corp"
        assert result.location == "San Francisco, CA"
        assert result.canonical_url == "https://example.com/jobs/123"
        assert result.description == "Build great software"
        assert result.publication_timestamp == "2026-01-01T10:00:00Z"
        assert result.employment_type == "full_time"
        assert result.compensation == {"min": 100000, "max": 150000, "currency": "USD"}
        assert result.experience == {"min_years": 2, "max_years": 5}
        assert result.collection_timestamp == "2026-01-01T00:00:00Z"
        
        # Verify provenance
        assert result.provenance.source_id == "example_source"
        assert result.provenance.collected_via == "public_api"
        assert result.provenance.policy_version == "policy-v1"
        assert result.provenance.source_record_url == "https://example.com/jobs/123"
    
    def test_normalize_all_fields_missing(
        self, normalizer, permitted_policy_decision
    ):
        """Test normalization when all optional fields are missing."""
        raw_data = RawJobData()
        
        result = normalizer.normalize(
            raw_data=raw_data,
            source_id="example_source",
            policy_decision=permitted_policy_decision,
            collected_via="rss",
        )
        
        # All common fields should be explicitly None
        assert result.source_record_id is None
        assert result.title is None
        assert result.organization is None
        assert result.location is None
        assert result.canonical_url is None
        assert result.description is None
        assert result.publication_timestamp is None
        assert result.employment_type is None
        assert result.compensation is None
        assert result.experience is None
        
        # Timestamp and provenance should still be present
        assert result.collection_timestamp == "2026-01-01T00:00:00Z"
        assert result.provenance.source_id == "example_source"
    
    def test_normalize_preserves_explicit_experience(
        self, normalizer, permitted_policy_decision
    ):
        """Test that explicit experience information is preserved without filtering."""
        # Test dict experience
        raw_data = RawJobData(
            title="Senior Engineer",
            experience={"min_years": 5, "max_years": 10},
        )
        
        result = normalizer.normalize(
            raw_data=raw_data,
            source_id="example_source",
            policy_decision=permitted_policy_decision,
            collected_via="public_api",
        )
        
        assert result.experience == {"min_years": 5, "max_years": 10}
        
        # Test string experience
        raw_data_str = RawJobData(
            title="Junior Engineer",
            experience="0-2 years",
        )
        
        result_str = normalizer.normalize(
            raw_data=raw_data_str,
            source_id="example_source",
            policy_decision=permitted_policy_decision,
            collected_via="public_api",
        )
        
        assert result_str.experience == "0-2 years"
    
    def test_normalize_builds_attribution_metadata(
        self, normalizer, permitted_policy_decision
    ):
        """Test that attribution metadata is correctly built from policy."""
        raw_data = RawJobData(title="Engineer")
        
        result = normalizer.normalize(
            raw_data=raw_data,
            source_id="example_source",
            policy_decision=permitted_policy_decision,
            collected_via="public_api",
        )
        
        attribution = result.provenance.attribution
        assert attribution["required"] is True
        assert attribution["text"] == "Provided by Example Source"
        assert attribution["url"] == "https://example.com"
        assert attribution["license"] == "example-license"
    
    def test_normalize_builds_redistribution_metadata(
        self, normalizer, permitted_policy_decision
    ):
        """Test that redistribution metadata is correctly built from policy."""
        raw_data = RawJobData(title="Engineer")
        
        result = normalizer.normalize(
            raw_data=raw_data,
            source_id="example_source",
            policy_decision=permitted_policy_decision,
            collected_via="public_api",
        )
        
        redistribution = result.provenance.redistribution
        assert redistribution["status"] == "allowed_with_attribution"
        assert redistribution["obligations"] == ["retain_attribution"]
        assert "allowed_fields" in redistribution
    
    def test_normalize_filters_source_data_by_allowed_fields(
        self, normalizer, permitted_policy_decision
    ):
        """Test that source-specific data is filtered by allowed_fields policy."""
        raw_data = RawJobData(
            title="Engineer",
            source_data={
                "source_category": "engineering",  # Not in allowed_fields
                "source_tags": ["python", "backend"],  # Not in allowed_fields
                "source_internal_id": "12345",  # Not in allowed_fields
            },
        )
        
        result = normalizer.normalize(
            raw_data=raw_data,
            source_id="example_source",
            policy_decision=permitted_policy_decision,
            collected_via="public_api",
        )
        
        # Source data should be empty since no fields are in allowed_fields
        assert result.source_data == {}
    
    def test_normalize_preserves_all_source_data_when_unrestricted(
        self, normalizer, unrestricted_policy_decision
    ):
        """Test that source data is preserved when no field restrictions exist."""
        raw_data = RawJobData(
            title="Engineer",
            source_data={
                "source_category": "engineering",
                "source_tags": ["python", "backend"],
                "source_internal_id": "12345",
            },
        )
        
        result = normalizer.normalize(
            raw_data=raw_data,
            source_id="example_source",
            policy_decision=unrestricted_policy_decision,
            collected_via="public_api",
        )
        
        # All source data should be preserved
        assert result.source_data == {
            "source_category": "engineering",
            "source_tags": ["python", "backend"],
            "source_internal_id": "12345",
        }
    
    def test_normalize_suppresses_all_when_not_permitted(
        self, normalizer, not_permitted_policy_decision
    ):
        """Test that source data is suppressed when redistribution not permitted."""
        raw_data = RawJobData(
            title="Engineer",
            source_data={
                "source_category": "engineering",
                "source_tags": ["python"],
            },
        )
        
        result = normalizer.normalize(
            raw_data=raw_data,
            source_id="example_source",
            policy_decision=not_permitted_policy_decision,
            collected_via="public_api",
        )
        
        # Source data should be empty
        assert result.source_data == {}
    
    def test_normalize_raises_on_missing_redistribution_policy(
        self, normalizer
    ):
        """Test that normalization fails when policy lacks redistribution rules."""
        raw_data = RawJobData(title="Engineer")
        
        # Policy decision without redistribution
        invalid_policy = PolicyDecision(
            source_id="example_source",
            outcome=PolicyOutcome.PERMIT,
            reason_code="verified_permitted",
            policy_version="policy-v1",
            redistribution=None,  # Missing
        )
        
        with pytest.raises(ValueError, match="lacks redistribution rules"):
            normalizer.normalize(
                raw_data=raw_data,
                source_id="example_source",
                policy_decision=invalid_policy,
                collected_via="public_api",
            )
    
    def test_cross_source_records_remain_separate(
        self, normalizer, permitted_policy_decision
    ):
        """Test that overlapping cross-source records keep separate provenance."""
        # Same job from two different sources
        raw_data = RawJobData(
            source_record_id="job-123",
            title="Software Engineer",
            organization="Example Corp",
        )
        
        result1 = normalizer.normalize(
            raw_data=raw_data,
            source_id="source_one",
            policy_decision=permitted_policy_decision,
            collected_via="public_api",
        )
        
        result2 = normalizer.normalize(
            raw_data=raw_data,
            source_id="source_two",
            policy_decision=permitted_policy_decision,
            collected_via="rss",
        )
        
        # Records should have different provenance
        assert result1.provenance.source_id == "source_one"
        assert result2.provenance.source_id == "source_two"
        assert result1.provenance.collected_via == "public_api"
        assert result2.provenance.collected_via == "rss"
        
        # But same normalized data
        assert result1.title == result2.title
        assert result1.organization == result2.organization


class TestDeduplicationIdentifier:
    """Test suite for DeduplicationIdentifier."""
    
    def test_identity_uses_source_record_id_when_available(self):
        """Test that preferred identity uses (source_id, source_record_id)."""
        identifier = DeduplicationIdentifier()
        
        job_record = JobRecord(
            source_record_id="job-123",
            collection_timestamp="2026-01-01T00:00:00Z",
            provenance=Provenance(
                source_id="example_source",
                source_record_url=None,
                collected_via="public_api",
                policy_version="v1",
                attribution={},
                redistribution={},
            ),
            title="Engineer",
        )
        
        identity = identifier.compute_identity("example_source", job_record)
        assert identity == "example_source:job-123"
    
    def test_identity_uses_canonical_url_as_fallback(self):
        """Test that canonical URL is used when source_record_id is missing."""
        identifier = DeduplicationIdentifier()
        
        job_record = JobRecord(
            source_record_id=None,
            collection_timestamp="2026-01-01T00:00:00Z",
            provenance=Provenance(
                source_id="example_source",
                source_record_url=None,
                collected_via="rss",
                policy_version="v1",
                attribution={},
                redistribution={},
            ),
            canonical_url="https://example.com/jobs/123",
            title="Engineer",
        )
        
        identity = identifier.compute_identity("example_source", job_record)
        assert identity == "example_source:url:https://example.com/jobs/123"
    
    def test_identity_uses_composite_as_last_resort(self):
        """Test deterministic identity from title+organization+location."""
        identifier = DeduplicationIdentifier()
        
        job_record = JobRecord(
            source_record_id=None,
            collection_timestamp="2026-01-01T00:00:00Z",
            provenance=Provenance(
                source_id="example_source",
                source_record_url=None,
                collected_via="public_api",
                policy_version="v1",
                attribution={},
                redistribution={},
            ),
            canonical_url=None,
            title="Software Engineer",
            organization="Example Corp",
            location="San Francisco",
        )
        
        identity = identifier.compute_identity("example_source", job_record)
        assert identity.startswith("example_source:hash:")
        
        # Should be deterministic - same input produces same identity
        identity2 = identifier.compute_identity("example_source", job_record)
        assert identity == identity2
    
    def test_identity_different_for_different_sources(self):
        """Test that same record from different sources has different identity."""
        identifier = DeduplicationIdentifier()
        
        job_record = JobRecord(
            source_record_id="job-123",
            collection_timestamp="2026-01-01T00:00:00Z",
            provenance=Provenance(
                source_id="source_one",
                source_record_url=None,
                collected_via="public_api",
                policy_version="v1",
                attribution={},
                redistribution={},
            ),
            title="Engineer",
        )
        
        identity1 = identifier.compute_identity("source_one", job_record)
        identity2 = identifier.compute_identity("source_two", job_record)
        
        assert identity1 != identity2
        assert identity1 == "source_one:job-123"
        assert identity2 == "source_two:job-123"


class TestFilterFieldsForRedistribution:
    """Test suite for filter_fields_for_redistribution utility."""
    
    def test_filter_suppresses_all_when_not_permitted(self):
        """Test that all fields except provenance are suppressed when not permitted."""
        job_record = JobRecord(
            source_record_id="job-123",
            collection_timestamp="2026-01-01T00:00:00Z",
            provenance=Provenance(
                source_id="example_source",
                source_record_url=None,
                collected_via="public_api",
                policy_version="v1",
                attribution={},
                redistribution={},
            ),
            title="Software Engineer",
            organization="Example Corp",
            location="San Francisco",
            source_data={"category": "engineering"},
        )
        
        policy = RedistributionPolicy(
            status=RedistributionStatus.NOT_PERMITTED,
        )
        
        filtered = filter_fields_for_redistribution(job_record, policy)
        
        # All data fields should be None
        assert filtered.source_record_id is None
        assert filtered.title is None
        assert filtered.organization is None
        assert filtered.location is None
        assert filtered.source_data == {}
        
        # Provenance should remain
        assert filtered.provenance == job_record.provenance
    
    def test_filter_preserves_allowed_fields(self):
        """Test that only allowed fields are preserved."""
        job_record = JobRecord(
            source_record_id="job-123",
            collection_timestamp="2026-01-01T00:00:00Z",
            provenance=Provenance(
                source_id="example_source",
                source_record_url=None,
                collected_via="public_api",
                policy_version="v1",
                attribution={},
                redistribution={},
            ),
            title="Software Engineer",
            organization="Example Corp",
            location="San Francisco",
            description="Build software",
            source_data={"category": "engineering", "priority": "high"},
        )
        
        policy = RedistributionPolicy(
            status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
            allowed_fields=("title", "organization", "category"),
        )
        
        filtered = filter_fields_for_redistribution(job_record, policy)
        
        # Allowed fields preserved
        assert filtered.title == "Software Engineer"
        assert filtered.organization == "Example Corp"
        assert filtered.source_data == {"category": "engineering"}
        
        # Disallowed fields suppressed
        assert filtered.location is None
        assert filtered.description is None
        assert "priority" not in filtered.source_data
    
    def test_filter_preserves_all_when_no_restrictions(self):
        """Test that all fields are preserved when no restrictions exist."""
        job_record = JobRecord(
            source_record_id="job-123",
            collection_timestamp="2026-01-01T00:00:00Z",
            provenance=Provenance(
                source_id="example_source",
                source_record_url=None,
                collected_via="public_api",
                policy_version="v1",
                attribution={},
                redistribution={},
            ),
            title="Software Engineer",
            organization="Example Corp",
            source_data={"category": "engineering"},
        )
        
        policy = RedistributionPolicy(
            status=RedistributionStatus.ALLOWED,
            allowed_fields=None,  # No restrictions
        )
        
        filtered = filter_fields_for_redistribution(job_record, policy)
        
        # Everything should be preserved
        assert filtered == job_record
    
    def test_filter_suppresses_all_when_no_policy(self):
        """Test that all fields are suppressed when policy is None."""
        job_record = JobRecord(
            source_record_id="job-123",
            collection_timestamp="2026-01-01T00:00:00Z",
            provenance=Provenance(
                source_id="example_source",
                source_record_url=None,
                collected_via="public_api",
                policy_version="v1",
                attribution={},
                redistribution={},
            ),
            title="Software Engineer",
            source_data={"category": "engineering"},
        )
        
        filtered = filter_fields_for_redistribution(job_record, None)
        
        # All data should be suppressed
        assert filtered.source_record_id is None
        assert filtered.title is None
        assert filtered.source_data == {}
        
        # Provenance remains
        assert filtered.provenance == job_record.provenance


class TestNoAIFilteringOrRanking:
    """Verify that the normalizer never applies AI filtering or candidate matching."""
    
    def test_normalizer_preserves_all_records_without_filtering(
        self, normalizer, permitted_policy_decision
    ):
        """Test that records are never filtered by AI or candidate fit."""
        # Records that might be filtered by an AI system
        records = [
            RawJobData(title="Intern - Software Development"),  # Entry level
            RawJobData(title="Chief Technology Officer"),  # C-level
            RawJobData(title="Custodian"),  # Non-technical
            RawJobData(title="Blockchain Ninja Rockstar"),  # Unusual title
            RawJobData(),  # Empty record
        ]
        
        results = [
            normalizer.normalize(
                raw_data=raw,
                source_id="example_source",
                policy_decision=permitted_policy_decision,
                collected_via="public_api",
            )
            for raw in records
        ]
        
        # All records should be normalized without rejection
        assert len(results) == 5
        for result in results:
            assert isinstance(result, JobRecord)
            assert result.provenance.source_id == "example_source"
    
    def test_normalizer_never_requires_experience(
        self, normalizer, permitted_policy_decision
    ):
        """Test that records without experience are accepted."""
        raw_data = RawJobData(
            title="Software Engineer",
            experience=None,  # No experience specified
        )
        
        result = normalizer.normalize(
            raw_data=raw_data,
            source_id="example_source",
            policy_decision=permitted_policy_decision,
            collected_via="public_api",
        )
        
        # Record should be accepted with explicit null experience
        assert result.experience is None
        assert result.title == "Software Engineer"
