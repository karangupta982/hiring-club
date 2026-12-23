"""Tests for YAML-based registry implementations.

Tests cover:
1. Source configuration loading and validation
2. Policy configuration loading and validation
3. Required field validation
4. Fixed excluded sources (LinkedIn, Naukri)
5. Policy evaluation logic
6. Schema validation and error handling
"""

import tempfile
from datetime import date
from pathlib import Path

import pytest
import yaml

from job_aggregator.adapters import YamlPolicyRegistry, YamlSourceRegistry
from job_aggregator.domain import (
    AccessMethod,
    AutomationPermission,
    CollectionMode,
    InvalidConfigurationError,
    PolicyClassification,
    PolicyOutcome,
    RedistributionStatus,
)


class TestYamlSourceRegistry:
    """Tests for YamlSourceRegistry."""

    def test_load_valid_sources(self, tmp_path: Path):
        """Test loading valid source configuration."""
        config = {
            "sources": {
                "test_source": {
                    "adapter": "test_adapter",
                    "modes": ["daily", "monthly"],
                    "enabled": True,
                    "extraction_profile": "profile_v1",
                    "metadata": {"description": "Test source"},
                }
            }
        }

        config_file = tmp_path / "sources.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlSourceRegistry(config_file)
        sources = registry.load_sources()

        assert "test_source" in sources
        source = sources["test_source"]
        assert source.source_id == "test_source"
        assert source.adapter_id == "test_adapter"
        assert source.modes == (CollectionMode.DAILY, CollectionMode.MONTHLY)
        assert source.enabled is True
        assert source.extraction_profile == "profile_v1"
        assert source.metadata["description"] == "Test source"

    def test_get_source_by_id(self, tmp_path: Path):
        """Test retrieving a specific source by ID."""
        config = {
            "sources": {
                "source1": {
                    "adapter": "adapter1",
                    "modes": ["daily"],
                    "enabled": True,
                },
                "source2": {
                    "adapter": "adapter2",
                    "modes": ["monthly"],
                    "enabled": False,
                },
            }
        }

        config_file = tmp_path / "sources.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlSourceRegistry(config_file)

        source1 = registry.get_source("source1")
        assert source1 is not None
        assert source1.source_id == "source1"
        assert source1.adapter_id == "adapter1"

        source2 = registry.get_source("source2")
        assert source2 is not None
        assert source2.enabled is False

        missing = registry.get_source("nonexistent")
        assert missing is None

    def test_missing_config_file(self, tmp_path: Path):
        """Test error when configuration file is missing."""
        config_file = tmp_path / "nonexistent.yaml"
        registry = YamlSourceRegistry(config_file)

        with pytest.raises(InvalidConfigurationError, match="not found"):
            registry.load_sources()

    def test_invalid_yaml(self, tmp_path: Path):
        """Test error on invalid YAML syntax."""
        config_file = tmp_path / "invalid.yaml"
        with config_file.open("w") as f:
            f.write("sources:\n  invalid: [unclosed")

        registry = YamlSourceRegistry(config_file)

        with pytest.raises(InvalidConfigurationError, match="Invalid YAML"):
            registry.load_sources()

    def test_missing_sources_key(self, tmp_path: Path):
        """Test error when 'sources' key is missing."""
        config = {"other_key": "value"}

        config_file = tmp_path / "sources.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlSourceRegistry(config_file)

        with pytest.raises(
            InvalidConfigurationError, match="must contain 'sources' key"
        ):
            registry.load_sources()

    def test_missing_required_fields(self, tmp_path: Path):
        """Test error when required source fields are missing."""
        # Missing 'adapter'
        config = {"sources": {"test": {"modes": ["daily"], "enabled": True}}}

        config_file = tmp_path / "sources.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlSourceRegistry(config_file)

        with pytest.raises(InvalidConfigurationError, match="adapter"):
            registry.load_sources()

    def test_invalid_collection_mode(self, tmp_path: Path):
        """Test error on invalid collection mode."""
        config = {
            "sources": {
                "test": {
                    "adapter": "adapter",
                    "modes": ["invalid_mode"],
                    "enabled": True,
                }
            }
        }

        config_file = tmp_path / "sources.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlSourceRegistry(config_file)

        with pytest.raises(InvalidConfigurationError, match="Invalid collection mode"):
            registry.load_sources()

    def test_optional_fields_with_defaults(self, tmp_path: Path):
        """Test that optional fields use appropriate defaults."""
        config = {
            "sources": {
                "minimal": {
                    "adapter": "adapter",
                    "modes": ["on_demand"],
                    "enabled": False,
                }
            }
        }

        config_file = tmp_path / "sources.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlSourceRegistry(config_file)
        sources = registry.load_sources()

        source = sources["minimal"]
        assert source.extraction_profile is None
        assert source.metadata == {}


