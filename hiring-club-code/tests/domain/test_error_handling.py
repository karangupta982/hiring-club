"""Tests for error handling and sanitization utilities."""

import pytest
from datetime import datetime

from job_aggregator.domain import (
    ErrorCategory,
    ReasonCode,
    PolicyViolation,
    ExcludedSourceError,
    AutomationBlockedError,
    CollectionError,
    SchemaVersionError,
    CheckpointIncompatibleError,
    InvalidCompanyEntryError,
    UnsafeRedirectError,
)
from job_aggregator.domain.error_handling import (
    ErrorClassification,
    SanitizedError,
    sanitize_text,
    sanitize_headers,
    sanitize_url,
    sanitize_dict,
    classify_exception,
    create_sanitized_error,
    is_retryable_error,
    is_terminal_error,
    is_blocked_error,
)


class TestSanitizeText:
    """Test text sanitization."""
    
    def test_sanitize_api_key(self):
        text = 'API_KEY=abc123def456'
        result = sanitize_text(text)
        assert 'abc123def456' not in result
        assert 'API_KEY=REDACTED' in result
    
    def test_sanitize_bearer_token(self):
        text = 'Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.test.signature'
        result = sanitize_text(text)
        assert 'Bearer REDACTED' in result
        assert 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9' not in result
    
    def test_sanitize_basic_auth(self):
        text = 'Authorization: Basic dXNlcjpwYXNzd29yZA=='
        result = sanitize_text(text)
        assert 'Basic REDACTED' in result
        assert 'dXNlcjpwYXNzd29yZA==' not in result
    
    def test_sanitize_password(self):
        text = 'password=mysecret123'
        result = sanitize_text(text)
        assert 'mysecret123' not in result
        assert 'password=REDACTED' in result
    
    def test_sanitize_aws_credentials(self):
        text = 'aws_access_key_id=AKIAIOSFODNN7EXAMPLE'
        result = sanitize_text(text)
        assert 'AKIAIOSFODNN7EXAMPLE' not in result
        assert 'aws_access_key_id=REDACTED' in result
    
    def test_sanitize_jwt_token(self):
        text = 'Token: eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U'
        result = sanitize_text(text)
        assert 'JWT_REDACTED' in result
        assert 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9' not in result
    
    def test_sanitize_session_id(self):
        text = 'session_id=a1b2c3d4e5f6'
        result = sanitize_text(text)
        assert 'a1b2c3d4e5f6' not in result
        assert 'session_id=REDACTED' in result
    
    def test_truncate_long_text(self):
        text = 'x' * 1000
        result = sanitize_text(text, max_length=100)
        assert len(result) <= 116  # 100 + "... [truncated]" (15 chars)
        assert '[truncated]' in result
    
    def test_empty_text(self):
        result = sanitize_text("")
        assert result == ""
    
    def test_safe_text_unchanged(self):
        text = "Normal error message without sensitive data"
        result = sanitize_text(text)
        assert result == text


class TestSanitizeHeaders:
    """Test header sanitization."""
    
    def test_sanitize_authorization_header(self):
        headers = {
            'Authorization': 'Bearer secret_token',
            'Content-Type': 'application/json'
        }
        result = sanitize_headers(headers)
        assert result['Authorization'] == 'REDACTED'
        assert result['Content-Type'] == 'application/json'
    
    def test_sanitize_api_key_header(self):
        headers = {
            'X-API-Key': 'secret_api_key',
            'User-Agent': 'JobAggregator/1.0'
        }
        result = sanitize_headers(headers)
        assert result['X-API-Key'] == 'REDACTED'
        assert result['User-Agent'] == 'JobAggregator/1.0'
    
    def test_sanitize_cookie_header(self):
        headers = {
            'Cookie': 'session_id=abc123; token=xyz789',
            'Accept': 'text/html'
        }
        result = sanitize_headers(headers)
        assert result['Cookie'] == 'REDACTED'
        assert result['Accept'] == 'text/html'
    
    def test_case_insensitive_matching(self):
        headers = {
            'AUTHORIZATION': 'Bearer token',
            'x-auth-token': 'token123'
        }
        result = sanitize_headers(headers)
        assert result['AUTHORIZATION'] == 'REDACTED'
        assert result['x-auth-token'] == 'REDACTED'
    
    def test_empty_headers(self):
        result = sanitize_headers({})
        assert result == {}


