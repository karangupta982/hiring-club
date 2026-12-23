# Extraction Profiles Architecture

## System Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                     Configuration Layer                          │
├─────────────────────────────────────────────────────────────────┤
│  sources.yaml            extraction_profiles.yaml                │
│  ┌──────────────┐        ┌────────────────────────────┐        │
│  │ my_source:   │        │ my_profile:                 │        │
│  │   adapter:   │───────▶│   content_type: json        │        │
│  │   extraction_│        │   field_extractors:         │        │
│  │   profile:   │        │     title:                  │        │
│  │   my_profile │        │       strategy: jsonpath    │        │
│  └──────────────┘        │       expression: "$.title" │        │
│                           └────────────────────────────┘        │
└─────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────┐
│                      Registry Layer                              │
├─────────────────────────────────────────────────────────────────┤
│  YamlSourceRegistry              YamlExtractionProfileRegistry  │
│  ┌──────────────────┐            ┌──────────────────────┐      │
│  │ load_sources()   │            │ load_profiles()       │      │
│  │ get_source(id)   │            │ get_profile(id)       │      │
│  └──────────────────┘            └──────────────────────┘      │
└─────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────┐
│                      Adapter Layer                               │
├─────────────────────────────────────────────────────────────────┤
│              ConfigExtractionAdapter                             │
│  ┌──────────────────────────────────────────────────┐          │
│  │ - extraction_profile: ExtractionProfile          │          │
│  │ - extraction_engine: ExtractionEngine            │          │
│  │                                                   │          │
│  │ extract_job_record(raw_data)                     │          │
│  │   └─▶ engine.extract(profile, raw_data)          │          │
│  │        └─▶ JobRecord                              │          │
│  └──────────────────────────────────────────────────┘          │
└─────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────┐
│                   Extraction Engine Layer                        │
├─────────────────────────────────────────────────────────────────┤
│                    ExtractionEngine                              │
│  ┌──────────────────────────────────────────────────┐          │
│  │ extract(profile, raw_data) → ExtractionResult    │          │
│  │   │                                               │          │
│  │   ├─▶ _parse_data(content_type)                  │          │
│  │   │                                               │          │
│  │   └─▶ for each field_extractor:                  │          │
│  │        ├─▶ _extract_jsonpath()                   │          │
│  │        ├─▶ _extract_css()                        │          │
│  │        ├─▶ _extract_regex()                      │          │
│  │        └─▶ _apply_transform()                    │          │
│  └──────────────────────────────────────────────────┘          │
└─────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────┐
│                      Domain Layer                                │
├─────────────────────────────────────────────────────────────────┤
│  ExtractionProfile           JobRecord                           │
│  ┌──────────────────┐       ┌──────────────────────┐           │
│  │ profile_id       │       │ source_record_id      │           │
│  │ schema_version   │       │ title                 │           │
│  │ content_type     │       │ organization          │           │
│  │ field_extractors │──────▶│ location              │           │
│  │ metadata         │       │ canonical_url         │           │
│  └──────────────────┘       │ description           │           │
│                              │ provenance            │           │
│                              │ source_data           │           │
│                              └──────────────────────┘           │
└─────────────────────────────────────────────────────────────────┘
```

## Data Flow

```
1. Configuration
   sources.yaml defines source with extraction_profile reference
   extraction_profiles.yaml defines field extraction rules
                     ↓
2. Registry Loading
   YamlSourceRegistry loads SourceDefinition
   YamlExtractionProfileRegistry loads ExtractionProfile
                     ↓
3. Adapter Creation
   ConfigExtractionAdapter created with profile
   ExtractionEngine initialized
                     ↓
4. Data Collection
   Raw source data fetched (JSON/HTML/XML/text)
                     ↓
5. Extraction
   ExtractionEngine.extract(profile, raw_data)
     ↓
   Parse data by content_type
     ↓
   For each field_extractor:
     - Apply extraction strategy (JSONPath/CSS/regex/literal)
     - Handle errors, use defaults if needed
     - Apply transforms if specified
     ↓
   Return ExtractionResult(fields, errors)
                     ↓
6. Record Creation
   ConfigExtractionAdapter maps fields to JobRecord
   Adds provenance metadata
   Separates common fields from source_data
                     ↓
7. Output
   JobRecord ready for persistence
