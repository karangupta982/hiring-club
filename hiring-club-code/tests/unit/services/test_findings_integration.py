"""
Unit tests for Task 7: Findings Integration.

Tests AcceptedJobLedger, IdentityBijectionValidator, and FindingsAssembler
following spec requirements for exact one-to-one correspondence and evidence linking.
"""

import pytest
from datetime import datetime, timezone

from job_aggregator.domain.company_coverage import ATSFamily
from job_aggregator.services.findings_integration import (
    AcceptedJob,
    AcceptedJobIdentity,
    AcceptedJobLedger,
    FindingsDocument,
    FindingsJobRecord,
    FindingsAssembler,
    IdentityBijectionValidator,
    BijectionViolation,
)


class TestAcceptedJobLedger:
    """Test AcceptedJobLedger tracks accepted jobs per company."""

    def _create_job(self, source_job_id: str, row_id: str = "row:abc123:1", company_name: str = "ACME Corp") -> AcceptedJob:
        """Helper to create an AcceptedJob."""
        return AcceptedJob(
            identity=AcceptedJobIdentity("test-source", source_job_id),
            company_row_ids=(row_id,),
            company_names=(company_name,),
            source_job_id=source_job_id,
            title=f"Job {source_job_id}",
            location="Remote",
            canonical_url=f"https://example.com/jobs/{source_job_id}",
            description="Test job description",
            source_identifier="test-source",
            ats_family=ATSFamily.GREENHOUSE,
        )

    def test_ledger_creation(self):
        """Test creating a ledger."""
        job1 = self._create_job("job-1")
        job2 = self._create_job("job-2")
        
        ledger = AcceptedJobLedger(
            run_id="run-123",
            ledger_version="1.0",
            created_at=datetime.now(timezone.utc),
            accepted_jobs=(job1, job2),
            total_accepted=2,
            unique_sources=1,
            companies_covered=1,
        )
        
        assert ledger.total_accepted == 2
        assert len(ledger.accepted_jobs) == 2
        assert ledger.unique_sources == 1

    def test_get_identity_set(self):
        """Test getting set of all identities."""
        job1 = self._create_job("job-1")
        job2 = self._create_job("job-2")
        
        ledger = AcceptedJobLedger(
            run_id="run-123",
            ledger_version="1.0",
            created_at=datetime.now(timezone.utc),
            accepted_jobs=(job1, job2),
            total_accepted=2,
            unique_sources=1,
            companies_covered=1,
        )
        
        identities = ledger.get_identity_set()
        
        assert len(identities) == 2
        assert AcceptedJobIdentity("test-source", "job-1") in identities
        assert AcceptedJobIdentity("test-source", "job-2") in identities

    def test_get_identity_counts(self):
        """Test getting identity counts."""
        job1 = self._create_job("job-1")
        job2 = self._create_job("job-2")
        
        ledger = AcceptedJobLedger(
            run_id="run-123",
            ledger_version="1.0",
            created_at=datetime.now(timezone.utc),
            accepted_jobs=(job1, job2),
            total_accepted=2,
            unique_sources=1,
            companies_covered=1,
        )
        
        counts = ledger.get_identity_counts()
        
        assert counts[AcceptedJobIdentity("test-source", "job-1")] == 1
        assert counts[AcceptedJobIdentity("test-source", "job-2")] == 1

    def test_identity_counts_detects_duplicates(self):
        """Test that identity counts can detect duplicates."""
        job1 = self._create_job("job-1")
        job1_dup = self._create_job("job-1")  # Same identity
        
        ledger = AcceptedJobLedger(
            run_id="run-123",
            ledger_version="1.0",
            created_at=datetime.now(timezone.utc),
            accepted_jobs=(job1, job1_dup),
            total_accepted=2,
            unique_sources=1,
            companies_covered=1,
        )
        
        counts = ledger.get_identity_counts()
        
        # Should show duplicate
        assert counts[AcceptedJobIdentity("test-source", "job-1")] == 2


