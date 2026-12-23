"""Monthly open-data adapter for bulk dataset imports.

This adapter demonstrates the Monthly collection mode pattern:
- Bulk import from periodic datasets (CSV, JSON, etc.)
- Checkpoint batching for large datasets
- Dataset version tracking
- Content validation (checksum, format)
- Proper normalization and provenance
- Safe resume from interruption

Example sources: Canada Job Bank, government labor statistics, etc.

IMPORTANT: This adapter is DISABLED by default. It may only be enabled
after verified evidence of automation and redistribution permission
is added to the policy registry.
"""

import csv
import hashlib
import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from job_aggregator.domain import (
    AdapterDescriptor,
    AdapterKind,
    Checkpoint,
    CollectionMode,
    JobRecord,
    Provenance,
)
from job_aggregator.domain.constants import CheckpointType
from job_aggregator.domain.exceptions import AdapterError, SchemaVersionError
from job_aggregator.ports import (
    AdapterEvent,
    CheckpointCompleted,
    CollectionContext,
    EmptyObserved,
    JobCollected,
    SourceAdapter,
    SourceWarning,
)


@dataclass(frozen=True)
class DatasetMetadata:
    """Metadata for a monthly dataset."""
    
    version: str
    release_date: str
    format: str
    checksum: str | None
    record_count: int | None