class TestSanitizeUrl:
    """Test URL sanitization."""
    
    def test_sanitize_url_with_credentials(self):
        url = 'https://user:password@example.com/api'
        result = sanitize_url(url)
        assert 'password' not in result
        assert 'REDACTED:REDACTED' in result
        assert 'example.com/api' in result
    
    def test_sanitize_url_without_credentials(self):
        url = 'https://example.com/api'
        result = sanitize_url(url)
        assert result == url
    
    def test_sanitize_http_url_with_credentials(self):
        url = 'http://admin:secret@localhost:8080/endpoint'
        result = sanitize_url(url)
        assert 'secret' not in result
        assert 'REDACTED:REDACTED' in result


class TestSanitizeDict:
    """Test dictionary sanitization."""
    
    def test_sanitize_password_key(self):
        data = {
            'username': 'testuser',
            'password': 'secret123',
            'email': 'test@example.com'
        }
        result = sanitize_dict(data)
        assert result['username'] == 'testuser'
        assert result['password'] == 'REDACTED'
        assert result['email'] == 'test@example.com'
    
    def test_sanitize_token_key(self):
        data = {
            'api_token': 'token123',
            'refresh_token': 'refresh456',
            'data': 'value'
        }
        result = sanitize_dict(data)
        assert result['api_token'] == 'REDACTED'
        assert result['refresh_token'] == 'REDACTED'
        assert result['data'] == 'value'
    
    def test_sanitize_nested_dict(self):
        data = {
            'outer': {
                'inner': {
                    'secret': 'value123'
                }
            }
        }
        result = sanitize_dict(data)
        assert result['outer']['inner']['secret'] == 'REDACTED'
    
    def test_max_depth_limit(self):
        data = {
            'level1': {
                'level2': {
                    'level3': {
                        'level4': 'deep_value'
                    }
                }
            }
        }
        result = sanitize_dict(data, max_depth=2)
        assert 'max_depth_reached' in str(result)
    
    def test_sanitize_list_values(self):
        data = {
            'items': ['item1', 'item2', 'Bearer token123']
        }
        result = sanitize_dict(data)
        assert 'token123' not in result['items'][2]
        assert 'Bearer REDACTED' in result['items'][2]
    
    def test_truncate_long_lists(self):
        data = {
            'items': list(range(20))
        }
        result = sanitize_dict(data)
        assert len(result['items']) == 11  # 10 items + "... [truncated]" string
        assert result['items'][-1] == '... [truncated]'


