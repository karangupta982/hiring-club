"""Error handling and sanitization utilities.

This module provides utilities for:
1. Classifying adapter-level exceptions into retry categories
2. Sanitizing error messages before persistence
3. Helpers for adapters to report errors consistently
"""

import re
from dataclasses import dataclass
from typing import Any

from job_aggregator.domain.constants import ErrorCategory, ReasonCode
from job_aggregator.domain.exceptions import (
    AutomationBlockedError,
    CollectionError,
    PolicyViolation,
    SchemaVersionError,
    UnsafeRedirectError,
    InvalidCompanyEntryError,
    CheckpointIncompatibleError,
    ExcludedSourceError,
)


# Sensitive patterns to redact from error messages
# Order matters! More specific patterns first
SENSITIVE_PATTERNS = [
    # JWT tokens in full context (most specific)
    (r'(Authorization|authorization):\s*(Bearer|bearer)\s+eyJ[a-zA-Z0-9_\-]+\.eyJ[a-zA-Z0-9_\-]+\.[a-zA-Z0-9_\-]+',
     r'\1: Bearer REDACTED'),
    
    # JWT tokens standalone
    (r'eyJ[a-zA-Z0-9_\-]+\.eyJ[a-zA-Z0-9_\-]+\.[a-zA-Z0-9_\-]+',
     r'JWT_REDACTED'),
    
    # Authorization header with Bearer token (before generic auth header)
    (r'(Authorization|authorization):\s*(Bearer|bearer)\s+([a-zA-Z0-9_\-\.]+)', 
     r'\1: Bearer REDACTED'),
    
    # Authorization header with Basic auth (before generic auth header)
    (r'(Authorization|authorization):\s*(Basic|basic)\s+([a-zA-Z0-9+/=]+)', 
     r'\1: Basic REDACTED'),
    
    # Generic bearer tokens (not in Authorization header)
    (r'(?i)bearer\s+([a-zA-Z0-9_\-\.]+)', 
     r'Bearer REDACTED'),
    
    # Generic basic auth (not in Authorization header)
    (r'(?i)basic\s+([a-zA-Z0-9+/=]+)', 
     r'Basic REDACTED'),
    
    # Other authorization headers
    (r'(?i)(x-api-key|x-auth-token):\s*([^\s,]+)', 
     r'\1: REDACTED'),
    
    # API keys and tokens
    (r'(?i)(api[_-]?key|apikey|access[_-]?token|auth[_-]?token|bearer[_-]?token)["\']?\s*[:=]\s*["\']?([a-zA-Z0-9_\-\.]+)', 
     r'\1=REDACTED'),
    
    # AWS credentials
    (r'(?i)(aws[_-]?access[_-]?key[_-]?id|aws[_-]?secret[_-]?access[_-]?key)["\']?\s*[:=]\s*["\']?([a-zA-Z0-9/+=]+)',
     r'\1=REDACTED'),
    
    # Passwords in URLs
    (r'(https?://[^:]+):([^@]+)@', 
     r'\1:REDACTED@'),
    
    # Generic secrets and passwords
    (r'(?i)(password|passwd|secret|credential)["\']?\s*[:=]\s*["\']?([^\s,"\']+)',
     r'\1=REDACTED'),
    
    # Session IDs and cookies
    (r'(?i)(session[_-]?id|sessionid|jsessionid|phpsessid)["\']?\s*[:=]\s*["\']?([a-zA-Z0-9_\-]+)',
     r'\1=REDACTED'),
    
    # JWT tokens (simplified pattern)
    (r'eyJ[a-zA-Z0-9_\-]+\.eyJ[a-zA-Z0-9_\-]+\.[a-zA-Z0-9_\-]+',
     r'JWT_REDACTED'),
]

# Sensitive header names to redact
SENSITIVE_HEADERS = frozenset([
    'authorization',
    'x-api-key',
    'x-auth-token',
    'x-access-token',
    'cookie',
    'set-cookie',
    'www-authenticate',
    'proxy-authorization',
    'x-csrf-token',
    'x-xsrf-token',
])


@dataclass(frozen=True)
class ErrorClassification:
    """Classification of an adapter exception for retry and persistence logic."""
    
    category: str  # ErrorCategory constant
    reason_code: str  # ReasonCode constant
    is_retryable: bool
    is_terminal: bool
    is_blocked: bool
    message: str
    sanitized_message: str


