"""
Job Filtering Service with Date-Based Rules

This module provides intelligent job filtering based on publication dates
and other criteria to reduce unnecessary collection and storage.

Features:
- Date-based filtering (30-day default)
- Limit jobs without dates (100 default)
- Configurable filtering rules
- Detailed filtering statistics

Requirements: 5.1, 5.2, 5.3
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional, Literal


@dataclass
class JobFilterConfig:
    """Configuration for job filtering rules"""
    
    # Date-based filtering
    max_age_days: int = 30  # Only jobs from last 30 days
    
    # Jobs without dates
    max_jobs_without_date: int = 100  # Limit for jobs without publication dates
    
    # Additional filters
    enabled: bool = True
    filter_closed: bool = True  # Filter out jobs marked as closed
    
    # Sorting for jobs without dates
    sort_strategy: Literal["first", "random", "none"] = "first"  # Keep first N jobs


@dataclass
class FilterResult:
    """Result of job filtering operation"""
    
    # Input
    total_input: int
    
    # Categorized outputs
    accepted_with_date: list
    accepted_without_date: list
    filtered_too_old: list
    filtered_closed: list
    filtered_excess_no_date: list
    
    # Statistics
    stats: dict


class DateBasedJobFilter:
    """
    Filter jobs based on publication dates and other criteria
    
    Strategy:
    1. Jobs with dates within max_age_days → ACCEPT
    2. Jobs with dates older than max_age_days → REJECT (too old)
    3. Jobs without dates → ACCEPT up to max_jobs_without_date limit
    4. Excess jobs without dates → REJECT
    """
    
    def __init__(self, config: JobFilterConfig = None):
        self.config = config or JobFilterConfig()
        self.cutoff_date = datetime.now() - timedelta(days=self.config.max_age_days)
    
    def should_accept_job(self, job: dict) -> tuple[bool, str]:
        """
        Check if a single job should be accepted
        
        Args:
            job: Job data dictionary
        
        Returns:
            (should_accept, reason_code)
        """
        # Check if job is marked as closed
        if self.config.filter_closed and job.get("is_closed"):
            return False, "job_closed"
        
        # Check publication date
        pub_date = self._parse_date(job.get("publication_date"))
        
        if pub_date:
            age_days = (datetime.now() - pub_date).days
            
            if age_days <= self.config.max_age_days:
                return True, f"recent_{age_days}d"
            else:
                return False, f"too_old_{age_days}d"
        
        # No publication date - will be limited separately
        return True, "no_date"
    
    def filter_jobs(self, jobs: list) -> FilterResult:
        """
        Filter a list of jobs based on configured rules
        
        Args:
            jobs: List of job dictionaries
        
        Returns:
            FilterResult with categorized jobs and statistics
        """
        if not self.config.enabled:
            # Filtering disabled - accept all
            return FilterResult(
                total_input=len(jobs),
                accepted_with_date=jobs,
                accepted_without_date=[],
                filtered_too_old=[],
                filtered_closed=[],
                filtered_excess_no_date=[],
                stats={
                    "filtering_enabled": False,
                    "total_accepted": len(jobs),
                }
            )
        
        # Categorize jobs
        accepted_with_date = []
        without_date = []
        filtered_too_old = []
        filtered_closed = []
        
        for job in jobs:
            should_accept, reason = self.should_accept_job(job)
            
            if not should_accept:
                if reason == "job_closed":
                    filtered_closed.append((job, reason))
                elif reason.startswith("too_old"):
                    filtered_too_old.append((job, reason))
            else:
                if reason == "no_date":
                    without_date.append(job)
                else:
                    accepted_with_date.append(job)
        
        # Apply limit to jobs without date
        filtered_excess_no_date = []
        if len(without_date) > self.config.max_jobs_without_date:
            # Sort if strategy specified
            if self.config.sort_strategy == "first":
                # Keep first N jobs (as scraped)
                accepted_without_date = without_date[:self.config.max_jobs_without_date]
                filtered_excess_no_date = without_date[self.config.max_jobs_without_date:]
            else:
                # Keep first N (no special sorting)
                accepted_without_date = without_date[:self.config.max_jobs_without_date]
                filtered_excess_no_date = without_date[self.config.max_jobs_without_date:]
        else:
            accepted_without_date = without_date
        
        # Calculate statistics
        total_accepted = len(accepted_with_date) + len(accepted_without_date)
        total_filtered = len(filtered_too_old) + len(filtered_closed) + len(filtered_excess_no_date)
        
        stats = {
            "filtering_enabled": True,
            "total_input": len(jobs),
            "total_accepted": total_accepted,
            "total_filtered": total_filtered,
            
            "accepted_with_date": len(accepted_with_date),
            "accepted_without_date": len(accepted_without_date),
            
            "filtered_too_old": len(filtered_too_old),
            "filtered_closed": len(filtered_closed),
            "filtered_excess_no_date": len(filtered_excess_no_date),
            
            "acceptance_rate": f"{(total_accepted / len(jobs) * 100):.1f}%" if jobs else "0%",
            "filter_rate": f"{(total_filtered / len(jobs) * 100):.1f}%" if jobs else "0%",
            
            "config": {
                "max_age_days": self.config.max_age_days,
                "max_jobs_without_date": self.config.max_jobs_without_date,
                "cutoff_date": self.cutoff_date.isoformat(),
            }
        }
        
        return FilterResult(
            total_input=len(jobs),
            accepted_with_date=accepted_with_date,
            accepted_without_date=accepted_without_date,
            filtered_too_old=filtered_too_old,
            filtered_closed=filtered_closed,
            filtered_excess_no_date=filtered_excess_no_date,
            stats=stats,
        )
    
    def get_accepted_jobs(self, filter_result: FilterResult) -> list:
        """Get all accepted jobs from filter result"""
        return filter_result.accepted_with_date + filter_result.accepted_without_date
    
    def _parse_date(self, date_str: Optional[str]) -> Optional[datetime]:
        """
        Parse date string to datetime object
        
        Supports multiple formats:
        - ISO 8601: 2024-01-15T10:30:00Z
        - Date only: 2024-01-15
        - Unix timestamp: 1705315800
        """
        if not date_str:
            return None
        
        # Handle datetime objects
        if isinstance(date_str, datetime):
            return date_str
        
        # Try ISO format
        try:
            # Try with timezone
            if 'T' in date_str:
                # Remove timezone suffix for parsing
                clean_date = date_str.replace('Z', '').split('+')[0].split('-')[0:3]
                clean_date = '-'.join(clean_date)
                return datetime.fromisoformat(date_str.replace('Z', '+00:00'))
            else:
                # Date only
                return datetime.fromisoformat(date_str)
        except (ValueError, AttributeError):
            pass
        
        # Try unix timestamp
        try:
            timestamp = float(date_str)
            return datetime.fromtimestamp(timestamp)
        except (ValueError, TypeError):
            pass
        
        # Could not parse
        return None
    
    def get_filter_summary(self, filter_result: FilterResult) -> str:
        """
        Generate human-readable filter summary
        
        Returns:
            Multi-line summary string
        """
        stats = filter_result.stats
        
        summary = f"""
