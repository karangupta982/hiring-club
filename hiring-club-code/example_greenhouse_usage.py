"""Example usage of the Greenhouse ATS adapter (Company-driven collection).

This example demonstrates:
1. Company-driven collection using CompanyEntry
2. Organization token configuration per company
3. One result per company input entry
4. Policy-aware HTTP client usage
5. Checkpoint-based pagination resume

NOTE: This is a demonstration using fixtures. Real usage requires:
- Verified Greenhouse API access terms
- Verified redistribution permissions
- Explicit company-to-org-token mappings
- No automatic slug guessing or enumeration
"""

import json
from datetime import datetime, timezone

from job_aggregator.adapters.sources.example_greenhouse_ats import (
    ExampleGreenhouseAtsAdapter,
)
from job_aggregator.domain import (
    AccessMethod,
    CollectionMode,
    CompanyEntry,
    OperatingLimits,
    PolicyEvidence,
    RedistributionPolicy,
    RedistributionStatus,
    SourceDefinition,
)
from job_aggregator.ports import (
    CheckpointCompleted,
    CollectionContext,
    EmptyObserved,
    JobCollected,
    PolicySnapshot,
    SourceWarning,
)
from job_aggregator.ports.transport import HttpResponse


class MockGreenhouseApi:
    """Mock Greenhouse API for demonstration."""

    def __init__(self):
        self._boards = {
            "acme": [
                {
                    "id": "123",
                    "title": "Senior Software Engineer",
                    "location": {"name": "San Francisco, CA"},
                    "content": "Build scalable systems...",
                    "updated_at": "2024-01-15T10:00:00Z",
                },
                {
                    "id": "124",
                    "title": "Product Manager",
                    "location": {"name": "New York, NY"},
                    "content": "Drive product strategy...",
                    "updated_at": "2024-01-15T11:00:00Z",
                },
            ],
            "bigcorp": [
                {
                    "id": "456",
                    "title": "Data Scientist",
                    "location": {"name": "Remote"},
                    "content": "Analyze large datasets...",
                    "updated_at": "2024-01-15T12:00:00Z",
                },
            ],
            "emptycorp": [],  # No open positions
        }

    def request(self, req):
        """Mock request handler."""
        # Extract org token from URL
        # URL format: https://boards-api.greenhouse.io/v1/boards/{token}/jobs
        parts = req.url.split("/")
        if "boards" in parts:
            idx = parts.index("boards")
            if idx + 1 < len(parts):
                org_token = parts[idx + 1].split("?")[0]  # Remove query params

                # Return mock data
                jobs = self._boards.get(org_token, [])
                body = json.dumps({"jobs": jobs})

                return HttpResponse(
                    status_code=200,
                    headers={"content-type": "application/json"},
                    body=body,
                    url=req.url,
                    classification=None,  # Mock doesn't need classification
                    retry_after_seconds=None,
                )

        # Default empty response
        return HttpResponse(
            status_code=200,
            headers={"content-type": "application/json"},
            body=json.dumps({"jobs": []}),
            url=req.url,
            classification=None,
            retry_after_seconds=None,
        )


class MockClock:
    """Mock clock for demonstration."""

    def now(self):
        return datetime(2024, 1, 15, 12, 0, 0, tzinfo=timezone.utc)


def create_company_context(
    company_name: str,
    org_token: str | None,
    careers_url: str | None = None,
) -> tuple[CompanyEntry, SourceDefinition]:
    """Create company context for collection.

    Args:
        company_name: Name of the company
        org_token: Greenhouse organization token (from mapping registry)
        careers_url: Optional careers page URL

    Returns:
        Tuple of (CompanyEntry, SourceDefinition with company context)
    """
    company = CompanyEntry(
        company_name=company_name,
        careers_url=careers_url,
        source_hint=None,
        source_line_number=1,
    )

    metadata = {
        "company_entry": {
            "company_name": company_name,
            "careers_url": careers_url,
            "source_hint": None,
            "source_line_number": 1,
        },
        "api_base_url": "https://boards-api.greenhouse.io/v1/boards",
    }

    # Add org token only if mapped
    if org_token:
        metadata["org_token"] = org_token

    source = SourceDefinition(
        source_id="example_greenhouse_ats",
        adapter_id="greenhouse_ats_adapter",
        modes=(CollectionMode.COMPANY_ATS,),
        enabled=False,  # Disabled until verified
        extraction_profile=None,
        metadata=metadata,
    )

    return company, source


