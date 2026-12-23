"""Tests for companies.md parser.

Tests cover:
- Multiple format support (parens, pipe, colon, name-only)
- Ignoring headings, comments, and blank lines
- Line number tracking
- Validation error reporting for malformed entries
- Deterministic parsing (same input produces same output)
"""

import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from job_aggregator.application.company_parser import CompanyFileParser
from job_aggregator.domain import CompanyEntry, CompanyParseResult
from job_aggregator.ports.clock import Clock


class FakeClock(Clock):
    """Fake clock for testing."""

    def __init__(self, fixed_time: datetime | None = None):
        self._fixed_time = fixed_time or datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    def now(self) -> datetime:
        return self._fixed_time


@pytest.fixture
def parser() -> CompanyFileParser:
    """Create a company file parser with a fake clock."""
    return CompanyFileParser(clock=FakeClock())


def test_parse_format_with_parens_url(parser: CompanyFileParser, tmp_path: Path) -> None:
    """Test parsing format: - Company Name (https://url)"""
    file_path = tmp_path / "companies.md"
    file_path.write_text(
        "- Acme Corp (https://acme.example/careers)\n"
        "- Widget Inc (https://widget.example/jobs)\n"
    )

    result = parser.parse_companies_file(str(file_path))

    assert len(result.eligible_entries) == 2
    assert len(result.validation_errors) == 0

    assert result.eligible_entries[0].company_name == "Acme Corp"
    assert result.eligible_entries[0].careers_url == "https://acme.example/careers"
    assert result.eligible_entries[0].source_hint is None
    assert result.eligible_entries[0].source_line_number == 1

    assert result.eligible_entries[1].company_name == "Widget Inc"
    assert result.eligible_entries[1].careers_url == "https://widget.example/jobs"
    assert result.eligible_entries[1].source_line_number == 2


def test_parse_format_with_pipe_hint(parser: CompanyFileParser, tmp_path: Path) -> None:
    """Test parsing format: - Company Name | hint"""
    file_path = tmp_path / "companies.md"
    file_path.write_text(
        "- Acme Corp | greenhouse\n"
        "- Widget Inc | lever\n"
    )

    result = parser.parse_companies_file(str(file_path))

    assert len(result.eligible_entries) == 2
    assert len(result.validation_errors) == 0

    assert result.eligible_entries[0].company_name == "Acme Corp"
    assert result.eligible_entries[0].careers_url is None
    assert result.eligible_entries[0].source_hint == "greenhouse"
    assert result.eligible_entries[0].source_line_number == 1

    assert result.eligible_entries[1].company_name == "Widget Inc"
    assert result.eligible_entries[1].source_hint == "lever"


def test_parse_format_with_colon_url(parser: CompanyFileParser, tmp_path: Path) -> None:
    """Test parsing format: Company Name: https://url"""
    file_path = tmp_path / "companies.md"
    file_path.write_text(
        "Acme Corp: https://acme.example/careers\n"
        "Widget Inc: https://widget.example/jobs\n"
    )

    result = parser.parse_companies_file(str(file_path))

    assert len(result.eligible_entries) == 2
    assert len(result.validation_errors) == 0

    assert result.eligible_entries[0].company_name == "Acme Corp"
    assert result.eligible_entries[0].careers_url == "https://acme.example/careers"
    assert result.eligible_entries[0].source_line_number == 1


def test_parse_format_name_only(parser: CompanyFileParser, tmp_path: Path) -> None:
    """Test parsing format: - Company Name (name only)"""
    file_path = tmp_path / "companies.md"
    file_path.write_text(
        "- Acme Corp\n"
        "- Widget Inc\n"
    )

    result = parser.parse_companies_file(str(file_path))

    assert len(result.eligible_entries) == 2
    assert len(result.validation_errors) == 0

    assert result.eligible_entries[0].company_name == "Acme Corp"
    assert result.eligible_entries[0].careers_url is None
    assert result.eligible_entries[0].source_hint is None
    assert result.eligible_entries[0].source_line_number == 1