class TestFindingsDocument:
    """Test FindingsDocument structure."""

    def test_add_source(self):
        """Test adding a source."""
        doc = FindingsDocument(
            run_id="run-123",
            generated_at=datetime.now(timezone.utc),
        )
        
        doc.add_source("test-source")
        
        assert "test-source" in doc.sources
        assert doc.sources["test-source"]["jobs"] == []

    def test_add_job(self):
        """Test adding a job to a source."""
        doc = FindingsDocument(
            run_id="run-123",
            generated_at=datetime.now(timezone.utc),
        )
        
        job = FindingsJobRecord(
            source_job_id="job-1",
            company_row_id="row:abc:1",
            company_name="ACME Corp",
            source_identifier="test-source",
            ats_family="Greenhouse",
            title="Software Engineer",
            location="Remote",
            canonical_url="https://example.com/jobs/1",
            description="Great job",
            publication_timestamp=None,
            employment_type=None,
            compensation=None,
            experience_level=None,
            collection_timestamp=datetime.now(timezone.utc).isoformat(),
            policy_version="1.0",
        )
        
        doc.add_job("test-source", job)
        
        assert "test-source" in doc.sources
        assert len(doc.sources["test-source"]["jobs"]) == 1
        assert doc.sources["test-source"]["jobs"][0]["source_job_id"] == "job-1"

    def test_get_all_identities(self):
        """Test getting all identities for a source."""
        doc = FindingsDocument(
            run_id="run-123",
            generated_at=datetime.now(timezone.utc),
        )
        
        job1 = FindingsJobRecord(
            source_job_id="job-1",
            company_row_id="row:abc:1",
            company_name="ACME Corp",
            source_identifier="test-source",
            ats_family="Greenhouse",
            title="Job 1",
            location="Remote",
            canonical_url="https://example.com/jobs/1",
            description=None,
            publication_timestamp=None,
            employment_type=None,
            compensation=None,
            experience_level=None,
            collection_timestamp=datetime.now(timezone.utc).isoformat(),
            policy_version="1.0",
        )
        
        job2 = FindingsJobRecord(
            source_job_id="job-2",
            company_row_id="row:abc:1",
            company_name="ACME Corp",
            source_identifier="test-source",
            ats_family="Greenhouse",
            title="Job 2",
            location="Remote",
            canonical_url="https://example.com/jobs/2",
            description=None,
            publication_timestamp=None,
            employment_type=None,
            compensation=None,
            experience_level=None,
            collection_timestamp=datetime.now(timezone.utc).isoformat(),
            policy_version="1.0",
        )
        
        doc.add_job("test-source", job1)
        doc.add_job("test-source", job2)
        
        identities = doc.get_all_identities("test-source")
        
        assert len(identities) == 2
        assert AcceptedJobIdentity("test-source", "job-1") in identities
        assert AcceptedJobIdentity("test-source", "job-2") in identities


