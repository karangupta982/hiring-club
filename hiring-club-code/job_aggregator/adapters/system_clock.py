"""System clock implementation for production use.

Provides real time operations using the system clock.
"""

from datetime import datetime, timezone


class SystemClock:
    """Real system clock implementation.
    
    Uses the actual system time for all operations. All times are in UTC.
    """
    
    def now(self) -> datetime:
        """Get the current UTC datetime.
        
        Returns:
            Current datetime in UTC timezone
        """
        return datetime.now(timezone.utc)
    
    def utc_timestamp(self) -> str:
        """Get the current UTC timestamp in ISO 8601 format.
        
        Returns:
            ISO 8601 formatted timestamp string (YYYY-MM-DDTHH:MM:SSZ)
        """
        return self.now().strftime("%Y-%m-%dT%H:%M:%SZ")
