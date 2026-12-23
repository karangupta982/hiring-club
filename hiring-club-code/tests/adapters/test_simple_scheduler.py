"""Tests for SimpleScheduler implementation.

Validates:
- Calendar-based scheduling (daily, monthly)
- Schedule key generation for idempotency
- Duplicate run prevention via StateStore
- Schedule registration and management
- Requirements 5.1, 5.2, 5.6, 5.7
"""

import pytest
from datetime import datetime, timezone, timedelta

from job_aggregator.adapters.simple_scheduler import (
    SimpleScheduler,
    CalendarInterval,
    ScheduledExecution,
)
from job_aggregator.domain import CollectionMode
from job_aggregator.ports import ScheduleConfig
from tests.fakes import FakeClock


class TestSimpleScheduler:
    """Test SimpleScheduler calendar scheduling and idempotency."""
    
    @pytest.fixture
    def clock(self):
        """Create a fake clock for testing."""
        return FakeClock(fixed_time=datetime(2026, 1, 15, 10, 30, 0, tzinfo=timezone.utc))
    
    @pytest.fixture
    def scheduler(self, clock):
        """Create a scheduler instance."""
        return SimpleScheduler(clock)
    
    def test_register_daily_schedule(self, scheduler):
        """Daily schedule can be registered."""
        config = ScheduleConfig(
            schedule_key="daily-collection",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,  # All enabled sources
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        
        # Verify schedule was registered
        retrieved = scheduler.get_schedule("daily-collection")
        assert retrieved is not None
        assert retrieved.schedule_key == "daily-collection"
        assert retrieved.mode == CollectionMode.DAILY
        assert retrieved.calendar_expression == "daily"
    
    def test_register_monthly_schedule(self, scheduler):
        """Monthly schedule can be registered."""
        config = ScheduleConfig(
            schedule_key="monthly-collection",
            mode=CollectionMode.MONTHLY,
            calendar_expression="monthly",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        
        retrieved = scheduler.get_schedule("monthly-collection")
        assert retrieved is not None
        assert retrieved.mode == CollectionMode.MONTHLY
        assert retrieved.calendar_expression == "monthly"
    
    def test_register_schedule_with_specific_sources(self, scheduler):
        """Schedule can specify source IDs."""
        config = ScheduleConfig(
            schedule_key="daily-api-only",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=("api_source_1", "api_source_2"),
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        
        retrieved = scheduler.get_schedule("daily-api-only")
        assert retrieved.source_ids == ("api_source_1", "api_source_2")
    
    def test_register_schedule_rejects_invalid_calendar_expression(self, scheduler):
        """Invalid calendar expressions are rejected."""
        config = ScheduleConfig(
            schedule_key="invalid-schedule",
            mode=CollectionMode.DAILY,
            calendar_expression="every-5-minutes",  # Not supported
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        with pytest.raises(ValueError, match="Invalid calendar_expression"):
            scheduler.register_schedule(config)
    
    def test_register_schedule_rejects_on_demand_mode(self, scheduler):
        """On-demand mode cannot be scheduled."""
        config = ScheduleConfig(
            schedule_key="on-demand-schedule",
            mode=CollectionMode.ON_DEMAND,  # Not schedulable
            calendar_expression="daily",
            timezone="UTC",
            source_ids=("opportunity_source",),
            overlap_policy="skip",
        )
        
        with pytest.raises(ValueError, match="On-demand mode cannot be scheduled"):
            scheduler.register_schedule(config)
    
    def test_register_schedule_rejects_non_utc_timezone(self, scheduler):
        """Non-UTC timezones are rejected in MVP."""
        config = ScheduleConfig(
            schedule_key="pst-schedule",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="America/Los_Angeles",  # Not supported
            source_ids=None,
            overlap_policy="skip",
        )
        
        with pytest.raises(ValueError, match="Only UTC is supported"):
            scheduler.register_schedule(config)
    
    def test_unregister_schedule(self, scheduler):
        """Schedules can be removed."""
        config = ScheduleConfig(
            schedule_key="temp-schedule",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        assert scheduler.get_schedule("temp-schedule") is not None
        
        scheduler.unregister_schedule("temp-schedule")
        assert scheduler.get_schedule("temp-schedule") is None
    
    def test_list_schedules(self, scheduler):
        """All registered schedules can be listed."""
        config1 = ScheduleConfig(
            schedule_key="daily-1",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        config2 = ScheduleConfig(
            schedule_key="monthly-1",
            mode=CollectionMode.MONTHLY,
            calendar_expression="monthly",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config1)
        scheduler.register_schedule(config2)
        
        schedules = scheduler.list_schedules()
        assert len(schedules) == 2
        schedule_keys = {s.schedule_key for s in schedules}
        assert schedule_keys == {"daily-1", "monthly-1"}
    
    def test_should_execute_new_daily_schedule(self, scheduler, clock):
        """New daily schedule should execute."""
        config = ScheduleConfig(
            schedule_key="daily-collection",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        
        should_exec, period = scheduler.should_execute("daily-collection")
        
        assert should_exec is True
        assert period == "2026-01-15"  # Current date from clock
    
    def test_should_execute_new_monthly_schedule(self, scheduler, clock):
        """New monthly schedule should execute."""
        config = ScheduleConfig(
            schedule_key="monthly-collection",
            mode=CollectionMode.MONTHLY,
            calendar_expression="monthly",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        
        should_exec, period = scheduler.should_execute("monthly-collection")
        
        assert should_exec is True
        assert period == "2026-01"  # Current year-month from clock
    
    def test_should_not_execute_already_completed_period(self, scheduler, clock):
        """Schedule should not re-execute in the same period."""
        config = ScheduleConfig(
            schedule_key="daily-collection",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        
        # First check: should execute
        should_exec, period = scheduler.should_execute("daily-collection")
        assert should_exec is True
        assert period == "2026-01-15"
        
        # Record successful execution
        scheduler.record_execution("daily-collection", period, success=True)
        
        # Second check: should not execute (same period)
        should_exec, period = scheduler.should_execute("daily-collection")
        assert should_exec is False
        assert period == "2026-01-15"
    
    def test_should_execute_new_period_after_time_advances(self, scheduler, clock):
        """Schedule should execute again in a new period."""
        config = ScheduleConfig(
            schedule_key="daily-collection",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        
        # Execute in first period
        should_exec, period = scheduler.should_execute("daily-collection")
        assert should_exec is True
        scheduler.record_execution("daily-collection", period, success=True)
        
        # Advance time to next day
        clock.advance(timedelta(days=1))
        
        # Should execute in new period
        should_exec, period = scheduler.should_execute("daily-collection")
        assert should_exec is True
        assert period == "2026-01-16"
    
    def test_should_execute_after_failed_attempt(self, scheduler, clock):
        """Schedule should retry after a failed execution."""
        config = ScheduleConfig(
            schedule_key="daily-collection",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        
        # Record failed execution
        should_exec, period = scheduler.should_execute("daily-collection")
        scheduler.record_execution("daily-collection", period, success=False)
        
        # Should still execute (failure doesn't count as completion)
        should_exec, period = scheduler.should_execute("daily-collection")
        assert should_exec is True
    
    def test_generate_schedule_key_for_run_daily(self, scheduler):
        """Daily schedule key is generated correctly."""
        key = scheduler.generate_schedule_key_for_run(
            "daily-collection",
            "2026-01-15"
        )
        
        assert key == "daily-collection-2026-01-15"
    
    def test_generate_schedule_key_for_run_monthly(self, scheduler):
        """Monthly schedule key is generated correctly."""
        key = scheduler.generate_schedule_key_for_run(
            "monthly-collection",
            "2026-01"
        )
        
        assert key == "monthly-collection-2026-01"
    
    def test_get_next_schedules_returns_ready_schedules(self, scheduler, clock):
        """get_next_schedules returns all ready schedules."""
        # Register multiple schedules
        daily_config = ScheduleConfig(
            schedule_key="daily-1",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        monthly_config = ScheduleConfig(
            schedule_key="monthly-1",
            mode=CollectionMode.MONTHLY,
            calendar_expression="monthly",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(daily_config)
        scheduler.register_schedule(monthly_config)
        
        # Get ready schedules
        ready = scheduler.get_next_schedules()
        
        assert len(ready) == 2
        schedule_keys = {config.schedule_key for config, _ in ready}
        assert schedule_keys == {"daily-1", "monthly-1"}
        
        # Verify periods
        periods = {period for _, period in ready}
        assert "2026-01-15" in periods  # Daily
        assert "2026-01" in periods     # Monthly
    
    def test_get_next_schedules_excludes_completed(self, scheduler, clock):
        """get_next_schedules excludes already completed schedules."""
        config = ScheduleConfig(
            schedule_key="daily-collection",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        
        # Mark as completed
        scheduler.record_execution("daily-collection", "2026-01-15", success=True)
        
        # Should not be in next schedules
        ready = scheduler.get_next_schedules()
        assert len(ready) == 0
    
    def test_execute_schedules_calls_callback(self, scheduler, clock):
        """execute_schedules invokes callback for ready schedules."""
        config = ScheduleConfig(
            schedule_key="daily-collection",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        
        # Track callback invocations
        invocations = []
        
        def callback(config: ScheduleConfig, period: str) -> bool:
            invocations.append((config.schedule_key, period))
            return True
        
        scheduler.execute_schedules(callback)
        
        assert len(invocations) == 1
        assert invocations[0] == ("daily-collection", "2026-01-15")
    
    def test_execute_schedules_records_success(self, scheduler, clock):
        """execute_schedules records execution outcome."""
        config = ScheduleConfig(
            schedule_key="daily-collection",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        
        def callback(config: ScheduleConfig, period: str) -> bool:
            return True  # Success
        
        scheduler.execute_schedules(callback)
        
        # Should not execute again in same period
        should_exec, _ = scheduler.should_execute("daily-collection")
        assert should_exec is False
    
    def test_execute_schedules_handles_callback_exception(self, scheduler, clock):
        """execute_schedules records failure when callback raises exception."""
        config = ScheduleConfig(
            schedule_key="daily-collection",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        
        def callback(config: ScheduleConfig, period: str) -> bool:
            raise RuntimeError("Collection failed")
        
        # Should not propagate exception
        scheduler.execute_schedules(callback)
        
        # Should be able to retry
        should_exec, _ = scheduler.should_execute("daily-collection")
        assert should_exec is True
    
    def test_clear_removes_all_schedules(self, scheduler):
        """clear() removes all schedules and execution history."""
        config1 = ScheduleConfig(
            schedule_key="daily-1",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        config2 = ScheduleConfig(
            schedule_key="monthly-1",
            mode=CollectionMode.MONTHLY,
            calendar_expression="monthly",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config1)
        scheduler.register_schedule(config2)
        
        # Record some executions
        scheduler.record_execution("daily-1", "2026-01-15", success=True)
        
        # Clear everything
        scheduler.clear()
        
        assert len(scheduler.list_schedules()) == 0
        assert scheduler.get_schedule("daily-1") is None
        assert scheduler.get_schedule("monthly-1") is None
    
    def test_monthly_period_generation(self, scheduler, clock):
        """Monthly periods span entire month."""
        config = ScheduleConfig(
            schedule_key="monthly-collection",
            mode=CollectionMode.MONTHLY,
            calendar_expression="monthly",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        
        # Execute on Jan 15
        _, period = scheduler.should_execute("monthly-collection")
        assert period == "2026-01"
        scheduler.record_execution("monthly-collection", period, success=True)
        
        # Still same period on Jan 25
        clock.set_now(datetime(2026, 1, 25, 10, 30, 0, tzinfo=timezone.utc))
        should_exec, period = scheduler.should_execute("monthly-collection")
        assert should_exec is False
        assert period == "2026-01"
        
        # New period on Feb 1
        clock.set_now(datetime(2026, 2, 1, 10, 30, 0, tzinfo=timezone.utc))
        should_exec, period = scheduler.should_execute("monthly-collection")
        assert should_exec is True
        assert period == "2026-02"
    
    def test_schedule_update_replaces_existing(self, scheduler):
        """Re-registering a schedule updates the configuration."""
        original = ScheduleConfig(
            schedule_key="daily-collection",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(original)
        
        # Update with different source IDs
        updated = ScheduleConfig(
            schedule_key="daily-collection",  # Same key
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=("source_1", "source_2"),  # Different
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(updated)
        
        retrieved = scheduler.get_schedule("daily-collection")
        assert retrieved.source_ids == ("source_1", "source_2")


class TestSchedulerIdempotency:
    """Test idempotency guarantees via schedule keys.
    
    These tests validate that the scheduler prevents duplicate runs
    for the same schedule in the same period by using schedule keys
    that the StateStore can enforce uniqueness on.
    """
    
    @pytest.fixture
    def clock(self):
        """Create a fake clock."""
        return FakeClock(fixed_time=datetime(2026, 1, 15, 10, 30, 0, tzinfo=timezone.utc))
    
    @pytest.fixture
    def scheduler(self, clock):
        """Create a scheduler instance."""
        return SimpleScheduler(clock)
    
    def test_daily_schedule_key_is_period_unique(self, scheduler, clock):
        """Daily schedule keys include the date for uniqueness."""
        config = ScheduleConfig(
            schedule_key="daily-collection",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        
        # Get schedule key for Jan 15
        _, period1 = scheduler.should_execute("daily-collection")
        key1 = scheduler.generate_schedule_key_for_run("daily-collection", period1)
        
        # Advance to Jan 16
        clock.advance(timedelta(days=1))
        
        # Get schedule key for Jan 16
        _, period2 = scheduler.should_execute("daily-collection")
        key2 = scheduler.generate_schedule_key_for_run("daily-collection", period2)
        
        # Keys should be different
        assert key1 == "daily-collection-2026-01-15"
        assert key2 == "daily-collection-2026-01-16"
        assert key1 != key2
    
    def test_monthly_schedule_key_is_period_unique(self, scheduler, clock):
        """Monthly schedule keys include the year-month for uniqueness."""
        config = ScheduleConfig(
            schedule_key="monthly-collection",
            mode=CollectionMode.MONTHLY,
            calendar_expression="monthly",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        
        # Get schedule key for January
        _, period1 = scheduler.should_execute("monthly-collection")
        key1 = scheduler.generate_schedule_key_for_run("monthly-collection", period1)
        
        # Advance to February
        clock.set_now(datetime(2026, 2, 1, 10, 30, 0, tzinfo=timezone.utc))
        
        # Get schedule key for February
        _, period2 = scheduler.should_execute("monthly-collection")
        key2 = scheduler.generate_schedule_key_for_run("monthly-collection", period2)
        
        # Keys should be different
        assert key1 == "monthly-collection-2026-01"
        assert key2 == "monthly-collection-2026-02"
        assert key1 != key2
    
    def test_same_period_generates_same_key(self, scheduler, clock):
        """Multiple checks in the same period generate identical keys."""
        config = ScheduleConfig(
            schedule_key="daily-collection",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        
        # Check 1: Morning
        _, period1 = scheduler.should_execute("daily-collection")
        key1 = scheduler.generate_schedule_key_for_run("daily-collection", period1)
        
        # Check 2: Evening (same day)
        clock.advance(timedelta(hours=8))
        _, period2 = scheduler.should_execute("daily-collection")
        key2 = scheduler.generate_schedule_key_for_run("daily-collection", period2)
        
        # Same key for same period
        assert key1 == key2
        assert key1 == "daily-collection-2026-01-15"
    
    def test_different_schedules_same_period_have_different_keys(self, scheduler):
        """Different schedule keys produce different run keys."""
        config1 = ScheduleConfig(
            schedule_key="daily-api",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=("api_source",),
            overlap_policy="skip",
        )
        config2 = ScheduleConfig(
            schedule_key="daily-feed",
            mode=CollectionMode.DAILY,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=("feed_source",),
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config1)
        scheduler.register_schedule(config2)
        
        # Same period, different schedules
        _, period = scheduler.should_execute("daily-api")
        key1 = scheduler.generate_schedule_key_for_run("daily-api", period)
        key2 = scheduler.generate_schedule_key_for_run("daily-feed", period)
        
        # Keys must be different
        assert key1 == "daily-api-2026-01-15"
        assert key2 == "daily-feed-2026-01-15"
        assert key1 != key2


class TestSchedulerCompanyATSMode:
    """Test scheduler with Company ATS mode."""
    
    @pytest.fixture
    def clock(self):
        """Create a fake clock."""
        return FakeClock(fixed_time=datetime(2026, 1, 15, 10, 30, 0, tzinfo=timezone.utc))
    
    @pytest.fixture
    def scheduler(self, clock):
        """Create a scheduler instance."""
        return SimpleScheduler(clock)
    
    def test_company_ats_mode_can_be_scheduled_daily(self, scheduler):
        """Company ATS mode can be scheduled as daily."""
        config = ScheduleConfig(
            schedule_key="company-ats-daily",
            mode=CollectionMode.COMPANY_ATS,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,  # Will read from companies.md
            overlap_policy="skip",
        )
        
        # Should register successfully
        scheduler.register_schedule(config)
        
        retrieved = scheduler.get_schedule("company-ats-daily")
        assert retrieved is not None
        assert retrieved.mode == CollectionMode.COMPANY_ATS
    
    def test_company_ats_schedule_generates_proper_keys(self, scheduler):
        """Company ATS schedule generates period-unique keys."""
        config = ScheduleConfig(
            schedule_key="company-ats-daily",
            mode=CollectionMode.COMPANY_ATS,
            calendar_expression="daily",
            timezone="UTC",
            source_ids=None,
            overlap_policy="skip",
        )
        
        scheduler.register_schedule(config)
        
        _, period = scheduler.should_execute("company-ats-daily")
        key = scheduler.generate_schedule_key_for_run("company-ats-daily", period)
        
        assert key == "company-ats-daily-2026-01-15"
