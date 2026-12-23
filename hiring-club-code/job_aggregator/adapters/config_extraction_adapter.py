"""Configuration-driven extraction adapter.

This adapter uses ExtractionProfiles to extract job fields from raw source data
without requiring custom code for each source. The extraction logic is defined
entirely in YAML configuration.

This enables:
- Adding new sources without writing adapter code
- Modifying field mappings via configuration changes
- Reusing extraction logic across similar sources
"""

from typing import Any, Iterator

from job_aggregator.application.extraction_engine import ExtractionEngine
from job_aggregator.domain import (
    AdapterDescriptor,
    AdapterKind,
    CollectionMode,
    InvalidConfigurationError,
    JobRecord,
    Provenance,
)
from job_aggregator.domain.extraction import ExtractionProfile


class ConfigExtractionAdapter:
    """Adapter that extracts job data using configuration-defined extraction profiles.
    
    This adapter delegates field extraction to an ExtractionEngine using an
    ExtractionProfile. It's suitable for sources where the response structure
    is stable and can be described via JSONPath, CSS selectors, or regex.
    
    Usage:
    1. Define an extraction profile in YAML
    2. Configure the source with extraction_profile: profile_id
    3. The adapter automatically applies the profile to raw responses
    """
    
    def __init__(
        self,
        extraction_profile: ExtractionProfile,
        source_id: str,
        adapter_id: str = "config_extraction_adapter",
    ):
        """Initialize the config extraction adapter.
        
        Args:
            extraction_profile: Extraction profile to use for field extraction
            source_id: Source identifier
            adapter_id: Adapter identifier (default: "config_extraction_adapter")
        """
        self.extraction_profile = extraction_profile
        self.source_id = source_id
        self.adapter_id = adapter_id
        self.extraction_engine = ExtractionEngine()
        
        # Create descriptor
        self.descriptor = AdapterDescriptor(
            adapter_id=adapter_id,
            source_id=source_id,
            supported_modes=(
                CollectionMode.DAILY,
                CollectionMode.MONTHLY,
                CollectionMode.ON_DEMAND,
            ),
            adapter_kind=AdapterKind.CONFIG_EXTRACTION,
            schema_version=extraction_profile.schema_version,
            requires_company_context=False,
            description=extraction_profile.metadata.get("description"),
        )
    
    def extract_job_record(
        self,
        raw_data: Any,
        provenance_base: dict[str, Any] | None = None,
    ) -> JobRecord | None:
        """Extract a job record from raw data using the extraction profile.
        
        Args:
            raw_data: Raw source data (JSON, HTML, etc.)
            provenance_base: Base provenance metadata to include
            
        Returns:
            JobRecord if extraction succeeds, None if extraction fails
            
        Raises:
            InvalidConfigurationError: If required fields are missing
        """
        # Apply extraction profile
        result = self.extraction_engine.extract(
            self.extraction_profile,
            raw_data
        )
        
        # Check for required field errors
        required_errors = [
            err for err in result.errors
            if "required" in err.lower() or any(
                field in err
                for field in ["title", "source_record_id"]
            )
        ]
        
        if required_errors:
            raise InvalidConfigurationError(
                f"Extraction failed for required fields: {'; '.join(required_errors)}"
            )
        
        # Build provenance
        provenance = self._build_provenance(provenance_base or {})
        
        # Map extracted fields to JobRecord
        return JobRecord(
            source_record_id=result.fields.get("source_record_id"),
            title=result.fields.get("title"),
            organization=result.fields.get("organization"),
            location=result.fields.get("location"),
            canonical_url=result.fields.get("canonical_url"),
            description=result.fields.get("description"),
            publication_timestamp=result.fields.get("publication_timestamp"),
            collection_timestamp=provenance_base.get("collection_timestamp", ""),
            employment_type=result.fields.get("employment_type"),
            compensation=result.fields.get("compensation"),
            experience=result.fields.get("experience"),
            provenance=provenance,
            source_data=self._extract_source_data(result.fields),
        )
    
    def extract_job_records(
        self,
        raw_data_list: list[Any],
        provenance_base: dict[str, Any] | None = None,
    ) -> Iterator[JobRecord]:
        """Extract multiple job records from a list of raw data items.
        
        Args:
            raw_data_list: List of raw source data items
            provenance_base: Base provenance metadata to include
            
        Yields:
            JobRecord for each successfully extracted item
        """
        for raw_data in raw_data_list:
            try:
                record = self.extract_job_record(raw_data, provenance_base)
                if record:
                    yield record
            except Exception:
                # Skip failed extractions, continue with rest
                continue
    
    def _build_provenance(self, base: dict[str, Any]) -> Provenance:
        """Build provenance metadata for extracted records.
        
        Args:
            base: Base provenance metadata
            
        Returns:
            Provenance object
        """
        return Provenance(
            source_id=self.source_id,
            source_record_url=base.get("source_record_url"),
            collected_via=base.get("collected_via", "config_extraction"),
            policy_version=base.get("policy_version", "1.0"),
            attribution=base.get("attribution", {}),
            redistribution=base.get("redistribution", {}),
        )
    
    def _extract_source_data(self, fields: dict[str, Any]) -> dict[str, Any]:
        """Extract source-specific data fields not in common schema.
        
        Args:
            fields: All extracted fields
            
        Returns:
            Dictionary of source-specific fields
        """
        common_fields = {
            "source_record_id",
            "title",
            "organization",
            "location",
            "canonical_url",
            "description",
            "publication_timestamp",
            "collection_timestamp",
            "employment_type",
            "compensation",
            "experience",
        }
        
        return {
            key: value
            for key, value in fields.items()
            if key not in common_fields and value is not None
        }