class TestYamlPolicyRegistry:
    """Tests for YamlPolicyRegistry."""

    def test_load_valid_policies(self, tmp_path: Path):
        """Test loading valid policy configuration."""
        config = {
            "policies": {
                "test_source": {
                    "classification": "permitted",
                    "access_method": "public_api",
                    "automation_permission": "allowed",
                    "redistribution": {
                        "status": "allowed_with_attribution",
                        "allowed_fields": ["title", "url"],
                        "attribution_text": "Provided by Test Source",
                        "attribution_url": "https://test.example",
                        "license": "test-license",
                        "obligations": ["retain_attribution"],
                    },
                    "evidence": {
                        "url": "https://test.example/terms",
                        "verified_at": "2024-01-15",
                        "verified_by": "reviewer",
                        "expiry_date": "2025-01-15",
                        "notes": "Test evidence",
                    },
                    "operating_limits": {
                        "requests_per_minute": 30,
                        "max_pages": 20,
                        "concurrency": 2,
                        "retry_count": 3,
                        "backoff_initial_seconds": 2.0,
                        "backoff_max_seconds": 30.0,
                        "timeout_seconds": 30.0,
                    },
                    "enabled": True,
                    "policy_version": "v1.0",
                }
            }
        }

        config_file = tmp_path / "policies.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlPolicyRegistry(config_file)
        policies = registry.load_policies()

        # Check parsed policy
        assert "test_source" in policies
        policy = policies["test_source"]
        assert policy.source_id == "test_source"
        assert policy.classification == PolicyClassification.PERMITTED
        assert policy.access_method == AccessMethod.PUBLIC_API
        assert policy.automation_permission == AutomationPermission.ALLOWED
        assert policy.redistribution.status == RedistributionStatus.ALLOWED_WITH_ATTRIBUTION
        assert policy.redistribution.allowed_fields == ("title", "url")
        assert policy.redistribution.attribution_text == "Provided by Test Source"
        assert policy.evidence.url == "https://test.example/terms"
        assert policy.evidence.verified_at == date(2024, 1, 15)
        assert policy.evidence.verified_by == "reviewer"
        assert policy.evidence.expiry_date == date(2025, 1, 15)
        assert policy.operating_limits.requests_per_minute == 30
        assert policy.operating_limits.max_pages == 20
        assert policy.operating_limits.concurrency == 2
        assert policy.enabled is True
        assert policy.policy_version == "v1.0"

    def test_excluded_sources_automatically_added(self, tmp_path: Path):
        """Test that LinkedIn and Naukri are automatically added as excluded."""
        config = {"policies": {}}

        config_file = tmp_path / "policies.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlPolicyRegistry(config_file)
        policies = registry.load_policies()

        # Check excluded sources are present
        assert "linkedin" in policies
        assert "naukri" in policies

        linkedin_policy = policies["linkedin"]
        assert linkedin_policy.classification == PolicyClassification.EXCLUDED
        assert linkedin_policy.automation_permission == AutomationPermission.DENIED
        assert linkedin_policy.redistribution.status == RedistributionStatus.NOT_PERMITTED
        assert linkedin_policy.enabled is False

        naukri_policy = policies["naukri"]
        assert naukri_policy.classification == PolicyClassification.EXCLUDED
        assert naukri_policy.enabled is False

    def test_cannot_override_excluded_sources(self, tmp_path: Path):
        """Test that attempting to configure LinkedIn or Naukri raises error."""
        config = {
            "policies": {
                "linkedin": {
                    "classification": "permitted",
                    "access_method": "public_api",
                    "automation_permission": "allowed",
                    "redistribution": {"status": "allowed"},
                    "evidence": {
                        "url": None,
                        "verified_at": "2024-01-01",
                        "verified_by": "test",
                    },
                    "operating_limits": {},
                    "enabled": True,
                    "policy_version": "v1.0",
                }
            }
        }

        config_file = tmp_path / "policies.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlPolicyRegistry(config_file)

        with pytest.raises(
            InvalidConfigurationError, match="excluded source: linkedin"
        ):
            registry.load_policies()

    def test_get_policy_by_id(self, tmp_path: Path):
        """Test retrieving a specific policy by ID."""
        config = {
            "policies": {
                "source1": {
                    "classification": "permitted",
                    "access_method": "public_api",
                    "automation_permission": "allowed",
                    "redistribution": {"status": "allowed"},
                    "evidence": {
                        "url": None,
                        "verified_at": "2024-01-01",
                        "verified_by": "test",
                    },
                    "operating_limits": {},
                    "enabled": True,
                    "policy_version": "v1.0",
                }
            }
        }

        config_file = tmp_path / "policies.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlPolicyRegistry(config_file)

        policy = registry.get_policy("source1")
        assert policy is not None
        assert policy.source_id == "source1"

        # Excluded source should be retrievable
        linkedin = registry.get_policy("linkedin")
        assert linkedin is not None
        assert linkedin.classification == PolicyClassification.EXCLUDED

        missing = registry.get_policy("nonexistent")
        assert missing is None

    def test_missing_required_policy_fields(self, tmp_path: Path):
        """Test error when required policy fields are missing."""
        # Missing 'evidence'
        config = {
            "policies": {
                "test": {
                    "classification": "permitted",
                    "access_method": "public_api",
                    "automation_permission": "allowed",
                    "redistribution": {"status": "allowed"},
                    "operating_limits": {},
                    "enabled": True,
                    "policy_version": "v1.0",
                }
            }
        }

        config_file = tmp_path / "policies.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlPolicyRegistry(config_file)

        with pytest.raises(InvalidConfigurationError, match="evidence"):
            registry.load_policies()

    def test_missing_evidence_required_fields(self, tmp_path: Path):
        """Test error when required evidence fields are missing."""
        config = {
            "policies": {
                "test": {
                    "classification": "permitted",
                    "access_method": "public_api",
                    "automation_permission": "allowed",
                    "redistribution": {"status": "allowed"},
                    "evidence": {
                        "url": "https://test.example",
                        # Missing verified_at and verified_by
                    },
                    "operating_limits": {},
                    "enabled": True,
                    "policy_version": "v1.0",
                }
            }
        }

        config_file = tmp_path / "policies.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlPolicyRegistry(config_file)

        with pytest.raises(InvalidConfigurationError, match="verified_at"):
            registry.load_policies()

    def test_invalid_date_format(self, tmp_path: Path):
        """Test error on invalid date format in evidence."""
        config = {
            "policies": {
                "test": {
                    "classification": "permitted",
                    "access_method": "public_api",
                    "automation_permission": "allowed",
                    "redistribution": {"status": "allowed"},
                    "evidence": {
                        "url": None,
                        "verified_at": "not-a-date",
                        "verified_by": "test",
                    },
                    "operating_limits": {},
                    "enabled": True,
                    "policy_version": "v1.0",
                }
            }
        }

        config_file = tmp_path / "policies.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlPolicyRegistry(config_file)

        with pytest.raises(InvalidConfigurationError, match="verified_at"):
            registry.load_policies()

    def test_evaluate_permitted_policy(self, tmp_path: Path):
        """Test policy evaluation for a permitted source."""
        config = {
            "policies": {
                "good_source": {
                    "classification": "permitted",
                    "access_method": "public_api",
                    "automation_permission": "allowed",
                    "redistribution": {"status": "allowed_with_attribution"},
                    "evidence": {
                        "url": "https://good.example/terms",
                        "verified_at": "2024-01-01",
                        "verified_by": "reviewer",
                    },
                    "operating_limits": {},
                    "enabled": True,
                    "policy_version": "v1.0",
                }
            }
        }

        config_file = tmp_path / "policies.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlPolicyRegistry(config_file)
        policy = registry.get_policy("good_source")
        decision = registry.evaluate("good_source", policy)

        assert decision.outcome == PolicyOutcome.PERMIT
        assert decision.source_id == "good_source"
        assert decision.policy_version == "v1.0"
        assert decision.evidence_reference == "https://good.example/terms"

    def test_evaluate_excluded_source(self, tmp_path: Path):
        """Test policy evaluation for excluded sources (LinkedIn, Naukri)."""
        config = {"policies": {}}

        config_file = tmp_path / "policies.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlPolicyRegistry(config_file)

        linkedin_policy = registry.get_policy("linkedin")
        linkedin_decision = registry.evaluate("linkedin", linkedin_policy)

        assert linkedin_decision.outcome == PolicyOutcome.EXCLUDE
        assert linkedin_decision.source_id == "linkedin"

        naukri_policy = registry.get_policy("naukri")
        naukri_decision = registry.evaluate("naukri", naukri_policy)

        assert naukri_decision.outcome == PolicyOutcome.EXCLUDE
        assert naukri_decision.source_id == "naukri"

    def test_evaluate_disabled_policy(self, tmp_path: Path):
        """Test policy evaluation for a disabled source."""
        config = {
            "policies": {
                "disabled_source": {
                    "classification": "permitted",
                    "access_method": "public_api",
                    "automation_permission": "allowed",
                    "redistribution": {"status": "allowed"},
                    "evidence": {
                        "url": None,
                        "verified_at": "2024-01-01",
                        "verified_by": "test",
                    },
                    "operating_limits": {},
                    "enabled": False,  # Disabled
                    "policy_version": "v1.0",
                }
            }
        }

        config_file = tmp_path / "policies.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlPolicyRegistry(config_file)
        policy = registry.get_policy("disabled_source")
        decision = registry.evaluate("disabled_source", policy)

        assert decision.outcome == PolicyOutcome.SKIP
        assert "disabled" in decision.reason_code

    def test_evaluate_automation_denied(self, tmp_path: Path):
        """Test policy evaluation when automation is denied."""
        config = {
            "policies": {
                "no_automation": {
                    "classification": "permitted",
                    "access_method": "public_api",
                    "automation_permission": "denied",  # Denied
                    "redistribution": {"status": "allowed"},
                    "evidence": {
                        "url": None,
                        "verified_at": "2024-01-01",
                        "verified_by": "test",
                    },
                    "operating_limits": {},
                    "enabled": True,
                    "policy_version": "v1.0",
                }
            }
        }

        config_file = tmp_path / "policies.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlPolicyRegistry(config_file)
        policy = registry.get_policy("no_automation")
        decision = registry.evaluate("no_automation", policy)

        assert decision.outcome == PolicyOutcome.SKIP
        assert "automation" in decision.reason_code.lower()

    def test_evaluate_redistribution_denied(self, tmp_path: Path):
        """Test policy evaluation when redistribution is denied."""
        config = {
            "policies": {
                "no_redistribution": {
                    "classification": "permitted",
                    "access_method": "public_api",
                    "automation_permission": "allowed",
                    "redistribution": {"status": "not_permitted"},  # Not permitted
                    "evidence": {
                        "url": None,
                        "verified_at": "2024-01-01",
                        "verified_by": "test",
                    },
                    "operating_limits": {},
                    "enabled": True,
                    "policy_version": "v1.0",
                }
            }
        }

        config_file = tmp_path / "policies.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlPolicyRegistry(config_file)
        policy = registry.get_policy("no_redistribution")
        decision = registry.evaluate("no_redistribution", policy)

        assert decision.outcome == PolicyOutcome.SKIP
        assert "redistribution" in decision.reason_code.lower()

    def test_evaluate_unverified_classification(self, tmp_path: Path):
        """Test policy evaluation for unverified classification."""
        config = {
            "policies": {
                "unverified": {
                    "classification": "unverified",  # Not permitted
                    "access_method": "public_api",
                    "automation_permission": "allowed",
                    "redistribution": {"status": "allowed"},
                    "evidence": {
                        "url": None,
                        "verified_at": "2024-01-01",
                        "verified_by": "pending",
                    },
                    "operating_limits": {},
                    "enabled": True,
                    "policy_version": "v1.0",
                }
            }
        }

        config_file = tmp_path / "policies.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlPolicyRegistry(config_file)
        policy = registry.get_policy("unverified")
        decision = registry.evaluate("unverified", policy)

        assert decision.outcome == PolicyOutcome.SKIP

    def test_optional_evidence_url(self, tmp_path: Path):
        """Test that evidence URL is optional."""
        config = {
            "policies": {
                "no_url": {
                    "classification": "permitted",
                    "access_method": "open_data",
                    "automation_permission": "allowed",
                    "redistribution": {"status": "allowed"},
                    "evidence": {
                        "url": None,  # Optional
                        "verified_at": "2024-01-01",
                        "verified_by": "reviewer",
                        "notes": "Verification through offline review",
                    },
                    "operating_limits": {},
                    "enabled": True,
                    "policy_version": "v1.0",
                }
            }
        }

        config_file = tmp_path / "policies.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlPolicyRegistry(config_file)
        policies = registry.load_policies()

        policy = policies["no_url"]
        assert policy.evidence.url is None
        assert policy.evidence.notes == "Verification through offline review"

    def test_operating_limits_with_defaults(self, tmp_path: Path):
        """Test that operating limits use appropriate defaults."""
        config = {
            "policies": {
                "minimal_limits": {
                    "classification": "permitted",
                    "access_method": "public_api",
                    "automation_permission": "allowed",
                    "redistribution": {"status": "allowed"},
                    "evidence": {
                        "url": None,
                        "verified_at": "2024-01-01",
                        "verified_by": "test",
                    },
                    "operating_limits": {},  # Empty, should use defaults
                    "enabled": True,
                    "policy_version": "v1.0",
                }
            }
        }

        config_file = tmp_path / "policies.yaml"
        with config_file.open("w") as f:
            yaml.dump(config, f)

        registry = YamlPolicyRegistry(config_file)
        policies = registry.load_policies()

        limits = policies["minimal_limits"].operating_limits
        assert limits.concurrency == 1
        assert limits.retry_count == 3
        assert limits.backoff_initial_seconds == 2.0
        assert limits.backoff_max_seconds == 30.0
        assert limits.timeout_seconds == 30.0
        assert limits.requests_per_minute is None
        assert limits.max_pages is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
