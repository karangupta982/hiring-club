"""Tests for configuration validation script.

This module tests the validate_config.py script to ensure it correctly validates:
- YAML syntax
- Policy completeness
- Boundary enforcement (LinkedIn/Naukri exclusion)
- Adapter registration validity
- Operating limits within bounds
"""

import tempfile
from datetime import date
from pathlib import Path

import pytest
import yaml

from validate_config import ConfigValidator, ValidationReport


class TestConfigValidator:
    """Tests for ConfigValidator class."""
    
    def test_valid_configuration(self):
        """Test that valid configuration passes validation."""
        sources = {
            "sources": {
                "test_source": {
                    "adapter": "test_adapter",
                    "modes": ["daily"],
                    "enabled": True,
                }
            }
        }
        
        policies = {
            "policies": {
                "test_source": {
                    "classification": "permitted",
                    "access_method": "public_api",
                    "automation_permission": "allowed",
                    "redistribution": {
                        "status": "allowed",
                    },
                    "evidence": {
                        "verified_at": "2024-01-01",
                        "verified_by": "test",
                    },
                    "operating_limits": {
                        "concurrency": 1,
                        "retry_count": 3,
                    },
                    "enabled": True,
                    "policy_version": "v1.0",
                }
            }
        }
        
        with tempfile.TemporaryDirectory() as tmpdir:
            sources_path = Path(tmpdir) / "sources.yaml"
            policies_path = Path(tmpdir) / "policies.yaml"
            
            with sources_path.open("w") as f:
                yaml.dump(sources, f)
            with policies_path.open("w") as f:
                yaml.dump(policies, f)
            
            validator = ConfigValidator(sources_path, policies_path)
            report = validator.validate_all()
            
            assert report.passed
            assert len(report.sources_errors) == 0
            assert len(report.policies_errors) == 0
    
    def test_missing_sources_file(self):
        """Test that missing sources file is detected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            sources_path = Path(tmpdir) / "nonexistent.yaml"
            policies_path = Path(tmpdir) / "policies.yaml"
            
            # Create empty policies file
            policies_path.write_text("policies: {}")
            
            validator = ConfigValidator(sources_path, policies_path)
            report = validator.validate_all()
            
            assert not report.sources_passed
            assert any("not found" in err for err in report.sources_errors)
    
    def test_invalid_yaml_syntax(self):
        """Test that invalid YAML syntax is detected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            sources_path = Path(tmpdir) / "sources.yaml"
            policies_path = Path(tmpdir) / "policies.yaml"
            
            # Write invalid YAML
            sources_path.write_text("sources:\n  invalid: [unclosed")
            policies_path.write_text("policies: {}")
            
            validator = ConfigValidator(sources_path, policies_path)
            report = validator.validate_all()
            
            assert not report.sources_passed
            assert any("Invalid YAML" in err for err in report.sources_errors)
    
    def test_linkedin_excluded(self):
        """Test that LinkedIn is rejected as an excluded source."""
        sources = {
            "sources": {
                "linkedin": {
                    "adapter": "linkedin_adapter",
                    "modes": ["daily"],
                    "enabled": True,
                }
            }
        }
        
        policies = {
            "policies": {}
        }
        
        with tempfile.TemporaryDirectory() as tmpdir:
            sources_path = Path(tmpdir) / "sources.yaml"
            policies_path = Path(tmpdir) / "policies.yaml"
            
            with sources_path.open("w") as f:
                yaml.dump(sources, f)
            with policies_path.open("w") as f:
                yaml.dump(policies, f)
            
            validator = ConfigValidator(sources_path, policies_path)
            report = validator.validate_all()
            
            assert not report.sources_passed
            assert any("linkedin" in err.lower() and "excluded" in err for err in report.sources_errors)
    
    def test_naukri_excluded(self):
        """Test that Naukri is rejected as an excluded source."""
        sources = {
            "sources": {
                "naukri": {
                    "adapter": "naukri_adapter",
                    "modes": ["daily"],
                    "enabled": True,
                }
            }
        }
        
        policies = {
            "policies": {}
        }
        
        with tempfile.TemporaryDirectory() as tmpdir:
            sources_path = Path(tmpdir) / "sources.yaml"
            policies_path = Path(tmpdir) / "policies.yaml"
            
            with sources_path.open("w") as f:
                yaml.dump(sources, f)
            with policies_path.open("w") as f:
                yaml.dump(policies, f)
            
            validator = ConfigValidator(sources_path, policies_path)
            report = validator.validate_all()
            
            assert not report.sources_passed
            assert any("naukri" in err.lower() and "excluded" in err for err in report.sources_errors)
    
    def test_missing_required_source_fields(self):
        """Test that missing required source fields are detected."""
        sources = {
            "sources": {
                "test_source": {
                    "adapter": "test_adapter",
                    # Missing modes and enabled
                }
            }
        }
        
        policies = {
            "policies": {}
        }
        
        with tempfile.TemporaryDirectory() as tmpdir:
            sources_path = Path(tmpdir) / "sources.yaml"
            policies_path = Path(tmpdir) / "policies.yaml"
            
            with sources_path.open("w") as f:
                yaml.dump(sources, f)
            with policies_path.open("w") as f:
                yaml.dump(policies, f)
            
            validator = ConfigValidator(sources_path, policies_path)
            report = validator.validate_all()
            
            assert not report.sources_passed
            assert any("modes" in err for err in report.sources_errors)
            assert any("enabled" in err for err in report.sources_errors)
    
    def test_invalid_collection_mode(self):
        """Test that invalid collection modes are detected."""
        sources = {
            "sources": {
                "test_source": {
                    "adapter": "test_adapter",
                    "modes": ["invalid_mode"],
                    "enabled": True,
                }
            }
        }
        
        policies = {
            "policies": {}
        }
        
        with tempfile.TemporaryDirectory() as tmpdir:
            sources_path = Path(tmpdir) / "sources.yaml"
            policies_path = Path(tmpdir) / "policies.yaml"
            
            with sources_path.open("w") as f:
                yaml.dump(sources, f)
            with policies_path.open("w") as f:
                yaml.dump(policies, f)
            
            validator = ConfigValidator(sources_path, policies_path)
            report = validator.validate_all()
            
            assert not report.sources_passed
            assert any("invalid_mode" in err for err in report.sources_errors)
    
    def test_missing_required_policy_fields(self):
        """Test that missing required policy fields are detected."""
        sources = {
            "sources": {}
        }
        
        policies = {
            "policies": {
                "test_source": {
                    "classification": "permitted",
                    # Missing other required fields
                }
            }
        }
        
        with tempfile.TemporaryDirectory() as tmpdir:
            sources_path = Path(tmpdir) / "sources.yaml"
            policies_path = Path(tmpdir) / "policies.yaml"
            
            with sources_path.open("w") as f:
                yaml.dump(sources, f)
            with policies_path.open("w") as f:
                yaml.dump(policies, f)
            
            validator = ConfigValidator(sources_path, policies_path)
            report = validator.validate_all()
            
            assert not report.policies_passed
            required_fields = [
                "access_method",
                "automation_permission",
                "redistribution",
                "evidence",
                "operating_limits",
                "enabled",
                "policy_version",
            ]
            for field in required_fields:
                assert any(field in err for err in report.policies_errors)
    
    def test_enabled_source_without_policy(self):
        """Test that enabled sources without policies are detected."""
        sources = {
            "sources": {
                "test_source": {
                    "adapter": "test_adapter",
                    "modes": ["daily"],
                    "enabled": True,
                }
            }
        }
        
        policies = {
            "policies": {}
        }
        
        with tempfile.TemporaryDirectory() as tmpdir:
            sources_path = Path(tmpdir) / "sources.yaml"
            policies_path = Path(tmpdir) / "policies.yaml"
            
            with sources_path.open("w") as f:
                yaml.dump(sources, f)
            with policies_path.open("w") as f:
                yaml.dump(policies, f)
            
            validator = ConfigValidator(sources_path, policies_path)
            report = validator.validate_all()
            
            assert not report.policies_passed
            assert any(
                "test_source" in err and "no corresponding policy" in err
                for err in report.policies_errors
            )
    
    def test_policy_bypass_detection(self):
        """Test that policy bypass attempts are detected."""
        sources = {
            "sources": {
                "test_source": {
                    "adapter": "test_adapter",
                    "modes": ["daily"],
                    "enabled": True,
                }
            }
        }
        
        policies = {
            "policies": {
                "test_source": {
                    "classification": "disabled",  # Not permitted
                    "access_method": "public_api",
                    "automation_permission": "allowed",
                    "redistribution": {
                        "status": "allowed",
                    },
                    "evidence": {
                        "verified_at": "2024-01-01",
                        "verified_by": "test",
                    },
                    "operating_limits": {
                        "concurrency": 1,
                    },
                    "enabled": True,
                    "policy_version": "v1.0",
                }
            }
        }
        
        with tempfile.TemporaryDirectory() as tmpdir:
            sources_path = Path(tmpdir) / "sources.yaml"
            policies_path = Path(tmpdir) / "policies.yaml"
            
            with sources_path.open("w") as f:
                yaml.dump(sources, f)
            with policies_path.open("w") as f:
                yaml.dump(policies, f)
            
            validator = ConfigValidator(sources_path, policies_path)
            report = validator.validate_all()
            
            assert not report.policies_passed
            assert any("bypass" in err.lower() for err in report.policies_errors)
    
    def test_operating_limits_bounds(self):
        """Test that operating limits out of bounds generate warnings."""
        sources = {
            "sources": {}
        }
        
        policies = {
            "policies": {
                "test_source": {
                    "classification": "permitted",
                    "access_method": "public_api",
                    "automation_permission": "allowed",
                    "redistribution": {
                        "status": "allowed",
                    },
                    "evidence": {
                        "verified_at": "2024-01-01",
                        "verified_by": "test",
                    },
                    "operating_limits": {
                        "concurrency": 1000,  # Very high, should warn
                        "requests_per_minute": 10000,  # Too high
                    },
                    "enabled": False,
                    "policy_version": "v1.0",
                }
            }
        }
        
        with tempfile.TemporaryDirectory() as tmpdir:
            sources_path = Path(tmpdir) / "sources.yaml"
            policies_path = Path(tmpdir) / "policies.yaml"
            
            with sources_path.open("w") as f:
                yaml.dump(sources, f)
            with policies_path.open("w") as f:
                yaml.dump(policies, f)
            
            validator = ConfigValidator(sources_path, policies_path)
            report = validator.validate_all()
            
            assert len(report.warnings) > 0
            assert any("concurrency" in warn for warn in report.warnings)
            assert any("requests_per_minute" in warn for warn in report.warnings)
    
    def test_invalid_backoff_relationship(self):
        """Test that invalid backoff configuration is detected."""
        sources = {
            "sources": {}
        }
        
        policies = {
            "policies": {
                "test_source": {
                    "classification": "permitted",
                    "access_method": "public_api",
                    "automation_permission": "allowed",
                    "redistribution": {
                        "status": "allowed",
                    },
                    "evidence": {
                        "verified_at": "2024-01-01",
                        "verified_by": "test",
                    },
                    "operating_limits": {
                        "concurrency": 1,
                        "backoff_initial_seconds": 60.0,
                        "backoff_max_seconds": 30.0,  # Max less than initial
                    },
                    "enabled": False,
                    "policy_version": "v1.0",
                }
            }
        }
        
        with tempfile.TemporaryDirectory() as tmpdir:
            sources_path = Path(tmpdir) / "sources.yaml"
            policies_path = Path(tmpdir) / "policies.yaml"
            
            with sources_path.open("w") as f:
                yaml.dump(sources, f)
            with policies_path.open("w") as f:
                yaml.dump(policies, f)
            
            validator = ConfigValidator(sources_path, policies_path)
            report = validator.validate_all()
            
            assert not report.policies_passed
            assert any("backoff" in err for err in report.policies_errors)
    
    def test_evidence_verification_date_format(self):
        """Test that invalid evidence date format is detected."""
        sources = {
            "sources": {}
        }
        
        policies = {
            "policies": {
                "test_source": {
                    "classification": "permitted",
                    "access_method": "public_api",
                    "automation_permission": "allowed",
                    "redistribution": {
                        "status": "allowed",
                    },
                    "evidence": {
                        "verified_at": "invalid-date",
                        "verified_by": "test",
                    },
                    "operating_limits": {
                        "concurrency": 1,
                    },
                    "enabled": False,
                    "policy_version": "v1.0",
                }
            }
        }
        
        with tempfile.TemporaryDirectory() as tmpdir:
            sources_path = Path(tmpdir) / "sources.yaml"
            policies_path = Path(tmpdir) / "policies.yaml"
            
            with sources_path.open("w") as f:
                yaml.dump(sources, f)
            with policies_path.open("w") as f:
                yaml.dump(policies, f)
            
            validator = ConfigValidator(sources_path, policies_path)
            report = validator.validate_all()
            
            assert not report.policies_passed
            assert any("verified_at" in err and "invalid" in err for err in report.policies_errors)
    
    def test_redistribution_missing_status(self):
        """Test that missing redistribution status is detected."""
        sources = {
            "sources": {}
        }
        
        policies = {
            "policies": {
                "test_source": {
                    "classification": "permitted",
                    "access_method": "public_api",
                    "automation_permission": "allowed",
                    "redistribution": {
                        # Missing status
                        "attribution_text": "Test",
                    },
                    "evidence": {
                        "verified_at": "2024-01-01",
                        "verified_by": "test",
                    },
                    "operating_limits": {
                        "concurrency": 1,
                    },
                    "enabled": False,
                    "policy_version": "v1.0",
                }
            }
        }
        
        with tempfile.TemporaryDirectory() as tmpdir:
            sources_path = Path(tmpdir) / "sources.yaml"
            policies_path = Path(tmpdir) / "policies.yaml"
            
            with sources_path.open("w") as f:
                yaml.dump(sources, f)
            with policies_path.open("w") as f:
                yaml.dump(policies, f)
            
            validator = ConfigValidator(sources_path, policies_path)
            report = validator.validate_all()
            
            assert not report.policies_passed
            assert any(
                "redistribution" in err and "status" in err
                for err in report.policies_errors
            )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
