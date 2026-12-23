"""YAML-based extraction profile registry.

This module provides a registry for loading extraction profiles from YAML configuration.
Profiles define field extraction rules without requiring adapter code changes.
"""

from pathlib import Path
from typing import Any

import yaml

from job_aggregator.domain.exceptions import InvalidConfigurationError
from job_aggregator.domain.extraction import (
    ExtractionProfile,
    ExtractionStrategy,
    FieldExtractor,
)


class YamlExtractionProfileRegistry:
    """YAML-based extraction profile registry.
    
    Loads extraction profiles from a YAML file with the structure:
    ```yaml
    extraction_profiles:
      profile_id:
        profile_id: profile_id
        schema_version: "1.0"
        content_type: json|html|xml|text
        field_extractors:
          field_name:
            strategy: jsonpath|css_selector|regex|literal
            expression: "..."
            default: null  # optional
            required: false  # optional
            transform: transform_name  # optional
        metadata:  # optional
          description: "..."
    ```
    """
    
    def __init__(self, config_path: Path | str):
        """Initialize the registry with a configuration file path.
        
        Args:
            config_path: Path to the YAML configuration file
        """
        self.config_path = Path(config_path)
        self._profiles: dict[str, ExtractionProfile] | None = None
    
    def load_profiles(self) -> dict[str, ExtractionProfile]:
        """Load all extraction profiles from YAML.
        
        Returns:
            Dictionary mapping profile_id to ExtractionProfile
            
        Raises:
            InvalidConfigurationError: If configuration is invalid or missing
        """
        if not self.config_path.exists():
            raise InvalidConfigurationError(
                f"Extraction profile configuration not found: {self.config_path}"
            )
        
        try:
            with self.config_path.open("r", encoding="utf-8") as f:
                config = yaml.safe_load(f)
        except yaml.YAMLError as e:
            raise InvalidConfigurationError(
                f"Invalid YAML in extraction profile configuration: {e}"
            ) from e
        
        if not config or "extraction_profiles" not in config:
            raise InvalidConfigurationError(
                "Configuration must contain 'extraction_profiles' key"
            )
        
        profiles = {}
        for profile_id, profile_config in config["extraction_profiles"].items():
            try:
                profile = self._parse_profile(profile_id, profile_config)
                profiles[profile_id] = profile
            except (ValueError, KeyError, TypeError) as e:
                raise InvalidConfigurationError(
                    f"Invalid extraction profile '{profile_id}': {e}"
                ) from e
        
        self._profiles = profiles
        return profiles
    
    def get_profile(self, profile_id: str) -> ExtractionProfile | None:
        """Get a specific extraction profile by ID.
        
        Args:
            profile_id: The profile identifier
            
        Returns:
            ExtractionProfile if found, None otherwise
        """
        if self._profiles is None:
            self.load_profiles()
        
        return self._profiles.get(profile_id) if self._profiles else None
    
    def _parse_profile(
        self,
        profile_id: str,
        config: dict[str, Any]
    ) -> ExtractionProfile:
        """Parse an extraction profile configuration entry.
        
        Args:
            profile_id: The profile identifier
            config: Profile configuration dictionary
            
        Returns:
            ExtractionProfile
            
        Raises:
            ValueError: If required fields are missing or invalid
        """
        # Validate required fields
        if "schema_version" not in config:
            raise ValueError("Missing required field: schema_version")
        if "content_type" not in config:
            raise ValueError("Missing required field: content_type")
        if "field_extractors" not in config:
            raise ValueError("Missing required field: field_extractors")
        
        # Validate content type
        valid_content_types = {"json", "html", "xml", "text"}
        content_type = config["content_type"]
        if content_type not in valid_content_types:
            raise ValueError(
                f"Invalid content_type '{content_type}'. "
                f"Must be one of: {', '.join(valid_content_types)}"
            )
        
        # Parse field extractors
        field_extractors = {}
        for field_name, extractor_config in config["field_extractors"].items():
            try:
                extractor = self._parse_field_extractor(field_name, extractor_config)
                field_extractors[field_name] = extractor
            except (ValueError, KeyError, TypeError) as e:
                raise ValueError(
                    f"Invalid field extractor '{field_name}': {e}"
                ) from e
        
        return ExtractionProfile(
            profile_id=profile_id,
            schema_version=str(config["schema_version"]),
            content_type=content_type,
            field_extractors=field_extractors,
            metadata=config.get("metadata", {}),
        )
    
    def _parse_field_extractor(
        self,
        field_name: str,
        config: dict[str, Any]
    ) -> FieldExtractor:
        """Parse a field extractor configuration entry.
        
        Args:
            field_name: The field name
            config: Field extractor configuration dictionary
            
        Returns:
            FieldExtractor
            
        Raises:
            ValueError: If required fields are missing or invalid
        """
        if "strategy" not in config:
            raise ValueError("Missing required field: strategy")
        if "expression" not in config:
            raise ValueError("Missing required field: expression")
        
        # Parse strategy
        try:
            strategy = ExtractionStrategy(config["strategy"])
        except ValueError as e:
            raise ValueError(f"Invalid strategy: {e}") from e
        
        return FieldExtractor(
            strategy=strategy,
            expression=str(config["expression"]),
            default=config.get("default"),
            required=bool(config.get("required", False)),
            transform=config.get("transform"),
        )
