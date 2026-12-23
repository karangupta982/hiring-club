"""Domain constants and configuration values.

This module contains constants used throughout the domain layer.
"""

# Schema versions
FINDINGS_SCHEMA_VERSION = "1.0"
CHECKPOINT_SCHEMA_VERSION = "1.0"

# Fixed excluded sources
EXCLUDED_SOURCES = frozenset(["linkedin", "naukri"])

# Error categories
class ErrorCategory:
    """Standard error categories for classification."""
    
    POLICY_REJECTED = "policy_rejected"
    EXCLUDED_SOURCE = "excluded_source"
    AUTOMATION_BLOCKED = "automation_blocked"
    RATE_LIMITED = "rate_limited"
    TRANSIENT_NETWORK = "transient_network"
    AUTHENTICATION_FAILED = "authentication_failed"
    SCHEMA_CHANGED = "schema_changed"
    EMPTY_UNVERIFIED = "empty_unverified"
    INVALID_COMPANY_ENTRY = "invalid_company_entry"
    UNSAFE_REDIRECT = "unsafe_redirect"
    PERSISTENCE_FAILED = "persistence_failed"
    ADAPTER_ERROR = "adapter_error"
    CONFIGURATION_ERROR = "configuration_error"
    LIMIT_EXCEEDED = "limit_exceeded"
    RETRIES_EXHAUSTED = "retries_exhausted"
    UNKNOWN_ERROR = "unknown_error"
    NAVIGATION_FAILED = "navigation_failed"
    EXTRACTION_FAILED = "extraction_failed"


# Reason codes
class ReasonCode:
    """Machine-readable reason codes for status decisions."""
    
    # Policy rejections
    POLICY_NOT_PERMITTED = "policy_not_permitted"
    POLICY_DISABLED = "policy_disabled"
    SOURCE_DISABLED = "source_disabled"
    EXCLUDED_SOURCE = "excluded_source"
    SOURCE_EXCLUDED = "source_excluded"
    MISSING_EVIDENCE = "missing_evidence"
    EVIDENCE_INVALID = "evidence_invalid"
    EXPIRED_VERIFICATION = "expired_verification"
    AUTOMATION_DENIED = "automation_denied"
    REDISTRIBUTION_DENIED = "redistribution_denied"
    PERMITTED = "permitted"
    
    # Blocking conditions
    LOGIN_REQUIRED = "login_required"
    CAPTCHA_DETECTED = "captcha_detected"
    BOT_CHALLENGE = "bot_challenge"
    AUTOMATION_PROHIBITED = "automation_prohibited"
    
    # Operational failures
    RATE_LIMITED = "rate_limited"
    RATE_LIMIT_EXCEEDED = "rate_limit_exceeded"
    NETWORK_TIMEOUT = "network_timeout"
    CONNECTION_FAILED = "connection_failed"
    INVALID_RESPONSE = "invalid_response"
    SCHEMA_INCOMPATIBLE = "schema_incompatible"
    SERVER_ERROR = "server_error"
    CLIENT_ERROR = "client_error"
    UNKNOWN_ERROR = "unknown_error"
    AUTHENTICATION_FAILED = "authentication_failed"
    NAVIGATION_FAILED = "navigation_failed"
    EXTRACTION_FAILED = "extraction_failed"
    
    # Success and results
    SUCCESS = "success"
    EMPTY_RESULT = "empty_result"
    
    # Company resolution
    COMPANY_UNMAPPED = "company_unmapped"
    COMPANY_UNVERIFIED = "company_unverified"
    REDIRECT_UNSAFE = "redirect_unsafe"
    
    # Adapter issues
    ADAPTER_EXCEPTION = "adapter_exception"
    CHECKPOINT_INCOMPATIBLE = "checkpoint_incompatible"
    
    # Empty results
    EMPTY_RESULT_UNVALIDATED = "empty_result_unvalidated"
    
    # Success
    COLLECTION_SUCCEEDED = "collection_succeeded"


# HTTP status code classifications
RETRYABLE_HTTP_STATUSES = frozenset([408, 429, 500, 502, 503, 504])
NON_RETRYABLE_CLIENT_ERRORS = frozenset([400, 401, 403, 404, 410])

# Default limits
DEFAULT_CONCURRENCY = 1
DEFAULT_RETRY_COUNT = 3
DEFAULT_BACKOFF_INITIAL_SECONDS = 2.0
DEFAULT_BACKOFF_MAX_SECONDS = 30.0
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_MAX_RETRIES = 3

# Field names for normalized job records
NORMALIZED_FIELDS = frozenset([
    "source_record_id",
    "title",
    "organization",
    "location",
    "canonical_url",
    "description",
    "publication_timestamp",
    "collection_timestamp",
    "employment_type",
    "compensation",
    "experience",
    "provenance",
    "source_data",
])

# Checkpoint types
class CheckpointType:
    """Standard checkpoint types."""
    
    PAGE = "page"
    OFFSET = "offset"
    CURSOR = "cursor"
    VERSION = "version"
    TIMESTAMP = "timestamp"
    TOKEN = "token"
