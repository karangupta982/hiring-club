"""Deterministic parser for companies.md file.

This module implements the sole reader of companies.md. It returns normalized
company entries with company name, optional careers URL, source hint, and
source line numbers.

Format support:
  - Company Name                              (name only)
  - Company Name (https://careers-url)        (name with URL)
  - Company Name | ats-hint                   (name with source hint)
  - Company Name: https://careers-url         (alternative format)

Ignored:
  - Markdown headings (lines starting with #)
  - Comment lines (lines starting with #)
  - Blank lines
  - Lines with only whitespace

Malformed entries generate validation errors rather than being silently dropped.
"""

import re
from dataclasses import replace
from datetime import datetime
from typing import Protocol

from job_aggregator.domain import CompanyEntry, CompanyParseResult
from job_aggregator.ports.clock import Clock


# Regex patterns for parsing different company entry formats
PATTERN_WITH_PARENS_URL = re.compile(
    r"^-?\s*(.+?)\s*\(([^)]+)\)\s*$"
)  # - Company Name (https://url)
PATTERN_WITH_PIPE_HINT = re.compile(
    r"^-?\s*(.+?)\s*\|\s*(.+?)\s*$"
)  # - Company Name | hint
PATTERN_WITH_COLON_URL = re.compile(
    r"^-?\s*(.+?)\s*:\s*(https?://\S+)\s*$"
)  # Company Name: https://url
PATTERN_NAME_ONLY = re.compile(
    r"^-?\s*(.+?)\s*$"
)  # - Company Name


class CompanyParser(Protocol):
    """Port for companies.md parser."""

    def parse_companies_file(self, file_path: str) -> CompanyParseResult:
        """Parse companies.md and return eligible entries with validation errors.

        Args:
            file_path: Path to the companies.md file

        Returns:
            CompanyParseResult with eligible entries and validation errors
        """
        ...


