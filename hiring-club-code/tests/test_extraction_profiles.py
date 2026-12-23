"""Tests for extraction profiles and extraction engine.

Tests cover:
1. ExtractionProfile model validation
2. ExtractionEngine with JSONPath, CSS selectors, regex, and literal strategies
3. YamlExtractionProfileRegistry loading and parsing
4. ConfigExtractionAdapter integration
5. Error handling for missing dependencies and invalid configurations
"""

import json
from pathlib import Path

import pytest

from job_aggregator.adapters.config_extraction_adapter import ConfigExtractionAdapter
from job_aggregator.adapters.yaml_extraction_registry import (
    YamlExtractionProfileRegistry,
)
from job_aggregator.application.extraction_engine import ExtractionEngine
from job_aggregator.domain import InvalidConfigurationError
from job_aggregator.domain.extraction import (
    ExtractionProfile,
    ExtractionStrategy,
    FieldExtractor,
)


class TestExtractionProfileModel:
    """Tests for ExtractionProfile model validation."""
    
    def test_valid_profile(self):
        """Valid extraction profile should be created successfully."""
        profile = ExtractionProfile(
            profile_id="test_profile",
            schema_version="1.0",
            content_type="json",
            field_extractors={
                "title": FieldExtractor(
                    strategy=ExtractionStrategy.JSONPATH,
                    expression="$.title",
                    required=True,
                )
            },
        )
        
        assert profile.profile_id == "test_profile"
        assert profile.schema_version == "1.0"
        assert profile.content_type == "json"
        assert "title" in profile.field_extractors
    
    def test_profile_requires_profile_id(self):
        """Profile without profile_id should raise ValueError."""
        with pytest.raises(ValueError, match="profile_id is required"):
            ExtractionProfile(
                profile_id="",
                schema_version="1.0",
                content_type="json",
                field_extractors={"title": FieldExtractor(
                    strategy=ExtractionStrategy.LITERAL,
                    expression="test",
                )},
            )
    
    def test_profile_requires_field_extractors(self):
        """Profile without field_extractors should raise ValueError."""
        with pytest.raises(ValueError, match="field_extractors cannot be empty"):
            ExtractionProfile(
                profile_id="test",
                schema_version="1.0",
                content_type="json",
                field_extractors={},
            )


class TestFieldExtractor:
    """Tests for FieldExtractor model validation."""
    
    def test_valid_extractor(self):
        """Valid field extractor should be created successfully."""
        extractor = FieldExtractor(
            strategy=ExtractionStrategy.JSONPATH,
            expression="$.data.title",
            required=True,
        )
        
        assert extractor.strategy == ExtractionStrategy.JSONPATH
        assert extractor.expression == "$.data.title"
        assert extractor.required is True
    
    def test_extractor_requires_expression_for_non_literal(self):
        """Extractor without expression for non-literal strategy should fail."""
        with pytest.raises(ValueError, match="expression is required"):
            FieldExtractor(
                strategy=ExtractionStrategy.JSONPATH,
                expression="",
            )
    
    def test_extractor_allows_empty_expression_for_literal(self):
        """Literal strategy should allow empty expression."""
        extractor = FieldExtractor(
            strategy=ExtractionStrategy.LITERAL,
            expression="",
        )
        assert extractor.strategy == ExtractionStrategy.LITERAL


class TestExtractionEngineJsonPath:
    """Tests for ExtractionEngine with JSONPath strategy."""
    
    def test_extract_simple_field(self):
        """Should extract simple field using JSONPath."""
        engine = ExtractionEngine()
        profile = ExtractionProfile(
            profile_id="test",
            schema_version="1.0",
            content_type="json",
            field_extractors={
                "title": FieldExtractor(
                    strategy=ExtractionStrategy.JSONPATH,
                    expression="$.title",
                )
            },
        )
        
        data = {"title": "Software Engineer"}
        result = engine.extract(profile, data)
        
        assert result.success
        assert result.fields["title"] == "Software Engineer"
    
    def test_extract_nested_field(self):
        """Should extract nested field using JSONPath."""
        engine = ExtractionEngine()
        profile = ExtractionProfile(
            profile_id="test",
            schema_version="1.0",
            content_type="json",
            field_extractors={
                "company": FieldExtractor(
                    strategy=ExtractionStrategy.JSONPATH,
                    expression="$.data.company.name",
                )
            },
        )
        
        data = {"data": {"company": {"name": "Acme Corp"}}}
        result = engine.extract(profile, data)
        
        assert result.success
        assert result.fields["company"] == "Acme Corp"
    
    def test_extract_missing_field_with_default(self):
        """Should return default for missing field."""
        engine = ExtractionEngine()
        profile = ExtractionProfile(
            profile_id="test",
            schema_version="1.0",
            content_type="json",
            field_extractors={
                "location": FieldExtractor(
                    strategy=ExtractionStrategy.JSONPATH,
                    expression="$.location",
                    default="Remote",
                )
            },
        )
        
        data = {}
        result = engine.extract(profile, data)
        
        assert result.fields["location"] == "Remote"
    
    def test_extract_with_transform(self):
        """Should apply transform to extracted value."""
        engine = ExtractionEngine()
        profile = ExtractionProfile(
            profile_id="test",
            schema_version="1.0",
            content_type="json",
            field_extractors={
                "type": FieldExtractor(
                    strategy=ExtractionStrategy.JSONPATH,
                    expression="$.employmentType",
                    transform="lower",
                )
            },
        )
        
        data = {"employmentType": "FULL-TIME"}
        result = engine.extract(profile, data)
        
        assert result.fields["type"] == "full-time"