def sanitize_text(text: str, max_length: int = 500) -> str:
    """Remove sensitive information from text and bound its length.
    
    Args:
        text: Text to sanitize
        max_length: Maximum length of output (default 500)
        
    Returns:
        Sanitized and bounded text
    """
    if not text:
        return ""
    
    sanitized = text
    
    # Apply all sensitive patterns
    for pattern, replacement in SENSITIVE_PATTERNS:
        sanitized = re.sub(pattern, replacement, sanitized)
    
    # Truncate if too long
    if len(sanitized) > max_length:
        sanitized = sanitized[:max_length] + "... [truncated]"
    
    return sanitized


def sanitize_headers(headers: dict[str, Any]) -> dict[str, str]:
    """Redact sensitive headers.
    
    Args:
        headers: HTTP headers dictionary
        
    Returns:
        New dictionary with sensitive headers redacted
    """
    sanitized = {}
    
    for key, value in headers.items():
        key_lower = key.lower()
        if key_lower in SENSITIVE_HEADERS:
            sanitized[key] = "REDACTED"
        else:
            # Still sanitize the value in case it contains sensitive data
            sanitized[key] = sanitize_text(str(value), max_length=200)
    
    return sanitized


def sanitize_url(url: str) -> str:
    """Remove credentials from URLs.
    
    Args:
        url: URL that may contain credentials
        
    Returns:
        URL with credentials redacted
    """
    # Remove username:password from URL
    return re.sub(r'(https?://)[^:]+:[^@]+@', r'\1REDACTED:REDACTED@', url)


def sanitize_dict(data: dict[str, Any], max_depth: int = 3) -> dict[str, Any]:
    """Recursively sanitize a dictionary.
    
    Args:
        data: Dictionary to sanitize
        max_depth: Maximum recursion depth
        
    Returns:
        Sanitized dictionary
    """
    if max_depth <= 0:
        return {"...": "max_depth_reached"}
    
    sanitized = {}
    
    for key, value in data.items():
        key_lower = key.lower()
        
        # Redact known sensitive keys
        if any(sensitive in key_lower for sensitive in [
            'password', 'secret', 'token', 'key', 'auth', 'credential',
            'session', 'cookie', 'csrf', 'xsrf'
        ]):
            sanitized[key] = "REDACTED"
        elif value is None:
            sanitized[key] = None
        elif isinstance(value, dict):
            sanitized[key] = sanitize_dict(value, max_depth - 1)
        elif isinstance(value, str):
            sanitized[key] = sanitize_text(value, max_length=200)
        elif isinstance(value, (list, tuple)):
            # Sanitize list/tuple items
            sanitized_list = [
                sanitize_text(str(item), max_length=200) if isinstance(item, str) else item
                for item in value[:10]  # Limit to first 10 items
            ]
            if len(value) > 10:
                sanitized_list.append("... [truncated]")
            sanitized[key] = sanitized_list
        else:
            sanitized[key] = value
    
    return sanitized


