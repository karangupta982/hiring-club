"""Simple calendar scheduler implementation.

Provides basic daily and monthly scheduling without complex cron parsing.
Generates schedule keys like "daily-2024-01-15" or "monthly-2024-01" for
idempotency checks in the state store.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from threading import RLock
from typing import Callable

from job_aggregator.domain import CollectionMode
from job_aggregator.ports import Clock, ScheduleConfig


class CalendarInterval(Enum):
    """Calendar-based scheduling intervals."""
    
    DAILY = "daily"
    MONTHLY = "monthly"


@dataclass(frozen=True)
class ScheduledExecution:
    """Record of a scheduled execution attempt."""
    
    schedule_key: str
    period: str
    executed_at: datetime
    success: bool


class SimpleScheduler:
    """Simple calendar-based scheduler for collection runs.
    
    This scheduler supports:
    - Daily scheduling (once per calendar day)
    - Monthly scheduling (once per calendar month)
    - Schedule key generation for idempotency
    - Basic overlap policies (skip duplicates)
    
    The scheduler does NOT:
    - Parse complex cron expressions
    - Handle time zones beyond UTC
    - Provide advanced scheduling features
    - Cache policy decisions (application reevaluates on each run)
    
    Schedule keys are generated as:
    - Daily: "{schedule_key}-daily-{YYYY-MM-DD}"
    - Monthly: "{schedule_key}-monthly-{YYYY-MM}"
    
    These keys are used by the StateStore to prevent duplicate submissions
    for the same schedule in the same period.
    """
    
    def __init__(self, clock: Clock):
        """Initialize the scheduler.
        
        Args:
            clock: Clock for time operations
        """
        self._clock = clock
        self._schedules: dict[str, ScheduleConfig] = {}
        self._executions: dict[str, list[ScheduledExecution]] = {}
        self._lock = RLock()  # Use RLock for reentrant locking
    
    def register_schedule(self, config: ScheduleConfig) -> None:
        """Register a scheduled collection run.
        
        Creates or updates a schedule that will trigger collection commands
        at configured intervals. The calendar_expression should be one of:
        - "daily" for daily execution
        - "monthly" for monthly execution
        
        Args:
            config: The schedule configuration
            
        Raises:
            ValueError: If schedule config is invalid
        """
        with self._lock:
            # Validate calendar expression
            expr = config.calendar_expression.lower()
            if expr not in {"daily", "monthly"}:
                raise ValueError(
                    f"Invalid calendar_expression: {config.calendar_expression}. "
                    "Must be 'daily' or 'monthly'"
                )
            
            # Validate mode compatibility
            if config.mode == CollectionMode.ON_DEMAND:
                raise ValueError(
                    "On-demand mode cannot be scheduled. "
                    "It must be triggered explicitly."
                )
            
            # Validate timezone (we only support UTC for MVP)
            if config.timezone.upper() != "UTC":
                raise ValueError(
                    f"Unsupported timezone: {config.timezone}. "
                    "Only UTC is supported in this implementation."
                )
            
            # Store the schedule
            self._schedules[config.schedule_key] = config
    
    def unregister_schedule(self, schedule_key: str) -> None:
        """Remove a registered schedule.
        
        Args:
            schedule_key: The schedule identifier to remove
        """
        with self._lock:
            self._schedules.pop(schedule_key, None)
            self._executions.pop(schedule_key, None)
    
    def get_schedule(self, schedule_key: str) -> ScheduleConfig | None:
        """Get configuration for a registered schedule.
        
        Args:
            schedule_key: The schedule identifier
            
        Returns:
            ScheduleConfig if found, None otherwise
        """
        with self._lock:
            return self._schedules.get(schedule_key)
    
    def list_schedules(self) -> list[ScheduleConfig]:
        """List all registered schedules.
        
        Returns:
            List of registered schedule configurations
        """
        with self._lock:
            return list(self._schedules.values())
    
    def should_execute(self, schedule_key: str) -> tuple[bool, str]:
        """Check if a schedule should execute now.
        
        Returns True and the period identifier if:
        1. The schedule exists
        2. The current time matches the schedule interval
        3. No execution has occurred for this period yet
        
        Args:
            schedule_key: The schedule identifier
            
        Returns:
            Tuple of (should_execute, period_identifier)
            Period identifier is in format "YYYY-MM-DD" for daily,
            "YYYY-MM" for monthly
        """
        with self._lock:
            config = self._schedules.get(schedule_key)
            if not config:
                return False, ""
            
            now = self._clock.now()
            period = self._generate_period(config.calendar_expression, now)
            
            # Check if already executed in this period
            executions = self._executions.get(schedule_key, [])
            for execution in executions:
                if execution.period == period and execution.success:
                    # Already executed successfully in this period
                    return False, period
            
            return True, period
    
    def record_execution(
        self,
        schedule_key: str,
        period: str,
        success: bool
    ) -> None:
        """Record that a scheduled execution was attempted.
        
        Args:
            schedule_key: The schedule identifier
            period: The period identifier (from should_execute)
            success: Whether the execution succeeded
        """
        with self._lock:
            if schedule_key not in self._executions:
                self._executions[schedule_key] = []
            
            execution = ScheduledExecution(
                schedule_key=schedule_key,
                period=period,
                executed_at=self._clock.now(),
                success=success
            )
            
            self._executions[schedule_key].append(execution)
    
    def generate_schedule_key_for_run(
        self,
        schedule_key: str,
        period: str
    ) -> str:
        """Generate the schedule key for a collection run.
        
        This key is stored in the CollectionRun and used by the StateStore
        to prevent duplicate runs for the same schedule and period.
        
        Args:
            schedule_key: The base schedule identifier
            period: The period identifier (YYYY-MM-DD or YYYY-MM)
            
        Returns:
            Combined schedule key like "{schedule_key}-{period}"
        """
        return f"{schedule_key}-{period}"
    
    def get_next_schedules(self) -> list[tuple[ScheduleConfig, str]]:
        """Get all schedules that should execute now.
        
        Returns:
            List of (config, period) tuples for schedules ready to execute
        """
        with self._lock:
            ready = []
            for schedule_key in list(self._schedules.keys()):
                should_exec, period = self.should_execute(schedule_key)
                if should_exec:
                    config = self._schedules[schedule_key]
                    ready.append((config, period))
            
            return ready
    
    def execute_schedules(
        self,
        execution_callback: Callable[[ScheduleConfig, str], bool]
    ) -> None:
        """Execute all ready schedules by calling the provided callback.
        
        The callback receives the schedule config and period, and should
        return True if the execution succeeded, False otherwise.
        
        This method is intended to be called periodically (e.g., every minute)
        by a scheduler loop.
        
        Args:
            execution_callback: Function to call for each ready schedule.
                Should return True if execution succeeded.
        """
        ready_schedules = self.get_next_schedules()
        
        for config, period in ready_schedules:
            try:
                success = execution_callback(config, period)
                self.record_execution(config.schedule_key, period, success)
            except Exception:
                # Record failure but don't propagate exception
                self.record_execution(config.schedule_key, period, False)
    
    def _generate_period(self, calendar_expression: str, dt: datetime) -> str:
        """Generate period identifier for a given datetime.
        
        Args:
            calendar_expression: "daily" or "monthly"
            dt: The datetime
            
        Returns:
            Period identifier
        """
        expr = calendar_expression.lower()
        
        if expr == "daily":
            return dt.strftime("%Y-%m-%d")
        elif expr == "monthly":
            return dt.strftime("%Y-%m")
        else:
            raise ValueError(f"Unknown calendar expression: {calendar_expression}")
    
    def clear(self) -> None:
        """Clear all schedules and execution history. Useful for testing."""
        with self._lock:
            self._schedules.clear()
            self._executions.clear()