def test_ignore_blank_lines(parser: CompanyFileParser, tmp_path: Path) -> None:
    """Test that blank lines are ignored."""
    file_path = tmp_path / "companies.md"
    file_path.write_text(
        "- Acme Corp\n"
        "\n"
        "  \n"
        "- Widget Inc\n"
        "\n"
    )

    result = parser.parse_companies_file(str(file_path))

    assert len(result.eligible_entries) == 2
    assert len(result.validation_errors) == 0
    assert result.eligible_entries[0].source_line_number == 1
    assert result.eligible_entries[1].source_line_number == 4


def test_ignore_headings(parser: CompanyFileParser, tmp_path: Path) -> None:
    """Test that markdown headings are ignored."""
    file_path = tmp_path / "companies.md"
    file_path.write_text(
        "# Companies List\n"
        "## Section A\n"
        "- Acme Corp\n"
        "### Subsection\n"
        "- Widget Inc\n"
    )

    result = parser.parse_companies_file(str(file_path))

    assert len(result.eligible_entries) == 2
    assert len(result.validation_errors) == 0
    assert result.eligible_entries[0].source_line_number == 3
    assert result.eligible_entries[1].source_line_number == 5


def test_ignore_comments(parser: CompanyFileParser, tmp_path: Path) -> None:
    """Test that comment lines are ignored."""
    file_path = tmp_path / "companies.md"
    file_path.write_text(
        "# This is a heading comment\n"
        "- Acme Corp\n"
        "# Another comment\n"
        "- Widget Inc\n"
    )

    result = parser.parse_companies_file(str(file_path))

    assert len(result.eligible_entries) == 2
    assert len(result.validation_errors) == 0


def test_validation_error_for_malformed_entry(parser: CompanyFileParser, tmp_path: Path) -> None:
    """Test that malformed entries generate validation errors."""
    file_path = tmp_path / "companies.md"
    file_path.write_text(
        "- Acme Corp\n"
        "This is not a valid format!!!\n"
        "- Widget Inc\n"
    )

    result = parser.parse_companies_file(str(file_path))

    # Should parse valid entries
    assert len(result.eligible_entries) == 2

    # Should have one validation error for malformed line
    assert len(result.validation_errors) == 1
    assert "Line 2" in result.validation_errors[0]
    assert "Malformed entry" in result.validation_errors[0]


def test_line_numbers_are_accurate(parser: CompanyFileParser, tmp_path: Path) -> None:
    """Test that line numbers are accurately tracked."""
    file_path = tmp_path / "companies.md"
    file_path.write_text(
        "# Header\n"  # Line 1 - ignored
        "\n"  # Line 2 - blank
        "- Company A\n"  # Line 3
        "- Company B\n"  # Line 4
        "\n"  # Line 5 - blank
        "- Company C (https://c.example)\n"  # Line 6
    )

    result = parser.parse_companies_file(str(file_path))

    assert len(result.eligible_entries) == 3
    assert result.eligible_entries[0].source_line_number == 3
    assert result.eligible_entries[1].source_line_number == 4
    assert result.eligible_entries[2].source_line_number == 6


def test_mixed_formats_in_same_file(parser: CompanyFileParser, tmp_path: Path) -> None:
    """Test parsing a file with mixed entry formats."""
    file_path = tmp_path / "companies.md"
    file_path.write_text(
        "- Acme Corp (https://acme.example/careers)\n"
        "- Widget Inc | lever\n"
        "Gadget LLC: https://gadget.example/jobs\n"
        "- Simple Company\n"
    )

    result = parser.parse_companies_file(str(file_path))

    assert len(result.eligible_entries) == 4
    assert len(result.validation_errors) == 0

    # Verify each format was parsed correctly
    assert result.eligible_entries[0].company_name == "Acme Corp"
    assert result.eligible_entries[0].careers_url == "https://acme.example/careers"

    assert result.eligible_entries[1].company_name == "Widget Inc"
    assert result.eligible_entries[1].source_hint == "lever"

    assert result.eligible_entries[2].company_name == "Gadget LLC"
    assert result.eligible_entries[2].careers_url == "https://gadget.example/jobs"

    assert result.eligible_entries[3].company_name == "Simple Company"


