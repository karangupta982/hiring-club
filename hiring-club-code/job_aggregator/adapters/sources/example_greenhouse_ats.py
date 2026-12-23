"""Example Greenhouse ATS Adapter - Fixture-based company-driven implementation.

This adapter demonstrates:
- Company ATS adapter contract implementation
- Organization token/slug configuration
- One result per company input entry
- Pagination with page-based checkpoints per company
- Policy-aware HTTP client usage
- Record normalization with company context
- Error handling and company-level status tracking

The adapter is DISABLED until real policy evidence is provided.
Do not name or enable an unverified source as permitted.
"""

import json
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any

from job_aggregator.domain import (
    AdapterDescriptor,
    AdapterKind,
    CollectionMode,
    Checkpoint,
    CompanyEntry,
    JobRecord,
    Provenance,
)
from job_aggregator.domain.constants import CheckpointType
from job_aggregator.domain.value_objects import Attribution, RedistributionMetadata
from job_aggregator.ports import (
    AdapterEvent,
    CheckpointCompleted,
    CollectionContext,
    EmptyObserved,
    JobCollected,
    SourceWarning,
)


class ExampleGreenhouseAtsAdapter:
    """Example Greenhouse ATS adapter using fixtures for company-driven collection.
    
    This adapter demonstrates the SourceAdapter protocol implementation
    for a Company ATS source that:
    - Takes CompanyEntry as input (requires_company_context=True)
    - Uses organization token/slug to fetch jobs from ATS API
    - Handles pagination with checkpoints per company
    - Returns one terminal result per company (success/failure/empty)
    - Normalizes records to the common JobRecord schema with company context
    - Preserves provenance and attribution metadata
    
    The adapter uses the PolicyAwareHttpClient which enforces:
    - Request rate limits
    - Page count limits
    - Retry behavior
    - Host boundaries
    - Automation blocking detection
    
    **This adapter is fixture-backed and DISABLED in example config.**
    Real usage requires verified access and redistribution evidence.
    
    Organization tokens/slugs must be configured explicitly in the mapping registry.
    This adapter never guesses slugs or enumerates organizations.
    """
    
    def __init__(self) -> None:
        """Initialize the adapter with its descriptor."""
        self._descriptor = AdapterDescriptor(
            source_id="example_greenhouse_ats",
            adapter_id="greenhouse_ats_adapter",
            supported_modes=(CollectionMode.COMPANY_ATS,),
            adapter_kind=AdapterKind.ATS,
            schema_version="1.0",
            requires_company_context=True,  # This adapter needs company info
        )
    
    @property
    def descriptor(self) -> AdapterDescriptor:
        """Return adapter metadata."""
        return self._descriptor
    
    def collect(self, context: CollectionContext) -> Iterator[AdapterEvent]:
        """Collect job records from Greenhouse ATS for the configured company.
        
        This implementation demonstrates company-driven collection:
        1. Extract company context from source metadata
        2. Retrieve organization token/slug from configuration
        3. Fetch jobs from company's Greenhouse board
        4. Handle pagination with company-specific checkpoints
        5. Return one terminal result per company
        
        The orchestrator ensures one result per company (success/failure/empty)
        even if the adapter raises an exception.
        
        Args:
            context: Collection context with policy-aware transports and company info
            
        Yields:
            AdapterEvent instances:
            - JobCollected for each normalized record from this company
            - CheckpointCompleted after each successful page
            - EmptyObserved when company board has zero records
            - SourceWarning for non-fatal issues
            
        Raises:
            CollectionError: For non-retryable collection failures
            AutomationBlockedError: When blocked by login/CAPTCHA/bot detection
        """
        # Extract company context from source metadata
        company_entry = self._get_company_entry(context)
        
        if company_entry is None:
            yield SourceWarning(
                category="missing_company_context",
                message="Company context not provided for company ATS adapter",
            )
            return
        
        # Get organization token/slug from configuration
        org_token = self._get_organization_token(company_entry, context)
        
        if org_token is None:
            # No mapping for this company - report unresolved
            yield SourceWarning(
                category="company_unresolved",
                message=f"No organization token configured for company: {company_entry.company_name}",
            )
            # Emit empty observed so orchestrator knows we completed processing this company
            yield EmptyObserved(
                message=f"Company {company_entry.company_name} has no token configuration"
            )
            return
        
        # Determine starting page from checkpoint or begin at page 1
        start_page = self._get_start_page(context.checkpoint, company_entry)
        
        # Get pagination limits from policy
        max_pages = self._get_max_pages(context)
        
        page = start_page
        total_jobs = 0
        
        while True:
            # Check if we've reached the page limit
            if max_pages and (page - start_page + 1) > max_pages:
                yield SourceWarning(
                    category="pagination_limit",
                    message=f"Company {company_entry.company_name}: Reached maximum page limit ({max_pages})",
                )
                break
            
            # Fetch page from the Greenhouse API for this company
            try:
                records = self._fetch_company_page(context, company_entry, org_token, page)
            except Exception as e:
                # Let orchestrator handle retries and error classification
                raise
            
            # Handle empty page
            if not records:
                yield EmptyObserved(
                    message=f"Company {company_entry.company_name} page {page} returned zero records"
                )
                # For company ATS, empty first page indicates company has no open jobs
                if page == 1:
                    break
                # Empty page in the middle indicates end of pagination
                break
            
            # Normalize and emit records with company context
            for raw_record in records:
                try:
                    job_record = self._normalize_record(
                        raw_record, context, company_entry, org_token
                    )
                    yield JobCollected(record=job_record)
                    total_jobs += 1
                except Exception as e:
                    # Log normalization issues but continue processing
                    yield SourceWarning(
                        category="normalization_error",
                        message=f"Company {company_entry.company_name}: Failed to normalize record: {str(e)[:100]}",
                    )
                    continue
            
            # Emit checkpoint after successful page processing
            # Include company in checkpoint metadata for resume
            checkpoint = Checkpoint(
                source_id=context.source.source_id,
                checkpoint_type=CheckpointType.PAGE,
                checkpoint_value=page,
                schema_version=self._descriptor.schema_version,
                created_at=context.clock.now(),
                items_processed=total_jobs,
                metadata={
                    "company_name": company_entry.company_name,
                    "company_line": company_entry.source_line_number,
                    "org_token": org_token,
                    "last_page": page,
                    "records_in_page": len(records),
                },
            )
            yield CheckpointCompleted(checkpoint=checkpoint)
            
            # Check if we should continue pagination
            if not self._has_next_page(records, context):
                break
            
            page += 1
    
    def _get_company_entry(self, context: CollectionContext) -> CompanyEntry | None:
        """Extract CompanyEntry from collection context metadata.
        
        The orchestrator provides company context in source metadata
        for company ATS adapters (requires_company_context=True).
        
        Args:
            context: Collection context
            
        Returns:
            CompanyEntry if available, None otherwise
        """
        # Company context should be in source metadata
        # This is provided by the orchestrator during Company ATS mode
        company_data = context.source.metadata.get("company_entry")
        
        if company_data is None:
            return None
        
        # Reconstruct CompanyEntry from metadata
        # (In production, orchestrator would pass structured object or sufficient data)
        if isinstance(company_data, dict):
            return CompanyEntry(
                company_name=company_data.get("company_name", ""),
                careers_url=company_data.get("careers_url"),
                source_hint=company_data.get("source_hint"),
                source_line_number=company_data.get("source_line_number", 0),
            )
        
        return None
    
    def _get_organization_token(
        self,
        company_entry: CompanyEntry,
        context: CollectionContext,
    ) -> str | None:
        """Get the organization token/slug for this company.
        
        Organization tokens must be configured explicitly in a mapping registry.
        This adapter NEVER guesses slugs or enumerates organizations.
        
        Args:
            company_entry: The company to look up
            context: Collection context with configuration
            
        Returns:
            Organization token/slug if configured, None otherwise
        """
        # Check for explicit token in source metadata (highest priority)
        # This would come from the company mapping registry
        org_token = context.source.metadata.get("org_token")
        if org_token:
            return org_token
        
        # Check for token in company metadata (from mapping)
        if company_entry.metadata and "org_token" in company_entry.metadata:
            return company_entry.metadata["org_token"]
        
        # For fixture testing, use company name as token
        # Production MUST use explicit mappings only
        # Return None to indicate unresolved
        return None
    
    def _get_start_page(
        self,
        checkpoint: Checkpoint | None,
        company_entry: CompanyEntry,
    ) -> int:
        """Determine the starting page from checkpoint.
        
        For company ATS, checkpoints are company-specific. We only resume
        if the checkpoint matches the current company.
        
        Args:
            checkpoint: Optional checkpoint from previous run
            company_entry: Current company being processed
            
        Returns:
            Page number to start from (1-indexed)
        """
        if checkpoint is None:
            return 1
        
        if checkpoint.checkpoint_type != CheckpointType.PAGE:
            return 1
        
        # Verify checkpoint is for this company
        checkpoint_company = checkpoint.metadata.get("company_name")
        if checkpoint_company != company_entry.company_name:
            # Different company, start from beginning
            return 1
        
        # Resume from the page AFTER the last completed checkpoint
        last_page = checkpoint.checkpoint_value
        if isinstance(last_page, int):
            return last_page + 1
        
        return 1
    
    def _get_max_pages(self, context: CollectionContext) -> int | None:
        """Get maximum pages limit from policy.
        
        Args:
            context: Collection context with policy snapshot
            
        Returns:
            Maximum pages to collect per company, or None for unlimited
        """
        return context.policy.limits.max_pages if context.policy.limits else None
    
    def _fetch_company_page(
        self,
        context: CollectionContext,
        company_entry: CompanyEntry,
        org_token: str,
        page: int,
    ) -> list[dict[str, Any]]:
        """Fetch a single page of job records from Greenhouse for this company.
        
        This demonstrates policy-aware HTTP client usage with organization tokens.
        The client automatically enforces rate limits, retries, timeouts, and
        detects automation blocking.
        
        Args:
            context: Collection context with HTTP client
            company_entry: Company being collected
            org_token: Organization token/slug for this company
            page: Page number to fetch (1-indexed)
            
        Returns:
            List of raw record dictionaries from the Greenhouse API
            
        Raises:
            CollectionError: For non-retryable failures
            AutomationBlockedError: When blocked by the source
        """
        # Build Greenhouse API request URL with organization token
        # Real Greenhouse API: https://boards-api.greenhouse.io/v1/boards/{token}/jobs
        base_url = context.source.metadata.get(
            "api_base_url", 
            "https://boards-api.greenhouse.io/v1/boards"
        )
        url = f"{base_url}/{org_token}/jobs"
        
        # Prepare request parameters
        params = {
            "page": page,
            "per_page": 50,  # Reasonable page size
        }
        
        # Make request using policy-aware client
        # The client handles rate limiting, retries, and automation detection
        from job_aggregator.ports.transport import HttpRequest
        
        request = HttpRequest(
            method="GET",
            url=url,
            headers={
                "Accept": "application/json",
                "User-Agent": "JobAggregator/1.0 (Policy-Compliant Bot)",
            },
            params=params,
            body=None,
            timeout_seconds=int(context.policy.limits.timeout_seconds) if context.policy.limits else 30,
        )
        
        response = context.http.request(request)
        
        # Parse JSON response
        try:
            data = json.loads(response.body)
        except json.JSONDecodeError as e:
            from job_aggregator.domain import CollectionError
            raise CollectionError(
                message=f"Failed to parse JSON response for company {company_entry.company_name}",
                category="schema_changed",
                details={"page": page, "company": company_entry.company_name, "error": str(e)},
            )
        
        # Extract records from response
        # Greenhouse API returns: {"jobs": [...]}
        if isinstance(data, dict):
            records = data.get("jobs", [])
            if not isinstance(records, list):
                records = []
        elif isinstance(data, list):
            # Some APIs return array directly
            records = data
        else:
            records = []
        
        return records
    
    def _normalize_record(
        self,
        raw_record: dict[str, Any],
        context: CollectionContext,
        company_entry: CompanyEntry,
        org_token: str,
    ) -> JobRecord:
        """Normalize a raw Greenhouse record to the common JobRecord schema.
        
        This demonstrates:
        - Extracting common fields from Greenhouse-specific structure
        - Using company context in normalization
        - Handling missing/null fields explicitly
        - Preserving source-specific data
        - Creating provenance metadata with company info
        - Applying redistribution policy
        
        Args:
            raw_record: Raw record dictionary from Greenhouse API
            context: Collection context with policy information
            company_entry: Company this job belongs to
            org_token: Organization token used for collection
            
        Returns:
            Normalized JobRecord with provenance and attribution
        """
        # Extract common fields - all are explicitly nullable
        source_record_id = raw_record.get("id")
        if source_record_id is not None:
            source_record_id = str(source_record_id)
        
        title = raw_record.get("title")
        
        # Organization comes from company context (guaranteed accurate)
        organization = company_entry.company_name
        
        # Location - Greenhouse provides location object
        location = None
        if "location" in raw_record and raw_record["location"]:
            loc = raw_record["location"]
            if isinstance(loc, dict):
                location = loc.get("name")
            elif isinstance(loc, str):
                location = loc
        
        # Build canonical URL
        canonical_url = None
        if source_record_id:
            # Greenhouse job URLs: https://boards.greenhouse.io/{token}/jobs/{job_id}
            canonical_url = f"https://boards.greenhouse.io/{org_token}/jobs/{source_record_id}"
        elif "absolute_url" in raw_record:
            canonical_url = raw_record["absolute_url"]
        
        # Description/content
        description = raw_record.get("content") or raw_record.get("description")
        
        # Parse publication timestamp if available
        publication_timestamp = None
        if "updated_at" in raw_record and raw_record["updated_at"]:
            publication_timestamp = raw_record["updated_at"]
        elif "created_at" in raw_record and raw_record["created_at"]:
            publication_timestamp = raw_record["created_at"]
        
        # Collection timestamp from context clock
        collection_timestamp = context.clock.now().isoformat()
        
        # Employment type - Greenhouse uses departments/offices/job type
        employment_type = None
        if "employment_type" in raw_record:
            employment_type = raw_record["employment_type"]
        
        # Compensation - may not be available in public API
        compensation = None
        if "salary" in raw_record and raw_record["salary"]:
            compensation = {
                "raw": raw_record["salary"],
            }
        
        # Experience - preserve as-is without requiring it
        experience = None
        if "experience" in raw_record:
            experience = raw_record["experience"]
        
        # Create provenance metadata with company context
        provenance = Provenance(
            source_id=context.source.source_id,
            source_record_url=canonical_url,
            collected_via=context.policy.access_method.value,
            policy_version=context.policy.policy_version,
            attribution=Attribution(
                required=context.policy.redistribution.status.value != "allowed",
                text=context.policy.redistribution.attribution_text,
                url=context.policy.redistribution.attribution_url,
                license=context.policy.redistribution.license,
            ),
            redistribution=RedistributionMetadata(
                status=context.policy.redistribution.status.value,
                obligations=tuple(context.policy.redistribution.obligations),
                verified_at=context.policy.evidence.verified_at,
            ),
        )
        
        # Filter source_data based on redistribution policy
        source_data = self._filter_source_data(raw_record, context)
        
        # Add company context to source_data for traceability
        source_data["_company_context"] = {
            "company_name": company_entry.company_name,
            "org_token": org_token,
            "source_line": company_entry.source_line_number,
        }
        
        # Create normalized record
        return JobRecord(
            source_record_id=source_record_id,
            collection_timestamp=collection_timestamp,
            provenance=provenance,
            title=title,
            organization=organization,
            location=location,
            canonical_url=canonical_url,
            description=description,
            publication_timestamp=publication_timestamp,
            employment_type=employment_type,
            compensation=compensation,
            experience=experience,
            source_data=source_data,
        )
    
    def _filter_source_data(
        self,
        raw_record: dict[str, Any],
        context: CollectionContext,
    ) -> dict[str, Any]:
        """Filter source-specific data based on redistribution policy.
        
        Only includes fields that the policy allows redistributing.
        
        Args:
            raw_record: Raw record from Greenhouse
            context: Collection context with policy
            
        Returns:
            Filtered source data dictionary
        """
        # If redistribution allows all fields, preserve everything
        allowed_fields = context.policy.redistribution.allowed_fields
        if allowed_fields is None:
            return dict(raw_record)
        
        # Otherwise, only include permitted source fields not in common schema
        common_fields = {
            "id", "title", "location", "content", "description",
            "updated_at", "created_at", "absolute_url",
            "employment_type", "salary", "experience",
        }
        
        filtered = {}
        for key, value in raw_record.items():
            # Skip common fields (already normalized)
            if key in common_fields:
                continue
            # Include if specifically allowed or if key is structural metadata
            if key in allowed_fields or key.startswith("_"):
                filtered[key] = value
        
        return filtered
    
    def _has_next_page(
        self,
        current_records: list[dict[str, Any]],
        context: CollectionContext,
    ) -> bool:
        """Determine if there are more pages to fetch.
        
        For Greenhouse, we typically continue while getting full pages.
        Empty or partial final page indicates end of results.
        
        Args:
            current_records: Records from the current page
            context: Collection context
            
        Returns:
            True if pagination should continue
        """
        # If page was empty, no more pages
        if not current_records:
            return False
        
        # If we got fewer records than page size, probably last page
        # (This is a heuristic - real API may provide explicit pagination metadata)
        expected_page_size = 50
        if len(current_records) < expected_page_size:
            return False
        
        # Otherwise assume more pages may exist
        return True