class TestIdentityBijectionValidator:
    """Test IdentityBijectionValidator enforces exact one-to-one correspondence."""

    def _create_job(self, source_job_id: str) -> AcceptedJob:
        """Helper to create an AcceptedJob."""
        return AcceptedJob(
            identity=AcceptedJobIdentity("test-source", source_job_id),
            company_row_ids=("row:abc123:1",),
            company_names=("ACME Corp",),
            source_job_id=source_job_id,
            title=f"Job {source_job_id}",
            location="Remote",
            canonical_url=f"https://example.com/jobs/{source_job_id}",
            description="Test job",
            source_identifier="test-source",
            ats_family=ATSFamily.GREENHOUSE,
        )

    def _create_findings_job(self, source_job_id: str) -> FindingsJobRecord:
        """Helper to create a FindingsJobRecord."""
        return FindingsJobRecord(
            source_job_id=source_job_id,
            company_row_id="row:abc123:1",
            company_name="ACME Corp",
            source_identifier="test-source",
            ats_family="Greenhouse",
            title=f"Job {source_job_id}",
            location="Remote",
            canonical_url=f"https://example.com/jobs/{source_job_id}",
            description="Test job",
            publication_timestamp=None,
            employment_type=None,
            compensation=None,
            experience_level=None,
            collection_timestamp=datetime.now(timezone.utc).isoformat(),
            policy_version="1.0",
        )

    def test_valid_bijection(self):
        """Test validation passes for exact one-to-one correspondence."""
        job1 = self._create_job("job-1")
        job2 = self._create_job("job-2")
        
        ledger = AcceptedJobLedger(
            run_id="run-123",
            ledger_version="1.0",
            created_at=datetime.now(timezone.utc),
            accepted_jobs=(job1, job2),
            total_accepted=2,
            unique_sources=1,
            companies_covered=1,
        )
        
        findings = FindingsDocument(
            run_id="run-123",
            generated_at=datetime.now(timezone.utc),
        )
        findings.add_job("test-source", self._create_findings_job("job-1"))
        findings.add_job("test-source", self._create_findings_job("job-2"))
        
        validator = IdentityBijectionValidator()
        result = validator.validate(ledger, findings, "test-source")
        
        assert result.is_valid is True
        assert len(result.violations) == 0

    def test_missing_in_findings(self):
        """Test validation fails when job missing in findings."""
        job1 = self._create_job("job-1")
        job2 = self._create_job("job-2")
        
        ledger = AcceptedJobLedger(
            run_id="run-123",
            ledger_version="1.0",
            created_at=datetime.now(timezone.utc),
            accepted_jobs=(job1, job2),
            total_accepted=2,
            unique_sources=1,
            companies_covered=1,
        )
        
        findings = FindingsDocument(
            run_id="run-123",
            generated_at=datetime.now(timezone.utc),
        )
        # Only add job-1, missing job-2
        findings.add_job("test-source", self._create_findings_job("job-1"))
        
        validator = IdentityBijectionValidator()
        result = validator.validate(ledger, findings, "test-source")
        
        assert result.is_valid is False
        assert len(result.violations) == 1
        assert result.violations[0].violation_type == "missing_in_findings"
        assert result.violations[0].identity == AcceptedJobIdentity("test-source", "job-2")

    def test_extra_in_findings(self):
        """Test validation fails when extra job in findings."""
        job1 = self._create_job("job-1")
        
        ledger = AcceptedJobLedger(
            run_id="run-123",
            ledger_version="1.0",
            created_at=datetime.now(timezone.utc),
            accepted_jobs=(job1,),
            total_accepted=1,
            unique_sources=1,
            companies_covered=1,
        )
        
        findings = FindingsDocument(
            run_id="run-123",
            generated_at=datetime.now(timezone.utc),
        )
        findings.add_job("test-source", self._create_findings_job("job-1"))
        findings.add_job("test-source", self._create_findings_job("job-2"))  # Extra
        
        validator = IdentityBijectionValidator()
        result = validator.validate(ledger, findings, "test-source")
        
        assert result.is_valid is False
        assert len(result.violations) == 1
        assert result.violations[0].violation_type == "extra_in_findings"
        assert result.violations[0].identity == AcceptedJobIdentity("test-source", "job-2")

    def test_duplicate_in_accepted(self):
        """Test validation fails when duplicate in accepted."""
        job1 = self._create_job("job-1")
        job1_dup = self._create_job("job-1")  # Duplicate
        
        ledger = AcceptedJobLedger(
            run_id="run-123",
            ledger_version="1.0",
            created_at=datetime.now(timezone.utc),
            accepted_jobs=(job1, job1_dup),
            total_accepted=2,
            unique_sources=1,
            companies_covered=1,
        )
        
        findings = FindingsDocument(
            run_id="run-123",
            generated_at=datetime.now(timezone.utc),
        )
        findings.add_job("test-source", self._create_findings_job("job-1"))
        
        validator = IdentityBijectionValidator()
        result = validator.validate(ledger, findings, "test-source")
        
        assert result.is_valid is False
        assert any(v.violation_type == "duplicate_in_accepted" for v in result.violations)

    def test_duplicate_in_findings(self):
        """Test validation fails when duplicate in findings."""
        job1 = self._create_job("job-1")
        
        ledger = AcceptedJobLedger(
            run_id="run-123",
            ledger_version="1.0",
            created_at=datetime.now(timezone.utc),
            accepted_jobs=(job1,),
            total_accepted=1,
            unique_sources=1,
            companies_covered=1,
        )
        
        findings = FindingsDocument(
            run_id="run-123",
            generated_at=datetime.now(timezone.utc),
        )
        findings.add_job("test-source", self._create_findings_job("job-1"))
        findings.add_job("test-source", self._create_findings_job("job-1"))  # Duplicate
        
        validator = IdentityBijectionValidator()
        result = validator.validate(ledger, findings, "test-source")
        
        assert result.is_valid is False
        assert any(v.violation_type == "duplicate_in_findings" for v in result.violations)


