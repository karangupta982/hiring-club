# Extraction Profiles Usage Guide

## Overview

Configuration-defined extraction profiles enable adding new job sources without writing custom adapter code. Field extraction rules are defined in YAML and support multiple strategies: JSONPath, CSS selectors, regex patterns, and literal values.

## Benefits

1. **No Code Changes**: Add new sources by editing YAML configuration
2. **Flexible Strategies**: Mix JSONPath, CSS selectors, regex, and literals
3. **Field Transformations**: Built-in transforms (lower, upper, strip, int, float, bool)
4. **Error Handling**: Graceful fallback with default values
5. **Easy Maintenance**: All extraction logic in one configuration file

## Quick Start

### 1. Define an Extraction Profile

Create or edit `extraction_profiles.yaml`:

```yaml
extraction_profiles:
  my_api_v1:
    profile_id: my_api_v1
    schema_version: "1.0"
    content_type: json  # json, html, xml, or text
    field_extractors:
      source_record_id:
        strategy: jsonpath
        expression: "$.data.id"
        required: true
      
      title:
        strategy: jsonpath
        expression: "$.data.jobTitle"
        required: true
      
      organization:
        strategy: jsonpath
        expression: "$.data.company.name"
        default: null
      
      location:
        strategy: jsonpath
        expression: "$.data.location.city"
        transform: upper
      
      employment_type:
        strategy: jsonpath
        expression: "$.data.type"
        transform: lower
```

### 2. Configure the Source

In `sources.yaml`, reference the profile:

```yaml
sources:
  my_new_source:
    adapter: config_extraction_adapter
    modes:
      - daily
    enabled: true
    extraction_profile: my_api_v1  # Reference the profile ID
    metadata:
      description: "My new API source"
```

### 3. Use the Adapter

```python
from job_aggregator.adapters.yaml_extraction_registry import YamlExtractionProfileRegistry
from job_aggregator.adapters.config_extraction_adapter import ConfigExtractionAdapter

# Load extraction profiles
registry = YamlExtractionProfileRegistry("extraction_profiles.yaml")
profile = registry.get_profile("my_api_v1")

# Create adapter
adapter = ConfigExtractionAdapter(profile, source_id="my_new_source")

# Extract job records
raw_api_response = {
    "data": {
        "id": "12345",
        "jobTitle": "Senior Software Engineer",
        "company": {"name": "Acme Corp"},
        "location": {"city": "san francisco"},
        "type": "FULL_TIME"
    }
}

record = adapter.extract_job_record(
    raw_api_response,
    provenance_base={
        "collection_timestamp": "2024-01-01T00:00:00Z",
        "policy_version": "1.0",
    }
)

print(record.title)  # "Senior Software Engineer"
print(record.location)  # "SAN FRANCISCO" (transformed to upper)
print(record.employment_type)  # "full_time" (transformed to lower)
```

## Extraction Strategies

### JSONPath (for JSON/dict data)

Extract fields from JSON responses using JSONPath expressions:

```yaml
field_extractors:
  title:
    strategy: jsonpath
    expression: "$.data.jobTitle"
  
  nested_field:
    strategy: jsonpath
    expression: "$.response.jobs[0].title"
```

**Common JSONPath patterns:**
- `$.field` - Top-level field
- `$.data.nested.field` - Nested field
- `$.items[0].field` - Array element
- `$..field` - Recursive descent (finds all matching fields)

### CSS Selector (for HTML data)

Extract from HTML using CSS selectors:

```yaml
field_extractors:
  title:
    strategy: css_selector
    expression: ".job-title"
  
  company:
    strategy: css_selector
    expression: "div.company-info > span.name"
```

**Common CSS selector patterns:**
- `.class-name` - By class
- `#id` - By ID
- `tag.class` - Tag with class
- `parent > child` - Direct child
- `a[href]` - Element with attribute

### Regex (for text data)

Extract using regular expressions:

```yaml
field_extractors:
  title:
    strategy: regex
    expression: "Job Title:\\s*(.+?)\\n"
  
  salary:
    strategy: regex
    expression: "\\$([\\d,]+)"
```

**Notes:**
- Use capture groups `()` to extract specific parts
- First capture group is returned
- If no capture groups, the full match is returned

### Literal (constant values)

Use literal values for constant or derived fields:

```yaml
field_extractors:
  collection_source:
    strategy: literal
    expression: "my_source_name"
```

## Field Options

### Required Fields

Mark fields as required (extraction will fail if missing):