class TestExtractionEngineRegex:
    """Tests for ExtractionEngine with regex strategy."""
    
    def test_extract_with_regex_capture_group(self):
        """Should extract using regex capture group."""
        engine = ExtractionEngine()
        profile = ExtractionProfile(
            profile_id="test",
            schema_version="1.0",
            content_type="text",
            field_extractors={
                "title": FieldExtractor(
                    strategy=ExtractionStrategy.REGEX,
                    expression=r"Job Title:\s*(.+?)\n",
                )
            },
        )
        
        data = "Job Title: Senior Developer\nLocation: NYC"
        result = engine.extract(profile, data)
        
        assert result.fields["title"] == "Senior Developer"
    
    def test_extract_regex_no_match(self):
        """Should return None when regex doesn't match."""
        engine = ExtractionEngine()
        profile = ExtractionProfile(
            profile_id="test",
            schema_version="1.0",
            content_type="text",
            field_extractors={
                "salary": FieldExtractor(
                    strategy=ExtractionStrategy.REGEX,
                    expression=r"Salary:\s*(\$[\d,]+)",
                    default="Not specified",
                )
            },
        )
        
        data = "No salary information"
        result = engine.extract(profile, data)
        
        assert result.fields["salary"] == "Not specified"


class TestExtractionEngineLiteral:
    """Tests for ExtractionEngine with literal strategy."""
    
    def test_extract_literal_value(self):
        """Should use literal value directly."""
        engine = ExtractionEngine()
        profile = ExtractionProfile(
            profile_id="test",
            schema_version="1.0",
            content_type="json",
            field_extractors={
                "source": FieldExtractor(
                    strategy=ExtractionStrategy.LITERAL,
                    expression="example_source",
                )
            },
        )
        
        data = {}
        result = engine.extract(profile, data)
        
        assert result.fields["source"] == "example_source"


class TestExtractionEngineErrorHandling:
    """Tests for ExtractionEngine error handling."""
    
    def test_invalid_json_data(self):
        """Should handle invalid JSON data gracefully."""
        engine = ExtractionEngine()
        profile = ExtractionProfile(
            profile_id="test",
            schema_version="1.0",
            content_type="json",
            field_extractors={
                "title": FieldExtractor(
                    strategy=ExtractionStrategy.JSONPATH,
                    expression="$.title",
                )
            },
        )
        
        result = engine.extract(profile, "invalid json{")
        
        assert not result.success
        assert len(result.errors) > 0
        assert "parse" in result.errors[0].lower()
    
    def test_required_field_missing(self):
        """Should handle missing required field."""
        engine = ExtractionEngine()
        profile = ExtractionProfile(
            profile_id="test",
            schema_version="1.0",
            content_type="json",
            field_extractors={
                "title": FieldExtractor(
                    strategy=ExtractionStrategy.JSONPATH,
                    expression="$.title",
                    required=True,
                )
            },
        )
        
        data = {}
        result = engine.extract(profile, data)
        
        # Required field that doesn't exist returns None
        assert result.fields["title"] is None


