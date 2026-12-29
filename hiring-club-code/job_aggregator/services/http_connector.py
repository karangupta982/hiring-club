"""HTTP connector for job board APIs.

This module implements HTTP-based collection from job board APIs using
connector profiles.
"""

import json
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterator
from urllib.parse import urlencode, urljoin

import requests
from jsonpath_ng import parse as jsonpath_parse

from job_aggregator.domain.connector_profiles import APIConnectorProfile
from job_aggregator.domain.models import JobRecord, Provenance


@dataclass(frozen=True)
class CollectionResult:
    """Result of HTTP collection from a source."""
    
    source_id: str
    records_collected: int
    pages_fetched: int
    duration_ms: int
    success: bool
    errors: tuple[str, ...] = ()
    checkpoint: dict[str, Any] | None = None


class HTTPConnector:
    """HTTP connector for collecting job listings from APIs."""
    
    def __init__(
        self,
        profile: APIConnectorProfile,
        credentials: dict[str, str] | None = None,
        max_pages: int | None = None,
    ):
        """Initialize HTTP connector.
        
        Args:
            profile: API connector profile
            credentials: Optional credentials dict (key name -> value)
            max_pages: Optional maximum pages to fetch
        """
        self.profile = profile
        self.credentials = credentials or {}
        self.max_pages = max_pages
        self.session = requests.Session()
    
    def collect(self) -> CollectionResult:
        """Collect job records from the API.
        
        Returns:
            CollectionResult with records and metrics
        """
        start_time = datetime.now()
        records = []
        errors = []
        pages_fetched = 0
        
        try:
            for record in self._fetch_all_pages():
                if record:  # Only count non-None records
                    records.append(record)
                    pages_fetched += 1
                
                # Check page limit
                if self.max_pages and pages_fetched >= self.max_pages:
                    break
        except Exception as e:
            errors.append(f"Collection failed: {str(e)}")
        
        duration_ms = int((datetime.now() - start_time).total_seconds() * 1000)
        
        return CollectionResult(
            source_id=self.profile.source_id,
            records_collected=len(records),
            pages_fetched=pages_fetched,
            duration_ms=duration_ms,
            success=len(errors) == 0,
            errors=tuple(errors),
        )
    
    def _fetch_all_pages(self) -> Iterator[JobRecord]:
        """Fetch all pages and yield job records.
        
        Yields:
            JobRecord instances
        """
        page = 1
        offset = 0
        total_fetched = 0
        
        while True:
            # Build URL with pagination
            url = self._build_url(page=page, offset=offset)
            
            # Build headers
            headers = self._build_headers()
            
            # Fetch page
            try:
                response = self.session.get(url, headers=headers, timeout=30)
                response.raise_for_status()
                
                data = response.json()
            except requests.RequestException as e:
                raise Exception(f"HTTP request failed: {str(e)}")
            except json.JSONDecodeError as e:
                raise Exception(f"Invalid JSON response: {str(e)}")
            
            # Extract results using JSONPath
            results = self._extract_results(data)
            
            if not results:
                break  # No more results
            
            # Convert to JobRecords
            for result in results:
                record = self._convert_to_job_record(result)
                if record:
                    yield record
                    total_fetched += 1
            
            # Check if we should continue
            if not self._should_fetch_next_page(data, len(results)):
                break
            
            # Update pagination
            if self.profile.pagination_strategy == "page":
                page += 1
            elif self.profile.pagination_strategy == "offset":
                offset += len(results)
            elif self.profile.pagination_strategy == "none":
                break  # Single request
            else:
                break
            
            # Rate limiting pause
            time.sleep(0.1)  # 100ms between requests
    
    def _build_url(self, page: int = 1, offset: int = 0) -> str:
        """Build request URL with pagination.
        
        Args:
            page: Page number (1-indexed)
            offset: Offset value
        
        Returns:
            Complete URL with query parameters
        """
        base = urljoin(self.profile.base_url, self.profile.listing_endpoint)
        
        # Start with profile query params
        params = dict(self.profile.query_params)
        
        # Add pagination params
        if self.profile.pagination_strategy == "page":
            if self.profile.page_param:
                params[self.profile.page_param] = str(page)
            if self.profile.page_size_param:
                params[self.profile.page_size_param] = str(self.profile.query_params.get(
                    self.profile.page_size_param, "100"
                ))
        elif self.profile.pagination_strategy == "offset":
            if self.profile.offset_param:
                params[self.profile.offset_param] = str(offset)
            if self.profile.page_size_param:
                params[self.profile.page_size_param] = str(self.profile.query_params.get(
                    self.profile.page_size_param, "100"
                ))
        
        # Build query string
        if params:
            query = urlencode(params)
            return f"{base}?{query}"
        return base
    
    def _build_headers(self) -> dict[str, str]:
        """Build HTTP headers with credential substitution.
        
        Returns:
            Headers dictionary
        """
        headers = dict(self.profile.headers)
        
        # Substitute credentials
        for key, value in headers.items():
            if value.startswith("${") and value.endswith("}"):
                cred_name = value[2:-1]
                if cred_name in self.credentials:
                    headers[key] = self.credentials[cred_name]
                # If credential not provided, remove the placeholder
                elif cred_name in self.profile.credential_bindings.values():
                    # Required credential missing - will be handled during request
                    pass
        
        return headers
    
    def _extract_results(self, data: dict) -> list[dict]:
        """Extract result items from response using JSONPath.
        
        Args:
            data: Response JSON data
        
        Returns:
            List of result items
        """
        if not self.profile.results_path:
            return [data] if isinstance(data, dict) else data if isinstance(data, list) else []
        
        try:
            jsonpath_expr = jsonpath_parse(self.profile.results_path)
            matches = jsonpath_expr.find(data)
            results = [match.value for match in matches]
            
            # Special handling for Remote OK (skip first "legal" entry)
            if self.profile.source_id == "remote-ok" and results:
                return [r for r in results if isinstance(r, dict) and r.get('id')]
            
            return results
        except Exception as e:
            raise Exception(f"JSONPath extraction failed: {str(e)}")
    
    def _convert_to_job_record(self, result: dict) -> JobRecord | None:
        """Convert API result to JobRecord.
        
        Args:
            result: API result dictionary
        
        Returns:
            JobRecord or None if conversion fails
        """
        try:
            # Build provenance
            provenance = Provenance(
                source_id=self.profile.source_id,
                source_record_url=self._extract_field(result, "url"),
                collected_via="api",
                policy_version="1.0",
                attribution={
                    "source": self.profile.source_id,
                    "access_method": "api",
                },
                redistribution={
                    "status": "allowed_with_attribution",
                },
            )
            
            # Extract mapped fields
            source_record_id = self._extract_field(result, "id")
            title = self._extract_field(result, "title")
            organization = self._extract_field(result, "organization") or self._extract_field(result, "company")
            location = self._extract_field(result, "location")
            canonical_url = self._extract_field(result, "url")
            description = self._extract_field(result, "description")
            publication_timestamp = self._extract_field(result, "posted_at")
            employment_type = self._extract_field(result, "employment_type")
            
            # Parse compensation if present
            compensation = None
            salary = self._extract_field(result, "salary")
            salary_min = self._extract_field(result, "salary_min")
            salary_max = self._extract_field(result, "salary_max")
            
            if salary or salary_min or salary_max:
                compensation = {}
                if salary:
                    compensation["raw"] = salary
                if salary_min:
                    compensation["min"] = salary_min
                if salary_max:
                    compensation["max"] = salary_max
            
            # Experience field
            experience = self._extract_field(result, "experience")
            
            # Build JobRecord
            return JobRecord(
                source_record_id=str(source_record_id) if source_record_id else None,
                collection_timestamp=datetime.now().isoformat(),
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
                source_data=result,  # Preserve original API response
            )
        except Exception as e:
            # Skip records that fail conversion
            return None
    
    def _extract_field(self, result: dict, field_name: str) -> Any:
        """Extract a mapped field from API result.
        
        Args:
            result: API result dictionary
            field_name: Target field name in JobRecord
        
        Returns:
            Field value or None
        """
        # Find API field name for this target field
        api_field = None
        for api_key, target_key in self.profile.field_mapping.items():
            if target_key == field_name:
                api_field = api_key
                break
        
        if api_field is None:
            return None
        
        # Handle nested fields (e.g., "fields.title")
        if '.' in api_field:
            parts = api_field.split('.')
            value = result
            for part in parts:
                if isinstance(value, dict):
                    value = value.get(part)
                else:
                    return None
            return value
        
        # Simple field extraction
        value = result.get(api_field)
        
        # Handle list fields (take first element)
        if isinstance(value, list) and value:
            return value[0]
        
        return value
    
    def _should_fetch_next_page(self, data: dict, results_count: int) -> bool:
        """Determine if another page should be fetched.
        
        Args:
            data: Response data
            results_count: Number of results in current page
        
        Returns:
            True if should fetch next page
        """
        # No pagination
        if self.profile.pagination_strategy == "none":
            return False
        
        # Empty results - no more pages
        if results_count == 0:
            return False
        
        # Check max pages limit
        if self.max_pages:
            # This check happens in the main loop
            pass
        
        # For Remote OK, single request gets all results
        if self.profile.source_id == "remote-ok":
            return False
        
        # Check declared total
        if self.profile.total_count_path:
            try:
                jsonpath_expr = jsonpath_parse(self.profile.total_count_path)
                matches = jsonpath_expr.find(data)
                if matches:
                    total = matches[0].value
                    # Would need to track current position to compare
            except Exception:
                pass
        
        # Default: continue if we got results
        return results_count > 0


def create_http_connector(
    profile: APIConnectorProfile,
    credentials: dict[str, str] | None = None,
    max_pages: int | None = None,
) -> HTTPConnector:
    """Create an HTTP connector for a profile.
    
    Args:
        profile: API connector profile
        credentials: Optional credentials
        max_pages: Optional max pages limit
    
    Returns:
        Configured HTTPConnector
    """
    return HTTPConnector(profile, credentials, max_pages)