```yaml
field_extractors:
  title:
    strategy: jsonpath
    expression: "$.title"
    required: true  # Extraction fails if not found
```

### Default Values

Provide fallback values for optional fields:

```yaml
field_extractors:
  location:
    strategy: jsonpath
    expression: "$.location"
    default: "Remote"  # Used if field not found
```

### Transformations

Apply built-in transformations to extracted values:

```yaml
field_extractors:
  employment_type:
    strategy: jsonpath
    expression: "$.type"
    transform: lower  # Convert to lowercase
```

**Available transforms:**
- `lower` - Convert to lowercase
- `upper` - Convert to uppercase
- `strip` - Remove leading/trailing whitespace
- `int` - Convert to integer
- `float` - Convert to float
- `bool` - Convert to boolean

## Content Types

### JSON

```yaml
content_type: json
```

For REST API responses, structured data. Expects dict or JSON string.

### HTML

```yaml
content_type: html
```

For web scraping. Requires `beautifulsoup4` and uses CSS selectors.

### XML

```yaml
content_type: xml
```

For XML feeds. Requires `beautifulsoup4` and uses CSS selectors.

### Text

```yaml
content_type: text
```

For plain text. Best used with regex extraction.

## Complete Example

Here's a complete extraction profile for a typical job API:

```yaml
extraction_profiles:
  job_board_api_v1:
    profile_id: job_board_api_v1
    schema_version: "1.0"
    content_type: json
    
    field_extractors:
      # Required fields
      source_record_id:
        strategy: jsonpath
        expression: "$.id"
        required: true
      
      title:
        strategy: jsonpath
        expression: "$.title"
        required: true
      
      # Optional fields with defaults
      organization:
        strategy: jsonpath
        expression: "$.company.name"
        default: null
      
      location:
        strategy: jsonpath
        expression: "$.location.display"
        default: "Remote"
      
      canonical_url:
        strategy: jsonpath
        expression: "$.apply_url"
        required: true
      
      description:
        strategy: jsonpath
        expression: "$.description_html"
        default: null
      
      # Transformed fields
      employment_type:
        strategy: jsonpath
        expression: "$.type"
        transform: lower
      
      # Compensation (nested object)
      compensation:
        strategy: jsonpath
        expression: "$.salary"
        default: null
      
      # Constant field
      source_type:
        strategy: literal
        expression: "api"
    
    metadata:
      description: "Job Board API v1 extraction profile"
      api_version: "1.0"
      last_updated: "2024-01-01"
```

## Dependencies

The extraction engine requires optional dependencies based on strategies used:

```bash
# For JSONPath extraction
pip install jsonpath-ng

# For CSS selector extraction (HTML/XML)
pip install beautifulsoup4 lxml
```

Or install all extraction dependencies:

```bash
pip install -e ".[extraction]"
```

## Error Handling

The extraction engine handles errors gracefully:

1. **Missing fields**: Returns `None` or default value
2. **Invalid expressions**: Returns default value if provided, otherwise `None`
3. **Parse errors**: Recorded in `ExtractionResult.errors`
4. **Required field failures**: Raises `InvalidConfigurationError`

Example error handling:

```python
result = engine.extract(profile, raw_data)

if not result.success:
    print(f"Extraction had {len(result.errors)} errors:")
    for error in result.errors:
        print(f"  - {error}")

# Fields are still available (may be None or defaults)
print(f"Extracted fields: {result.fields}")
```

## Best Practices

1. **Mark critical fields as required**: Ensures extraction fails fast for invalid data
2. **Provide sensible defaults**: Makes extraction more resilient
3. **Use specific selectors**: Avoids false matches
4. **Document profiles**: Use metadata to track profile purpose and version
5. **Test with real data**: Validate profiles against actual source responses
6. **Version profiles**: Include version in profile_id for schema changes
7. **Keep transforms simple**: Complex logic should be in custom adapters

## Migration from Custom Adapters

To migrate an existing custom adapter to use extraction profiles:

1. Identify the extraction logic in your adapter
2. Convert field extraction to YAML rules
3. Test the profile with sample data
4. Update source configuration to use `config_extraction_adapter`
5. Remove custom adapter code if no longer needed

## Limitations

1. **Complex transformations**: Limited to built-in transforms
2. **Conditional logic**: Cannot express if/else or complex conditions
3. **Multi-step extraction**: Each field extracted independently
4. **Stateful extraction**: No context sharing between fields

For complex extraction needs, consider writing a custom adapter.