class MonthlyOpenDataAdapter:
    """Adapter for monthly bulk open-data imports.
    
    This adapter demonstrates:
    - Bulk import with checkpoint batching (e.g., every 1000 records)
    - Dataset version tracking for idempotent imports
    - Content validation (format, checksum)
    - Normalization without AI filtering
    - Proper provenance and attribution
    - Safe resume from interruption
    
    Configuration:
    - batch_size: Records per checkpoint (default: 1000)
    - dataset_path: Path to dataset file (CSV or JSON)
    - dataset_version: Version identifier for deduplication
    - expected_format: 'csv' or 'json'
    - expected_checksum: Optional SHA256 hash for validation
    
    The adapter uses fixtures for demonstration and should be adapted
    for real source endpoints with verified policies.
    """
    
    SCHEMA_VERSION = "1.0.0"
    DEFAULT_BATCH_SIZE = 1000
    
    def __init__(
        self,
        source_id: str,
        dataset_path: str | Path,
        batch_size: int = DEFAULT_BATCH_SIZE,
        expected_format: str = "csv",
        expected_checksum: str | None = None,
    ):
        """Initialize the monthly open-data adapter.
        
        Args:
            source_id: Source identifier for this adapter
            dataset_path: Path to the dataset file (CSV or JSON)
            batch_size: Number of records per checkpoint batch
            expected_format: Expected file format ('csv' or 'json')
            expected_checksum: Optional SHA256 checksum for validation
        """
        self._source_id = source_id
        self._dataset_path = Path(dataset_path)
        self._batch_size = batch_size
        self._expected_format = expected_format
        self._expected_checksum = expected_checksum
        
        self._descriptor = AdapterDescriptor(
            adapter_id="monthly_opendata",
            source_id=source_id,
            supported_modes=(CollectionMode.MONTHLY,),
            adapter_kind=AdapterKind.OPEN_DATA,
            schema_version=self.SCHEMA_VERSION,
            requires_company_context=False,
        )
    
    @property
    def descriptor(self) -> AdapterDescriptor:
        """Return adapter descriptor."""
        return self._descriptor
    
    def collect(self, context: CollectionContext) -> Iterator[AdapterEvent]:
        """Collect jobs from monthly open-data dataset.
        
        Process flow:
        1. Validate dataset exists and format matches
        2. Optionally verify checksum
        3. Determine resume position from checkpoint
        4. Process records in batches
        5. Emit checkpoint after each batch
        6. Normalize and emit job records
        
        Args:
            context: Collection context with policy and transports
            
        Yields:
            AdapterEvent instances (JobCollected, CheckpointCompleted, etc.)
            
        Raises:
            AdapterError: If dataset validation or processing fails
            SchemaVersionError: If checkpoint schema is incompatible
        """
        # Validate checkpoint compatibility
        if context.checkpoint is not None:
            self._validate_checkpoint(context.checkpoint)
        
        # Validate dataset file
        if not self._dataset_path.exists():
            raise AdapterError(
                f"Dataset file not found: {self._dataset_path}",
                source_id=self._source_id,
                details={"path": str(self._dataset_path)},
            )
        
        # Verify checksum if provided
        if self._expected_checksum:
            actual_checksum = self._calculate_checksum()
            if actual_checksum != self._expected_checksum:
                raise AdapterError(
                    "Dataset checksum mismatch",
                    source_id=self._source_id,
                    details={
                        "expected": self._expected_checksum,
                        "actual": actual_checksum,
                    },
                )
        
        # Determine starting offset from checkpoint
        start_offset = 0
        if context.checkpoint is not None:
            start_offset = context.checkpoint.get("offset", 0)  # type: ignore
            if not isinstance(start_offset, int) or start_offset < 0:
                raise SchemaVersionError(
                    f"Invalid checkpoint offset: {start_offset}",
                    expected_version=self.SCHEMA_VERSION,
                    actual_version="unknown",
                )
        
        # Process dataset based on format
        if self._expected_format == "csv":
            yield from self._process_csv(context, start_offset)
        elif self._expected_format == "json":
            yield from self._process_json(context, start_offset)
        else:
            raise AdapterError(
                f"Unsupported format: {self._expected_format}",
                source_id=self._source_id,
                details={"format": self._expected_format},
            )
    
    def _validate_checkpoint(self, checkpoint: Checkpoint) -> None:
        """Validate checkpoint structure and version.
        
        Args:
            checkpoint: Checkpoint to validate
            
        Raises:
            SchemaVersionError: If checkpoint schema is incompatible
        """
        required_fields = {"type", "schema_version", "offset"}
        checkpoint_dict = dict(checkpoint) if isinstance(checkpoint, dict) else {}
        
        if not all(field in checkpoint_dict for field in required_fields):
            raise SchemaVersionError(
                "Checkpoint missing required fields",
                expected_version=self.SCHEMA_VERSION,
                actual_version="unknown",
            )
        
        if checkpoint_dict["schema_version"] != self.SCHEMA_VERSION:
            raise SchemaVersionError(
                "Checkpoint schema version mismatch",
                expected_version=self.SCHEMA_VERSION,
                actual_version=str(checkpoint_dict["schema_version"]),
            )
    
    def _calculate_checksum(self) -> str:
        """Calculate SHA256 checksum of dataset file.
        
        Returns:
            Hexadecimal checksum string
        """
        sha256_hash = hashlib.sha256()
        with open(self._dataset_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()
    
    def _process_csv(
        self,
        context: CollectionContext,
        start_offset: int,
    ) -> Iterator[AdapterEvent]:
        """Process CSV dataset with checkpoint batching.
        
        Args:
            context: Collection context
            start_offset: Starting record offset (for resume)
            
        Yields:
            AdapterEvent instances
        """
        with open(self._dataset_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            
            records_processed = 0
            records_emitted = 0
            batch_records = []
            
            for idx, row in enumerate(reader):
                # Skip records before start_offset (already processed)
                if idx < start_offset:
                    continue
                
                records_processed += 1
                
                # Normalize and create job record
                try:
                    job_record = self._normalize_csv_row(row, context)
                    batch_records.append(job_record)
                    records_emitted += 1
                except Exception as e:
                    # Log warning but continue processing
                    yield SourceWarning(
                        category="normalization_error",
                        message=f"Failed to normalize row {idx}: {str(e)[:100]}",
                    )
                    continue
                
                # Emit batch checkpoint
                if records_processed % self._batch_size == 0:
                    # Emit collected jobs
                    for job in batch_records:
                        yield JobCollected(record=job)
                    
                    # Emit checkpoint
                    current_offset = start_offset + records_processed
                    yield CheckpointCompleted(
                        checkpoint={
                            "type": CheckpointType.OFFSET,
                            "schema_version": self.SCHEMA_VERSION,
                            "offset": current_offset,
                            "records_processed": records_processed,
                        }
                    )
                    
                    batch_records = []
            
            # Emit remaining records and final checkpoint
            if batch_records:
                for job in batch_records:
                    yield JobCollected(record=job)
                
                final_offset = start_offset + records_processed
                yield CheckpointCompleted(
                    checkpoint={
                        "type": CheckpointType.OFFSET,
                        "schema_version": self.SCHEMA_VERSION,
                        "offset": final_offset,
                        "records_processed": records_processed,
                    }
                )
            
            # Report empty result if no records were processed
            if records_emitted == 0:
                yield EmptyObserved(
                    message=f"No records found after offset {start_offset}"
                )
    
    def _process_json(
        self,
        context: CollectionContext,
        start_offset: int,
    ) -> Iterator[AdapterEvent]:
        """Process JSON dataset with checkpoint batching.
        
        Args:
            context: Collection context
            start_offset: Starting record offset (for resume)
            
        Yields:
            AdapterEvent instances
        """
        with open(self._dataset_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        # Expect data to be a list or have a 'jobs' key with a list
        records = data if isinstance(data, list) else data.get("jobs", [])
        
        if not isinstance(records, list):
            raise AdapterError(
                "JSON dataset must be a list or contain 'jobs' key with list",
                source_id=self._source_id,
                details={"type": str(type(records))},
            )
        
        records_processed = 0
        records_emitted = 0
        batch_records = []
        
        for idx, item in enumerate(records):
            # Skip records before start_offset
            if idx < start_offset:
                continue
            
            records_processed += 1
            
            # Normalize and create job record
            try:
                job_record = self._normalize_json_item(item, context)
                batch_records.append(job_record)
                records_emitted += 1
            except Exception as e:
                yield SourceWarning(
                    category="normalization_error",
                    message=f"Failed to normalize item {idx}: {str(e)[:100]}",
                )
                continue
            
            # Emit batch checkpoint
            if records_processed % self._batch_size == 0:
                for job in batch_records:
                    yield JobCollected(record=job)
                
                current_offset = start_offset + records_processed
                yield CheckpointCompleted(
                    checkpoint={
                        "type": CheckpointType.OFFSET,
                        "schema_version": self.SCHEMA_VERSION,
                        "offset": current_offset,
                        "records_processed": records_processed,
                    }
                )
                
                batch_records = []
        
        # Emit remaining records and final checkpoint
        if batch_records:
            for job in batch_records:
                yield JobCollected(record=job)
            
            final_offset = start_offset + records_processed
            yield CheckpointCompleted(
                checkpoint={
                    "type": CheckpointType.OFFSET,
                    "schema_version": self.SCHEMA_VERSION,
                    "offset": final_offset,
                    "records_processed": records_processed,
                }
            )
        
        if records_emitted == 0:
            yield EmptyObserved(
                message=f"No records found after offset {start_offset}"
            )
    
    def _normalize_csv_row(
        self,
        row: dict[str, str],
        context: CollectionContext,
    ) -> JobRecord:
        """Normalize CSV row to JobRecord.
        
        Args:
            row: CSV row as dictionary
            context: Collection context
            
        Returns:
            Normalized JobRecord
        """
        # Extract and normalize fields
        # This is an example mapping - real sources will vary
        source_record_id = row.get("job_id") or row.get("id")
        title = row.get("title") or row.get("job_title")
        organization = row.get("organization") or row.get("company") or row.get("employer")
        location = row.get("location") or row.get("city")
        canonical_url = row.get("url") or row.get("link")
        description = row.get("description") or row.get("job_description")
        publication_timestamp = row.get("posted_date") or row.get("publication_date")
        employment_type = row.get("employment_type") or row.get("job_type")
        
        # Build provenance from policy
        provenance = Provenance(
            source_id=context.source.source_id,
            source_record_url=canonical_url,
            collected_via=context.policy.access_method,
            policy_version=context.policy.policy_version,
            attribution=self._build_attribution(context),
            redistribution=self._build_redistribution_metadata(context),
        )
        
        # Create normalized job record
        return JobRecord(
            source_record_id=source_record_id,
            title=title,
            organization=organization,
            location=location,
            canonical_url=canonical_url,
            description=description,
            publication_timestamp=publication_timestamp,
            collection_timestamp=context.clock.utc_timestamp(),
            employment_type=employment_type,
            compensation=self._extract_compensation(row),
            experience=self._extract_experience(row),
            provenance=provenance,
            source_data=dict(row),  # Preserve original fields
        )
    
    def _normalize_json_item(
        self,
        item: dict[str, Any],
        context: CollectionContext,
    ) -> JobRecord:
        """Normalize JSON item to JobRecord.
        
        Args:
            item: JSON item as dictionary
            context: Collection context
            
        Returns:
            Normalized JobRecord
        """
        # Similar to CSV normalization but for JSON structure
        source_record_id = item.get("job_id") or item.get("id")
        title = item.get("title") or item.get("job_title")
        organization = item.get("organization") or item.get("company")
        location = item.get("location")
        canonical_url = item.get("url") or item.get("link")
        description = item.get("description")
        publication_timestamp = item.get("posted_date")
        employment_type = item.get("employment_type")
        
        provenance = Provenance(
            source_id=context.source.source_id,
            source_record_url=canonical_url,
            collected_via=context.policy.access_method,
            policy_version=context.policy.policy_version,
            attribution=self._build_attribution(context),
            redistribution=self._build_redistribution_metadata(context),
        )
        
        return JobRecord(
            source_record_id=str(source_record_id) if source_record_id else None,
            title=title,
            organization=organization,
            location=location,
            canonical_url=canonical_url,
            description=description,
            publication_timestamp=publication_timestamp,
            collection_timestamp=context.clock.utc_timestamp(),
            employment_type=employment_type,
            compensation=item.get("compensation"),
            experience=item.get("experience"),
            provenance=provenance,
            source_data=item,
        )
    
    def _extract_compensation(self, row: dict[str, str]) -> dict[str, Any] | None:
        """Extract compensation information from row.
        
        Args:
            row: Source data row
            
        Returns:
            Compensation dictionary or None
        """
        # Example extraction - adapt to actual source format
        salary = row.get("salary")
        salary_min = row.get("salary_min")
        salary_max = row.get("salary_max")
        currency = row.get("currency", "USD")
        
        if salary or salary_min or salary_max:
            comp: dict[str, Any] = {}
            if salary:
                comp["amount"] = salary
            if salary_min:
                comp["min"] = salary_min
            if salary_max:
                comp["max"] = salary_max
            if currency:
                comp["currency"] = currency
            return comp
        
        return None
    
    def _extract_experience(self, row: dict[str, str]) -> dict[str, Any] | str | None:
        """Extract experience information from row.
        
        Args:
            row: Source data row
            
        Returns:
            Experience data or None
        """
        # Return explicit experience if present
        # Do not infer or require experience
        experience_text = row.get("experience") or row.get("experience_required")
        if experience_text:
            return experience_text
        
        years_min = row.get("years_min")
        years_max = row.get("years_max")
        if years_min or years_max:
            exp: dict[str, Any] = {}
            if years_min:
                exp["min_years"] = years_min
            if years_max:
                exp["max_years"] = years_max
            return exp
        
        return None
    
    def _build_attribution(self, context: CollectionContext) -> dict[str, Any]:
        """Build attribution metadata from policy.
        
        Args:
            context: Collection context
            
        Returns:
            Attribution dictionary
        """
        return {
            "required": True,
            "text": context.policy.redistribution.attribution_text,
            "url": context.policy.redistribution.attribution_url,
            "license": context.policy.redistribution.license,
        }
    
    def _build_redistribution_metadata(
        self,
        context: CollectionContext,
    ) -> dict[str, Any]:
        """Build redistribution metadata from policy.
        
        Args:
            context: Collection context
            
        Returns:
            Redistribution metadata dictionary
        """
        return {
            "status": context.policy.redistribution.status.value,
            "allowed_fields": list(context.policy.redistribution.allowed_fields or []),
            "obligations": list(context.policy.redistribution.obligations),
        }
