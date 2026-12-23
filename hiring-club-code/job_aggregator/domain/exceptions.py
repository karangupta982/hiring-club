"""Domain exceptions for the Global Job Aggregation Platform.

All exceptions are derived from a base domain exception for easy catching
and handling at application boundaries.
"""


class DomainError(Exception):
    """Base exception for all domain errors."""
    
    def __init__(self, message: str, reason_code: str | None = None, **context):
        super().__init__(message)
        self.message = message
        self.reason_code = reason_code
        self.context = context


class PolicyViolation(DomainError):
    """Raised when a source access violates policy."""
    pass


class ExcludedSourceError(DomainError):
    """Raised when attempting to collect from an excluded source."""
    pass


class AutomationBlockedError(DomainError):
    """Raised when a source blocks automation (login, CAPTCHA, etc.)."""
    pass


class InvalidConfigurationError(DomainError):
    """Raised when configuration is invalid or incomplete."""
    pass


class CheckpointIncompatibleError(DomainError):
    """Raised when attempting to resume with an incompatible checkpoint."""
    pass


class SchemaVersionError(DomainError):
    """Raised when schema versions are incompatible."""
    pass


class InvalidCompanyEntryError(DomainError):
    """Raised when a company entry is malformed."""
    pass


class UnsafeRedirectError(DomainError):
    """Raised when a redirect violates identity or domain boundaries."""
    pass


class AdapterError(DomainError):
    """Base exception for adapter-level errors."""
    pass


class CollectionError(DomainError):
    """Raised during collection when an unrecoverable error occurs."""
    pass
