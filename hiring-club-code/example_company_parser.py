"""Example usage of the CompanyFileParser.

This example demonstrates how to use the company parser to read
and validate companies.md files for Company ATS Mode collection.
"""

from datetime import datetime, timezone

from job_aggregator.application import CompanyFileParser
from job_aggregator.ports.clock import Clock


class SystemClock(Clock):
    """Real system clock implementation."""

    def now(self) -> datetime:
        return datetime.now(timezone.utc)


def main() -> None:
    """Demonstrate company file parsing."""
    # Create parser with real clock
    parser = CompanyFileParser(clock=SystemClock())

    # Example: Parse a companies file
    # In production, this path would come from configuration
    companies_file = "../project-1/companies.md"

    print("Parsing companies.md...")
    result = parser.parse_companies_file(companies_file)

    # Display summary
    print(f"\n✅ Successfully parsed {len(result.eligible_entries)} companies")
    print(f"⚠️  Validation errors: {len(result.validation_errors)}")
    print(f"📅 Parse timestamp: {result.parse_timestamp.isoformat()}")

    # Show first 10 entries
    print("\n📋 First 10 companies:")
    for i, entry in enumerate(result.eligible_entries[:10], start=1):
        print(f"\n{i}. {entry.company_name}")
        if entry.careers_url:
            print(f"   🔗 URL: {entry.careers_url}")
        if entry.source_hint:
            print(f"   💡 Hint: {entry.source_hint}")
        print(f"   📍 Line: {entry.source_line_number}")

    # Show validation errors if any
    if result.validation_errors:
        print("\n❌ Validation Errors:")
        for error in result.validation_errors:
            print(f"   - {error}")

    # Example: Filter companies by criteria
    print("\n🔍 Companies with hints (ATS platform specified):")
    companies_with_hints = [e for e in result.eligible_entries if e.source_hint]
    print(f"   Found {len(companies_with_hints)} companies with hints")
    for entry in companies_with_hints[:5]:
        print(f"   - {entry.company_name} → {entry.source_hint}")

    print("\n🔍 Companies with direct URLs:")
    companies_with_urls = [e for e in result.eligible_entries if e.careers_url]
    print(f"   Found {len(companies_with_urls)} companies with URLs")

    print("\n🔍 Companies needing resolution (no URL or hint):")
    companies_needing_resolution = [
        e
        for e in result.eligible_entries
        if not e.careers_url and not e.source_hint
    ]
    print(f"   Found {len(companies_needing_resolution)} companies")

    # Example: Integration with Company ATS Mode
    print("\n🚀 Ready for Company ATS Mode integration:")
    print(f"   - {len(result.eligible_entries)} eligible companies")
    print(f"   - Deterministic parsing (same input → same output)")
    print(f"   - Line numbers tracked for error reporting")
    print(f"   - Validation errors reported, not silently dropped")


if __name__ == "__main__":
    main()
