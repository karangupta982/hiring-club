#!/usr/bin/env python3
"""Configuration validation script for the Global Job Aggregation Platform.

This script performs static validation of configuration files before runtime,
checking for:
- YAML syntax correctness
- Policy completeness (all enabled sources have required policy fields)
- Boundary enforcement (LinkedIn/Naukri excluded, no policy bypasses)
- Adapter registration validity
- Operating limits within acceptable bounds

Exits with code 0 on success, non-zero on validation failure.

Usage:
    python validate_config.py [--sources SOURCES_PATH] [--policies POLICIES_PATH]
    python validate_config.py --help
"""

import argparse
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml

# Try to import domain types if available, otherwise define minimal versions
try:
    from job_aggregator.domain import (
        EXCLUDED_SOURCES,
        AccessMethod,
        AutomationPermission,
        CollectionMode,
        PolicyClassification,
        RedistributionStatus,
        is_excluded_source,
    )
except ImportError:
    # Fallback definitions for standalone execution
    EXCLUDED_SOURCES = {"linkedin", "naukri"}
    
    def is_excluded_source(source_id: str) -> bool:
        return source_id.lower() in EXCLUDED_SOURCES
    
    class CollectionMode:
        DAILY = "daily"
        MONTHLY = "monthly"
        COMPANY_ATS = "company_ats"
        ON_DEMAND = "on_demand"
        
        @classmethod
        def values(cls):
            return ["daily", "monthly", "company_ats", "on_demand"]
    
    class AccessMethod:
        PUBLIC_API = "public_api"
        PUBLIC_RSS = "public_rss"
        OPEN_DATA = "open_data"
        PUBLIC_ATS = "public_ats"
        PERMITTED_BROWSER = "permitted_browser"
        
        @classmethod
        def values(cls):
            return ["public_api", "public_rss", "open_data", "public_ats", "permitted_browser"]
    
    class AutomationPermission:
        ALLOWED = "allowed"
        DENIED = "denied"
        CONDITIONAL = "conditional"
        
        @classmethod
        def values(cls):
            return ["allowed", "denied", "conditional"]
    
    class PolicyClassification:
        PERMITTED = "permitted"
        DISABLED = "disabled"
        EXCLUDED = "excluded"
        UNVERIFIED = "unverified"
        
        @classmethod
        def values(cls):
            return ["permitted", "disabled", "excluded", "unverified"]
    
    class RedistributionStatus:
        ALLOWED = "allowed"
        ALLOWED_WITH_ATTRIBUTION = "allowed_with_attribution"
        NOT_PERMITTED = "not_permitted"
        CONDITIONAL = "conditional"
        
        @classmethod
        def values(cls):
            return ["allowed", "allowed_with_attribution", "not_permitted", "conditional"]


@dataclass
class ValidationResult:
    """Result of a validation check."""
    
    passed: bool
    error: str | None = None
    warnings: list[str] | None = None


@dataclass
class ValidationReport:
    """Complete validation report."""
    
    sources_passed: bool
    policies_passed: bool
    sources_errors: list[str]
    policies_errors: list[str]
    warnings: list[str]
    
    @property
    def passed(self) -> bool:
        """Overall validation status."""
        return self.sources_passed and self.policies_passed