def create_test_policy() -> PolicySnapshot:
    """Create policy snapshot for Greenhouse ATS."""
    return PolicySnapshot(
        source_id="example_greenhouse_ats",
        policy_version="v1.0",
        access_method=AccessMethod.PUBLIC_ATS,
        automation_permitted=True,
        redistribution=RedistributionPolicy(
            status=RedistributionStatus.ALLOWED_WITH_ATTRIBUTION,
            allowed_fields=None,
            attribution_text="Job listings from company Greenhouse boards",
            attribution_url="https://www.greenhouse.io",
            license=None,
            obligations=["retain_attribution", "organization_token_required"],
        ),
        evidence=PolicyEvidence(
            url="https://developers.greenhouse.io/job-board.html",
            verified_at="2024-01-01",
            verified_by="pending",
            expiry_date=None,
            notes="Placeholder - requires real verification",
        ),
        limits=OperatingLimits(
            requests_per_minute=20,
            max_pages=10,
            max_records=500,
            concurrency=1,
            retry_count=3,
            backoff_initial_seconds=3.0,
            backoff_max_seconds=45.0,
            timeout_seconds=30.0,
        ),
        snapshot_timestamp="2024-01-15T12:00:00Z",
    )


def collect_from_company(company_name: str, org_token: str | None):
    """Demonstrate collecting jobs from a single company.

    Args:
        company_name: Name of the company
        org_token: Organization token (None for unmapped companies)
    """
    print(f"\n{'='*60}")
    print(f"Collecting from: {company_name}")
    print(f"Organization token: {org_token or '(not mapped)'}")
    print(f"{'='*60}\n")

    # Create adapter
    adapter = ExampleGreenhouseAtsAdapter()

    # Create company context
    company, source = create_company_context(
        company_name=company_name,
        org_token=org_token,
        careers_url=f"https://{company_name.lower().replace(' ', '')}.com/careers",
    )

    # Create collection context
    context = CollectionContext(
        run_id="demo-run-001",
        source=source,
        policy=create_test_policy(),
        checkpoint=None,
        http=MockGreenhouseApi(),
        browser=None,
        clock=MockClock(),
    )

    # Collect events
    job_count = 0
    checkpoint_count = 0

    for event in adapter.collect(context):
        if isinstance(event, JobCollected):
            job = event.record
            job_count += 1
            print(f"✓ Job {job_count}: {job.title}")
            print(f"  Organization: {job.organization}")
            print(f"  Location: {job.location or 'Not specified'}")
            print(f"  URL: {job.canonical_url}")
            print()

        elif isinstance(event, CheckpointCompleted):
            checkpoint = event.checkpoint
            checkpoint_count += 1
            print(
                f"→ Checkpoint {checkpoint_count}: Page {checkpoint.checkpoint_value}, "
                f"{checkpoint.items_processed} total jobs"
            )
            print()

        elif isinstance(event, EmptyObserved):
            print(f"⊗ Empty: {event.message}")
            print()

        elif isinstance(event, SourceWarning):
            print(f"⚠ Warning: {event.message}")
            print()

    print(f"Summary: {job_count} jobs collected, {checkpoint_count} checkpoints")
    print()


def main():
    """Run demonstration examples."""
    print("\n" + "=" * 60)
    print("Greenhouse ATS Adapter - Company-Driven Collection Demo")
    print("=" * 60)

    # Example 1: Company with mapped org token and jobs
    collect_from_company("Acme Corp", "acme")

    # Example 2: Another company with jobs
    collect_from_company("Big Corp", "bigcorp")

    # Example 3: Company with no open positions
    collect_from_company("Empty Corp", "emptycorp")

    # Example 4: Company without org token mapping (unresolved)
    collect_from_company("Unknown Corp", None)

    print("\n" + "=" * 60)
    print("Demo Complete")
    print("=" * 60)
    print("\nKey Observations:")
    print("1. Each company receives one result (success/empty/unresolved)")
    print("2. Organization tokens are explicit (never guessed)")
    print("3. Company context preserved in job records")
    print("4. Checkpoints are company-specific for resume")
    print("5. Unmapped companies return unresolved (not errors)")
    print()


if __name__ == "__main__":
    main()