def classify_exception(exception: Exception) -> ErrorClassification:
    """Classify an adapter exception into a retry category.
    
    Args:
        exception: The exception to classify
        
    Returns:
        ErrorClassification with retry behavior and sanitized message
    """
    message = str(exception)
    sanitized = sanitize_text(message)
    
    # Policy violations - not retryable, terminal
    if isinstance(exception, PolicyViolation):
        return ErrorClassification(
            category=ErrorCategory.POLICY_REJECTED,
            reason_code=getattr(exception, 'reason_code', None) or ReasonCode.POLICY_NOT_PERMITTED,
            is_retryable=False,
            is_terminal=True,
            is_blocked=False,
            message=message,
            sanitized_message=sanitized,
        )
    
    # Excluded sources - not retryable, terminal
    if isinstance(exception, ExcludedSourceError):
        return ErrorClassification(
            category=ErrorCategory.EXCLUDED_SOURCE,
            reason_code=ReasonCode.EXCLUDED_SOURCE,
            is_retryable=False,
            is_terminal=True,
            is_blocked=False,
            message=message,
            sanitized_message=sanitized,
        )
    
    # Automation blocked - not retryable, terminal, blocked
    if isinstance(exception, AutomationBlockedError):
        return ErrorClassification(
            category=ErrorCategory.AUTOMATION_BLOCKED,
            reason_code=getattr(exception, 'reason_code', None) or ReasonCode.AUTOMATION_PROHIBITED,
            is_retryable=False,
            is_terminal=True,
            is_blocked=True,
            message=message,
            sanitized_message=sanitized,
        )
    
    # Schema incompatibility - not retryable, terminal
    if isinstance(exception, (SchemaVersionError, CheckpointIncompatibleError)):
        return ErrorClassification(
            category=ErrorCategory.SCHEMA_CHANGED,
            reason_code=ReasonCode.SCHEMA_INCOMPATIBLE,
            is_retryable=False,
            is_terminal=True,
            is_blocked=False,
            message=message,
            sanitized_message=sanitized,
        )
    
    # Company resolution issues - not retryable, terminal
    if isinstance(exception, (InvalidCompanyEntryError, UnsafeRedirectError)):
        category = (ErrorCategory.INVALID_COMPANY_ENTRY 
                   if isinstance(exception, InvalidCompanyEntryError)
                   else ErrorCategory.UNSAFE_REDIRECT)
        reason_code = (ReasonCode.COMPANY_UNMAPPED
                      if isinstance(exception, InvalidCompanyEntryError)
                      else ReasonCode.REDIRECT_UNSAFE)
        return ErrorClassification(
            category=category,
            reason_code=reason_code,
            is_retryable=False,
            is_terminal=True,
            is_blocked=False,
            message=message,
            sanitized_message=sanitized,
        )
    
    # Collection errors - check if retryable based on category
    if isinstance(exception, CollectionError):
        error_category = getattr(exception, 'context', {}).get('category', ErrorCategory.UNKNOWN_ERROR)
        
        # Transient errors are retryable (but should already be handled by transport)
        is_retryable = error_category in (
            ErrorCategory.TRANSIENT_NETWORK,
            ErrorCategory.RATE_LIMITED,
        )
        
        # Authentication and schema errors are blocked/terminal
        is_blocked = error_category in (
            ErrorCategory.AUTHENTICATION_FAILED,
            ErrorCategory.AUTOMATION_BLOCKED,
        )
        
        reason_code = getattr(exception, 'reason_code', None) or ReasonCode.UNKNOWN_ERROR
        
        return ErrorClassification(
            category=error_category,
            reason_code=reason_code,
            is_retryable=is_retryable,
            is_terminal=not is_retryable,
            is_blocked=is_blocked,
            message=message,
            sanitized_message=sanitized,
        )
    
    # Unknown exceptions - not retryable, terminal
    return ErrorClassification(
        category=ErrorCategory.UNKNOWN_ERROR,
        reason_code=ReasonCode.UNKNOWN_ERROR,
        is_retryable=False,
        is_terminal=True,
        is_blocked=False,
        message=message,
        sanitized_message=sanitized,
    )


@dataclass(frozen=True)
class SanitizedError:
    """A sanitized error suitable for persistence.
    
    This structure is what gets stored in FindingsDocument.errors[].
    """
    
    category: str
    reason_code: str
    message: str  # Sanitized message
    timestamp: str  # ISO format
    context: dict[str, Any] | None = None  # Sanitized context


def create_sanitized_error(
    exception: Exception,
    timestamp: str,
    context: dict[str, Any] | None = None,
) -> SanitizedError:
    """Create a sanitized error from an exception for persistence.
    
    Args:
        exception: The exception that occurred
        timestamp: ISO timestamp when the error occurred
        context: Optional context dictionary (will be sanitized)
        
    Returns:
        SanitizedError ready for persistence
    """
    classification = classify_exception(exception)
    
    sanitized_context = None
    if context:
        sanitized_context = sanitize_dict(context, max_depth=2)
    
    return SanitizedError(
        category=classification.category,
        reason_code=classification.reason_code,
        message=classification.sanitized_message,
        timestamp=timestamp,
        context=sanitized_context,
    )


def is_retryable_error(exception: Exception) -> bool:
    """Quick check if an exception should be retried.
    
    Args:
        exception: The exception to check
        
    Returns:
        True if the error should be retried
    """
    classification = classify_exception(exception)
    return classification.is_retryable


def is_terminal_error(exception: Exception) -> bool:
    """Quick check if an exception is terminal (no retry).
    
    Args:
        exception: The exception to check
        
    Returns:
        True if the error is terminal
    """
    classification = classify_exception(exception)
    return classification.is_terminal


def is_blocked_error(exception: Exception) -> bool:
    """Quick check if an exception indicates automation blocking.
    
    Args:
        exception: The exception to check
        
    Returns:
        True if automation is blocked
    """
    classification = classify_exception(exception)
    return classification.is_blocked