class ConfigValidator:
    """Validates source and policy configuration files."""
    
    def __init__(
        self,
        sources_path: Path | str = "sources.yaml",
        policies_path: Path | str = "policies.yaml",
    ):
        """Initialize validator with configuration paths.
        
        Args:
            sources_path: Path to sources.yaml
            policies_path: Path to policies.yaml
        """
        self.sources_path = Path(sources_path)
        self.policies_path = Path(policies_path)
    
    def validate_all(self) -> ValidationReport:
        """Run all validation checks.
        
        Returns:
            ValidationReport with all check results
        """
        sources_errors = []
        policies_errors = []
        warnings = []
        
        # Validate YAML syntax
        sources_data = self._validate_yaml_syntax(
            self.sources_path, "sources", sources_errors
        )
        policies_data = self._validate_yaml_syntax(
            self.policies_path, "policies", policies_errors
        )
        
        # If YAML is invalid, cannot continue
        if not sources_data or not policies_data:
            return ValidationReport(
                sources_passed=bool(sources_data),
                policies_passed=bool(policies_data),
                sources_errors=sources_errors,
                policies_errors=policies_errors,
                warnings=warnings,
            )
        
        # Extract sources and policies
        sources = sources_data.get("sources", {})
        policies = policies_data.get("policies", {})
        
        # Validate sources configuration
        self._validate_sources(sources, sources_errors, warnings)
        
        # Validate policies configuration
        self._validate_policies(policies, policies_errors, warnings)
        
        # Cross-validate sources and policies
        self._cross_validate(sources, policies, sources_errors, policies_errors, warnings)
        
        # Validate boundary constraints
        self._validate_boundaries(sources, policies, sources_errors, policies_errors)
        
        return ValidationReport(
            sources_passed=len(sources_errors) == 0,
            policies_passed=len(policies_errors) == 0,
            sources_errors=sources_errors,
            policies_errors=policies_errors,
            warnings=warnings,
        )
    
    def _validate_yaml_syntax(
        self, path: Path, config_type: str, errors: list[str]
    ) -> dict[str, Any] | None:
        """Validate YAML file syntax and basic structure.
        
        Args:
            path: Path to YAML file
            config_type: Type of configuration (for error messages)
            errors: List to append errors to
            
        Returns:
            Parsed YAML data or None if validation failed
        """
        if not path.exists():
            errors.append(f"{config_type} file not found: {path}")
            return None
        
        try:
            with path.open("r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
        except yaml.YAMLError as e:
            errors.append(f"Invalid YAML syntax in {config_type}: {e}")
            return None
        except Exception as e:
            errors.append(f"Failed to read {config_type} file: {e}")
            return None
        
        if not isinstance(data, dict):
            errors.append(f"{config_type} must be a YAML dictionary")
            return None
        
        return data
    
    def _validate_sources(
        self, sources: dict[str, Any], errors: list[str], warnings: list[str]
    ):
        """Validate sources configuration.
        
        Args:
            sources: Parsed sources dictionary
            errors: List to append errors to
            warnings: List to append warnings to
        """
        if not sources:
            warnings.append("No sources configured")
            return
        
        for source_id, config in sources.items():
            # Validate source ID
            if not source_id or not isinstance(source_id, str):
                errors.append(f"Invalid source ID: {source_id}")
                continue
            
            # Check for excluded sources
            if is_excluded_source(source_id):
                errors.append(
                    f"Source '{source_id}' is excluded and cannot be configured "
                    f"(LinkedIn and Naukri are permanently excluded)"
                )
                continue
            
            # Validate required fields
            if not isinstance(config, dict):
                errors.append(f"Source '{source_id}' configuration must be a dictionary")
                continue
            
            required_fields = ["adapter", "modes", "enabled"]
            for field in required_fields:
                if field not in config:
                    errors.append(f"Source '{source_id}' missing required field: {field}")
            
            # Validate adapter field
            if "adapter" in config:
                if not config["adapter"] or not isinstance(config["adapter"], str):
                    errors.append(f"Source '{source_id}' has invalid adapter: {config['adapter']}")
            
            # Validate modes
            if "modes" in config:
                modes = config["modes"]
                if not isinstance(modes, list):
                    errors.append(f"Source '{source_id}' modes must be a list")
                else:
                    valid_modes = CollectionMode.values() if hasattr(CollectionMode, 'values') else \
                                  ["daily", "monthly", "company_ats", "on_demand"]
                    for mode in modes:
                        if mode not in valid_modes:
                            errors.append(
                                f"Source '{source_id}' has invalid mode '{mode}'. "
                                f"Valid modes: {', '.join(valid_modes)}"
                            )
            
            # Validate enabled field
            if "enabled" in config:
                if not isinstance(config["enabled"], bool):
                    errors.append(f"Source '{source_id}' enabled field must be boolean")
            
            # Validate extraction_profile if present
            if "extraction_profile" in config:
                profile = config["extraction_profile"]
                if profile is not None and not isinstance(profile, str):
                    errors.append(f"Source '{source_id}' extraction_profile must be string or null")
            
            # Validate metadata if present
            if "metadata" in config:
                if not isinstance(config["metadata"], dict):
                    errors.append(f"Source '{source_id}' metadata must be a dictionary")
    
    def _validate_policies(
        self, policies: dict[str, Any], errors: list[str], warnings: list[str]
    ):
        """Validate policies configuration.
        
        Args:
            policies: Parsed policies dictionary
            errors: List to append errors to
            warnings: List to append warnings to
        """
        if not policies:
            warnings.append("No policies configured")
            return
        
        for source_id, config in policies.items():
            # Validate policy structure
            if not isinstance(config, dict):
                errors.append(f"Policy '{source_id}' configuration must be a dictionary")
                continue
            
            # Check for excluded sources
            if is_excluded_source(source_id):
                errors.append(
                    f"Cannot configure policy for excluded source '{source_id}' "
                    f"(LinkedIn and Naukri are permanently excluded)"
                )
                continue
            
            # Validate required top-level fields
            required_fields = [
                "classification",
                "access_method",
                "automation_permission",
                "redistribution",
                "evidence",
                "operating_limits",
                "enabled",
                "policy_version",
            ]
            for field in required_fields:
                if field not in config:
                    errors.append(f"Policy '{source_id}' missing required field: {field}")
            
            # Validate classification
            if "classification" in config:
                valid_classifications = PolicyClassification.values() if hasattr(PolicyClassification, 'values') else \
                                       ["permitted", "disabled", "excluded", "unverified"]
                if config["classification"] not in valid_classifications:
                    errors.append(
                        f"Policy '{source_id}' has invalid classification '{config['classification']}'. "
                        f"Valid: {', '.join(valid_classifications)}"
                    )
            
            # Validate access_method
            if "access_method" in config:
                valid_methods = AccessMethod.values() if hasattr(AccessMethod, 'values') else \
                               ["public_api", "public_rss", "open_data", "public_ats", "permitted_browser"]
                if config["access_method"] not in valid_methods:
                    errors.append(
                        f"Policy '{source_id}' has invalid access_method '{config['access_method']}'. "
                        f"Valid: {', '.join(valid_methods)}"
                    )
            
            # Validate automation_permission
            if "automation_permission" in config:
                valid_perms = AutomationPermission.values() if hasattr(AutomationPermission, 'values') else \
                             ["allowed", "denied", "conditional"]
                if config["automation_permission"] not in valid_perms:
                    errors.append(
                        f"Policy '{source_id}' has invalid automation_permission "
                        f"'{config['automation_permission']}'. Valid: {', '.join(valid_perms)}"
                    )
            
            # Validate redistribution
            if "redistribution" in config:
                self._validate_redistribution(source_id, config["redistribution"], errors)
            
            # Validate evidence
            if "evidence" in config:
                self._validate_evidence(source_id, config["evidence"], errors, warnings)
            
            # Validate operating_limits
            if "operating_limits" in config:
                self._validate_operating_limits(source_id, config["operating_limits"], errors, warnings)
            
            # Validate enabled
            if "enabled" in config:
                if not isinstance(config["enabled"], bool):
                    errors.append(f"Policy '{source_id}' enabled field must be boolean")
            
            # Validate policy_version
            if "policy_version" in config:
                if not config["policy_version"] or not isinstance(config["policy_version"], str):
                    errors.append(f"Policy '{source_id}' policy_version must be a non-empty string")
    
    def _validate_redistribution(
        self, source_id: str, config: dict[str, Any], errors: list[str]
    ):
        """Validate redistribution policy.
        
        Args:
            source_id: Source identifier
            config: Redistribution configuration dictionary
            errors: List to append errors to
        """
        if not isinstance(config, dict):
            errors.append(f"Policy '{source_id}' redistribution must be a dictionary")
            return
        
        # Validate required status field
        if "status" not in config:
            errors.append(f"Policy '{source_id}' redistribution missing required field: status")
        else:
            valid_statuses = RedistributionStatus.values() if hasattr(RedistributionStatus, 'values') else \
                           ["allowed", "allowed_with_attribution", "not_permitted", "conditional"]
            if config["status"] not in valid_statuses:
                errors.append(
                    f"Policy '{source_id}' has invalid redistribution status '{config['status']}'. "
                    f"Valid: {', '.join(valid_statuses)}"
                )
        
        # Validate allowed_fields if present
        if "allowed_fields" in config and config["allowed_fields"] is not None:
            if not isinstance(config["allowed_fields"], list):
                errors.append(f"Policy '{source_id}' redistribution.allowed_fields must be a list or null")
        
        # Validate obligations if present
        if "obligations" in config:
            if not isinstance(config["obligations"], list):
                errors.append(f"Policy '{source_id}' redistribution.obligations must be a list")
    
    def _validate_evidence(
        self, source_id: str, config: dict[str, Any], errors: list[str], warnings: list[str]
    ):
        """Validate policy evidence.
        
        Args:
            source_id: Source identifier
            config: Evidence configuration dictionary
            errors: List to append errors to
            warnings: List to append warnings to
        """
        if not isinstance(config, dict):
            errors.append(f"Policy '{source_id}' evidence must be a dictionary")
            return
        
        # Validate required fields
        required_fields = ["verified_at", "verified_by"]
        for field in required_fields:
            if field not in config:
                errors.append(f"Policy '{source_id}' evidence missing required field: {field}")
        
        # Validate verified_at date format
        if "verified_at" in config:
            try:
                if isinstance(config["verified_at"], str):
                    # Validate YYYY-MM-DD format
                    parts = config["verified_at"].split("-")
                    if len(parts) != 3:
                        raise ValueError("Invalid date format")
                    year, month, day = int(parts[0]), int(parts[1]), int(parts[2])
                    date(year, month, day)
                elif not isinstance(config["verified_at"], date):
                    errors.append(
                        f"Policy '{source_id}' evidence.verified_at must be YYYY-MM-DD string or date"
                    )
            except (ValueError, TypeError):
                errors.append(
                    f"Policy '{source_id}' evidence.verified_at has invalid date format: "
                    f"{config['verified_at']}"
                )
        
        # Validate expiry_date if present
        if "expiry_date" in config and config["expiry_date"] is not None:
            try:
                if isinstance(config["expiry_date"], str):
                    parts = config["expiry_date"].split("-")
                    if len(parts) != 3:
                        raise ValueError("Invalid date format")
                    year, month, day = int(parts[0]), int(parts[1]), int(parts[2])
                    expiry = date(year, month, day)
                    
                    # Check if expired
                    if expiry < date.today():
                        warnings.append(
                            f"Policy '{source_id}' evidence has expired (expiry_date: {expiry})"
                        )
                elif not isinstance(config["expiry_date"], date):
                    errors.append(
                        f"Policy '{source_id}' evidence.expiry_date must be YYYY-MM-DD string or date"
                    )
            except (ValueError, TypeError):
                errors.append(
                    f"Policy '{source_id}' evidence.expiry_date has invalid date format: "
                    f"{config['expiry_date']}"
                )
        
        # Validate verified_by
        if "verified_by" in config:
            if not config["verified_by"] or not isinstance(config["verified_by"], str):
                errors.append(f"Policy '{source_id}' evidence.verified_by must be a non-empty string")
        
        # Warn if no URL provided
        if "url" not in config or not config["url"]:
            warnings.append(f"Policy '{source_id}' evidence has no URL reference")
    
    def _validate_operating_limits(
        self, source_id: str, config: dict[str, Any], errors: list[str], warnings: list[str]
    ):
        """Validate operating limits.
        
        Args:
            source_id: Source identifier
            config: Operating limits configuration dictionary
            errors: List to append errors to
            warnings: List to append warnings to
        """
        if not isinstance(config, dict):
            errors.append(f"Policy '{source_id}' operating_limits must be a dictionary")
            return
        
        # Validate numeric fields
        numeric_fields = {
            "requests_per_minute": (1, 1000),
            "max_pages": (1, 10000),
            "max_records": (1, 1000000),
            "concurrency": (1, 100),
            "retry_count": (0, 10),
            "backoff_initial_seconds": (0.1, 300),
            "backoff_max_seconds": (1, 3600),
            "timeout_seconds": (1, 3600),
        }
        
        for field, (min_val, max_val) in numeric_fields.items():
            if field in config and config[field] is not None:
                value = config[field]
                try:
                    # Allow int or float
                    if not isinstance(value, (int, float)):
                        errors.append(
                            f"Policy '{source_id}' operating_limits.{field} must be numeric"
                        )
                    elif value < min_val or value > max_val:
                        warnings.append(
                            f"Policy '{source_id}' operating_limits.{field} = {value} "
                            f"is outside recommended range [{min_val}, {max_val}]"
                        )
                except (ValueError, TypeError):
                    errors.append(
                        f"Policy '{source_id}' operating_limits.{field} has invalid value: {value}"
                    )
        
        # Validate backoff relationship
        if "backoff_initial_seconds" in config and "backoff_max_seconds" in config:
            initial = config["backoff_initial_seconds"]
            max_backoff = config["backoff_max_seconds"]
            if initial is not None and max_backoff is not None:
                if initial > max_backoff:
                    errors.append(
                        f"Policy '{source_id}' backoff_initial_seconds ({initial}) "
                        f"cannot exceed backoff_max_seconds ({max_backoff})"
                    )
    
    def _cross_validate(
        self,
        sources: dict[str, Any],
        policies: dict[str, Any],
        sources_errors: list[str],
        policies_errors: list[str],
        warnings: list[str],
    ):
        """Cross-validate sources against policies.
        
        Args:
            sources: Parsed sources dictionary
            policies: Parsed policies dictionary
            sources_errors: List to append source errors to
            policies_errors: List to append policy errors to
            warnings: List to append warnings to
        """
        # Check all enabled sources have policies
        for source_id, config in sources.items():
            if not isinstance(config, dict):
                continue
            
            if config.get("enabled", False):
                if source_id not in policies:
                    policies_errors.append(
                        f"Enabled source '{source_id}' has no corresponding policy entry"
                    )
                else:
                    policy_config = policies[source_id]
                    if not isinstance(policy_config, dict):
                        continue
                    
                    # Verify policy is also enabled and permits collection
                    if not policy_config.get("enabled", False):
                        warnings.append(
                            f"Source '{source_id}' is enabled but policy is disabled"
                        )
                    
                    if policy_config.get("classification") not in ["permitted"]:
                        warnings.append(
                            f"Source '{source_id}' is enabled but policy classification is "
                            f"'{policy_config.get('classification')}' (should be 'permitted')"
                        )
                    
                    if policy_config.get("automation_permission") != "allowed":
                        warnings.append(
                            f"Source '{source_id}' is enabled but automation_permission is "
                            f"'{policy_config.get('automation_permission')}' (should be 'allowed')"
                        )
                    
                    if policy_config.get("redistribution", {}).get("status") == "not_permitted":
                        warnings.append(
                            f"Source '{source_id}' is enabled but redistribution is not permitted"
                        )
        
        # Check for orphaned policies
        for policy_id in policies:
            if policy_id not in sources and not is_excluded_source(policy_id):
                warnings.append(
                    f"Policy '{policy_id}' has no corresponding source configuration"
                )
    
    def _validate_boundaries(
        self,
        sources: dict[str, Any],
        policies: dict[str, Any],
        sources_errors: list[str],
        policies_errors: list[str],
    ):
        """Validate boundary constraints.
        
        Args:
            sources: Parsed sources dictionary
            policies: Parsed policies dictionary
            sources_errors: List to append source errors to
            policies_errors: List to append policy errors to
        """
        # Verify LinkedIn and Naukri are not in sources
        for excluded in EXCLUDED_SOURCES:
            if excluded in sources:
                sources_errors.append(
                    f"Excluded source '{excluded}' found in sources configuration. "
                    f"LinkedIn and Naukri are permanently excluded and cannot be configured."
                )
        
        # Verify LinkedIn and Naukri are not in policies (or are properly excluded)
        for excluded in EXCLUDED_SOURCES:
            if excluded in policies:
                policy_config = policies[excluded]
                if isinstance(policy_config, dict):
                    # If present, must be properly excluded
                    if policy_config.get("classification") != "excluded":
                        policies_errors.append(
                            f"Excluded source '{excluded}' must have classification='excluded'"
                        )
                    if policy_config.get("enabled", False):
                        policies_errors.append(
                            f"Excluded source '{excluded}' cannot be enabled"
                        )
        
        # Verify no policy bypass mechanisms (all enabled sources properly gated)
        for source_id, config in sources.items():
            if not isinstance(config, dict):
                continue
            
            # Enabled sources must have valid, permissive policies
            if config.get("enabled", False):
                if source_id not in policies:
                    continue  # Already caught in cross_validate
                
                policy_config = policies[source_id]
                if not isinstance(policy_config, dict):
                    continue
                
                # This is a critical boundary check - no enabled source should bypass policy
                has_policy_gate = (
                    policy_config.get("classification") == "permitted"
                    and policy_config.get("automation_permission") == "allowed"
                    and policy_config.get("redistribution", {}).get("status") != "not_permitted"
                    and policy_config.get("enabled", False)
                )
                
                if not has_policy_gate:
                    policies_errors.append(
                        f"Policy bypass detected: Source '{source_id}' is enabled but policy "
                        f"does not fully permit collection (classification="
                        f"{policy_config.get('classification')}, automation="
                        f"{policy_config.get('automation_permission')}, redistribution="
                        f"{policy_config.get('redistribution', {}).get('status')}, enabled="
                        f"{policy_config.get('enabled')})"
                    )


def print_report(report: ValidationReport):
    """Print validation report to stdout.
    
    Args:
        report: ValidationReport to print
    """
    print("=" * 70)
    print("Configuration Validation Report")
    print("=" * 70)
    print()
    
    if report.passed:
        print("✓ All validation checks passed")
    else:
        print("✗ Validation FAILED")
    
    print()
    
    # Print sources errors
    if report.sources_errors:
        print(f"Sources Configuration Errors ({len(report.sources_errors)}):")
        print("-" * 70)
        for error in report.sources_errors:
            print(f"  ✗ {error}")
        print()
    else:
        print("✓ Sources configuration is valid")
        print()
    
    # Print policies errors
    if report.policies_errors:
        print(f"Policies Configuration Errors ({len(report.policies_errors)}):")
        print("-" * 70)
        for error in report.policies_errors:
            print(f"  ✗ {error}")
        print()
    else:
        print("✓ Policies configuration is valid")
        print()
    
    # Print warnings
    if report.warnings:
        print(f"Warnings ({len(report.warnings)}):")
        print("-" * 70)
        for warning in report.warnings:
            print(f"  ⚠ {warning}")
        print()
    
    print("=" * 70)
    print(f"Summary: {'PASSED' if report.passed else 'FAILED'}")
    print("=" * 70)


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Validate Global Job Aggregation Platform configuration",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python validate_config.py
  python validate_config.py --sources config/sources.yaml --policies config/policies.yaml
        """,
    )
    parser.add_argument(
        "--sources",
        type=str,
        default="sources.yaml",
        help="Path to sources.yaml (default: sources.yaml)",
    )
    parser.add_argument(
        "--policies",
        type=str,
        default="policies.yaml",
        help="Path to policies.yaml (default: policies.yaml)",
    )
    
    args = parser.parse_args()
    
    # Create validator
    validator = ConfigValidator(
        sources_path=args.sources,
        policies_path=args.policies,
    )
    
    # Run validation
    report = validator.validate_all()
    
    # Print report
    print_report(report)
    
    # Exit with appropriate code
    sys.exit(0 if report.passed else 1)


if __name__ == "__main__":
    main()
