"""Scheduler port for calendar-based collection triggers.

Defines the contract for scheduling daily, monthly, and company ATS
collection runs at configured intervals.
"""

from dataclasses import dataclass
from typing import Protocol

from job_aggregator.domain import CollectionMode


@dataclass(frozen=True)
class ScheduleConfig:
    """Configuration for a scheduled collection run."""

    schedule_key: str
    mode: CollectionMode
    calendar_expression: str  # cron-like or calendar expression
    timezone: str
    source_ids: tuple[str, ...] | None = None  # None = all enabled for mode
    overlap_policy: str = "skip"  # skip, queue, or cancel_previous


class Scheduler(Protocol):
    """Port for calendar-based collection scheduling.

    Implementations translate calendar expressions into collection commands
    and enforce overlap policies to prevent duplicate runs for the same period.
    """

    def register_schedule(self, config: ScheduleConfig) -> None:
        """Register a scheduled collection run.

        Creates or updates a schedule that will trigger collection commands
        at configured intervals. A uniqueness constraint on
        (schedule_key, scheduled_period) prevents duplicate submissions.

        Args:
            config: The schedule configuration

        Raises:
            InvalidConfigurationError: If schedule config is invalid
        """
        ...

    def unregister_schedule(self, schedule_key: str) -> None:
        """Remove a registered schedule.

        Args:
            schedule_key: The schedule identifier to remove
        """
        ...

    def get_schedule(self, schedule_key: str) -> ScheduleConfig | None:
        """Get configuration for a registered schedule.

        Args:
            schedule_key: The schedule identifier

        Returns:
            ScheduleConfig if found, None otherwise
        """
        ...

    def list_schedules(self) -> list[ScheduleConfig]:
        """List all registered schedules.

        Returns:
            List of registered schedule configurations
        """
        ...