```

## Extraction Strategies

```
┌─────────────────────────────────────────────────────────────────┐
│                   Extraction Strategies                          │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  JSONPath                                                        │
│  ┌──────────────────────────────────────────────────┐          │
│  │ Content Type: json                                │          │
│  │ Library: jsonpath-ng                              │          │
│  │ Example: "$.data.jobTitle"                        │          │
│  │ Use Case: REST APIs, structured JSON             │          │
│  └──────────────────────────────────────────────────┘          │
│                                                                  │
│  CSS Selector                                                    │
│  ┌──────────────────────────────────────────────────┐          │
│  │ Content Type: html, xml                           │          │
│  │ Library: beautifulsoup4                           │          │
│  │ Example: ".job-title"                             │          │
│  │ Use Case: Web scraping, HTML pages               │          │
│  └──────────────────────────────────────────────────┘          │
│                                                                  │
│  Regex                                                           │
│  ┌──────────────────────────────────────────────────┐          │
│  │ Content Type: text, any                           │          │
│  │ Library: re (stdlib)                              │          │
│  │ Example: "Job Title:\s*(.+?)\n"                   │          │
│  │ Use Case: Plain text, unstructured data          │          │
│  └──────────────────────────────────────────────────┘          │
│                                                                  │
│  Literal                                                         │
│  ┌──────────────────────────────────────────────────┐          │
│  │ Content Type: any                                 │          │
│  │ Library: none                                     │          │
│  │ Example: "constant_value"                         │          │
│  │ Use Case: Constant fields, metadata              │          │
│  └──────────────────────────────────────────────────┘          │
└─────────────────────────────────────────────────────────────────┘
```

## Component Responsibilities

### Domain Layer (`job_aggregator/domain/extraction.py`)
- **ExtractionProfile**: Immutable profile configuration
- **FieldExtractor**: Single field extraction rule
- **ExtractionStrategy**: Enumeration of strategies
- **ExtractionResult**: Extraction outcome with fields and errors

**Responsibilities:**
- Define extraction configuration structure
- Validate profile and extractor configurations
- No business logic, just data models

### Application Layer (`job_aggregator/application/extraction_engine.py`)
- **ExtractionEngine**: Orchestrates extraction process

**Responsibilities:**
- Parse raw data by content type
- Apply extraction strategies
- Handle errors gracefully
- Apply transformations
- Return structured results

### Adapter Layer (`job_aggregator/adapters/`)
- **YamlExtractionProfileRegistry**: Load profiles from YAML
- **ConfigExtractionAdapter**: Adapter using extraction profiles

**Responsibilities:**
- Load and validate YAML configuration
- Integrate with adapter contract
- Map extracted fields to JobRecord
- Manage provenance metadata

## Error Handling Strategy

```
Error Type              Handler                 Result
─────────────────────────────────────────────────────────────
Parse error             ExtractionEngine        Empty fields + error
Missing field           FieldExtractor          Use default or None
Invalid expression      Strategy method         Use default or raise
Missing dependency      Engine initialization   Clear error message
Transform error         _apply_transform        Use untransformed value
Required field missing  ConfigExtractionAdapter Raise InvalidConfigError
```

## Extension Points

### Adding New Strategies

1. Add strategy to `ExtractionStrategy` enum
2. Implement `_extract_<strategy>()` method in `ExtractionEngine`
3. Update `_extract_field()` switch statement
4. Add tests for new strategy

### Adding New Transforms

1. Add transform function to `_apply_transform()` method
2. Update transforms dictionary
3. Document in usage guide
4. Add tests

### Adding New Content Types

1. Add content type to `ExtractionProfile` validation
2. Implement parsing in `_parse_data()` method
3. Ensure compatible strategies work
4. Add tests

## Performance Considerations

1. **Lazy Loading**: Registries load on first access
2. **Dependency Detection**: Check once at engine initialization
3. **Strategy Selection**: O(1) dictionary lookup
4. **Error Isolation**: Field failures don't stop extraction
5. **No Caching**: Profiles loaded fresh (can be added if needed)

## Security Considerations

1. **Expression Validation**: Limited to supported syntax
2. **No Code Execution**: Pure data extraction, no eval()
3. **Resource Limits**: Relies on operating limits from policy
4. **Sanitization**: Done by transport layer, not extraction
5. **Dependency Safety**: Well-known libraries (jsonpath-ng, beautifulsoup4)

## Future Enhancements

1. **Conditional Extraction**: If/else logic in profiles
2. **Multi-step Extraction**: Chain extractors
3. **Custom Transforms**: User-defined transformation functions
4. **Profile Inheritance**: Extend base profiles
5. **Validation Rules**: Assert extracted values meet criteria
6. **Field Dependencies**: Extract one field based on another
7. **Performance Caching**: Cache parsed data/compiled expressions
8. **Profile Versioning**: Track and migrate profile versions
