"""YAML-based source and policy registry implementation.

This module provides concrete implementations of SourceRegistry and PolicyRegistry
that load configuration from YAML files. It enforces:

1. Required policy fields (evidence, verification date, automation/redistribution)
2. Fixed excluded entries for LinkedIn and Naukri
3. Versioned schema validation
4. Configuration-driven extraction profiles

The registries are read-only and reload from disk on each load_* call.
"""

from datetime import date, datetime
from pathlib import Path
from typing import Any

import yaml

from job_aggregator.domain import (
    EXCLUDED_SOURCES,
    AccessMethod,
    AccessPolicy,
    AutomationPermission,
    CollectionMode,
    InvalidConfigurationError,
    OperatingLimits,
    PolicyClassification,
    PolicyDecision,
    PolicyEvidence,
    PolicyOutcome,
    RedistributionPolicy,
    RedistributionStatus,
    ReasonCode,
    SourceDefinition,
    enforce_exclusion,
    is_excluded_source,
    is_policy_permitted,
    validate_policy_evidence,
    validate_source_id,
)


class YamlSourceRegistry:
    """YAML-based source registry implementation.

    Loads source configuration from a YAML file with the structure:
    ```yaml
    sources:
      source_id:
        adapter: adapter_id
        modes: [daily, monthly, company_ats, on_demand]
        enabled: true
        extraction_profile: profile_name  # optional
        metadata: {}  # optional
    ```
    """

    def __init__(self, config_path: Path | str):
        """Initialize the registry with a configuration file path.

        Args:
            config_path: Path to the YAML configuration file
        """
        self.config_path = Path(config_path)

    def load_sources(self) -> dict[str, SourceDefinition]:
        """Load all configured sources from YAML.

        Returns:
            Dictionary mapping source_id to SourceDefinition

        Raises:
            InvalidConfigurationError: If configuration is invalid or missing
        """
        if not self.config_path.exists():
            raise InvalidConfigurationError(
                f"Source configuration not found: {self.config_path}"
            )

        try:
            with self.config_path.open("r", encoding="utf-8") as f:
                config = yaml.safe_load(f)
        except yaml.YAMLError as e:
            raise InvalidConfigurationError(
                f"Invalid YAML in source configuration: {e}"
            ) from e

        if not config or "sources" not in config:
            raise InvalidConfigurationError(
                "Source configuration must contain 'sources' key"
            )

        sources = {}
        for source_id, source_config in config["sources"].items():
            try:
                validate_source_id(source_id)
                source = self._parse_source(source_id, source_config)
                sources[source_id] = source
            except (ValueError, KeyError, TypeError) as e:
                raise InvalidConfigurationError(
                    f"Invalid source configuration for '{source_id}': {e}"
                ) from e

        return sources

    def get_source(self, source_id: str) -> SourceDefinition | None:
        """Get a specific source by ID.

        Args:
            source_id: The source identifier

        Returns:
            SourceDefinition if found, None otherwise
        """
        sources = self.load_sources()
        return sources.get(source_id)

    def _parse_source(
        self, source_id: str, config: dict[str, Any]
    ) -> SourceDefinition:
        """Parse a source configuration entry.

        Args:
            source_id: The source identifier
            config: Source configuration dictionary

        Returns:
            SourceDefinition

        Raises:
            ValueError: If required fields are missing or invalid
        """
        if "adapter" not in config:
            raise ValueError("Missing required field: adapter")
        if "modes" not in config:
            raise ValueError("Missing required field: modes")
        if "enabled" not in config:
            raise ValueError("Missing required field: enabled")

        # Parse modes
        try:
            modes = tuple(CollectionMode(mode) for mode in config["modes"])
        except ValueError as e:
            raise ValueError(f"Invalid collection mode: {e}") from e

        return SourceDefinition(
            source_id=source_id,
            adapter_id=config["adapter"],
            modes=modes,
            enabled=bool(config["enabled"]),
            extraction_profile=config.get("extraction_profile"),
            metadata=config.get("metadata", {}),
        )


