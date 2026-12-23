"""Field extraction engine implementation.

This module provides the ExtractionEngine that applies ExtractionProfiles
to raw source data using JSONPath, CSS selectors, and regex patterns.

Supported strategies:
- JSONPath: Extract from JSON/dict structures using JSONPath expressions
- CSS Selector: Extract from HTML using CSS selectors
- Regex: Extract using regular expression patterns
- Literal: Use a literal value (no extraction)
"""

import json
import re
from typing import Any

from job_aggregator.domain.extraction import (
    ExtractionProfile,
    ExtractionResult,
    ExtractionStrategy,
    FieldExtractor,
)


class ExtractionEngine:
    """Applies extraction profiles to raw source data.
    
    The engine supports multiple extraction strategies and handles errors gracefully,
    allowing extraction to continue even if individual fields fail.
    """
    
    def __init__(self):
        """Initialize the extraction engine."""
        self._jsonpath_available = False
        self._beautifulsoup_available = False
        
        # Try importing optional dependencies
        try:
            import jsonpath_ng  # noqa: F401
            self._jsonpath_available = True
        except ImportError:
            pass
            
        try:
            import bs4  # noqa: F401
            self._beautifulsoup_available = True
        except ImportError:
            pass
    
    def extract(
        self,
        profile: ExtractionProfile,
        raw_data: Any
    ) -> ExtractionResult:
        """Extract fields from raw data using the given profile.
        
        Args:
            profile: Extraction profile defining field extraction rules
            raw_data: Raw source data (JSON string, HTML string, dict, etc.)
            
        Returns:
            ExtractionResult with extracted fields and any errors
        """
        fields = {}
        errors = []
        
        # Parse raw data based on content type
        try:
            parsed_data = self._parse_data(raw_data, profile.content_type)
        except Exception as e:
            errors.append(f"Failed to parse {profile.content_type} data: {e}")
            return ExtractionResult(fields={}, errors=errors)
        
        # Extract each field
        for field_name, extractor in profile.field_extractors.items():
            try:
                value = self._extract_field(
                    field_name,
                    extractor,
                    parsed_data,
                    profile.content_type
                )
                fields[field_name] = value
            except Exception as e:
                error_msg = f"Failed to extract field '{field_name}': {e}"
                errors.append(error_msg)
                
                # Use default if available, otherwise fail if required
                if extractor.default is not None:
                    fields[field_name] = extractor.default
                elif extractor.required:
                    # Required field failed - keep error
                    fields[field_name] = None
                else:
                    # Optional field failed - use None
                    fields[field_name] = None
        
        return ExtractionResult(fields=fields, errors=errors)
    
    def _parse_data(self, raw_data: Any, content_type: str) -> Any:
        """Parse raw data into a structure suitable for extraction.
        
        Args:
            raw_data: Raw source data
            content_type: Content type (json, html, xml, text)
            
        Returns:
            Parsed data structure
            
        Raises:
            ValueError: If parsing fails
        """
        if content_type == "json":
            if isinstance(raw_data, (dict, list)):
                return raw_data
            elif isinstance(raw_data, str):
                return json.loads(raw_data)
            else:
                raise ValueError(f"Cannot parse JSON from {type(raw_data)}")
                
        elif content_type in ("html", "xml"):
            if not self._beautifulsoup_available:
                raise ValueError(
                    f"{content_type} extraction requires beautifulsoup4. "
                    "Install with: pip install beautifulsoup4"
                )
            
            from bs4 import BeautifulSoup
            
            if isinstance(raw_data, str):
                parser = "html.parser" if content_type == "html" else "xml"
                return BeautifulSoup(raw_data, parser)
            else:
                raise ValueError(f"Cannot parse {content_type} from {type(raw_data)}")
                
        elif content_type == "text":
            if isinstance(raw_data, str):
                return raw_data
            else:
                return str(raw_data)
        
        else:
            raise ValueError(f"Unsupported content type: {content_type}")
    
    def _extract_field(
        self,
        field_name: str,
        extractor: FieldExtractor,
        parsed_data: Any,
        content_type: str
    ) -> Any:
        """Extract a single field using the specified strategy.
        
        Args:
            field_name: Name of the field being extracted
            extractor: Field extractor configuration
            parsed_data: Parsed source data
            content_type: Content type
            
        Returns:
            Extracted value (or default if extraction fails)
            
        Raises:
            ValueError: If extraction fails and no default is available
        """
        try:
            if extractor.strategy == ExtractionStrategy.JSONPATH:
                value = self._extract_jsonpath(extractor.expression, parsed_data)
                
            elif extractor.strategy == ExtractionStrategy.CSS_SELECTOR:
                value = self._extract_css(extractor.expression, parsed_data)
                
            elif extractor.strategy == ExtractionStrategy.REGEX:
                value = self._extract_regex(extractor.expression, parsed_data)
                
            elif extractor.strategy == ExtractionStrategy.LITERAL:
                value = extractor.expression
                
            else:
                raise ValueError(f"Unsupported strategy: {extractor.strategy}")
            
            # If value is None and default is available, use default
            if value is None and extractor.default is not None:
                return extractor.default
            
            # Apply transformation if specified
            if extractor.transform and value is not None:
                value = self._apply_transform(extractor.transform, value)
            
            return value
            
        except Exception as e:
            if extractor.default is not None:
                return extractor.default
            raise ValueError(f"Extraction failed: {e}") from e
    
    def _extract_jsonpath(self, expression: str, data: Any) -> Any:
        """Extract value using JSONPath expression.
        
        Args:
            expression: JSONPath expression (e.g., "$.data.title")
            data: Parsed JSON data (dict or list)
            
        Returns:
            Extracted value or None if not found
            
        Raises:
            ValueError: If jsonpath_ng is not available or extraction fails
        """
        if not self._jsonpath_available:
            raise ValueError(
                "JSONPath extraction requires jsonpath-ng. "
                "Install with: pip install jsonpath-ng"
            )
        
        from jsonpath_ng import parse
        
        jsonpath_expr = parse(expression)
        matches = jsonpath_expr.find(data)
        
        if not matches:
            return None
        
        # Return first match value
        return matches[0].value
    
    def _extract_css(self, selector: str, data: Any) -> Any:
        """Extract value using CSS selector.
        
        Args:
            selector: CSS selector (e.g., ".job-title")
            data: BeautifulSoup parsed HTML
            
        Returns:
            Extracted text content or None if not found
            
        Raises:
            ValueError: If beautifulsoup4 is not available or extraction fails
        """
        if not self._beautifulsoup_available:
            raise ValueError(
                "CSS selector extraction requires beautifulsoup4. "
                "Install with: pip install beautifulsoup4"
            )
        
        element = data.select_one(selector)
        if element is None:
            return None
        
        return element.get_text(strip=True)
    
    def _extract_regex(self, pattern: str, data: Any) -> Any:
        """Extract value using regular expression.
        
        Args:
            pattern: Regex pattern
            data: Text data to search
            
        Returns:
            First capture group or full match if no groups, None if no match
            
        Raises:
            ValueError: If regex compilation or matching fails
        """
        if not isinstance(data, str):
            data = str(data)
        
        match = re.search(pattern, data)
        if not match:
            return None
        
        # Return first group if available, otherwise full match
        if match.groups():
            return match.group(1)
        return match.group(0)
    
    def _apply_transform(self, transform_name: str, value: Any) -> Any:
        """Apply a named transformation to a value.
        
        Args:
            transform_name: Name of the transformation
            value: Value to transform
            
        Returns:
            Transformed value
            
        Raises:
            ValueError: If transformation is not supported
        """
        transforms = {
            "lower": lambda v: str(v).lower(),
            "upper": lambda v: str(v).upper(),
            "strip": lambda v: str(v).strip(),
            "int": lambda v: int(v),
            "float": lambda v: float(v),
            "bool": lambda v: bool(v),
        }
        
        if transform_name not in transforms:
            raise ValueError(f"Unsupported transform: {transform_name}")
        
        return transforms[transform_name](value)