class TestClassifyException:
    """Test exception classification."""
    
    def test_classify_policy_violation(self):
        exc = PolicyViolation("Host not allowed", ErrorCategory.POLICY_REJECTED)
        classification = classify_exception(exc)
        
        assert classification.category == ErrorCategory.POLICY_REJECTED
        assert classification.is_retryable is False
        assert classification.is_terminal is True
        assert classification.is_blocked is False
    
    def test_classify_excluded_source(self):
        exc = ExcludedSourceError("LinkedIn is excluded")
        classification = classify_exception(exc)
        
        assert classification.category == ErrorCategory.EXCLUDED_SOURCE
        assert classification.reason_code == ReasonCode.EXCLUDED_SOURCE
        assert classification.is_retryable is False
        assert classification.is_terminal is True
    
    def test_classify_automation_blocked(self):
        exc = AutomationBlockedError("CAPTCHA detected", ErrorCategory.AUTOMATION_BLOCKED)
        classification = classify_exception(exc)
        
        assert classification.category == ErrorCategory.AUTOMATION_BLOCKED
        assert classification.is_retryable is False
        assert classification.is_terminal is True
        assert classification.is_blocked is True
    
    def test_classify_schema_error(self):
        exc = SchemaVersionError("Schema incompatible")
        classification = classify_exception(exc)
        
        assert classification.category == ErrorCategory.SCHEMA_CHANGED
        assert classification.reason_code == ReasonCode.SCHEMA_INCOMPATIBLE
        assert classification.is_retryable is False
        assert classification.is_terminal is True
    
    def test_classify_checkpoint_incompatible(self):
        exc = CheckpointIncompatibleError("Cannot resume")
        classification = classify_exception(exc)
        
        assert classification.category == ErrorCategory.SCHEMA_CHANGED
        assert classification.is_retryable is False
        assert classification.is_terminal is True
    
    def test_classify_invalid_company_entry(self):
        exc = InvalidCompanyEntryError("Malformed entry")
        classification = classify_exception(exc)
        
        assert classification.category == ErrorCategory.INVALID_COMPANY_ENTRY
        assert classification.reason_code == ReasonCode.COMPANY_UNMAPPED
        assert classification.is_retryable is False
    
    def test_classify_unsafe_redirect(self):
        exc = UnsafeRedirectError("Redirect boundary violation")
        classification = classify_exception(exc)
        
        assert classification.category == ErrorCategory.UNSAFE_REDIRECT
        assert classification.reason_code == ReasonCode.REDIRECT_UNSAFE
        assert classification.is_retryable is False
    
    def test_classify_collection_error_transient(self):
        exc = CollectionError("Network timeout", ErrorCategory.TRANSIENT_NETWORK)
        exc.context = {'category': ErrorCategory.TRANSIENT_NETWORK}
        classification = classify_exception(exc)
        
        assert classification.category == ErrorCategory.TRANSIENT_NETWORK
        assert classification.is_retryable is True
        assert classification.is_terminal is False
    
    def test_classify_collection_error_auth(self):
        exc = CollectionError("Auth failed", ErrorCategory.AUTHENTICATION_FAILED)
        exc.context = {'category': ErrorCategory.AUTHENTICATION_FAILED}
        exc.reason_code = ReasonCode.AUTHENTICATION_FAILED
        classification = classify_exception(exc)
        
        assert classification.category == ErrorCategory.AUTHENTICATION_FAILED
        assert classification.is_blocked is True
        assert classification.is_retryable is False
    
    def test_classify_unknown_exception(self):
        exc = ValueError("Some unexpected error")
        classification = classify_exception(exc)
        
        assert classification.category == ErrorCategory.UNKNOWN_ERROR
        assert classification.reason_code == ReasonCode.UNKNOWN_ERROR
        assert classification.is_retryable is False
        assert classification.is_terminal is True
    
    def test_message_sanitized(self):
        exc = PolicyViolation("API_KEY=secret123 not allowed")
        classification = classify_exception(exc)
        
        assert 'secret123' not in classification.sanitized_message
        assert 'REDACTED' in classification.sanitized_message


class TestCreateSanitizedError:
    """Test sanitized error creation."""
    
    def test_create_basic_sanitized_error(self):
        exc = CollectionError("Request failed")
        timestamp = datetime.utcnow().isoformat()
        
        error = create_sanitized_error(exc, timestamp)
        
        assert isinstance(error, SanitizedError)
        assert error.timestamp == timestamp
        assert error.message == "Request failed"
        assert error.context is None
    
    def test_create_error_with_context(self):
        exc = CollectionError("Auth failed")
        timestamp = datetime.utcnow().isoformat()
        context = {
            'url': 'https://example.com',
            'api_key': 'secret123',
            'status_code': 401
        }
        
        error = create_sanitized_error(exc, timestamp, context)
        
        assert error.context is not None
        assert error.context['url'] == 'https://example.com'
        assert error.context['api_key'] == 'REDACTED'
        assert error.context['status_code'] == 401
    
    def test_create_error_sanitizes_message(self):
        exc = AutomationBlockedError("CAPTCHA at https://user:pass@example.com")
        timestamp = datetime.utcnow().isoformat()
        
        error = create_sanitized_error(exc, timestamp)
        
        assert 'pass' not in error.message
        assert 'REDACTED' in error.message