Job Filtering Summary
=====================
Total Input Jobs: {stats['total_input']}

✅ ACCEPTED: {stats['total_accepted']} ({stats['acceptance_rate']})
  - With date (last {self.config.max_age_days} days): {stats['accepted_with_date']}
  - Without date (up to {self.config.max_jobs_without_date}): {stats['accepted_without_date']}

❌ FILTERED: {stats['total_filtered']} ({stats['filter_rate']})
  - Too old: {stats['filtered_too_old']}
  - Closed: {stats['filtered_closed']}
  - Excess without date: {stats['filtered_excess_no_date']}

Configuration:
  - Max age: {self.config.max_age_days} days
  - Cutoff date: {stats['config']['cutoff_date'][:10]}
  - Max jobs without date: {self.config.max_jobs_without_date}
        """.strip()
        
        return summary


class SmartJobFilter:
    """
    Enhanced job filter with additional intelligence
    
    Features:
    - Date-based filtering
    - Duplicate detection within batch
    - Quality filtering (optional)
    - Adaptive limits based on job velocity
    """
    
    def __init__(self, config: JobFilterConfig = None):
        self.base_filter = DateBasedJobFilter(config)
        self.config = config or JobFilterConfig()
    
    def filter_with_deduplication(self, jobs: list, seen_job_ids: set = None) -> FilterResult:
        """
        Filter jobs with batch-level deduplication
        
        Args:
            jobs: List of job dictionaries
            seen_job_ids: Set of job IDs already seen in this batch
        
        Returns:
            FilterResult with deduplication applied
        """
        if seen_job_ids is None:
            seen_job_ids = set()
        
        # Remove duplicates within this batch
        unique_jobs = []
        batch_duplicates = []
        
        for job in jobs:
            job_id = job.get("job_id") or job.get("id")
            if job_id and job_id in seen_job_ids:
                batch_duplicates.append(job)
            else:
                unique_jobs.append(job)
                if job_id:
                    seen_job_ids.add(job_id)
        
        # Apply date-based filtering
        result = self.base_filter.filter_jobs(unique_jobs)
        
        # Add batch deduplication stats
        result.stats["batch_duplicates"] = len(batch_duplicates)
        result.stats["unique_jobs_input"] = len(unique_jobs)
        
        return result
    
    def adaptive_limit(self, jobs: list, company_history: dict = None) -> int:
        """
        Calculate adaptive job limit based on company history
        
        Args:
            jobs: Current job list
            company_history: Historical data about company
        
        Returns:
            Recommended limit for jobs without dates
        """
        base_limit = self.config.max_jobs_without_date
        
        if not company_history:
            return base_limit
        
        # Adjust based on historical job velocity
        avg_new_jobs = company_history.get("avg_new_jobs_per_run", 10)
        
        if avg_new_jobs > 50:
            # High-velocity company - increase limit
            return min(base_limit * 2, 200)
        elif avg_new_jobs < 5:
            # Low-velocity company - decrease limit
            return max(base_limit // 2, 50)
        
        return base_limit


# Convenience functions
def create_filter(max_age_days: int = 30, max_jobs_without_date: int = 100) -> DateBasedJobFilter:
    """Create a date-based job filter with custom settings"""
    config = JobFilterConfig(
        max_age_days=max_age_days,
        max_jobs_without_date=max_jobs_without_date,
    )
    return DateBasedJobFilter(config)


def filter_recent_jobs(jobs: list, days: int = 30, max_no_date: int = 100) -> list:
    """
    Quick filter to get only recent jobs
    
    Args:
        jobs: List of job dictionaries
        days: Maximum age in days
        max_no_date: Maximum jobs without dates
    
    Returns:
        List of accepted jobs
    """
    filter_service = create_filter(days, max_no_date)
    result = filter_service.filter_jobs(jobs)
    return filter_service.get_accepted_jobs(result)