def test_deterministic_parsing(parser: CompanyFileParser, tmp_path: Path) -> None:
    """Test that parsing the same file produces the same result."""
    file_path = tmp_path / "companies.md"
    content = (
        "# Companies\n"
        "- Acme Corp (https://acme.example/careers)\n"
        "- Widget Inc | lever\n"
        "\n"
        "- Gadget LLC\n"
    )
    file_path.write_text(content)

    # Parse twice
    result1 = parser.parse_companies_file(str(file_path))
    result2 = parser.parse_companies_file(str(file_path))

    # Should produce identical results
    assert result1.eligible_entries == result2.eligible_entries
    assert result1.validation_errors == result2.validation_errors


def test_file_not_found(parser: CompanyFileParser, tmp_path: Path) -> None:
    """Test handling of non-existent file."""
    file_path = tmp_path / "nonexistent.md"

    result = parser.parse_companies_file(str(file_path))

    assert len(result.eligible_entries) == 0
    assert len(result.validation_errors) == 1
    assert "File not found" in result.validation_errors[0]


def test_empty_file(parser: CompanyFileParser, tmp_path: Path) -> None:
    """Test parsing an empty file."""
    file_path = tmp_path / "companies.md"
    file_path.write_text("")

    result = parser.parse_companies_file(str(file_path))

    assert len(result.eligible_entries) == 0
    assert len(result.validation_errors) == 0


def test_whitespace_handling(parser: CompanyFileParser, tmp_path: Path) -> None:
    """Test that extra whitespace is handled correctly."""
    file_path = tmp_path / "companies.md"
    file_path.write_text(
        "  - Acme Corp  \n"
        "-   Widget Inc   (  https://widget.example  )  \n"
        "  Gadget LLC  :  https://gadget.example  \n"
    )

    result = parser.parse_companies_file(str(file_path))

    assert len(result.eligible_entries) == 3
    assert result.eligible_entries[0].company_name == "Acme Corp"
    assert result.eligible_entries[1].company_name == "Widget Inc"
    assert result.eligible_entries[1].careers_url == "https://widget.example"
    assert result.eligible_entries[2].company_name == "Gadget LLC"


def test_url_validation(parser: CompanyFileParser, tmp_path: Path) -> None:
    """Test that only valid URLs are accepted."""
    file_path = tmp_path / "companies.md"
    file_path.write_text(
        "- Good Company (https://good.example)\n"
        "- Also Good (http://alsogood.example)\n"
        "- Bad URL (not-a-url)\n"
    )

    result = parser.parse_companies_file(str(file_path))

    # First two should parse, third should be a validation error
    # (because the URL in parens is not valid)
    assert len(result.eligible_entries) == 2
    assert result.eligible_entries[0].company_name == "Good Company"
    assert result.eligible_entries[1].company_name == "Also Good"


def test_parse_timestamp(parser: CompanyFileParser, tmp_path: Path) -> None:
    """Test that parse timestamp is included in result."""
    file_path = tmp_path / "companies.md"
    file_path.write_text("- Acme Corp\n")

    result = parser.parse_companies_file(str(file_path))

    assert isinstance(result.parse_timestamp, datetime)
    assert result.parse_timestamp == datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)


def test_real_world_example(parser: CompanyFileParser, tmp_path: Path) -> None:
    """Test with a realistic companies.md excerpt."""
    file_path = tmp_path / "companies.md"
    file_path.write_text(
        """# Tech Companies

## Remote-First Companies

- Coinbase (https://www.coinbase.com/careers/positions)
- Airbnb (https://careers.airbnb.com/)
- Dropbox (https://jobs.dropbox.com/)

## By ATS Platform

### Greenhouse
- Acme Corp | greenhouse

### Lever
- Widget Inc | lever

## Other
Spotify: https://www.lifeatspotify.com/jobs
HubSpot: https://www.hubspot.com/careers
"""
    )

    result = parser.parse_companies_file(str(file_path))

    # Should parse all company entries, ignoring headings
    assert len(result.eligible_entries) == 7
    assert len(result.validation_errors) == 0

    # Spot check a few entries
    assert result.eligible_entries[0].company_name == "Coinbase"
    assert result.eligible_entries[0].careers_url == "https://www.coinbase.com/careers/positions"

    assert result.eligible_entries[3].company_name == "Acme Corp"
    assert result.eligible_entries[3].source_hint == "greenhouse"

    assert result.eligible_entries[5].company_name == "Spotify"
    assert result.eligible_entries[5].careers_url == "https://www.lifeatspotify.com/jobs"
