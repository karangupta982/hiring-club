"""Extraction profile models and field extraction engine.

This module defines:
1. ExtractionProfile - configuration-driven field extraction rules
2. ExtractionEngine - applies extraction rules to raw data
3. Support for JSONPath, CSS selectors, and regex patterns

Extraction profiles enable adapters to be customized via YAML without code changes.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Literal


class ExtractionStrategy(str, Enum):
    """Strategy for field extraction."""
    
    JSONPATH = "jsonpath"
    CSS_SELECTOR = "css_selector"
    REGEX = "regex"
    LITERAL = "literal"


@dataclass(frozen=True)
class FieldExtractor:
    """Single field extraction rule.
    
    Defines how to extract one field from raw source data using a specific
    strategy (JSONPath, CSS selector, regex, or literal value).
    """
    
    strategy: ExtractionStrategy
    expression: str
    default: Any | None = None
    required: bool = False
    transform: str | None = None  # Optional transformation function name
    
    def __post_init__(self):
        """Validate extractor configuration."""
        if not self.expression and self.strategy != ExtractionStrategy.LITERAL:
            raise ValueError(
                f"expression is required for strategy {self.strategy}"
            )


@dataclass(frozen=True)
class ExtractionProfile:
    """Configuration-driven field extraction profile.
    
    Defines how to extract normalized job fields from raw source data.
    Each field maps to a FieldExtractor that specifies the extraction strategy.
    
    Example YAML configuration:
    ```yaml
    extraction_profiles:
      example_profile_v1:
        profile_id: example_profile_v1
        schema_version: "1.0"
        content_type: json
        field_extractors:
          title:
            strategy: jsonpath
            expression: "$.data.jobTitle"
            required: true
          location:
            strategy: jsonpath
            expression: "$.data.location.city"
            default: null
          description:
            strategy: jsonpath
            expression: "$.data.description"
    ```
    """
    
    profile_id: str
    schema_version: str
    content_type: Literal["json", "html", "xml", "text"]
    field_extractors: dict[str, FieldExtractor]
    metadata: dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        """Validate profile configuration."""
        if not self.profile_id:
            raise ValueError("profile_id is required")
        if not self.schema_version:
            raise ValueError("schema_version is required")
        if not self.field_extractors:
            raise ValueError("field_extractors cannot be empty")


@dataclass(frozen=True)
class ExtractionResult:
    """Result of field extraction operation.
    
    Contains extracted field values and any errors encountered during extraction.
    """
    
    fields: dict[str, Any]
    errors: list[str] = field(default_factory=list)
    
    @property
    def success(self) -> bool:
        """Whether extraction succeeded without errors."""
        return len(self.errors) == 0