class YamlPolicyRegistry:
    """YAML-based policy registry implementation.

    Loads access policies from a YAML file with the structure:
    ```yaml
    policies:
      source_id:
        classification: permitted|disabled|excluded|unverified
        access_method: public_api|public_rss|open_data|public_ats|permitted_browser
        automation_permission: allowed|denied|conditional
        redistribution:
          status: allowed|allowed_with_attribution|not_permitted|conditional
          allowed_fields: [field1, field2, ...]  # optional
          attribution_text: "..."  # optional
          attribution_url: "..."  # optional
          license: "..."  # optional
          obligations: [obligation1, ...]  # optional
        evidence:
          url: "https://..."  # optional but recommended
          verified_at: "YYYY-MM-DD"
          verified_by: "reviewer-id"
          expiry_date: "YYYY-MM-DD"  # optional
          notes: "..."  # optional
        operating_limits:
          requests_per_minute: 30  # optional
          max_pages: 20  # optional
          max_records: 1000  # optional
          concurrency: 1
          retry_count: 3
          backoff_initial_seconds: 2.0
          backoff_max_seconds: 30.0
          timeout_seconds: 30.0
        enabled: true
        policy_version: "v1.0"
    ```

    LinkedIn and Naukri are automatically added as excluded sources and cannot
    be overridden.
    """

    def __init__(self, config_path: Path | str, schema_version: str = "1.0"):
        """Initialize the registry with a configuration file path.

        Args:
            config_path: Path to the YAML configuration file
            schema_version: Policy schema version for validation
        """
        self.config_path = Path(config_path)
        self.schema_version = schema_version

    def load_policies(self) -> dict[str, AccessPolicy]:
        """Load all access policies from YAML.

        LinkedIn and Naukri are automatically included as excluded sources.

        Returns:
            Dictionary mapping source_id to AccessPolicy

        Raises:
            InvalidConfigurationError: If configuration is invalid or missing
        """
        if not self.config_path.exists():
            raise InvalidConfigurationError(
                f"Policy configuration not found: {self.config_path}"
            )

        try:
            with self.config_path.open("r", encoding="utf-8") as f:
                config = yaml.safe_load(f)
        except yaml.YAMLError as e:
            raise InvalidConfigurationError(
                f"Invalid YAML in policy configuration: {e}"
            ) from e

        if not config or "policies" not in config:
            raise InvalidConfigurationError(
                "Policy configuration must contain 'policies' key"
            )

        policies = {}

        # Parse configured policies
        for source_id, policy_config in config["policies"].items():
            try:
                validate_source_id(source_id)

                # Prevent overriding excluded sources
                if is_excluded_source(source_id):
                    raise InvalidConfigurationError(
                        f"Cannot configure policy for excluded source: {source_id}"
                    )

                policy = self._parse_policy(source_id, policy_config)
                policies[source_id] = policy
            except (ValueError, KeyError, TypeError) as e:
                raise InvalidConfigurationError(
                    f"Invalid policy configuration for '{source_id}': {e}"
                ) from e

        # Add fixed excluded sources
        policies.update(self._create_excluded_policies())

        return policies

    def get_policy(self, source_id: str) -> AccessPolicy | None:
        """Get access policy for a specific source.

        Args:
            source_id: The source identifier

        Returns:
            AccessPolicy if found, None otherwise
        """
        policies = self.load_policies()
        return policies.get(source_id)

    def evaluate(self, source_id: str, policy: AccessPolicy) -> PolicyDecision:
        """Evaluate whether a source is permitted for collection.

        Checks:
        1. Excluded sources (LinkedIn, Naukri) are always blocked
        2. Classification must be PERMITTED
        3. Automation must be ALLOWED
        4. Redistribution must not be NOT_PERMITTED
        5. Policy must be enabled
        6. Evidence must be valid

        Args:
            source_id: The source identifier
            policy: The access policy to evaluate

        Returns:
            PolicyDecision with permit/skip/exclude/block outcome
        """
        # Check excluded sources first
        if is_excluded_source(source_id):
            return PolicyDecision(
                source_id=source_id,
                outcome=PolicyOutcome.EXCLUDE,
                reason_code=ReasonCode.EXCLUDED_SOURCE,
                policy_version=policy.policy_version,
                evidence_reference=None,
            )

        # Check if policy permits collection
        if not is_policy_permitted(policy):
            # Determine specific reason
            if policy.classification != PolicyClassification.PERMITTED:
                reason = ReasonCode.POLICY_NOT_PERMITTED
            elif policy.automation_permission != AutomationPermission.ALLOWED:
                reason = ReasonCode.AUTOMATION_DENIED
            elif policy.redistribution.status == RedistributionStatus.NOT_PERMITTED:
                reason = ReasonCode.REDISTRIBUTION_DENIED
            elif not policy.enabled:
                reason = ReasonCode.POLICY_DISABLED
            else:
                reason = ReasonCode.POLICY_NOT_PERMITTED

            return PolicyDecision(
                source_id=source_id,
                outcome=PolicyOutcome.SKIP,
                reason_code=reason,
                policy_version=policy.policy_version,
                evidence_reference=policy.evidence.url,
            )

        # Validate evidence
        evidence_errors = validate_policy_evidence(policy)
        if evidence_errors:
            return PolicyDecision(
                source_id=source_id,
                outcome=PolicyOutcome.SKIP,
                reason_code=ReasonCode.EVIDENCE_INVALID,
                policy_version=policy.policy_version,
                evidence_reference=policy.evidence.url,
            )

        # Policy permits collection
        return PolicyDecision(
            source_id=source_id,
            outcome=PolicyOutcome.PERMIT,
            reason_code=ReasonCode.PERMITTED,
            policy_version=policy.policy_version,
            evidence_reference=policy.evidence.url,
        )

    def _parse_policy(
        self, source_id: str, config: dict[str, Any]
    ) -> AccessPolicy:
        """Parse a policy configuration entry.

        Args:
            source_id: The source identifier
            config: Policy configuration dictionary

        Returns:
            AccessPolicy

        Raises:
            ValueError: If required fields are missing or invalid
        """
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
                raise ValueError(f"Missing required field: {field}")

        # Parse classification
        try:
            classification = PolicyClassification(config["classification"])
        except ValueError as e:
            raise ValueError(f"Invalid classification: {e}") from e

        # Parse access method
        try:
            access_method = AccessMethod(config["access_method"])
        except ValueError as e:
            raise ValueError(f"Invalid access_method: {e}") from e

        # Parse automation permission
        try:
            automation_permission = AutomationPermission(
                config["automation_permission"]
            )
        except ValueError as e:
            raise ValueError(f"Invalid automation_permission: {e}") from e

        # Parse redistribution policy
        redistribution = self._parse_redistribution(config["redistribution"])

        # Parse evidence
        evidence = self._parse_evidence(config["evidence"])

        # Parse operating limits
        operating_limits = self._parse_operating_limits(config["operating_limits"])

        return AccessPolicy(
            source_id=source_id,
            classification=classification,
            access_method=access_method,
            automation_permission=automation_permission,
            redistribution=redistribution,
            evidence=evidence,
            operating_limits=operating_limits,
            enabled=bool(config["enabled"]),
            policy_version=str(config["policy_version"]),
        )

    def _parse_redistribution(
        self, config: dict[str, Any]
    ) -> RedistributionPolicy:
        """Parse redistribution policy configuration.

        Args:
            config: Redistribution configuration dictionary

        Returns:
            RedistributionPolicy

        Raises:
            ValueError: If required fields are missing or invalid
        """
        if "status" not in config:
            raise ValueError("redistribution.status is required")

        try:
            status = RedistributionStatus(config["status"])
        except ValueError as e:
            raise ValueError(f"Invalid redistribution.status: {e}") from e

        allowed_fields = config.get("allowed_fields")
        if allowed_fields is not None:
            allowed_fields = tuple(allowed_fields)

        obligations = config.get("obligations", [])
        if not isinstance(obligations, list):
            raise ValueError("redistribution.obligations must be a list")

        return RedistributionPolicy(
            status=status,
            allowed_fields=allowed_fields,
            attribution_text=config.get("attribution_text"),
            attribution_url=config.get("attribution_url"),
            license=config.get("license"),
            obligations=tuple(obligations),
        )

    def _parse_evidence(self, config: dict[str, Any]) -> PolicyEvidence:
        """Parse policy evidence configuration.

        Args:
            config: Evidence configuration dictionary

        Returns:
            PolicyEvidence

        Raises:
            ValueError: If required fields are missing or invalid
        """
        required_fields = ["verified_at", "verified_by"]
        for field in required_fields:
            if field not in config:
                raise ValueError(f"evidence.{field} is required")

        # Parse verified_at date
        try:
            if isinstance(config["verified_at"], date):
                verified_at = config["verified_at"]
            elif isinstance(config["verified_at"], str):
                verified_at = datetime.strptime(
                    config["verified_at"], "%Y-%m-%d"
                ).date()
            else:
                raise ValueError("verified_at must be a date or YYYY-MM-DD string")
        except (ValueError, TypeError) as e:
            raise ValueError(f"Invalid evidence.verified_at: {e}") from e

        # Parse optional expiry_date
        expiry_date = None
        if "expiry_date" in config and config["expiry_date"] is not None:
            try:
                if isinstance(config["expiry_date"], date):
                    expiry_date = config["expiry_date"]
                elif isinstance(config["expiry_date"], str):
                    expiry_date = datetime.strptime(
                        config["expiry_date"], "%Y-%m-%d"
                    ).date()
                else:
                    raise ValueError(
                        "expiry_date must be a date or YYYY-MM-DD string"
                    )
            except (ValueError, TypeError) as e:
                raise ValueError(f"Invalid evidence.expiry_date: {e}") from e

        return PolicyEvidence(
            url=config.get("url"),
            verified_at=verified_at,
            verified_by=str(config["verified_by"]),
            expiry_date=expiry_date,
            notes=config.get("notes"),
        )

    def _parse_operating_limits(
        self, config: dict[str, Any]
    ) -> OperatingLimits:
        """Parse operating limits configuration.

        Args:
            config: Operating limits configuration dictionary

        Returns:
            OperatingLimits

        Raises:
            ValueError: If values are invalid
        """
        # All fields are optional with defaults
        return OperatingLimits(
            requests_per_minute=config.get("requests_per_minute"),
            max_pages=config.get("max_pages"),
            max_records=config.get("max_records"),
            concurrency=int(config.get("concurrency", 1)),
            retry_count=int(config.get("retry_count", 3)),
            backoff_initial_seconds=float(
                config.get("backoff_initial_seconds", 2.0)
            ),
            backoff_max_seconds=float(config.get("backoff_max_seconds", 30.0)),
            timeout_seconds=float(config.get("timeout_seconds", 30.0)),
        )

    def _create_excluded_policies(self) -> dict[str, AccessPolicy]:
        """Create fixed excluded policies for LinkedIn and Naukri.

        These policies are non-overridable and always block collection.

        Returns:
            Dictionary mapping excluded source IDs to AccessPolicy
        """
        excluded_policies = {}

        for source_id in EXCLUDED_SOURCES:
            # Create a minimal excluded policy
            policy = AccessPolicy(
                source_id=source_id,
                classification=PolicyClassification.EXCLUDED,
                access_method=AccessMethod.PUBLIC_API,  # Placeholder
                automation_permission=AutomationPermission.DENIED,
                redistribution=RedistributionPolicy(
                    status=RedistributionStatus.NOT_PERMITTED
                ),
                evidence=PolicyEvidence(
                    url=None,
                    verified_at=date(2024, 1, 1),
                    verified_by="system",
                    notes=f"{source_id} is excluded from collection by policy",
                ),
                operating_limits=OperatingLimits(),
                enabled=False,
                policy_version=self.schema_version,
            )
            excluded_policies[source_id] = policy

        return excluded_policies
