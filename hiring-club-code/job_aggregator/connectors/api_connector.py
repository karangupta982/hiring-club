"""Generic API connector with multiple pagination strategies.

Supports:
- Page-based pagination (page=1, page=2, ...)
- Offset-based pagination (offset=0&limit=20, offset=20&limit=20, ...)
- Cursor-based pagination (cursor=xyz, cursor=abc, ...)
- Next-link pagination (next_url from response)
- Declared-total pagination (total_count in response)
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal
import asyncio

from job_aggregator.domain.connector_profiles import APIConnectorProfile
from job_aggregator.domain.manifest import OperatingLimits
from job_aggregator.domain.models import JobRecord, Provenance


@dataclass
class PaginationState:
    """Current state of pagination traversal."""
    
    strategy: Literal["page", "offset", "cursor", "next_link", "none"]
    
    # Page strategy
    current_page: int = 1
    total_pages: int | None = None
    
    # Offset strategy
    current_offset: int = 0
    limit: int = 20
    total_count: int | None = None
    
    # Cursor strategy
    current_cursor: str | None = None
    next_cursor: str | None = None
    
    # Next-link strategy
    next_url: str | None = None
    
    # Traversal state
    is_complete: bool = False
    pages_fetched: int = 0
    items_discovered: int = 0
    
    def advance(self, response_data: dict[str, Any]) -> bool:
        """
        Advance pagination state based on response.
        
        Returns True if more pages available, False if complete.
        """
        if self.strategy == "page":
            # Check if response indicates no more pages
            if not response_data.get("jobs") or len(response_data.get("jobs", [])) == 0:
                self.is_complete = True
                return False
            
            # Page had jobs, advance
            self.current_page += 1
            self.pages_fetched += 1
            
            # Check if we've reached total_pages
            if self.total_pages and self.current_page > self.total_pages:
                self.is_complete = True
                return False
            
            return True
        
        elif self.strategy == "offset":
            items_in_page = len(response_data.get("jobs", []))
            self.items_discovered += items_in_page
            self.current_offset += self.limit
            self.pages_fetched += 1
            
            # Check if we've reached total_count
            if self.total_count and self.current_offset >= self.total_count:
                self.is_complete = True
                return False
            
            # Check if page was not full
            if items_in_page < self.limit:
                self.is_complete = True
                return False
            
            return True
        
        elif self.strategy == "cursor":
            self.next_cursor = response_data.get("next_cursor")
            self.current_cursor = self.next_cursor
            self.pages_fetched += 1
            
            if not self.next_cursor:
                self.is_complete = True
                return False
            
            return True
        
        elif self.strategy == "next_link":
            self.next_url = response_data.get("next")
            self.pages_fetched += 1
            
            if not self.next_url:
                self.is_complete = True
                return False
            
            return True
        
        else:  # "none"
            self.pages_fetched += 1
            self.is_complete = True
            return False


@dataclass
class APICollectionResult:
    """Result of API collection run."""
    
    source_id: str
    run_id: str
    
    # Status
    status: Literal["complete", "limited", "failed"] = "complete"
    
    # Counts
    pages_fetched: int = 0
    jobs_discovered: int = 0
    jobs_accepted: int = 0
    jobs_rejected: int = 0
    
    # Details
    jobs: list[JobRecord] = field(default_factory=list)
    
    # Errors
    errors: list[str] = field(default_factory=list)
    
    # Timing
    started_at: datetime = field(default_factory=datetime.now)
    completed_at: datetime | None = None


class APIConnector:
    """Generic API connector with configurable pagination."""
    
    def __init__(
        self,
        profile: APIConnectorProfile,
        operating_limits: OperatingLimits,
        http_client: Any,  # Injected HTTP client
    ):
        self.profile = profile
        self.operating_limits = operating_limits
        self.http_client = http_client
        
        # Request tracking
        self.requests_made = 0
        self.last_request_time: datetime | None = None
    
    async def collect(
        self,
        source_id: str,
        run_id: str,
        base_url: str,
    ) -> APICollectionResult:
        """
        Collect jobs from API source.
        
        Args:
            source_id: Source identifier
            run_id: Collection run ID
            base_url: Base URL for API requests
        
        Returns:
            Collection result with jobs and status
        """
        result = APICollectionResult(
            source_id=source_id,
            run_id=run_id,
        )
        
        try:
            # Initialize pagination
            pagination = PaginationState(
                strategy=self.profile.pagination_strategy or "none",
                limit=self.operating_limits.max_results_per_request or 20,
            )
            
            # Collect pages
            while not pagination.is_complete:
                # Check limits
                if (self.operating_limits.max_requests_per_day is not None and 
                    self.requests_made >= self.operating_limits.max_requests_per_day):
                    result.status = "limited"
                    result.errors.append("Reached daily request limit")
                    break
                
                # Build request URL
                request_url = self._build_request_url(base_url, pagination)
                
                # Apply rate limiting
                await self._apply_rate_limit()
                
                # Fetch page
                try:
                    response = await self._fetch_page(request_url)
                    self.requests_made += 1
                    self.last_request_time = datetime.now()
                    
                    # Extract jobs
                    page_jobs = self._extract_jobs(response, source_id, run_id)
                    result.jobs.extend(page_jobs)
                    result.jobs_discovered += len(page_jobs)
                    
                    # Advance pagination
                    has_more = pagination.advance(response)
                    result.pages_fetched = pagination.pages_fetched
                    
                    if not has_more:
                        break
                
                except Exception as e:
                    result.errors.append(f"Page fetch failed: {str(e)}")
                    result.status = "failed"
                    break
            
            # Finalize result
            if result.status != "failed" and result.status != "limited":
                result.status = "complete"
            
            result.jobs_accepted = len(result.jobs)
            result.completed_at = datetime.now()
        
        except Exception as e:
            result.status = "failed"
            result.errors.append(f"Collection failed: {str(e)}")
            result.completed_at = datetime.now()
        
        return result
    
    def _build_request_url(self, base_url: str, pagination: PaginationState) -> str:
        """Build request URL with pagination parameters."""
        if pagination.strategy == "page":
            sep = "&" if "?" in base_url else "?"
            return f"{base_url}{sep}page={pagination.current_page}"
        
        elif pagination.strategy == "offset":
            sep = "&" if "?" in base_url else "?"
            return f"{base_url}{sep}offset={pagination.current_offset}&limit={pagination.limit}"
        
        elif pagination.strategy == "cursor":
            if pagination.current_cursor:
                sep = "&" if "?" in base_url else "?"
                return f"{base_url}{sep}cursor={pagination.current_cursor}"
            return base_url
        
        elif pagination.strategy == "next_link":
            if pagination.next_url:
                return pagination.next_url
            return base_url
        
        else:  # "none"
            return base_url
    
    async def _apply_rate_limit(self):
        """Apply rate limiting between requests."""
        if self.last_request_time and self.operating_limits.max_requests_per_minute:
            elapsed = (datetime.now() - self.last_request_time).total_seconds()
            # Convert per-minute to per-second
            requests_per_second = self.operating_limits.max_requests_per_minute / 60.0
            min_interval = 1.0 / requests_per_second
            
            if elapsed < min_interval:
                await asyncio.sleep(min_interval - elapsed)
    
    async def _fetch_page(self, url: str) -> dict[str, Any]:
        """Fetch a single page from API."""
        # Delegate to injected HTTP client
        response = await self.http_client.get(url)
        return response
    
    def _extract_jobs(
        self,
        response: dict[str, Any],
        source_id: str,
        run_id: str,
    ) -> list[JobRecord]:
        """Extract job records from API response."""
        jobs = []
        
        # Get jobs array from response
        jobs_data = response.get("jobs", [])
        if not jobs_data and "data" in response:
            jobs_data = response.get("data", [])
        
        for job_data in jobs_data:
            try:
                # Create job record
                job = self._create_job_record(job_data, source_id, run_id)
                if job:
                    jobs.append(job)
            except Exception as e:
                # Skip invalid jobs
                continue
        
        return jobs
    
    def _create_job_record(
        self,
        job_data: dict[str, Any],
        source_id: str,
        run_id: str,
    ) -> JobRecord | None:
        """Create JobRecord from API response data."""
        # Extract required fields
        job_id = job_data.get("id")
        title = job_data.get("title")
        
        if not job_id or not title:
            return None
        
        # Create provenance
        provenance = Provenance(
            source_id=source_id,
            source_record_url=job_data.get("url"),
            collected_via="api",
            policy_version="1.0",
            attribution={},
            redistribution={},
        )
        
        # Create job record
        job = JobRecord(
            source_record_id=str(job_id),
            collection_timestamp=datetime.now().isoformat(),
            provenance=provenance,
            title=title,
            organization=job_data.get("company"),
            location=job_data.get("location"),
            canonical_url=job_data.get("url"),
            description=job_data.get("description"),
            publication_timestamp=job_data.get("posted_at"),
            employment_type=job_data.get("employment_type"),
            source_data=job_data,
        )
        
        return job


class RateLimiter:
    """Token bucket rate limiter for API requests."""
    
    def __init__(self, requests_per_second: float, burst: int = 10):
        self.rate = requests_per_second
        self.burst = burst
        self.tokens = float(burst)
        self.last_update = datetime.now()
        self.lock = asyncio.Lock()
    
    async def acquire(self):
        """Acquire permission to make a request."""
        async with self.lock:
            now = datetime.now()
            elapsed = (now - self.last_update).total_seconds()
            
            # Add tokens based on elapsed time
            self.tokens = min(self.burst, self.tokens + elapsed * self.rate)
            self.last_update = now
            
            # Wait if no tokens available
            if self.tokens < 1.0:
                wait_time = (1.0 - self.tokens) / self.rate
                await asyncio.sleep(wait_time)
                self.tokens = 0.0
            else:
                self.tokens -= 1.0
