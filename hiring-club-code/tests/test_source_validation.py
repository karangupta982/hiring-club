"""Tests for source validation.

Tests Task 4.1-4.3: Source contracts and validation.
Requirements: 2.3, 2.4, 3.7, 3.8, 4.1-4.8, 6.3
"""

import pytest
import json

from job_aggregator.domain.company_coverage import ATSFamily
from job_aggregator.services.source_validation import (
    SourceValidator,
    ATSSourceContract,
)
from job_aggregator.services.ats_recognition import CompanyIdentity


class TestSourceValidation:
    """Test exact source validation."""
    
    def test_valid_greenhouse_response(self):
        """Valid Greenhouse response passes all checks."""
        validator = SourceValidator()
        
        response_body = json.dumps({
            "jobs": [
                {
                    "id": 123,
                    "title": "Software Engineer",
                    "absolute_url": "https://example.com/job/123"
                }
            ]
        })
        
        company = CompanyIdentity(
            raw_name="Example Corp",
            normalized_name="example corp",
        )
        
        result = validator.validate_source(
            contract_id="greenhouse-v1",
            response_status=200,
            response_headers={"content-type": "application/json"},
            response_body=response_body,
            company_identity=company,
        )
        
        assert result.outcome == "validated"
        assert result.contract_id == "greenhouse-v1"
        assert all(check.passed for check in result.checks)
    
    def test_invalid_status_code_rejected(self):
        """Non-200 status rejected."""
        validator = SourceValidator()
        
        company = CompanyIdentity(
            raw_name="Example Corp",
            normalized_name="example corp",
        )
        
        result = validator.validate_source(
            contract_id="greenhouse-v1",
            response_status=404,
            response_headers={"content-type": "application/json"},
            response_body="{}",
            company_identity=company,
        )
        
        assert result.outcome == "rejected"
        assert result.reason_code == "invalid_status"
        
        # Check that status check failed
        status_checks = [c for c in result.checks if c.check_name == "status_code"]
        assert len(status_checks) == 1
        assert not status_checks[0].passed
    
    def test_invalid_content_type_rejected(self):
        """Non-JSON content type rejected."""
        validator = SourceValidator()
        
        company = CompanyIdentity(
            raw_name="Example Corp",
            normalized_name="example corp",
        )
        
        result = validator.validate_source(
            contract_id="greenhouse-v1",
            response_status=200,
            response_headers={"content-type": "text/html"},
            response_body="<html>Not JSON</html>",
            company_identity=company,
        )
        
        assert result.outcome == "rejected"
        assert result.reason_code == "invalid_content_type"
    
    def test_malformed_json_rejected(self):
        """Malformed JSON rejected."""
        validator = SourceValidator()
        
        company = CompanyIdentity(
            raw_name="Example Corp",
            normalized_name="example corp",
        )
        
        result = validator.validate_source(
            contract_id="greenhouse-v1",
            response_status=200,
            response_headers={"content-type": "application/json"},
            response_body="{invalid json}",
            company_identity=company,
        )
        
        assert result.outcome == "rejected"
        assert result.reason_code == "not_parseable"
    
    def test_missing_jobs_path_rejected(self):
        """Missing jobs collection rejected."""
        validator = SourceValidator()
        
        response_body = json.dumps({
            "not_jobs": []
        })
        
        company = CompanyIdentity(
            raw_name="Example Corp",
            normalized_name="example corp",
        )
        
        result = validator.validate_source(
            contract_id="greenhouse-v1",
            response_status=200,
            response_headers={"content-type": "application/json"},
            response_body=response_body,
            company_identity=company,
        )
        
        assert result.outcome == "rejected"
        assert result.reason_code == "jobs_path_missing"
    
    def test_missing_required_fields_rejected(self):
        """Jobs missing required fields rejected."""
        validator = SourceValidator()
        
        response_body = json.dumps({
            "jobs": [
                {
                    "id": 123,
                    # Missing title and absolute_url
                }
            ]
        })
        
        company = CompanyIdentity(
            raw_name="Example Corp",
            normalized_name="example corp",
        )
        
        result = validator.validate_source(
            contract_id="greenhouse-v1",
            response_status=200,
            response_headers={"content-type": "application/json"},
            response_body=response_body,
            company_identity=company,
        )
        
        assert result.outcome == "rejected"
        assert result.reason_code == "missing_required_fields"
    
    def test_newly_discovered_empty_unverified(self):
        """Newly discovered empty source = unverified."""
        validator = SourceValidator()
        
        response_body = json.dumps({
            "jobs": []
        })
        
        company = CompanyIdentity(
            raw_name="Example Corp",
            normalized_name="example corp",
        )
        
        result = validator.validate_source(
            contract_id="greenhouse-v1",
            response_status=200,
            response_headers={"content-type": "application/json"},
            response_body=response_body,
            company_identity=company,
            is_newly_discovered=True,
        )
        
        assert result.outcome == "empty_unverified"
        assert result.reason_code == "newly_discovered_empty"
    
    def test_prevalidated_empty_validated(self):
        """Pre-validated empty source = validated."""
        validator = SourceValidator()
        
        response_body = json.dumps({
            "jobs": []
        })
        
        company = CompanyIdentity(
            raw_name="Example Corp",
            normalized_name="example corp",
        )
        
        result = validator.validate_source(
            contract_id="greenhouse-v1",
            response_status=200,
            response_headers={"content-type": "application/json"},
            response_body=response_body,
            company_identity=company,
            is_newly_discovered=False,  # Pre-validated
        )
        
        assert result.outcome == "empty_validated"
    
    def test_lever_response_validation(self):
        """Lever response (array at root) validated."""
        validator = SourceValidator()
        
        response_body = json.dumps([
            {
                "id": "abc123",
                "text": "Engineer",
                "hostedUrl": "https://example.com/job"
            }
        ])
        
        company = CompanyIdentity(
            raw_name="Example Corp",
            normalized_name="example corp",
        )
        
        result = validator.validate_source(
            contract_id="lever-v1",
            response_status=200,
            response_headers={"content-type": "application/json"},
            response_body=response_body,
            company_identity=company,
        )
        
        assert result.outcome == "validated"
    
    def test_unknown_contract_rejected(self):
        """Unknown contract ID rejected."""
        validator = SourceValidator()
        
        company = CompanyIdentity(
            raw_name="Example Corp",
            normalized_name="example corp",
        )
        
        result = validator.validate_source(
            contract_id="unknown-contract",
            response_status=200,
            response_headers={"content-type": "application/json"},
            response_body="{}",
            company_identity=company,
        )
        
        assert result.outcome == "rejected"
        assert result.reason_code == "unknown_contract"


class TestATSContracts:
    """Test ATS contract definitions."""
    
    def test_greenhouse_contract_exists(self):
        """Greenhouse contract defined."""
        validator = SourceValidator()
        contract = validator.get_contract("greenhouse-v1")
        
        assert contract is not None
        assert contract.ats_family == ATSFamily.GREENHOUSE
        assert contract.jobs_path == "jobs"
    
    def test_lever_contract_exists(self):
        """Lever contract defined."""
        validator = SourceValidator()
        contract = validator.get_contract("lever-v1")
        
        assert contract is not None
        assert contract.ats_family == ATSFamily.LEVER
        assert contract.jobs_path == ""  # Root is array
    
    def test_workable_contract_requires_tenant(self):
        """Workable contract requires tenant binding."""
        validator = SourceValidator()
        contract = validator.get_contract("workable-v1")
        
        assert contract is not None
        assert contract.tenant_binding_required
