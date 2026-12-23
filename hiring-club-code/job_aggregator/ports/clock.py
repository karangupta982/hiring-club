"""Clock port for time-dependent operations.

Provides a testable abstraction for current time and timestamps.
"""

from datetime import datetime
from typing import Protocol


class Clock(Protocol):
    """Port for time operations.

    Allows test implementations to control time progression for
    deterministic testing of scheduling, retry backoff, and timestamps.
    """

    def now(self) -> datetime:
        """Get the current UTC datetime.

        Returns:
            Current datetime in UTC timezone
        """
        ...

    def utc_timestamp(self) -> str:
        """Get the current UTC timestamp in ISO 8601 format.

        Returns:
            ISO 8601 formatted timestamp string (YYYY-MM-DDTHH:MM:SSZ)
        """
        ...
