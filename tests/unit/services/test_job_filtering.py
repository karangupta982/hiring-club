"""
Unit tests for job filtering service

Tests date-based filtering, job limits, and filter statistics.
"""

import pytest
from datetime import datetime, timedelta
import sys
from pathlib import Path

# Add hiring-club-code to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "hiring-club-code"))

from job_aggregator.services.job_filtering import (
    DateBasedJobFilter,
    JobFilterConfig,
    FilterResult,
    create_filter,
    filter_recent_jobs,
)


@pytest.fixture
def sample_jobs():
    """Generate sample jobs with various dates"""
    now = datetime.now()
    
    return [
        # Recent jobs (last 30 days)
        {"job_id": "1", "title": "Job 1", "publication_date": now.isoformat()},
        {"job_id": "2", "title": "Job 2", "publication_date": (now - timedelta(days=10)).isoformat()},
        {"job_id": "3", "title": "Job 3", "publication_date": (now - timedelta(days=25)).isoformat()},
        
        # Old jobs (> 30 days)
        {"job_id": "4", "title": "Job 4", "publication_date": (now - timedelta(days=45)).isoformat()},
        {"job_id": "5", "title": "Job 5", "publication_date": (now - timedelta(days=60)).isoformat()},
        
        # Jobs without dates
        {"job_id": "6", "title": "Job 6", "publication_date": None},
        {"job_id": "7", "title": "Job 7", "publication_date": None},
        {"job_id": "8", "title": "Job 8"},  # No date field at all
    ]


def test_filter_service_creation():
    """Test filter service can be created"""
    filter_service = DateBasedJobFilter()
    assert filter_service is not None
    assert filter_service.config.max_age_days == 30
    assert filter_service.config.max_jobs_without_date == 100


def test_filter_accepts_recent_jobs(sample_jobs):
    """Test that recent jobs are accepted"""
    filter_service = DateBasedJobFilter()
    result = filter_service.filter_jobs(sample_jobs)
    
    # Should accept 3 recent jobs with dates
    assert len(result.accepted_with_date) == 3
    assert all(job["job_id"] in ["1", "2", "3"] for job in result.accepted_with_date)


def test_filter_rejects_old_jobs(sample_jobs):
    """Test that old jobs are rejected"""
    filter_service = DateBasedJobFilter()
    result = filter_service.filter_jobs(sample_jobs)
    
    # Should reject 2 old jobs
    assert len(result.filtered_too_old) == 2
    assert all(job[0]["job_id"] in ["4", "5"] for job in result.filtered_too_old)


def test_filter_accepts_jobs_without_dates(sample_jobs):
    """Test that jobs without dates are accepted up to limit"""
    filter_service = DateBasedJobFilter()
    result = filter_service.filter_jobs(sample_jobs)
    
    # Should accept 3 jobs without dates (all of them, under limit)
    assert len(result.accepted_without_date) == 3


def test_filter_limits_jobs_without_dates():
    """Test that jobs without dates are limited"""
    # Create 150 jobs without dates
    jobs = [{"job_id": str(i), "title": f"Job {i}"} for i in range(150)]
    
    config = JobFilterConfig(max_jobs_without_date=100)
    filter_service = DateBasedJobFilter(config)
    result = filter_service.filter_jobs(jobs)
    
    # Should accept only 100
    assert len(result.accepted_without_date) == 100
    assert len(result.filtered_excess_no_date) == 50


def test_filter_statistics(sample_jobs):
    """Test that filter statistics are correct"""
    filter_service = DateBasedJobFilter()
    result = filter_service.filter_jobs(sample_jobs)
    
    stats = result.stats
    assert stats["total_input"] == 8
    assert stats["total_accepted"] == 6  # 3 with date + 3 without
    assert stats["total_filtered"] == 2  # 2 old jobs
    assert stats["accepted_with_date"] == 3
    assert stats["accepted_without_date"] == 3
    assert stats["filtered_too_old"] == 2


def test_should_accept_job():
    """Test individual job acceptance check"""
    filter_service = DateBasedJobFilter()
    
    # Recent job
    recent_job = {"publication_date": datetime.now().isoformat()}
    should_accept, reason = filter_service.should_accept_job(recent_job)
    assert should_accept is True
    assert "recent" in reason
    
    # Old job
    old_job = {"publication_date": (datetime.now() - timedelta(days=60)).isoformat()}
    should_accept, reason = filter_service.should_accept_job(old_job)
    assert should_accept is False
    assert "too_old" in reason
    
    # No date
    no_date_job = {"title": "Job"}
    should_accept, reason = filter_service.should_accept_job(no_date_job)
    assert should_accept is True
    assert reason == "no_date"


def test_get_accepted_jobs(sample_jobs):
    """Test getting all accepted jobs"""
    filter_service = DateBasedJobFilter()
    result = filter_service.filter_jobs(sample_jobs)
    
    accepted = filter_service.get_accepted_jobs(result)
    assert len(accepted) == 6  # 3 with date + 3 without


def test_filter_disabled():
    """Test that filtering can be disabled"""
    config = JobFilterConfig(enabled=False)
    filter_service = DateBasedJobFilter(config)
    
    jobs = [{"job_id": str(i)} for i in range(10)]
    result = filter_service.filter_jobs(jobs)
    
    # All jobs should be accepted
    assert len(result.accepted_with_date) == 10
    assert result.stats["filtering_enabled"] is False


def test_create_filter_convenience():
    """Test convenience function for creating filters"""
    filter_service = create_filter(max_age_days=60, max_jobs_without_date=50)
    
    assert filter_service.config.max_age_days == 60
    assert filter_service.config.max_jobs_without_date == 50


def test_filter_recent_jobs_convenience(sample_jobs):
    """Test convenience function for quick filtering"""
    accepted = filter_recent_jobs(sample_jobs, days=30, max_no_date=100)
    
    # Should return 6 accepted jobs
    assert len(accepted) == 6


def test_filter_summary(sample_jobs):
    """Test filter summary generation"""
    filter_service = DateBasedJobFilter()
    result = filter_service.filter_jobs(sample_jobs)
    
    summary = filter_service.get_filter_summary(result)
    
    assert "Job Filtering Summary" in summary
    assert "Total Input Jobs: 8" in summary
    assert "ACCEPTED: 6" in summary
    assert "FILTERED: 2" in summary


def test_custom_max_age():
    """Test custom max age configuration"""
    config = JobFilterConfig(max_age_days=60)
    filter_service = DateBasedJobFilter(config)
    
    # Job 50 days old should be accepted with 60-day limit
    job = {"publication_date": (datetime.now() - timedelta(days=50)).isoformat()}
    should_accept, reason = filter_service.should_accept_job(job)
    assert should_accept is True


def test_date_parsing():
    """Test various date format parsing"""
    filter_service = DateBasedJobFilter()
    
    # ISO format
    date1 = filter_service._parse_date("2024-01-15T10:30:00Z")
    assert date1 is not None
    
    # Date only
    date2 = filter_service._parse_date("2024-01-15")
    assert date2 is not None
    
    # None
    date3 = filter_service._parse_date(None)
    assert date3 is None
    
    # Invalid
    date4 = filter_service._parse_date("invalid")
    assert date4 is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
