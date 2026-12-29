# Task 5.1 Summary: Deterministic companies.md Parser

## Implementation Complete ✅

Implemented the deterministic parser for `companies.md` that serves as the sole reader of company entries for Company ATS Mode collection.

## Files Created/Modified

### New Files
- `job_aggregator/application/company_parser.py` - Main parser implementation
- `tests/test_company_parser.py` - Comprehensive test suite (17 tests, all passing)

### Modified Files
- `job_aggregator/application/__init__.py` - Added exports for `CompanyFileParser` and `CompanyParser` protocol

## Features Implemented

### Supported Formats
The parser handles all specified company entry formats:

1. **With parentheses URL**: `- Company Name (https://careers-url)`
2. **With pipe hint**: `- Company Name | ats-hint`
3. **With colon URL**: `Company Name: https://careers-url`
4. **Name only**: `- Company Name`

### Ignored Content
The parser correctly ignores:
- Markdown headings (lines starting with `#`)
- Comment lines
- Blank lines and whitespace-only lines

### Validation and Error Reporting
- Tracks source line numbers (1-indexed) for all entries
- Generates validation errors for malformed entries
- Validation errors include line numbers and excerpt of problematic content
- Malformed entries are reported, not silently dropped

### Deterministic Parsing
- Same input always produces same output
- Preserves document order
- Accurate line number tracking across blank lines and comments

## Implementation Details

### Core Components

**`CompanyFileParser`** - Main implementation class
- Uses regex patterns to match different entry formats
- Prioritizes format matching to handle edge cases correctly
- Validates URLs (must start with `http://` or `https://`)
- Detects and rejects malformed structured entries
- Returns `CompanyParseResult` with entries and validation errors

**`CompanyParser`** - Protocol (port interface)
- Defines the contract for company file parsing
- Allows alternative implementations if needed

### Validation Logic
The parser includes sophisticated validation:
- URL validation for formats expecting URLs
- Plausibility checks for name-only entries
- Detection of malformed structured formats (e.g., sentences, excessive punctuation)
- Proper handling of edge cases (invalid URLs in parens, etc.)

## Test Coverage

### Test Suite (17 tests, 100% passing)
1. Format support tests (4 tests - each format variation)
2. Ignore rules tests (3 tests - blanks, headings, comments)
3. Validation tests (2 tests - malformed entries, URL validation)
4. Accuracy tests (3 tests - line numbers, determinism, whitespace)
5. Edge cases (3 tests - file not found, empty file, mixed formats)
6. Real-world test (1 test - realistic companies.md structure)

### Real-World Validation
- Successfully parsed the actual 275-company `project-1/companies.md` file
- Zero validation errors on real data
- All entries parsed correctly with accurate line numbers

## Usage Example

```python
from job_aggregator.application import CompanyFileParser
from job_aggregator.ports.clock import Clock

parser = CompanyFileParser(clock=clock)
result = parser.parse_companies_file("companies.md")

# Access parsed entries
for entry in result.eligible_entries:
    print(f"{entry.company_name} at line {entry.source_line_number}")
    if entry.careers_url:
        print(f"  URL: {entry.careers_url}")
    if entry.source_hint:
        print(f"  Hint: {entry.source_hint}")

# Check for validation errors
if result.validation_errors:
    for error in result.validation_errors:
        print(f"ERROR: {error}")
```

## Integration Points

The parser is ready for integration with:
- **Run Planner** (Task 5.2) - For Company ATS mode planning
- **Company Resolution** (Task 5.2) - Maps parsed entries to sources
- **Company ATS Adapters** (Task 5.3) - Consumes company entries

## Requirements Satisfied

**Requirement 4.1**: "WHEN Company_ATS_Mode starts, THE Global_Job_Aggregation_Platform SHALL read eligible company entries from the Companies_File."

The parser:
✅ Reads eligible company entries from companies.md
✅ Parses company names, optional career URLs, and source hints
✅ Tracks source line numbers for error reporting
✅ Ignores headings, comments, and blank lines per documented grammar
✅ Emits validation results for malformed entries (not silent omissions)
✅ Is deterministic (same input → same output)

## Next Steps

The parser is complete and tested. Ready for:
1. Integration into Run Planner for Company ATS mode
2. Use by company resolution service (Task 5.2)
3. Integration testing with company ATS flow (Task 5.3)
