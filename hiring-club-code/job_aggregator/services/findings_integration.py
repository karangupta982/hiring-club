"""Findings integration and identity bijection validation.

Task 7.1-7.2: Accepted job ledger, findings assembly, bijection validation.
Requirements: 9.1-9.10

Design principles:
- Immutable accepted job ledger
- Exact one-to-one identity bijection
- Normalized job records with provenance
- No findings for non-covered results
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from job_aggregator.domain.company_coverage import ATSFamily


# ============================================================================
# Accepted Job Identity
# ============================================================================

@dataclass(frozen=True)
class AcceptedJobIdentity:
    """Stable identity for an accepted job.
    
    Scoped to (validated_source_id, source_job_id).
    """
    
    validated_source_id: str
    source_job_id: str
    
    def __str__(self) -> str:
        return f"{self.validated_source_id}:{self.source_job_id}"


# ============================================================================
# Accepted Job
# ============================================================================

@dataclass(frozen=True)
class AcceptedJob:
    """Job accepted for findings integration."""
    
    identity: AcceptedJobIdentity
    
    # Company provenance (can be multiple rows for same source)
    company_row_ids: tuple[str, ...]
    company_names: tuple[str, ...]
    
    # Normalized record
    source_job_id: str
    title: str
    location: str | None
    canonical_url: str
    description: str | None
    
    # Optional fields
    publication_timestamp: datetime | None = None
    employment_type: str | None = None
    compensation: str | None = None
    experience_level: str | None = None
    
    # Source-specific fields (preserved)
    source_specific_fields: dict = field(default_factory=dict)
    
    # Provenance
    source_identifier: str = ""
    ats_family: ATSFamily | None = None
    collection_timestamp: datetime = field(default_factory=datetime.now)
    policy_version: str = "1.0"
    
    # Evidence
    acceptance_evidence_refs: tuple[str, ...] = field(default_factory=tuple)


# ============================================================================
# Accepted Job Ledger
# ============================================================================

@dataclass(frozen=True)
class AcceptedJobLedger:
    """Immutable ledger of all accepted jobs for a run.
    
    Built after successful reconciliation.
    One entry per unique identity.
    """
    
    run_id: str
    ledger_version: str
    created_at: datetime
    
    accepted_jobs: tuple[AcceptedJob, ...]
    
    # Statistics
    total_accepted: int
    unique_sources: int
    companies_covered: int
    
    def get_identity_set(self) -> set[AcceptedJobIdentity]:
        """Get set of all accepted identities."""
        return {job.identity for job in self.accepted_jobs}
    
    def get_identity_counts(self) -> dict[AcceptedJobIdentity, int]:
        """Get identity counts (should all be 1)."""
        counts: dict[AcceptedJobIdentity, int] = {}
        for job in self.accepted_jobs:
            counts[job.identity] = counts.get(job.identity, 0) + 1
        return counts


# ============================================================================
# Findings Record
# ============================================================================

@dataclass(frozen=True)
class FindingsJobRecord:
    """Normalized job record for findings document.
    
    Maps to sources.<source_id>.jobs[] in findings.json
    """
    
    # Identity (must match AcceptedJobIdentity)
    source_job_id: str
    
    # Company provenance
    company_row_id: str  # Primary company row
    company_name: str
    
    # Source metadata
    source_identifier: str
    ats_family: str | None
    
    # Job fields
    title: str
    location: str | None
    canonical_url: str
    description: str | None
    publication_timestamp: str | None  # ISO format
    employment_type: str | None
    compensation: str | None
    experience_level: str | None
    
    # Provenance
    collection_timestamp: str  # ISO format
    policy_version: str
    
    # Source-specific fields
    source_specific: dict = field(default_factory=dict)


# ============================================================================
# Findings Document
# ============================================================================

@dataclass
class FindingsDocument:
    """Findings document structure.
    
    Organized as sources.<source_id>.jobs[]
    """
    
    run_id: str
    generated_at: datetime
    
    # Sources structure: { source_id: { "jobs": [...] } }
    sources: dict[str, dict] = field(default_factory=dict)
    
    def add_source(self, source_id: str) -> None:
        """Add source to document."""
        if source_id not in self.sources:
            self.sources[source_id] = {"jobs": []}
    
    def add_job(self, source_id: str, job: FindingsJobRecord) -> None:
        """Add job to source."""
        if source_id not in self.sources:
            self.add_source(source_id)
        
        # Convert to dict
        job_dict = {
            "source_job_id": job.source_job_id,
            "company_row_id": job.company_row_id,
            "company_name": job.company_name,
            "source_identifier": job.source_identifier,
            "ats_family": job.ats_family,
            "title": job.title,
            "location": job.location,
            "canonical_url": job.canonical_url,
            "description": job.description,
            "publication_timestamp": job.publication_timestamp,
            "employment_type": job.employment_type,
            "compensation": job.compensation,
            "experience_level": job.experience_level,
            "collection_timestamp": job.collection_timestamp,
            "policy_version": job.policy_version,
            "source_specific": job.source_specific,
        }
        
        self.sources[source_id]["jobs"].append(job_dict)
    
    def get_all_identities(self, source_id: str) -> list[AcceptedJobIdentity]:
        """Get all job identities for a source."""
        if source_id not in self.sources:
            return []
        
        jobs = self.sources[source_id].get("jobs", [])
        return [
            AcceptedJobIdentity(source_id, job["source_job_id"])
            for job in jobs
        ]


# ============================================================================
# Identity Bijection Validator
# ============================================================================

@dataclass(frozen=True)
class BijectionViolation:
    """Violation of identity bijection."""
    
    violation_type: Literal[
        "missing_in_findings",
        "extra_in_findings",
        "duplicate_in_accepted",
        "duplicate_in_findings",
    ]
    identity: AcceptedJobIdentity
    details: str = ""


@dataclass(frozen=True)
class BijectionResult:
    """Result of bijection validation."""
    
    is_valid: bool
    
    # Identity sets
    accepted_identities: set[AcceptedJobIdentity] = field(default_factory=set)
    findings_identities: set[AcceptedJobIdentity] = field(default_factory=set)
    
    # Counts (for duplicate detection)
    accepted_counts: dict[AcceptedJobIdentity, int] = field(default_factory=dict)
    findings_counts: dict[AcceptedJobIdentity, int] = field(default_factory=dict)
    
    # Violations
    violations: tuple[BijectionViolation, ...] = field(default_factory=tuple)
    
    # Summary
    missing_from_findings: set[AcceptedJobIdentity] = field(default_factory=set)
    extra_in_findings: set[AcceptedJobIdentity] = field(default_factory=set)
    duplicate_accepted: set[AcceptedJobIdentity] = field(default_factory=set)
    duplicate_findings: set[AcceptedJobIdentity] = field(default_factory=set)


class IdentityBijectionValidator:
    """Validates exact one-to-one bijection between accepted and findings.
    
    Key invariant: Accepted jobs and findings form exact identity bijection.
    """
    
    def validate(
        self,
        ledger: AcceptedJobLedger,
        findings: FindingsDocument,
        source_id: str,
    ) -> BijectionResult:
        """Validate identity bijection.
        
        Args:
            ledger: Accepted job ledger
            findings: Findings document
            source_id: Source identifier to check
        
        Returns:
            BijectionResult with validation status
        """
        # Get identity sets
        accepted_identities = ledger.get_identity_set()
        findings_identities = set(findings.get_all_identities(source_id))
        
        # Get counts (for duplicate detection)
        accepted_counts = ledger.get_identity_counts()
        findings_counts = self._count_findings_identities(findings, source_id)
        
        violations = []
        
        # Check for missing in findings
        missing = accepted_identities - findings_identities
        for identity in missing:
            violations.append(BijectionViolation(
                violation_type="missing_in_findings",
                identity=identity,
                details=f"Accepted but not in findings",
            ))
        
        # Check for extra in findings
        extra = findings_identities - accepted_identities
        for identity in extra:
            violations.append(BijectionViolation(
                violation_type="extra_in_findings",
                identity=identity,
                details=f"In findings but not accepted",
            ))
        
        # Check for duplicates in accepted
        duplicate_accepted = {
            identity for identity, count in accepted_counts.items()
            if count > 1
        }
        for identity in duplicate_accepted:
            violations.append(BijectionViolation(
                violation_type="duplicate_in_accepted",
                identity=identity,
                details=f"Appears {accepted_counts[identity]} times in accepted",
            ))
        
        # Check for duplicates in findings
        duplicate_findings = {
            identity for identity, count in findings_counts.items()
            if count > 1
        }
        for identity in duplicate_findings:
            violations.append(BijectionViolation(
                violation_type="duplicate_in_findings",
                identity=identity,
                details=f"Appears {findings_counts[identity]} times in findings",
            ))
        
        is_valid = len(violations) == 0
        
        return BijectionResult(
            is_valid=is_valid,
            accepted_identities=accepted_identities,
            findings_identities=findings_identities,
            accepted_counts=accepted_counts,
            findings_counts=findings_counts,
            violations=tuple(violations),
            missing_from_findings=missing,
            extra_in_findings=extra,
            duplicate_accepted=duplicate_accepted,
            duplicate_findings=duplicate_findings,
        )
    
    def _count_findings_identities(
        self,
        findings: FindingsDocument,
        source_id: str,
    ) -> dict[AcceptedJobIdentity, int]:
        """Count identity occurrences in findings."""
        counts: dict[AcceptedJobIdentity, int] = {}
        
        identities = findings.get_all_identities(source_id)
        for identity in identities:
            counts[identity] = counts.get(identity, 0) + 1
        
        return counts


# ============================================================================
# Findings Assembler
# ============================================================================

class FindingsAssembler:
    """Assembles findings document from accepted job ledger."""
    
    def __init__(self, source_id: str = "company-career-portals"):
        self.source_id = source_id
    
    def assemble(
        self,
        ledger: AcceptedJobLedger,
        run_id: str,
    ) -> FindingsDocument:
        """Assemble findings document from ledger.
        
        Creates exactly one findings record per accepted job.
        """
        findings = FindingsDocument(
            run_id=run_id,
            generated_at=datetime.now(),
        )
        
        findings.add_source(self.source_id)
        
        # Add each accepted job
        for job in ledger.accepted_jobs:
            findings_record = self._create_findings_record(job)
            findings.add_job(self.source_id, findings_record)
        
        return findings
    
    def _create_findings_record(self, job: AcceptedJob) -> FindingsJobRecord:
        """Create findings record from accepted job."""
        # Use first company row as primary (all in provenance)
        primary_row_id = job.company_row_ids[0] if job.company_row_ids else "unknown"
        primary_company = job.company_names[0] if job.company_names else "unknown"
        
        return FindingsJobRecord(
            source_job_id=job.source_job_id,
            company_row_id=primary_row_id,
            company_name=primary_company,
            source_identifier=job.source_identifier,
            ats_family=job.ats_family.value if job.ats_family else None,
            title=job.title,
            location=job.location,
            canonical_url=job.canonical_url,
            description=job.description,
            publication_timestamp=(
                job.publication_timestamp.isoformat()
                if job.publication_timestamp else None
            ),
            employment_type=job.employment_type,
            compensation=job.compensation,
            experience_level=job.experience_level,
            collection_timestamp=job.collection_timestamp.isoformat(),
            policy_version=job.policy_version,
            source_specific=job.source_specific_fields,
        )