class CompanyFileParser:
    """Implementation of deterministic companies.md parser.

    This parser:
    1. Reads companies.md line-by-line
    2. Ignores headings, comments, and blank lines
    3. Parses eligible entries with multiple format support
    4. Tracks line numbers for error reporting
    5. Returns validation errors for malformed entries
    """

    def __init__(self, clock: Clock):
        """Initialize the company file parser.

        Args:
            clock: Clock for timestamps
        """
        self._clock = clock

    def parse_companies_file(self, file_path: str) -> CompanyParseResult:
        """Parse companies.md and return eligible entries with validation errors.

        This method reads the file line-by-line and applies the documented grammar:
        - Blank lines, headings, and comments are ignored
        - Valid entries are normalized into CompanyEntry objects
        - Malformed entries generate validation errors with line numbers

        Args:
            file_path: Path to the companies.md file

        Returns:
            CompanyParseResult with eligible entries and validation errors

        Raises:
            FileNotFoundError: If the file does not exist
            PermissionError: If the file cannot be read
        """
        entries: list[CompanyEntry] = []
        validation_errors: list[str] = []

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
        except FileNotFoundError:
            validation_errors.append(f"File not found: {file_path}")
            return CompanyParseResult(
                eligible_entries=tuple(),
                validation_errors=tuple(validation_errors),
                parse_timestamp=self._clock.now(),
            )
        except PermissionError:
            validation_errors.append(f"Permission denied reading file: {file_path}")
            return CompanyParseResult(
                eligible_entries=tuple(),
                validation_errors=tuple(validation_errors),
                parse_timestamp=self._clock.now(),
            )

        for line_num, line in enumerate(lines, start=1):
            # Strip whitespace for analysis
            stripped = line.strip()

            # Ignore blank lines
            if not stripped:
                continue

            # Ignore headings (lines starting with #)
            if stripped.startswith("#"):
                continue

            # Try to parse as a company entry
            entry = self._parse_line(stripped, line_num)

            if entry is not None:
                entries.append(entry)
            else:
                # Line is not blank, not a comment, but couldn't be parsed
                validation_errors.append(
                    f"Line {line_num}: Malformed entry - '{stripped[:50]}...'"
                    if len(stripped) > 50
                    else f"Line {line_num}: Malformed entry - '{stripped}'"
                )

        return CompanyParseResult(
            eligible_entries=tuple(entries),
            validation_errors=tuple(validation_errors),
            parse_timestamp=self._clock.now(),
        )

    def _parse_line(self, line: str, line_num: int) -> CompanyEntry | None:
        """Parse a single line into a CompanyEntry.

        Supported formats:
          - Company Name (https://url)
          - Company Name | hint
          - Company Name: https://url
          - Company Name

        Args:
            line: Stripped line content
            line_num: Source line number (1-indexed)

        Returns:
            CompanyEntry if successfully parsed, None if malformed
        """
        # Try format: - Company Name (https://url)
        # This must be tried before name-only to avoid capturing invalid URLs in parens
        match = PATTERN_WITH_PARENS_URL.match(line)
        if match:
            company_name = match.group(1).strip()
            url = match.group(2).strip()
            if company_name and self._is_valid_url(url):
                return CompanyEntry(
                    company_name=company_name,
                    careers_url=url,
                    source_hint=None,
                    source_line_number=line_num,
                )
            # If parens exist but URL is invalid, this is malformed
            elif company_name:
                # Return None to trigger validation error
                return None

        # Try format: - Company Name | hint
        match = PATTERN_WITH_PIPE_HINT.match(line)
        if match:
            company_name = match.group(1).strip()
            hint = match.group(2).strip()
            if company_name and hint:
                return CompanyEntry(
                    company_name=company_name,
                    careers_url=None,
                    source_hint=hint,
                    source_line_number=line_num,
                )

        # Try format: Company Name: https://url
        match = PATTERN_WITH_COLON_URL.match(line)
        if match:
            company_name = match.group(1).strip()
            url = match.group(2).strip()
            if company_name and self._is_valid_url(url):
                return CompanyEntry(
                    company_name=company_name,
                    careers_url=url,
                    source_hint=None,
                    source_line_number=line_num,
                )

        # Try format: - Company Name (name only)
        # This should only match if there are no parens, pipes, or colons with content after
        match = PATTERN_NAME_ONLY.match(line)
        if match:
            company_name = match.group(1).strip()
            # Avoid false positives from lines with special chars that aren't company names
            # Also reject if it looks like it was meant to be another format
            if (
                company_name
                and self._is_plausible_company_name(company_name)
                and not self._looks_like_malformed_structured_format(company_name)
            ):
                return CompanyEntry(
                    company_name=company_name,
                    careers_url=None,
                    source_hint=None,
                    source_line_number=line_num,
                )

        return None

    def _is_valid_url(self, url: str) -> bool:
        """Check if a string looks like a valid URL.

        Args:
            url: The string to check

        Returns:
            True if it looks like a URL, False otherwise
        """
        return url.startswith("http://") or url.startswith("https://")

    def _is_plausible_company_name(self, name: str) -> bool:
        """Check if a string looks like a plausible company name.

        This helps avoid treating random text as a company name.
        A plausible company name should not contain certain special
        characters that suggest it's not an actual company name.

        Args:
            name: The string to check

        Returns:
            True if it looks like a company name, False otherwise
        """
        # Reject if it looks like a URL
        if name.startswith("http://") or name.startswith("https://"):
            return False

        # Reject if it contains too many special characters suggesting markup
        special_char_count = sum(1 for c in name if c in "[]{}()<>|")
        if special_char_count > 2:
            return False

        # Reject if it's too short (likely not a real company name)
        if len(name) < 2:
            return False

        return True

    def _looks_like_malformed_structured_format(self, name: str) -> bool:
        """Check if a name looks like it was meant to be a structured format.

        This detects cases like "Company (not-a-url)" or lines with excessive
        punctuation that suggest the user intended a different format.

        Args:
            name: The candidate company name

        Returns:
            True if it looks like a malformed structured entry, False otherwise
        """
        # If it has multiple exclamation or question marks, probably not a company name
        if name.count("!") >= 2 or name.count("?") >= 2:
            return True

        # If it looks like a sentence (has "is", "not", "this", etc.), probably not a company
        lowercase_name = name.lower()
        sentence_indicators = ["is not", "this is", "that is", "are not", "was not"]
        if any(indicator in lowercase_name for indicator in sentence_indicators):
            return True

        return False
