"""Example On-Demand Opportunity Adapter - Fixture-based implementation.

This adapter demonstrates:
- On-Demand collection mode (never auto-scheduled, explicitly triggered)
- Opportunity platform integration (Turing, Toptal, Upwork, etc.)
- Two collection patterns:
  1. Full listing collection (when platform API permits)
  2. URL-only mode (when platform doesn't allow listing scraping)
- Policy-aware HTTP client usage
- Minimal pagination (opportunities are typically pre-filtered)
- Record normalization for opportunity listings

The adapter is DISABLED until real policy evidence is provided.
Do not name or enable an unverified source as permitted.

IMPORTANT: This adapter is for ON_DEMAND mode only. It never runs automatically
through daily/monthly schedules and must be explicitly requested by an operator.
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


class ExampleOnDemandOpportunitiesAdapter:
    """Example on-demand opportunity adapter using fixtures.
    
    This adapter demonstrates the SourceAdapter protocol implementation
    for an on-demand opportunity collection source that:
    - Collects AI-work/talent platform opportunities (Turing, Toptal, etc.)
    - Only runs when explicitly triggered (never scheduled)
    - Supports two patterns:
      a) Full listing collection (when API permits)
      b) URL-only collection (when platform prohibits listing scraping)
    - Uses minimal pagination (opportunities often pre-filtered by user/profile)
    - Normalizes opportunity data to JobRecord schema
    
    The adapter uses the PolicyAwareHttpClient which enforces:
    - Request rate limits (typically stricter for on-demand)
    - Page/record count limits
    - Retry behavior
    - Host boundaries
    - Automation blocking detection
    
    **This adapter is fixture-backed and DISABLED in example config.**
    Real usage requires verified access and redistribution evidence.
    
    **ON-DEMAND MODE ONLY:** This adapter is never scheduled automatically.
    It must be explicitly selected through CLI or REST interface.
    """
    
    def __init__(self, url_only_mode: bool = False) -> None:
        """Initialize the adapter with its descriptor.
        
        Args:
            url_only_mode: If True, collect only URLs (for platforms that
                          don't permit full listing collection)
        """
        self._url_only_mode = url_only_mode
        self._descriptor = AdapterDescriptor(
            source_id="example_ondemand_opportunities",
            adapter_id="example_opportunity_adapter",
            supported_modes=(CollectionMode.ON_DEMAND,),  # ON_DEMAND only
            adapter_kind=AdapterKind.PUBLIC_API,
            schema_version="1.0",
            requires_company_context=False,
        )
    
    @property
    def descriptor(self) -> AdapterDescriptor:
        """Return adapter metadata."""
        return self._descriptor
    
    def collect(self, context: CollectionContext) -> Iterator[AdapterEvent]:
        """Collect opportunity records from the on-demand platform.
        
        This implementation demonstrates:
        1. On-demand explicit collection (no auto-scheduling)
        2. Two collection modes:
           - Full listing: collect title, org, description, etc.
           - URL-only: collect just verified URLs when platform prohibits scraping
        3. Minimal pagination (opportunities often pre-filtered)
        4. Policy-aware HTTP requests
        5. Opportunity-specific field handling
        
        Args:
            context: Collection context with policy-aware transports
            
        Yields:
            AdapterEvent instances:
            - JobCollected for each normalized opportunity record
            - CheckpointCompleted after each successful page/batch
            - EmptyObserved when no opportunities are available
            - SourceWarning for non-fatal issues
            
        Raises:
            CollectionError: For non-retryable collection failures
            AutomationBlockedError: When blocked by login/CAPTCHA/bot detection
        """
        # Determine starting page from checkpoint or begin at page 1
        start_page = self._get_start_page(context.checkpoint)
        
        # Get pagination limits from policy (typically strict for on-demand)
        max_pages = self._get_max_pages(context)
        max_records = self._get_max_records(context)
        
        page = start_page
        total_opportunities = 0
        
        # Check if we're in URL-only mode from metadata or config
        url_only = self._url_only_mode or context.source.metadata.get("url_only_mode", False)
        
        if url_only:
            yield SourceWarning(
                category="url_only_mode",
                message="Platform does not permit listing collection - collecting URLs only",
            )
        
        while True:
            # Check if we've reached the page limit
            if max_pages and (page - start_page + 1) > max_pages:
                yield SourceWarning(
                    category="pagination_limit",
                    message=f"Reached maximum page limit ({max_pages})",
                )
                break
            
            # Check if we've reached the record limit before fetching
            if max_records and total_opportunities >= max_records:
                yield SourceWarning(
                    category="record_limit",
                    message=f"Reached maximum record limit ({max_records})",
                )
                break
            
            # Fetch page from the API
            try:
                records = self._fetch_page(context, page, url_only)
            except Exception as e:
                # Let orchestrator handle retries and error classification
                raise
            
            # Handle empty page
            if not records:
                yield EmptyObserved(
                    message=f"Page {page} returned zero opportunities"
                )
                # For on-demand, empty result may mean no matching opportunities
                # for the current user/query/filter
                break
            
            # Normalize and emit records
            records_in_page = 0
            hit_record_limit = False
            for raw_record in records:
                # Check record limit before processing
                if max_records and total_opportunities >= max_records:
                    hit_record_limit = True
                    break
                
                try:
                    if url_only:
                        opportunity_record = self._normalize_url_only_record(raw_record, context)
                    else:
                        opportunity_record = self._normalize_full_record(raw_record, context)
                    
                    yield JobCollected(record=opportunity_record)
                    total_opportunities += 1
                    records_in_page += 1
                except Exception as e:
                    # Log normalization issues but continue processing
                    yield SourceWarning(
                        category="normalization_error",
                        message=f"Failed to normalize opportunity record: {str(e)[:100]}",
                    )
                    continue
            
            # Emit checkpoint after successful page processing
            checkpoint = Checkpoint(
                source_id=context.source.source_id,
                checkpoint_type=CheckpointType.PAGE,
                checkpoint_value=page,
                schema_version=self._descriptor.schema_version,
                created_at=context.clock.now(),
                items_processed=total_opportunities,
                metadata={
                    "last_page": page,
                    "records_in_page": records_in_page,
                    "url_only_mode": url_only,
                },
            )
            yield CheckpointCompleted(checkpoint=checkpoint)
            
            # Check if we hit the record limit
            if hit_record_limit:
                yield SourceWarning(
                    category="record_limit",
                    message=f"Reached maximum record limit ({max_records})",
                )
                break
            
            # For on-demand sources, pagination is typically minimal
            # Often there's only 1 page or very few pages
            if not self._has_next_page(records, context, page):
                break
            
            page += 1
    
    def _get_start_page(self, checkpoint: Checkpoint | None) -> int:
        """Determine the starting page from checkpoint.
        
        Args:
            checkpoint: Optional checkpoint from previous run
            
        Returns:
            Page number to start from (1-indexed)
        """
        if checkpoint is None:
            return 1
        
        if checkpoint.checkpoint_type != CheckpointType.PAGE:
            return 1
        
        # Resume from the page AFTER the last completed checkpoint
        last_page = checkpoint.checkpoint_value
        if isinstance(last_page, int):
            return last_page + 1
        
        return 1
    
    def _get_max_pages(self, context: CollectionContext) -> int | None:
        """Get maximum pages limit from policy.
        
        On-demand sources typically have stricter pagination limits.
        
        Args:
            context: Collection context with policy snapshot
            
        Returns:
            Maximum pages to collect, or None for unlimited
        """
        return context.policy.limits.max_pages if context.policy.limits else None
    
    def _get_max_records(self, context: CollectionContext) -> int | None:
        """Get maximum records limit from policy.
        
        On-demand sources often have explicit record limits.
        
        Args:
            context: Collection context with policy snapshot
            
        Returns:
            Maximum records to collect, or None for unlimited
        """
        return context.policy.limits.max_records if context.policy.limits else None
    
    def _fetch_page(
        self,
        context: CollectionContext,
        page: int,
        url_only: bool,
    ) -> list[dict[str, Any]]:
        """Fetch a single page of opportunity records from the API.
        
        This demonstrates policy-aware HTTP client usage. The client
        automatically enforces rate limits, retries, timeouts, and
        detects automation blocking.
        
        Args:
            context: Collection context with HTTP client
            page: Page number to fetch (1-indexed)
            url_only: Whether to request URL-only data
            
        Returns:
            List of raw opportunity dictionaries from the API
            
        Raises:
            CollectionError: For non-retryable failures
            AutomationBlockedError: When blocked by the source
        """
        # Build API request URL with pagination
        base_url = context.source.metadata.get("api_base_url", "https://api.opportunities.example.com")
        
        # Different endpoints for URL-only vs full listing
        if url_only:
            url = f"{base_url}/opportunities/urls"
        else:
            url = f"{base_url}/opportunities"
        
        # Prepare request parameters
        # On-demand sources may require authentication or user context
        params: dict[str, Any] = {
            "page": page,
            "per_page": 20,  # Smaller page size for on-demand
        }
        
        # Add URL-only flag if applicable
        if url_only:
            params["fields"] = "id,url,title,updated_at"
        
        # Make request using policy-aware client
        # The client handles rate limiting, retries, and automation detection
        from job_aggregator.ports.transport import HttpRequest
        
        request = HttpRequest(
            method="GET",
            url=url,
            headers={
                "Accept": "application/json",
                "User-Agent": "JobAggregator/1.0 (Policy-Compliant Bot)",
                # On-demand sources may require API key (from config)
                # "Authorization": f"Bearer {context.source.metadata.get('api_key')}",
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
                message="Failed to parse JSON response",
                category="schema_changed",
                details={"page": page, "url_only": url_only, "error": str(e)},
            )
        
        # Extract records from response
        # Adapt this based on actual API response structure
        if isinstance(data, dict):
            records = data.get("opportunities", [])
            if not isinstance(records, list):
                records = []
        elif isinstance(data, list):
            records = data
        else:
            records = []
        
        return records
    
    def _normalize_full_record(
        self,
        raw_record: dict[str, Any],
        context: CollectionContext,
    ) -> JobRecord:
        """Normalize a full opportunity record to the JobRecord schema.
        
        This handles full listing collection when the platform permits it.
        
        Args:
            raw_record: Raw opportunity dictionary from the API
            context: Collection context with policy information
            
        Returns:
            Normalized JobRecord with provenance and attribution
        """
        # Extract common fields - all are explicitly nullable
        source_record_id = raw_record.get("id")
        if source_record_id is not None:
            source_record_id = str(source_record_id)
        
        # Opportunity-specific: title may be project/gig/role title
        title = raw_record.get("title") or raw_record.get("project_title") or raw_record.get("role")
        
        # Organization may be client name or platform name
        organization = raw_record.get("client") or raw_record.get("company") or raw_record.get("organization")
        
        # Location may be "Remote", "Anywhere", or specific location
        location = raw_record.get("location") or raw_record.get("work_location")
        
        # Build canonical URL if record ID is available
        canonical_url = None
        # Prefer the URL from the record if available
        if "url" in raw_record and raw_record["url"]:
            canonical_url = raw_record["url"]
        elif source_record_id:
            # Fallback: construct URL from API base and record ID
            base_url = context.source.metadata.get("api_base_url", "https://api.opportunities.example.com")
            canonical_url = f"{base_url}/opportunities/{source_record_id}"
        
        # Description may be project description or requirements
        description = raw_record.get("description") or raw_record.get("requirements")
        
        # Parse publication timestamp if available
        publication_timestamp = None
        if "published_at" in raw_record and raw_record["published_at"]:
            publication_timestamp = raw_record["published_at"]
        elif "created_at" in raw_record and raw_record["created_at"]:
            publication_timestamp = raw_record["created_at"]
        elif "posted_at" in raw_record and raw_record["posted_at"]:
            publication_timestamp = raw_record["posted_at"]
        
        # Collection timestamp from context clock
        collection_timestamp = context.clock.now().isoformat()
        
        # Employment type - opportunities may be contract/freelance/project
        employment_type = raw_record.get("employment_type") or raw_record.get("engagement_type") or raw_record.get("type")
        
        # Compensation - may be hourly rate, project budget, or salary range
        compensation = None
        if "compensation" in raw_record and raw_record["compensation"]:
            compensation = raw_record["compensation"]
        elif "rate" in raw_record and raw_record["rate"]:
            compensation = {
                "type": "hourly" if "hourly" in str(raw_record.get("rate_type", "")) else "fixed",
                "rate": raw_record["rate"],
                "currency": raw_record.get("currency"),
            }
        elif "budget" in raw_record and raw_record["budget"]:
            compensation = {
                "type": "project",
                "budget": raw_record["budget"],
                "currency": raw_record.get("currency"),
            }
        
        # Experience - preserve as-is without requiring it
        experience = None
        if "experience" in raw_record:
            experience = raw_record["experience"]
        elif "experience_level" in raw_record:
            experience = raw_record["experience_level"]
        elif "skill_level" in raw_record:
            experience = raw_record["skill_level"]
        
        # Create provenance metadata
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
    
    def _normalize_url_only_record(
        self,
        raw_record: dict[str, Any],
        context: CollectionContext,
    ) -> JobRecord:
        """Normalize a URL-only opportunity record to the JobRecord schema.
        
        This handles URL-only collection when the platform doesn't permit
        full listing scraping. Only canonical URLs and minimal metadata
        are collected.
        
        Args:
            raw_record: Raw URL record from the API
            context: Collection context with policy information
            
        Returns:
            Normalized JobRecord with minimal fields and provenance
        """
        # Extract minimal fields for URL-only mode
        source_record_id = raw_record.get("id")
        if source_record_id is not None:
            source_record_id = str(source_record_id)
        
        # In URL-only mode, we only get the URL and maybe title/updated_at
        canonical_url = raw_record.get("url")
        title = raw_record.get("title")  # May be null
        
        # Publication timestamp (may be "updated_at" in URL-only mode)
        publication_timestamp = None
        if "updated_at" in raw_record and raw_record["updated_at"]:
            publication_timestamp = raw_record["updated_at"]
        elif "published_at" in raw_record and raw_record["published_at"]:
            publication_timestamp = raw_record["published_at"]
        
        # Collection timestamp from context clock
        collection_timestamp = context.clock.now().isoformat()
        
        # Create provenance metadata
        provenance = Provenance(
            source_id=context.source.source_id,
            source_record_url=canonical_url,
            collected_via=context.policy.access_method.value,
            policy_version=context.policy.policy_version,
            attribution=Attribution(
                required=True,  # URL-only always requires attribution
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
        
        # In URL-only mode, most fields are null
        # Only preserve what the API provides
        source_data = {
            "url_only_mode": True,
            "original_id": raw_record.get("id"),
        }
        
        # Create minimal normalized record
        return JobRecord(
            source_record_id=source_record_id,
            collection_timestamp=collection_timestamp,
            provenance=provenance,
            title=title,
            organization=None,  # Not available in URL-only mode
            location=None,
            canonical_url=canonical_url,
            description=None,  # Not available in URL-only mode
            publication_timestamp=publication_timestamp,
            employment_type=None,
            compensation=None,
            experience=None,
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
            raw_record: Raw record from source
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
            "id", "title", "project_title", "role", "client", "company", "organization",
            "location", "work_location", "url", "description", "requirements",
            "published_at", "created_at", "posted_at", "employment_type",
            "engagement_type", "type", "compensation", "rate", "rate_type",
            "budget", "currency", "experience", "experience_level", "skill_level",
            "updated_at",
        }
        
        filtered = {}
        for key, value in raw_record.items():
            # Skip common fields (already normalized)
            if key in common_fields:
                continue
            # Include if specifically allowed
            if key in allowed_fields:
                filtered[key] = value
        
        return filtered
    
    def _has_next_page(
        self,
        current_records: list[dict[str, Any]],
        context: CollectionContext,
        current_page: int,
    ) -> bool:
        """Determine if there are more pages to fetch.
        
        For on-demand sources, pagination is typically minimal.
        Many opportunity platforms return all results in one page
        or provide explicit pagination metadata.
        
        Args:
            current_records: Records from the current page
            context: Collection context
            current_page: Current page number
            
        Returns:
            True if pagination should continue
        """
        # If page was empty, no more pages
        if not current_records:
            return False
        
        # On-demand sources often have explicit "has_more" or "next_page" indicators
        # For fixture testing, we'll limit to a small number of pages
        # In production, check API pagination metadata from response headers or body
        
        # Conservative default for on-demand: stop after first page
        # unless explicitly told there are more pages
        # This prevents excessive pagination on platforms that return
        # pre-filtered/personalized results
        return False
