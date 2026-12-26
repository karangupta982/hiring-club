"""Company career portal coverage domain models.

This module defines models for accounting, discovering, validating, and collecting
from company career portals and ATS systems. Every row in companies.md receives
exactly one terminal classification.

Task 1.1: Create versioned snapshot, row, accounting, work-item, and evidence models.
Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 10.2, 10.3

Design principles:
- Preserve raw text, source order, line number, row subtype
- Use fingerprint + occurrence ordinal for stable row IDs
- Nullable parsed fields for malformed/non-company rows
- Explicit evidence references, not embedded raw data
- Serialization version tracking
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Literal
import hashlib


# ============================================================================
# Versioning and Evidence
# ============================================================================

SNAPSHOT_VERSION = "1.0"
SCANNER_RULE_VERSION = "1.0"
GRAMMAR_VERSION = "1.0"


@dataclass(frozen=True)
class EvidenceReference:
    """Stable reference to evidence, never embedding raw responses."""
    
    evidence_id: str  # Stable identifier
    evidence_type: Literal[
        "snapshot",
        "policy_decision",
        "request_trace",
        "source_validation",
        "pagination_evidence",
        "detail_validation",
        "reconciliation",
        "findings_record",
        "override",
        "terminal_decision",
    ]
    timestamp: datetime = field(default_factory=datetime.now)
    summary: str = ""  # Brief description, not full data


# ============================================================================
# Immutable Companies Snapshot
# ============================================================================

@dataclass(frozen=True)
class CompaniesSnapshot:
    """Immutable snapshot of companies.md at run start.
    
    All later stages reference this single snapshot.
    Snapshot identity includes path, byte length, SHA-256 hash, and optional Git object ID.
    """
    
    relative_path: str  # Repository-relative path
    content_hash: str  # SHA-256 of byte content
    byte_length: int
    scanner_rule_version: str = SCANNER_RULE_VERSION
    grammar_version: str = GRAMMAR_VERSION
    snapshot_version: str = SNAPSHOT_VERSION
    git_object_id: str | None = None  # Optional Git reference
    rows: tuple["CompanyRow", ...] = field(default_factory=tuple)
    
    def compute_hash(self, content_bytes: bytes) -> str:
        """Compute SHA-256 hash of file bytes."""
        return hashlib.sha256(content_bytes).hexdigest()


# ============================================================================
# Row Types and Classification
# ============================================================================

class RowAccountingClassification(str, Enum):
    """Classification for every physical row in companies.md."""
    
    VALID_COMPANY = "valid_company"
    """Row contains valid company name and optional career URL."""
    
    NON_COMPANY = "non_company"
    """Row is blank, comment, or heading."""
    
    MALFORMED_COMPANY = "malformed_company"
    """Row cannot be parsed as valid company or defined non-company."""


class RowType(str, Enum):
    """Specific row type."""
    
    COMPANY = "company"
    BLANK = "blank"
    COMMENT = "comment"
    HEADING = "heading"
    MALFORMED = "malformed"


@dataclass(frozen=True)
class CompanyRow:
    """Single physical row from companies.md.
    
    Design per spec:
    - Stable row_id = "row:" + fingerprint[0:20] + ":" + occurrence_ordinal
    - Preserves raw text, source order, line number
    - Nullable parsed fields for malformed/non-company
    - Fingerprint = SHA-256(grammar_version + row_type + normalized_row_content)
    """
    
    row_id: str  # Stable identifier with occurrence ordinal
    line_number: int  # 1-based source line number
    raw_text: str  # Original row text without modification
    row_type: RowType
    
    # Parsed company data (nullable for non-company/malformed)
    input_company_name: str | None
    input_career_url: str | None
    
    # Identity components
    row_fingerprint: str  # SHA-256 hash
    occurrence_ordinal: int  # 1-based occurrence of same fingerprint
    
    @staticmethod
    def compute_fingerprint(grammar_version: str, row_type: RowType, normalized_content: str) -> str:
        """Compute row fingerprint per spec."""
        material = f"{grammar_version}:{row_type.value}:{normalized_content}"
        return hashlib.sha256(material.encode()).hexdigest()
    
    @staticmethod
    def make_row_id(fingerprint: str, occurrence: int) -> str:
        """Build stable row ID: row:<fingerprint[0:20]>:<occurrence>"""
        return f"row:{fingerprint[:20]}:{occurrence}"


# ============================================================================
# Row Accounting
# ============================================================================

@dataclass(frozen=True)
class RowAccountingRecord:
    """Accounting record for one physical row.
    
    Every physical row gets exactly one record.
    Valid and malformed rows create work items; non-company rows do not.
    """
    
    row_id: str
    line_number: int
    row_type: str  # RowType value
    classification: RowAccountingClassification
    work_item_id: str | None  # Present only for valid_company and malformed_company


# ============================================================================
# Work Items
# ============================================================================

@dataclass(frozen=True)
class CompanyWorkItem:
    """Work item for one valid or malformed company row.
    
    Created exactly for valid_company and malformed_company classifications.
    Not created for non_company rows.
    """
    
    work_item_id: str  # Unique work item identifier
    row_id: str  # Reference to CompanyRow
    company_name: str | None  # Parsed name, nullable for malformed
    career_url: str | None  # Parsed URL, nullable for malformed
    
    # Planning
    planned_at: datetime = field(default_factory=datetime.now)
    priority: int = 0
    
    # Status
    status: Literal[
        "pending",
        "in_progress",
        "completed",
        "failed",
    ] = "pending"


# ============================================================================
# ATS Recognition
# ============================================================================

class ATSFamily(str, Enum):
    """Named ATS families to recognize."""
    
    GREENHOUSE = "Greenhouse"
    LEVER = "Lever"
    ASHBY = "Ashby"
    WORKABLE = "Workable"
    RECRUITEE = "Recruitee"
    SMARTRECRUITERS = "SmartRecruiters"
    WORKDAY = "Workday"
    TALEO = "Taleo"
    ICIMS = "iCIMS"
    SUCCESSFACTORS = "SuccessFactors"
    DARWINBOX = "Darwinbox"
    KEKA = "Keka"
    ZOHO_RECRUIT = "Zoho Recruit"
    EIGHTFOLD = "Eightfold"
    PHENOM = "Phenom"
    ORACLE_CLOUD = "Oracle Cloud"
    JOBVITE = "Jobvite"
    BAMBOOHR = "BambooHR"
    
    # Generic/Unknown
    UNKNOWN = "Unknown"


@dataclass(frozen=True)
class ATSFingerprint:
    """Evidence used to recognize an ATS family."""
    
    ats_family: ATSFamily
    
    # Evidence types
    url_pattern: str | None = None
    domain_pattern: str | None = None
    html_signature: str | None = None
    api_path: str | None = None
    response_structure: str | None = None
    
    # Confidence
    confidence: Literal["high", "medium", "low"] = "high"


# ============================================================================
# Coverage Status and Terminal Classification
# ============================================================================

class CoverageStatus(str, Enum):
    """Terminal classification for company result.
    
    Exactly one per valid_company or malformed_company row.
    Precedence per spec design:
    1. invalid_input (malformed or override conflict)
    2. policy_excluded (denied policy)
    3. access_blocked (observed barrier)
    4. unsupported_ats (recognized but no executable contract)
    5. unresolved (exhausted discovery)
    6. collection_failed (validation/collection/bijection failure)
    7. validated_empty (zero jobs after validation)
    8. covered (complete with >= 1 job)
    """
    
    COVERED = "covered"
    """Successfully collected and integrated jobs."""
    
    VALIDATED_EMPTY = "validated_empty"
    """Source validated but has zero jobs."""
    
    UNSUPPORTED_ATS = "unsupported_ats"
    """Recognized ATS family without collection contract."""
    
    POLICY_EXCLUDED = "policy_excluded"
    """Denied by access policy."""
    
    ACCESS_BLOCKED = "access_blocked"
    """Stopped by login/CAPTCHA/bot-protection."""
    
    UNRESOLVED = "unresolved"
    """Cannot discover or validate source."""
    
    INVALID_INPUT = "invalid_input"
    """Malformed company row or override conflict."""
    
    COLLECTION_FAILED = "collection_failed"
    """Collection attempted but failed."""


@dataclass(frozen=True)
class CompanyResult:
    """Final terminal result for one company row.
    
    Per spec:
    - Exactly one per valid_company or malformed_company row
    - Zero for non_company rows
    - Includes evidence references, not raw data
    - Machine-readable reason code required for non-success
    """
    
    row_id: str
    company_name: str | None
    
    # Terminal classification
    status: CoverageStatus
    reason_code: str  # Machine-readable, stable
    reason_message: str = ""  # Human-readable explanation
    
    # Discovery
    attempted_urls: tuple[str, ...] = field(default_factory=tuple)
    final_url: str | None = None
    
    # ATS recognition
    recognized_ats: ATSFamily | None = None
    ats_evidence_ref: str | None = None  # Evidence reference, not raw data
    
    # Validation
    source_id: str | None = None
    contract_version: str | None = None
    
    # Collection results
    jobs_discovered: int = 0
    jobs_collected: int = 0
    jobs_accepted: int = 0
    
    # Evidence
    evidence_refs: tuple[str, ...] = field(default_factory=tuple)
    
    # Applied overrides
    override_refs: tuple[str, ...] = field(default_factory=tuple)
    
    # Timing
    started_at: datetime | None = None
    completed_at: datetime | None = None


# ============================================================================
# Source Validation
# ============================================================================

@dataclass(frozen=True)
class SourceContract:
    """Declared response and pagination semantics for validation."""
    
    contract_id: str
    ats_family: ATSFamily
    
    # Expected response (defaults must come after required fields)
    expected_status_codes: tuple[int, ...] = field(default_factory=lambda: (200,))
    expected_content_type: str = "application/json"
    jobs_path: str = ""  # JSONPath to job array
    required_fields: tuple[str, ...] = field(default_factory=lambda: ("id", "title"))
    
    # Pagination
    supports_pagination: bool = True
    next_page_field: str | None = None
    page_size_param: str | None = None
    tenant_field: str | None = None  # Field containing company identifier
    detail_url_template: str | None = None


@dataclass(frozen=True)
class ValidatedSource:
    """Career source that passed exact payload validation."""
    
    source_id: str
    company_name: str
    career_url: str
    final_url: str
    contract: SourceContract
    validation_passed: bool
    ats_family: ATSFamily
    
    # Optional fields must come after required fields
    validation_errors: tuple[str, ...] = field(default_factory=tuple)
    tenant_id: str | None = None
    supports_pagination: bool = True
    supports_detail: bool = False
    total_jobs_available: int | None = None


# ============================================================================
# Request Control
# ============================================================================

class RequestStopReason(str, Enum):
    """Reason for establishing request stop state."""
    
    POLICY_DENIED = "policy_denied"
    ACCESS_DENIED = "access_denied"
    LOGIN_REQUIRED = "login_required"
    CAPTCHA_DETECTED = "captcha_detected"
    BOT_PROTECTION = "bot_protection"
    AUTOMATION_PROHIBITED = "automation_prohibited"


@dataclass(frozen=True)
class RequestStopState:
    """Terminal request-control state for a company/source."""
    
    row_id: str
    source_url: str
    
    reason: RequestStopReason
    evidence: str  # What triggered the stop
    
    established_at: datetime = field(default_factory=datetime.now)
    request_count_after: int = 0  # Must remain 0


# ============================================================================
# Coverage Report
# ============================================================================

@dataclass(frozen=True)
class CompanyCoverageReport:
    """Complete coverage report for one coverage run."""
    
    # Metadata
    run_id: str
    companies_file_version: str
    generated_at: datetime = field(default_factory=datetime.now)
    
    # Row accounting
    total_physical_rows: int = 0
    valid_company_rows: int = 0
    non_company_rows: int = 0
    malformed_company_rows: int = 0
    
    # Coverage by status
    covered_count: int = 0
    validated_empty_count: int = 0
    unsupported_ats_count: int = 0
    policy_excluded_count: int = 0
    access_blocked_count: int = 0
    unresolved_count: int = 0
    invalid_input_count: int = 0
    collection_failed_count: int = 0
    
    # ATS family breakdown
    ats_family_counts: dict[str, int] = field(default_factory=dict)
    
    # Company results
    company_results: tuple[CompanyResult, ...] = field(default_factory=tuple)
    
    # Total jobs
    total_jobs_collected: int = 0
    total_jobs_accepted: int = 0
    
    def __post_init__(self) -> None:
        """Validate report invariants."""
        # Accounting must be complete
        accounting_sum = (
            self.valid_company_rows + 
            self.non_company_rows + 
            self.malformed_company_rows
        )
        if accounting_sum != self.total_physical_rows:
            raise ValueError(
                f"Row accounting incomplete: {accounting_sum} != {self.total_physical_rows}"
            )
        
        # Every valid/malformed row must have result
        expected_results = self.valid_company_rows + self.malformed_company_rows
        if len(self.company_results) != expected_results:
            raise ValueError(
                f"Result count mismatch: {len(self.company_results)} != {expected_results}"
            )
        
        # Status counts must sum to total results
        status_sum = (
            self.covered_count +
            self.validated_empty_count +
            self.unsupported_ats_count +
            self.policy_excluded_count +
            self.access_blocked_count +
            self.unresolved_count +
            self.invalid_input_count +
            self.collection_failed_count
        )
        if status_sum != len(self.company_results):
            raise ValueError(
                f"Status count mismatch: {status_sum} != {len(self.company_results)}"
            )


# ============================================================================
# Progress State
# ============================================================================

@dataclass(frozen=True)
class CompanyProgressState:
    """Persisted progress for one company in a coverage run."""
    
    row_id: str
    run_id: str
    
    # Current stage
    stage: Literal[
        "parsed",
        "planned",
        "discovering",
        "fingerprinted",
        "validating",
        "collecting",
        "retrying",
        "integrating",
        "completed",
        "failed",
    ]
    
    # Counters
    discovery_attempts: int = 0
    validation_attempts: int = 0
    collection_requests: int = 0
    jobs_collected: int = 0
    jobs_accepted: int = 0
    
    # Checkpoints
    last_checkpoint: str | None = None
    can_resume: bool = True
    
    # Timing
    started_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    
    # Failure info
    failure_reason: str | None = None
    failure_message: str | None = None


# ============================================================================
# Terminal Coverage
# ============================================================================

class CoverageOutcome(str, Enum):
    """8-level terminal classification for company coverage.
    
    Precedence (higher levels take precedence):
    1. SUCCESS_WITH_JOBS
    2. SUCCESS_ZERO_JOBS  
    3. NO_CAREER_PORTAL
    4. ATS_UNRECOGNIZED
    5. SOURCE_VALIDATION_FAILED
    6. EXTRACTION_FAILED
    7. DISCOVERY_FAILED
    8. UNRESOLVED (default fallback)
    """
    
    SUCCESS_WITH_JOBS = "success_with_jobs"
    """Company portal successfully collected >= 1 job."""
    
    SUCCESS_ZERO_JOBS = "success_zero_jobs"
    """Company portal validated but has zero jobs."""
    
    NO_CAREER_PORTAL = "no_career_portal"
    """Company has no discoverable career portal."""
    
    ATS_UNRECOGNIZED = "ats_unrecognized"
    """Career portal found but ATS family unrecognized."""
    
    SOURCE_VALIDATION_FAILED = "source_validation_failed"
    """ATS recognized but source validation failed."""
    
    EXTRACTION_FAILED = "extraction_failed"
    """Saw jobs but extraction/acceptance failed."""
    
    DISCOVERY_FAILED = "discovery_failed"
    """Source validation passed but discovery failed."""
    
    UNRESOLVED = "unresolved"
    """Cannot determine outcome."""


@dataclass(frozen=True)
class TerminalCoverage:
    """Terminal coverage decision for one company.
    
    One per company row after all collection attempts complete.
    Includes evidence references proving the terminal classification.
    """
    
    outcome: CoverageOutcome
    
    # Evidence references (required for most outcomes)
    ats_recognition_evidence: EvidenceReference | None = None
    source_validation_evidence: EvidenceReference | None = None
    discovery_evidence: EvidenceReference | None = None
    detail_evidence: EvidenceReference | None = None
    
    # Failure details if applicable
    failure_stage: str | None = None
    failure_message: str | None = None


# ============================================================================
# Findings
# ============================================================================

@dataclass(frozen=True)
class CompanyFinding:
    """Final integrated finding for one company.
    
    Links company row with accepted jobs and evidence.
    Created only after bijection validation passes.
    """
    
    row: "CompanyRow"
    accepted_jobs: list[str]  # Job IDs
    evidence_references: list[EvidenceReference]
    terminal_coverage: TerminalCoverage