class TestFindingsAssembler:
    """Test FindingsAssembler links ledger with findings."""

    def _create_job(self, source_job_id: str) -> AcceptedJob:
        """Helper to create an AcceptedJob."""
        return AcceptedJob(
            identity=AcceptedJobIdentity("company-career-portals", source_job_id),
            company_row_ids=("row:abc123:1",),
            company_names=("ACME Corp",),
            source_job_id=source_job_id,
            title=f"Job {source_job_id}",
            location="Remote",
            canonical_url=f"https://example.com/jobs/{source_job_id}",
            description="Test job",
            source_identifier="acme-corp-careers",
            ats_family=ATSFamily.GREENHOUSE,
        )

    def test_assemble_basic(self):
        """Test basic assembly."""
        job1 = self._create_job("job-1")
        job2 = self._create_job("job-2")
        
        ledger = AcceptedJobLedger(
            run_id="run-123",
            ledger_version="1.0",
            created_at=datetime.now(timezone.utc),
            accepted_jobs=(job1, job2),
            total_accepted=2,
            unique_sources=1,
            companies_covered=1,
        )
        
        assembler = FindingsAssembler()
        findings = assembler.assemble(ledger, "run-123")
        
        assert findings.run_id == "run-123"
        assert "company-career-portals" in findings.sources
        assert len(findings.sources["company-career-portals"]["jobs"]) == 2

    def test_assemble_validates_bijection(self):
        """Test that assembly creates valid bijection."""
        job1 = self._create_job("job-1")
        job2 = self._create_job("job-2")
        
        ledger = AcceptedJobLedger(
            run_id="run-123",
            ledger_version="1.0",
            created_at=datetime.now(timezone.utc),
            accepted_jobs=(job1, job2),
            total_accepted=2,
            unique_sources=1,
            companies_covered=1,
        )
        
        assembler = FindingsAssembler()
        findings = assembler.assemble(ledger, "run-123")
        
        # Validate bijection
        validator = IdentityBijectionValidator()
        result = validator.validate(ledger, findings, "company-career-portals")
        
        assert result.is_valid is True

    def test_assemble_preserves_job_data(self):
        """Test that assembly preserves job data."""
        job = AcceptedJob(
            identity=AcceptedJobIdentity("company-career-portals", "job-123"),
            company_row_ids=("row:abc:1", "row:xyz:2"),
            company_names=("ACME Corp", "ACME Inc"),
            source_job_id="job-123",
            title="Senior Engineer",
            location="San Francisco, CA",
            canonical_url="https://example.com/jobs/123",
            description="Great opportunity",
            publication_timestamp=datetime(2024, 1, 15, tzinfo=timezone.utc),
            employment_type="Full-time",
            compensation="$150k-$200k",
            experience_level="Senior",
            source_identifier="acme-careers",
            ats_family=ATSFamily.LEVER,
            source_specific_fields={"custom_field": "custom_value"},
        )
        
        ledger = AcceptedJobLedger(
            run_id="run-123",
            ledger_version="1.0",
            created_at=datetime.now(timezone.utc),
            accepted_jobs=(job,),
            total_accepted=1,
            unique_sources=1,
            companies_covered=1,
        )
        
        assembler = FindingsAssembler()
        findings = assembler.assemble(ledger, "run-123")
        
        job_dict = findings.sources["company-career-portals"]["jobs"][0]
        
        assert job_dict["source_job_id"] == "job-123"
        assert job_dict["title"] == "Senior Engineer"
        assert job_dict["location"] == "San Francisco, CA"
        assert job_dict["employment_type"] == "Full-time"
        assert job_dict["compensation"] == "$150k-$200k"
        assert job_dict["experience_level"] == "Senior"
        assert job_dict["ats_family"] == "Lever"
        assert job_dict["source_specific"]["custom_field"] == "custom_value"
        # Uses first company row as primary
        assert job_dict["company_row_id"] == "row:abc:1"
        assert job_dict["company_name"] == "ACME Corp"
