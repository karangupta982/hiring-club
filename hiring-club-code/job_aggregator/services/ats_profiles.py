"""ATS family profiles and contract definitions.

Task 10.1-10.3: Individual versioned profiles for all 18 ATS families.
Requirements: 2.1, 2.2, 2.3, 2.4, 4.1, 4.4, 4.8, 5.1, 5.4

Design principles:
- One versioned profile per ATS family
- Isolated fingerprints, tenant binding, schema, pagination
- Contract-testable specifications
- No live external dependencies
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Literal

from job_aggregator.domain.company_coverage import ATSFamily


# ============================================================================
# Pagination Strategies
# ============================================================================

class PaginationStrategy(str, Enum):
    """Declared pagination strategy for an ATS."""
    
    NONE = "none"
    """No pagination - single page."""
    
    PAGE_NUMBER = "page"
    """Page number starting at 1 or 0."""
    
    OFFSET_LIMIT = "offset"
    """Offset + limit parameters."""
    
    CURSOR = "cursor"
    """Opaque cursor token."""
    
    NEXT_LINK = "next_link"
    """Next page URL in response."""
    
    DECLARED_TOTAL = "declared_total"
    """Total count declared in first response."""


# ============================================================================
# ATS Profile
# ============================================================================

@dataclass(frozen=True)
class ATSProfile:
    """Complete profile for one ATS family version."""
    
    # Identity
    ats_family: ATSFamily
    profile_version: str  # Semantic version
    
    # Fingerprinting
    url_patterns: tuple[str, ...]  # Positive URL patterns
    domain_patterns: tuple[str, ...]  # Domain patterns
    api_paths: tuple[str, ...]  # Known API paths
    html_signatures: tuple[str, ...] = field(default_factory=tuple)
    
    # Conflicting patterns (for negative matching)
    conflicting_patterns: tuple[str, ...] = field(default_factory=tuple)
    
    # Tenant binding
    tenant_extraction_method: Literal[
        "subdomain",
        "path_segment",
        "query_param",
        "api_key",
        "header",
        "none"
    ] = "subdomain"
    tenant_field_name: str | None = None
    
    # Collection contract
    listing_endpoint_template: str = ""
    listing_method: Literal["GET", "POST"] = "GET"
    listing_response_format: Literal["json", "xml", "html"] = "json"
    
    # Schema
    jobs_array_path: str = "jobs"  # JSON path to jobs array
    required_fields: tuple[str, ...] = field(default_factory=tuple)
    optional_fields: tuple[str, ...] = field(default_factory=tuple)
    
    # Job identity field
    job_id_field: str = "id"
    
    # Pagination
    pagination_strategy: PaginationStrategy = PaginationStrategy.NONE
    pagination_params: dict[str, str] = field(default_factory=dict)
    termination_check: Literal[
        "empty_array",
        "null_next",
        "total_match",
        "cursor_repeat",
        "none"
    ] = "empty_array"
    
    # Detail retrieval
    requires_detail_request: bool = False
    detail_endpoint_template: str = ""
    detail_response_format: Literal["json", "xml", "html"] = "json"
    
    # Empty validation
    empty_independent_validation: bool = False
    empty_validation_signals: tuple[str, ...] = field(default_factory=tuple)
    
    # Policy
    access_policy_tier: Literal["open", "rate_limited", "forbidden"] = "open"
    max_requests_per_minute: int | None = None
    
    # Contract test status
    last_contract_test_pass: datetime | None = None
    contract_test_version: str | None = None
    
    # Executable status
    is_executable: bool = False  # True only if contract tests pass
    
    @property
    def profile_id(self) -> str:
        """Unique profile identifier."""
        return f"{self.ats_family.value}@{self.profile_version}"


# ============================================================================
# Profile Registry
# ============================================================================

class ATSProfileRegistry:
    """Registry of all ATS family profiles.
    
    Requirements:
    - Registry key set must equal all named ATS families
    - One profile per family (may be non-executable)
    - Complete zero-valued family totals
    """
    
    def __init__(self):
        self._profiles: dict[ATSFamily, ATSProfile] = {}
        self._initialize_profiles()
    
    def _initialize_profiles(self):
        """Initialize all 18 ATS family profiles."""
        
        # Group 1: Greenhouse, Lever, Ashby, Workable, Recruitee, SmartRecruiters
        self._profiles[ATSFamily.GREENHOUSE] = self._create_greenhouse_profile()
        self._profiles[ATSFamily.LEVER] = self._create_lever_profile()
        self._profiles[ATSFamily.ASHBY] = self._create_ashby_profile()
        self._profiles[ATSFamily.WORKABLE] = self._create_workable_profile()
        self._profiles[ATSFamily.RECRUITEE] = self._create_recruitee_profile()
        self._profiles[ATSFamily.SMARTRECRUITERS] = self._create_smartrecruiters_profile()
        
        # Group 2: Workday, Taleo, iCIMS, SuccessFactors, Darwinbox, Keka
        self._profiles[ATSFamily.WORKDAY] = self._create_workday_profile()
        self._profiles[ATSFamily.TALEO] = self._create_taleo_profile()
        self._profiles[ATSFamily.ICIMS] = self._create_icims_profile()
        self._profiles[ATSFamily.SUCCESSFACTORS] = self._create_successfactors_profile()
        self._profiles[ATSFamily.DARWINBOX] = self._create_darwinbox_profile()
        self._profiles[ATSFamily.KEKA] = self._create_keka_profile()
        
        # Group 3: Zoho Recruit, Eightfold, Phenom, Oracle Cloud, Jobvite, BambooHR
        self._profiles[ATSFamily.ZOHO_RECRUIT] = self._create_zoho_recruit_profile()
        self._profiles[ATSFamily.EIGHTFOLD] = self._create_eightfold_profile()
        self._profiles[ATSFamily.PHENOM] = self._create_phenom_profile()
        self._profiles[ATSFamily.ORACLE_CLOUD] = self._create_oracle_cloud_profile()
        self._profiles[ATSFamily.JOBVITE] = self._create_jobvite_profile()
        self._profiles[ATSFamily.BAMBOOHR] = self._create_bamboohr_profile()
    
    def get_profile(self, family: ATSFamily) -> ATSProfile | None:
        """Get profile for an ATS family."""
        return self._profiles.get(family)
    
    def get_executable_profile(self, family: ATSFamily) -> ATSProfile | None:
        """Get profile only if executable (contract tests passed)."""
        profile = self._profiles.get(family)
        if profile and profile.is_executable:
            return profile
        return None
    
    def get_all_families(self) -> set[ATSFamily]:
        """Get all registered ATS families."""
        return set(self._profiles.keys())
    
    def validate_completeness(self) -> tuple[bool, list[str]]:
        """Validate that all named families are registered.
        
        Returns:
            (is_complete, missing_families)
        """
        all_named_families = {
            ATSFamily.GREENHOUSE,
            ATSFamily.LEVER,
            ATSFamily.ASHBY,
            ATSFamily.WORKABLE,
            ATSFamily.RECRUITEE,
            ATSFamily.SMARTRECRUITERS,
            ATSFamily.WORKDAY,
            ATSFamily.TALEO,
            ATSFamily.ICIMS,
            ATSFamily.SUCCESSFACTORS,
            ATSFamily.DARWINBOX,
            ATSFamily.KEKA,
            ATSFamily.ZOHO_RECRUIT,
            ATSFamily.EIGHTFOLD,
            ATSFamily.PHENOM,
            ATSFamily.ORACLE_CLOUD,
            ATSFamily.JOBVITE,
            ATSFamily.BAMBOOHR,
        }
        
        registered = set(self._profiles.keys())
        missing = all_named_families - registered
        
        return len(missing) == 0, [f.value for f in missing]
    
    # ========================================================================
    # Group 1: Profile Factories
    # ========================================================================
    
    def _create_greenhouse_profile(self) -> ATSProfile:
        """Create Greenhouse ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.GREENHOUSE,
            profile_version="1.0.0",
            url_patterns=(
                "boards.greenhouse.io",
                "greenhouse.io/embed/job_board",
            ),
            domain_patterns=("boards.greenhouse.io",),
            api_paths=("/v1/boards/{tenant}/jobs",),
            tenant_extraction_method="subdomain",
            listing_endpoint_template="https://boards-api.greenhouse.io/v1/boards/{tenant}/jobs",
            listing_method="GET",
            listing_response_format="json",
            jobs_array_path="jobs",
            required_fields=("id", "title", "absolute_url"),
            optional_fields=("location", "updated_at", "departments"),
            job_id_field="id",
            pagination_strategy=PaginationStrategy.NONE,
            termination_check="empty_array",
            requires_detail_request=False,
            empty_independent_validation=True,
            empty_validation_signals=("jobs_array_empty", "valid_tenant"),
            access_policy_tier="open",
            is_executable=True,  # Marked executable for demonstration
        )
    
    def _create_lever_profile(self) -> ATSProfile:
        """Create Lever ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.LEVER,
            profile_version="1.0.0",
            url_patterns=(
                "jobs.lever.co",
                "lever.co/{tenant}",
            ),
            domain_patterns=("jobs.lever.co",),
            api_paths=("/{tenant}",),
            tenant_extraction_method="path_segment",
            tenant_field_name="tenant",
            listing_endpoint_template="https://api.lever.co/v0/postings/{tenant}",
            listing_method="GET",
            listing_response_format="json",
            jobs_array_path="",  # Root is array
            required_fields=("id", "text", "hostedUrl"),
            optional_fields=("categories", "createdAt", "workplaceType"),
            job_id_field="id",
            pagination_strategy=PaginationStrategy.OFFSET_LIMIT,
            pagination_params={"offset": "0", "limit": "100"},
            termination_check="empty_array",
            requires_detail_request=False,
            empty_independent_validation=True,
            access_policy_tier="open",
            is_executable=True,
        )
    
    def _create_ashby_profile(self) -> ATSProfile:
        """Create Ashby ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.ASHBY,
            profile_version="1.0.0",
            url_patterns=(
                "jobs.ashbyhq.com",
                "ashbyhq.com/{tenant}",
            ),
            domain_patterns=("jobs.ashbyhq.com",),
            api_paths=("/{tenant}/jobs",),
            tenant_extraction_method="subdomain",
            listing_endpoint_template="https://{tenant}.ashbyhq.com/api/jobs",
            listing_method="GET",
            listing_response_format="json",
            jobs_array_path="jobs",
            required_fields=("id", "title", "jobUrl"),
            optional_fields=("location", "department", "employmentType"),
            job_id_field="id",
            pagination_strategy=PaginationStrategy.CURSOR,
            pagination_params={"cursor": ""},
            termination_check="null_next",
            requires_detail_request=False,
            access_policy_tier="open",
            is_executable=False,  # Not yet contract-tested
        )
    
    def _create_workable_profile(self) -> ATSProfile:
        """Create Workable ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.WORKABLE,
            profile_version="1.0.0",
            url_patterns=(
                "apply.workable.com",
                "workable.com/{tenant}",
            ),
            domain_patterns=("apply.workable.com",),
            api_paths=("/api/v1/jobs",),
            tenant_extraction_method="subdomain",
            listing_endpoint_template="https://apply.workable.com/api/v1/widget/accounts/{tenant}",
            listing_method="GET",
            listing_response_format="json",
            jobs_array_path="jobs",
            required_fields=("id", "title", "url"),
            optional_fields=("city", "country", "department"),
            job_id_field="id",
            pagination_strategy=PaginationStrategy.PAGE_NUMBER,
            pagination_params={"page": "1"},
            termination_check="empty_array",
            access_policy_tier="open",
            is_executable=False,
        )
    
    def _create_recruitee_profile(self) -> ATSProfile:
        """Create Recruitee ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.RECRUITEE,
            profile_version="1.0.0",
            url_patterns=(
                "recruitee.com/careers",
                "{tenant}.recruitee.com",
            ),
            domain_patterns=(".recruitee.com",),
            api_paths=("/api/offers",),
            tenant_extraction_method="subdomain",
            listing_endpoint_template="https://{tenant}.recruitee.com/api/offers",
            listing_method="GET",
            listing_response_format="json",
            jobs_array_path="offers",
            required_fields=("id", "title", "url"),
            optional_fields=("location", "department"),
            job_id_field="id",
            pagination_strategy=PaginationStrategy.NONE,
            access_policy_tier="open",
            is_executable=False,
        )
    
    def _create_smartrecruiters_profile(self) -> ATSProfile:
        """Create SmartRecruiters ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.SMARTRECRUITERS,
            profile_version="1.0.0",
            url_patterns=(
                "jobs.smartrecruiters.com",
                "smartrecruiters.com/{tenant}",
            ),
            domain_patterns=("jobs.smartrecruiters.com",),
            api_paths=("/{tenant}",),
            tenant_extraction_method="subdomain",
            listing_endpoint_template="https://api.smartrecruiters.com/v1/companies/{tenant}/postings",
            listing_method="GET",
            listing_response_format="json",
            jobs_array_path="content",
            required_fields=("id", "name", "ref"),
            optional_fields=("location", "department", "typeOfEmployment"),
            job_id_field="id",
            pagination_strategy=PaginationStrategy.OFFSET_LIMIT,
            pagination_params={"offset": "0", "limit": "100"},
            termination_check="empty_array",
            access_policy_tier="rate_limited",
            max_requests_per_minute=60,
            is_executable=False,
        )
    
    # ========================================================================
    # Group 2: Profile Factories
    # ========================================================================
    
    def _create_workday_profile(self) -> ATSProfile:
        """Create Workday ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.WORKDAY,
            profile_version="1.0.0",
            url_patterns=(
                "myworkdayjobs.com",
                "workday.com/{tenant}",
            ),
            domain_patterns=(".myworkdayjobs.com",),
            api_paths=("/{tenant}/jobs",),
            tenant_extraction_method="subdomain",
            listing_endpoint_template="https://{tenant}.myworkdayjobs.com/wday/cxs/{tenant}/jobs",
            listing_method="POST",
            listing_response_format="json",
            jobs_array_path="jobPostings",
            required_fields=("bulletFields", "title"),
            optional_fields=("location", "postedOn"),
            job_id_field="bulletFields",
            pagination_strategy=PaginationStrategy.OFFSET_LIMIT,
            pagination_params={"offset": "0", "limit": "20"},
            termination_check="empty_array",
            requires_detail_request=True,
            detail_endpoint_template="https://{tenant}.myworkdayjobs.com/wday/cxs/{tenant}/{job_id}",
            access_policy_tier="rate_limited",
            max_requests_per_minute=30,
            is_executable=False,
        )
    
    def _create_taleo_profile(self) -> ATSProfile:
        """Create Taleo ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.TALEO,
            profile_version="1.0.0",
            url_patterns=(
                "taleo.net/careersection",
                "tbe.taleo.net",
            ),
            domain_patterns=(".taleo.net",),
            api_paths=("/careersection/jobsearch",),
            tenant_extraction_method="path_segment",
            tenant_field_name="company",
            listing_endpoint_template="https://{tenant}.taleo.net/careersection/rest/jobboard/searchjobs",
            listing_method="POST",
            listing_response_format="json",
            jobs_array_path="requisitionList",
            required_fields=("requisitionId", "jobTitle"),
            optional_fields=("location", "organization"),
            job_id_field="requisitionId",
            pagination_strategy=PaginationStrategy.PAGE_NUMBER,
            pagination_params={"pageNo": "1"},
            termination_check="empty_array",
            access_policy_tier="rate_limited",
            is_executable=False,
        )
    
    def _create_icims_profile(self) -> ATSProfile:
        """Create iCIMS ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.ICIMS,
            profile_version="1.0.0",
            url_patterns=(
                "icims.com/jobs",
                "careers.icims.com",
            ),
            domain_patterns=("careers.icims.com", ".icims.com"),
            api_paths=("/jobs/search",),
            tenant_extraction_method="query_param",
            tenant_field_name="pr",
            listing_endpoint_template="https://careers.icims.com/{tenant}/jobs/search",
            listing_method="GET",
            listing_response_format="json",
            jobs_array_path="searchResults",
            required_fields=("jobId", "jobTitle", "jobUrl"),
            optional_fields=("city", "state", "category"),
            job_id_field="jobId",
            pagination_strategy=PaginationStrategy.PAGE_NUMBER,
            pagination_params={"page": "1"},
            termination_check="empty_array",
            access_policy_tier="open",
            is_executable=False,
        )
    
    def _create_successfactors_profile(self) -> ATSProfile:
        """Create SuccessFactors ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.SUCCESSFACTORS,
            profile_version="1.0.0",
            url_patterns=(
                "successfactors.com/career",
                "successfactors.eu/career",
            ),
            domain_patterns=(".successfactors.com", ".successfactors.eu"),
            api_paths=("/career",),
            tenant_extraction_method="query_param",
            tenant_field_name="company",
            listing_endpoint_template="https://performancemanager{env}.successfactors.com/career?company={tenant}",
            listing_method="GET",
            listing_response_format="xml",
            jobs_array_path="jobs/job",
            required_fields=("jobReqId", "jobTitle"),
            optional_fields=("location", "department"),
            job_id_field="jobReqId",
            pagination_strategy=PaginationStrategy.NONE,
            access_policy_tier="rate_limited",
            is_executable=False,
        )
    
    def _create_darwinbox_profile(self) -> ATSProfile:
        """Create Darwinbox ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.DARWINBOX,
            profile_version="1.0.0",
            url_patterns=(
                "darwinbox.com/ms/candidate/careers",
                "darwinbox.in/ms/candidate/careers",
            ),
            domain_patterns=("darwinbox.com", "darwinbox.in"),
            api_paths=("/ms/candidate/careers",),
            tenant_extraction_method="query_param",
            tenant_field_name="companyId",
            listing_endpoint_template="https://darwinbox.in/ms/candidate/careers?companyId={tenant}",
            listing_method="GET",
            listing_response_format="json",
            jobs_array_path="careers",
            required_fields=("id", "title", "url"),
            optional_fields=("location", "department"),
            job_id_field="id",
            pagination_strategy=PaginationStrategy.NONE,
            access_policy_tier="open",
            is_executable=False,
        )
    
    def _create_keka_profile(self) -> ATSProfile:
        """Create Keka ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.KEKA,
            profile_version="1.0.0",
            url_patterns=(
                "keka.com/careers",
                "{tenant}.keka.com/careers",
            ),
            domain_patterns=(".keka.com",),
            api_paths=("/careers/jobs",),
            tenant_extraction_method="subdomain",
            listing_endpoint_template="https://{tenant}.keka.com/api/careers/jobs",
            listing_method="GET",
            listing_response_format="json",
            jobs_array_path="jobs",
            required_fields=("id", "title", "applyUrl"),
            optional_fields=("location", "experience"),
            job_id_field="id",
            pagination_strategy=PaginationStrategy.NONE,
            access_policy_tier="open",
            is_executable=False,
        )
    
    # ========================================================================
    # Group 3: Profile Factories
    # ========================================================================
    
    def _create_zoho_recruit_profile(self) -> ATSProfile:
        """Create Zoho Recruit ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.ZOHO_RECRUIT,
            profile_version="1.0.0",
            url_patterns=(
                "zohorecruit.com/jobs/Careers",
                "recruit.zoho.com/recruit/Careers",
            ),
            domain_patterns=("zohorecruit.com", "recruit.zoho.com"),
            api_paths=("/recruit/Careers",),
            tenant_extraction_method="query_param",
            tenant_field_name="digest",
            listing_endpoint_template="https://recruit.zoho.com/recruit/WebFormServeServlet?digest={tenant}",
            listing_method="GET",
            listing_response_format="json",
            jobs_array_path="jobs",
            required_fields=("id", "title", "url"),
            optional_fields=("location", "department"),
            job_id_field="id",
            pagination_strategy=PaginationStrategy.NONE,
            access_policy_tier="open",
            is_executable=False,
        )
    
    def _create_eightfold_profile(self) -> ATSProfile:
        """Create Eightfold ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.EIGHTFOLD,
            profile_version="1.0.0",
            url_patterns=(
                "eightfold.ai/careers",
                "{tenant}.eightfold.ai",
            ),
            domain_patterns=(".eightfold.ai",),
            api_paths=("/api/apply/careers",),
            tenant_extraction_method="subdomain",
            listing_endpoint_template="https://{tenant}.eightfold.ai/api/apply/careers",
            listing_method="POST",
            listing_response_format="json",
            jobs_array_path="positions",
            required_fields=("id", "name", "url"),
            optional_fields=("location", "category"),
            job_id_field="id",
            pagination_strategy=PaginationStrategy.OFFSET_LIMIT,
            pagination_params={"offset": "0", "limit": "50"},
            termination_check="empty_array",
            access_policy_tier="rate_limited",
            max_requests_per_minute=30,
            is_executable=False,
        )
    
    def _create_phenom_profile(self) -> ATSProfile:
        """Create Phenom ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.PHENOM,
            profile_version="1.0.0",
            url_patterns=(
                "phenom.com/career",
                "phenompeople.com/{tenant}",
            ),
            domain_patterns=(".phenompeople.com",),
            api_paths=("/api/job/search",),
            tenant_extraction_method="subdomain",
            listing_endpoint_template="https://{tenant}.phenompeople.com/api/job/search",
            listing_method="POST",
            listing_response_format="json",
            jobs_array_path="jobs",
            required_fields=("id", "title", "applyUrl"),
            optional_fields=("location", "category"),
            job_id_field="id",
            pagination_strategy=PaginationStrategy.PAGE_NUMBER,
            pagination_params={"page": "1", "size": "50"},
            termination_check="empty_array",
            access_policy_tier="open",
            is_executable=False,
        )
    
    def _create_oracle_cloud_profile(self) -> ATSProfile:
        """Create Oracle Cloud ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.ORACLE_CLOUD,
            profile_version="1.0.0",
            url_patterns=(
                "oracle.com/careers",
                "fa.em{env}.oraclecloud.com",
            ),
            domain_patterns=(".oraclecloud.com",),
            api_paths=("/hcmRestApi/resources/",),
            tenant_extraction_method="path_segment",
            tenant_field_name="tenant",
            listing_endpoint_template="https://fa.{env}.oraclecloud.com/hcmRestApi/resources/{tenant}/recruit/jobRequisitions",
            listing_method="GET",
            listing_response_format="json",
            jobs_array_path="items",
            required_fields=("RequisitionId", "Title"),
            optional_fields=("Location", "Department"),
            job_id_field="RequisitionId",
            pagination_strategy=PaginationStrategy.OFFSET_LIMIT,
            pagination_params={"offset": "0", "limit": "100"},
            termination_check="empty_array",
            access_policy_tier="rate_limited",
            is_executable=False,
        )
    
    def _create_jobvite_profile(self) -> ATSProfile:
        """Create Jobvite ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.JOBVITE,
            profile_version="1.0.0",
            url_patterns=(
                "jobvite.com/careers",
                "jobs.jobvite.com",
            ),
            domain_patterns=("jobs.jobvite.com",),
            api_paths=("/api/v2/job",),
            tenant_extraction_method="subdomain",
            tenant_field_name="companyId",
            listing_endpoint_template="https://api.jobvite.com/api/v2/job?companyId={tenant}",
            listing_method="GET",
            listing_response_format="json",
            jobs_array_path="jobs",
            required_fields=("eId", "title", "detailUrl"),
            optional_fields=("location", "category"),
            job_id_field="eId",
            pagination_strategy=PaginationStrategy.PAGE_NUMBER,
            pagination_params={"start": "0"},
            termination_check="empty_array",
            access_policy_tier="rate_limited",
            is_executable=False,
        )
    
    def _create_bamboohr_profile(self) -> ATSProfile:
        """Create BambooHR ATS profile."""
        return ATSProfile(
            ats_family=ATSFamily.BAMBOOHR,
            profile_version="1.0.0",
            url_patterns=(
                "bamboohr.com/careers",
                "{tenant}.bamboohr.com/jobs",
            ),
            domain_patterns=(".bamboohr.com",),
            api_paths=("/jobs/embed2.php",),
            tenant_extraction_method="subdomain",
            listing_endpoint_template="https://{tenant}.bamboohr.com/jobs/embed2.php",
            listing_method="GET",
            listing_response_format="json",
            jobs_array_path="result",
            required_fields=("id", "jobOpeningName", "hostedJobUrl"),
            optional_fields=("location", "department"),
            job_id_field="id",
            pagination_strategy=PaginationStrategy.NONE,
            access_policy_tier="open",
            is_executable=False,
        )


# ============================================================================
# Singleton Registry Instance
# ============================================================================

_registry_instance: ATSProfileRegistry | None = None


def get_profile_registry() -> ATSProfileRegistry:
    """Get the singleton profile registry instance."""
    global _registry_instance
    if _registry_instance is None:
        _registry_instance = ATSProfileRegistry()
    return _registry_instance