class TestYamlExtractionProfileRegistry:
    """Tests for YAML extraction profile registry."""
    
    def test_load_valid_profiles(self, tmp_path):
        """Should load valid extraction profiles from YAML."""
        config = """
extraction_profiles:
  test_profile:
    profile_id: test_profile
    schema_version: "1.0"
    content_type: json
    field_extractors:
      title:
        strategy: jsonpath
        expression: "$.title"
        required: true
"""
        config_path = tmp_path / "extraction_profiles.yaml"
        config_path.write_text(config)
        
        registry = YamlExtractionProfileRegistry(config_path)
        profiles = registry.load_profiles()
        
        assert "test_profile" in profiles
        profile = profiles["test_profile"]
        assert profile.profile_id == "test_profile"
        assert "title" in profile.field_extractors
    
    def test_get_specific_profile(self, tmp_path):
        """Should retrieve specific profile by ID."""
        config = """
extraction_profiles:
  profile_a:
    profile_id: profile_a
    schema_version: "1.0"
    content_type: json
    field_extractors:
      title:
        strategy: jsonpath
        expression: "$.title"
  profile_b:
    profile_id: profile_b
    schema_version: "1.0"
    content_type: html
    field_extractors:
      title:
        strategy: css_selector
        expression: ".title"
"""
        config_path = tmp_path / "extraction_profiles.yaml"
        config_path.write_text(config)
        
        registry = YamlExtractionProfileRegistry(config_path)
        profile = registry.get_profile("profile_b")
        
        assert profile is not None
        assert profile.profile_id == "profile_b"
        assert profile.content_type == "html"
    
    def test_missing_config_file(self, tmp_path):
        """Should raise error for missing config file."""
        config_path = tmp_path / "nonexistent.yaml"
        
        registry = YamlExtractionProfileRegistry(config_path)
        
        with pytest.raises(InvalidConfigurationError, match="not found"):
            registry.load_profiles()
    
    def test_invalid_yaml_syntax(self, tmp_path):
        """Should raise error for invalid YAML syntax."""
        config_path = tmp_path / "invalid.yaml"
        config_path.write_text("invalid: yaml: syntax:")
        
        registry = YamlExtractionProfileRegistry(config_path)
        
        with pytest.raises(InvalidConfigurationError, match="Invalid YAML"):
            registry.load_profiles()
    
    def test_missing_required_fields(self, tmp_path):
        """Should raise error for missing required fields."""
        config = """
extraction_profiles:
  incomplete:
    profile_id: incomplete
    # Missing schema_version and content_type
    field_extractors:
      title:
        strategy: jsonpath
        expression: "$.title"
"""
        config_path = tmp_path / "incomplete.yaml"
        config_path.write_text(config)
        
        registry = YamlExtractionProfileRegistry(config_path)
        
        with pytest.raises(InvalidConfigurationError):
            registry.load_profiles()


class TestConfigExtractionAdapter:
    """Tests for ConfigExtractionAdapter integration."""
    
    def test_extract_job_record(self):
        """Should extract job record using profile."""
        profile = ExtractionProfile(
            profile_id="test",
            schema_version="1.0",
            content_type="json",
            field_extractors={
                "source_record_id": FieldExtractor(
                    strategy=ExtractionStrategy.JSONPATH,
                    expression="$.id",
                    required=True,
                ),
                "title": FieldExtractor(
                    strategy=ExtractionStrategy.JSONPATH,
                    expression="$.title",
                    required=True,
                ),
                "organization": FieldExtractor(
                    strategy=ExtractionStrategy.JSONPATH,
                    expression="$.company",
                ),
            },
        )
        
        adapter = ConfigExtractionAdapter(profile, "test_source")
        
        raw_data = {
            "id": "job123",
            "title": "Backend Engineer",
            "company": "Tech Corp",
        }
        
        record = adapter.extract_job_record(
            raw_data,
            {"collection_timestamp": "2024-01-01T00:00:00Z"}
        )
        
        assert record is not None
        assert record.source_record_id == "job123"
        assert record.title == "Backend Engineer"
        assert record.organization == "Tech Corp"
    
    def test_extract_multiple_records(self):
        """Should extract multiple job records from list."""
        profile = ExtractionProfile(
            profile_id="test",
            schema_version="1.0",
            content_type="json",
            field_extractors={
                "source_record_id": FieldExtractor(
                    strategy=ExtractionStrategy.JSONPATH,
                    expression="$.id",
                    required=True,
                ),
                "title": FieldExtractor(
                    strategy=ExtractionStrategy.JSONPATH,
                    expression="$.title",
                    required=True,
                ),
            },
        )
        
        adapter = ConfigExtractionAdapter(profile, "test_source")
        
        raw_data_list = [
            {"id": "1", "title": "Job 1"},
            {"id": "2", "title": "Job 2"},
            {"id": "3", "title": "Job 3"},
        ]
        
        records = list(adapter.extract_job_records(
            raw_data_list,
            {"collection_timestamp": "2024-01-01T00:00:00Z"}
        ))
        
        assert len(records) == 3
        assert records[0].source_record_id == "1"
        assert records[1].title == "Job 2"
    
    def test_adapter_descriptor(self):
        """Should create proper adapter descriptor."""
        profile = ExtractionProfile(
            profile_id="test",
            schema_version="1.0",
            content_type="json",
            field_extractors={
                "title": FieldExtractor(
                    strategy=ExtractionStrategy.LITERAL,
                    expression="test",
                )
            },
            metadata={"description": "Test profile"},
        )
        
        adapter = ConfigExtractionAdapter(profile, "test_source", "my_adapter")
        
        assert adapter.descriptor.adapter_id == "my_adapter"
        assert adapter.descriptor.source_id == "test_source"
        assert adapter.descriptor.schema_version == "1.0"
        assert adapter.descriptor.description == "Test profile"