class TestHelperFunctions:
    """Test helper functions for quick error checks."""
    
    def test_is_retryable_error_true(self):
        exc = CollectionError("Timeout", ErrorCategory.TRANSIENT_NETWORK)
        exc.context = {'category': ErrorCategory.TRANSIENT_NETWORK}
        assert is_retryable_error(exc) is True
    
    def test_is_retryable_error_false(self):
        exc = PolicyViolation("Not allowed")
        assert is_retryable_error(exc) is False
    
    def test_is_terminal_error_true(self):
        exc = ExcludedSourceError("LinkedIn excluded")
        assert is_terminal_error(exc) is True
    
    def test_is_terminal_error_false(self):
        exc = CollectionError("Rate limited", ErrorCategory.RATE_LIMITED)
        exc.context = {'category': ErrorCategory.RATE_LIMITED}
        assert is_terminal_error(exc) is False
    
    def test_is_blocked_error_true(self):
        exc = AutomationBlockedError("Login required")
        assert is_blocked_error(exc) is True
    
    def test_is_blocked_error_false(self):
        exc = CollectionError("Server error")
        assert is_blocked_error(exc) is False


class TestSensitivePatternCoverage:
    """Test coverage of various sensitive data patterns."""
    
    def test_various_token_formats(self):
        patterns = [
            'access_token=abc123',
            'accessToken: "xyz789"',
            "auth-token='token123'",
            'bearer_token = bearer123',
        ]
        
        for pattern in patterns:
            result = sanitize_text(pattern)
            # Should not contain the actual token
            assert 'abc123' not in result if 'abc123' in pattern else True
            assert 'xyz789' not in result if 'xyz789' in pattern else True
            assert 'token123' not in result if 'token123' in pattern else True
            assert 'bearer123' not in result if 'bearer123' in pattern else True
    
    def test_various_password_formats(self):
        patterns = [
            'password=pass123',
            'passwd: "secret"',
            "credential='cred123'",
        ]
        
        for pattern in patterns:
            result = sanitize_text(pattern)
            assert 'REDACTED' in result
    
    def test_url_credentials_in_different_contexts(self):
        texts = [
            'Error accessing https://user:password@api.example.com',
            'Failed to connect to http://admin:secret@localhost:8080',
            'Redirect to https://token:key@service.com/endpoint',
        ]
        
        for text in texts:
            result = sanitize_text(text)
            assert 'password' not in result if 'password' in text else True
            assert 'secret' not in result if 'secret' in text else True
            assert 'REDACTED' in result


class TestEdgeCases:
    """Test edge cases and boundary conditions."""
    
    def test_none_values(self):
        # 'key' doesn't contain sensitive words, so None should be preserved
        result = sanitize_dict({'data': None, 'count': None})
        assert result['data'] is None
        assert result['count'] is None
    
    def test_numeric_values(self):
        result = sanitize_dict({'count': 42, 'rate': 3.14})
        assert result['count'] == 42
        assert result['rate'] == 3.14
    
    def test_boolean_values(self):
        result = sanitize_dict({'enabled': True, 'failed': False})
        assert result['enabled'] is True
        assert result['failed'] is False
    
    def test_empty_string_values(self):
        result = sanitize_text("")
        assert result == ""
        
        result = sanitize_dict({'empty': ''})
        assert result['empty'] == ''
    
    def test_unicode_text(self):
        text = "Error: 认证失败 🔐"
        result = sanitize_text(text)
        assert result == text  # Should preserve unicode
    
    def test_malformed_headers(self):
        headers = {
            'Header-With-Null': None,
            'Header-With-Int': 123,
        }
        result = sanitize_headers(headers)
        # Should handle type conversion
        assert isinstance(result['Header-With-Int'], str)
