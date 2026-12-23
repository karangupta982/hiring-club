"""Example Daily API Adapter - Fixture-based implementation.

This adapter demonstrates:
- Public API adapter contract implementation
- Pagination with page-based checkpoints
- Policy-aware HTTP client usage
- Record normalization and provenance tracking
- Error handling and retry classification
- Empty result validation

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


class ExampleDailyApiAdapter:
    """Example daily API adapter using fixtures.
    
    This adapter demonstrates the SourceAdapter protocol implementation
    for a daily collection source that:
    - Fetches job listings from a paginated API endpoint
    - Tracks progress with page-based checkpoints
    - Normalizes records to the common JobRecord schema
    - Preserves provenance and attribution metadata
    - Handles pagination boundaries and empty results
    
    The adapter uses the PolicyAwareHttpClient which enforces:
    - Request rate limits
    - Page count limits
    - Retry behavior
    - Host boundaries
    - Automation blocking detection
    
    **This adapter is fixture-backed and DISABLED in example config.**
    Real usage requires verified access and redistribution evidence.
    """
    
    def __init__(self) -> None:
        """Initialize the adapter with its descriptor."""
        self._descriptor = AdapterDescriptor(
            source_id="example_daily_api",
            adapter_id="example_api_adapter",
            supported_modes=(CollectionMode.DAILY,),
            adapter_kind=AdapterKind.PUBLIC_API,
            schema_version="1.0",
            requires_company_context=False,
        )
    
    @property
    def descriptor(self) -> AdapterDescriptor:
        """Return adapter metadata."""
        return self._descriptor
    
    def collect(self, context: CollectionContext) -> Iterator[AdapterEvent]:
        """Collect job records from the example daily API.
        
        This implementation demonstrates:
        1. Resume from checkpoint if available
        2. Paginated collection with page-based checkpoints
        3. Record normalization with provenance
        4. Empty result detection
        5. Policy-aware HTTP requests
        6. Error classification
        
        Args:
            context: Collection context with policy-aware transports
            
        Yields:
            AdapterEvent instances:
            - JobCollected for each normalized record
            - CheckpointCompleted after each successful page
            - EmptyObserved when a page has zero records
            - SourceWarning for non-fatal issues
            
        Raises:
            CollectionError: For non-retryable collection failures
            AutomationBlockedError: When blocked by login/CAPTCHA/bot detection
        """
        # Determine starting page from checkpoint or begin at page 1
        start_page = self._get_start_page(context.checkpoint)
        
        # Get pagination limits from policy
        max_pages = self._get_max_pages(context)
        
        page = start_page
        total_jobs = 0
        
        while True:
            # Check if we've reached the page limit
            if max_pages and (page - start_page + 1) > max_pages:
                yield SourceWarning(
                    category="pagination_limit",
                    message=f"Reached maximum page limit ({max_pages})",
                )
                break
            
            # Fetch page from the API
            try:
                records = self._fetch_page(context, page)
            except Exception as e:
                # Let orchestrator handle retries and error classification
                raise
            
            # Handle empty page
            if not records:
                yield EmptyObserved(
                    message=f"Page {page} returned zero records"
                )
                # For daily APIs, an empty first page may indicate no new data
                # or a source issue - let the orchestrator apply validation rules
                if page == 1:
                    break
                # Empty page in the middle may indicate end of pagination
                break
            
            # Normalize and emit records
            for raw_record in records:
                try:
                    job_record = self._normalize_record(raw_record, context)
                    yield JobCollected(record=job_record)
                    total_jobs += 1
                except Exception as e:
                    # Log normalization issues but continue processing
                    yield SourceWarning(
                        category="normalization_error",
                        message=f"Failed to normalize record: {str(e)[:100]}",
                    )
                    continue
            
            # Emit checkpoint after successful page processing
            checkpoint = Checkpoint(
                source_id=context.source.source_id,
                checkpoint_type=CheckpointType.PAGE,
                checkpoint_value=page,
                schema_version=self._descriptor.schema_version,
                created_at=context.clock.now(),
                items_processed=total_jobs,
                metadata={"last_page": page, "records_in_page": len(records)},
            )
            yield CheckpointCompleted(checkpoint=checkpoint)
            
            # Check if we should continue pagination
            if not self._has_next_page(records, context):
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
        
        Args:
            context: Collection context with policy snapshot
            
        Returns:
            Maximum pages to collect, or None for unlimited
        """
        return context.policy.limits.max_pages if context.policy.limits else None
    
    def _fetch_page(
        self,
        context: CollectionContext,
        page: int,
    ) -> list[dict[str, Any]]:
        """Fetch a single page of records from the API.
        
        This demonstrates policy-aware HTTP client usage. The client
        automatically enforces rate limits, retries, timeouts, and
        detects automation blocking.
        
        Args:
            context: Collection context with HTTP client
            page: Page number to fetch (1-indexed)
            
        Returns:
            List of raw record dictionaries from the API
            
        Raises:
            CollectionError: For non-retryable failures
            AutomationBlockedError: When blocked by the source
        """
        # Build API request URL with pagination
        base_url = context.source.metadata.get("api_base_url", "https://api.example.com")
        url = f"{base_url}/jobs"
        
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
                message="Failed to parse JSON response",
                category="schema_changed",
                details={"page": page, "error": str(e)},
            )
        
        # Extract records from response
        # Adapt this based on actual API response structure
        if isinstance(data, dict):
            records = data.get("jobs", [])
            if not isinstance(records, list):
                records = []
        elif isinstance(data, list):
            records = data
        else:
            records = []
        
        return records
    
    def _normalize_record(
        self,
        raw_record: dict[str, Any],
        context: CollectionContext,
    ) -> JobRecord:
        """Normalize a raw API record to the common JobRecord schema.
        
        This demonstrates:
        - Extracting common fields from source-specific structure
        - Handling missing/null fields explicitly
        - Preserving source-specific data
        - Creating provenance metadata
        - Applying redistribution policy
        
        Args:
            raw_record: Raw record dictionary from the API
            context: Collection context with policy information
            
        Returns:
            Normalized JobRecord with provenance and attribution
        """
        # Extract common fields - all are explicitly nullable
        source_record_id = raw_record.get("id")
        if source_record_id is not None:
            source_record_id = str(source_record_id)
        
        title = raw_record.get("title")
        organization = raw_record.get("company") or raw_record.get("organization")
        location = raw_record.get("location")
        
        # Build canonical URL if record ID is available
        canonical_url = None
        if source_record_id:
            base_url = context.source.metadata.get("api_base_url", "https://api.example.com")
            canonical_url = f"{base_url}/jobs/{source_record_id}"
        
        description = raw_record.get("description")
        
        # Parse publication timestamp if available
        publication_timestamp = None
        if "published_at" in raw_record and raw_record["published_at"]:
            publication_timestamp = raw_record["published_at"]
        elif "created_at" in raw_record and raw_record["created_at"]:
            publication_timestamp = raw_record["created_at"]
        
        # Collection timestamp from context clock
        collection_timestamp = context.clock.now().isoformat()
        
        # Employment type
        employment_type = raw_record.get("employment_type") or raw_record.get("type")
        
        # Compensation - preserve structure if available
        compensation = None
        if "salary" in raw_record and raw_record["salary"]:
            compensation = {
                "raw": raw_record["salary"],
                "currency": raw_record.get("currency"),
                "min": raw_record.get("salary_min"),
                "max": raw_record.get("salary_max"),
            }
        
        # Experience - preserve as-is without requiring it
        experience = None
        if "experience" in raw_record:
            experience = raw_record["experience"]
        elif "experience_level" in raw_record:
            experience = raw_record["experience_level"]
        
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
            "id", "title", "company", "organization", "location",
            "description", "published_at", "created_at", "employment_type",
            "type", "salary", "currency", "salary_min", "salary_max",
            "experience", "experience_level",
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
    ) -> bool:
        """Determine if there are more pages to fetch.
        
        This is a simplified heuristic. Real APIs may provide explicit
        pagination metadata (e.g., has_next, total_pages, next_url).
        
        For testing purposes, we continue pagination as long as we got
        some records (even if fewer than page size), to allow fixture
        testing with small page sizes.
        
        Args:
            current_records: Records from the current page
            context: Collection context
            
        Returns:
            True if pagination should continue
        """
        # If page was empty, no more pages
        if not current_records:
            return False
        
        # In production, check API pagination metadata here
        # For now, assume more pages may exist if we got any records
        # Real implementations should check response headers or body for pagination info
        return True
