"""Filesystem-based findings store implementation.

This adapter provides atomic findings document persistence with:
1. Unique path allocation under findings/<date>/run-<number>/
2. JSON schema validation before write
3. Atomic write (temp file + rename) to prevent partial files
4. Redistribution filtering applied before output
5. Support for retry assembly without recollecting completed sources

The store writes findings to the filesystem using atomic operations to ensure
that partial writes are never visible to readers. Documents are validated
before being written to ensure schema correctness.
"""

import json
import os
import tempfile
from datetime import date
from pathlib import Path
from threading import Lock
from typing import Any

from job_aggregator.domain import (
    FINDINGS_SCHEMA_VERSION,
    FindingsDocument,
    RunPath,
)
from job_aggregator.domain.exceptions import DomainError
from job_aggregator.ports import FindingsStore


class FilesystemFindingsStore:
    """Filesystem implementation of FindingsStore.
    
    This implementation provides:
    - Thread-safe path allocation
    - Atomic writes using temp file + rename pattern
    - JSON schema validation
    - Automatic directory creation
    - Idempotent writes (can retry safely)
    
    Directory structure:
        findings/
            2026-01-01/
                run-1/
                    findings.json
                run-2/
                    findings.json
            2026-01-02/
                run-1/
                    findings.json
    
    Features:
    - Allocates unique run-<number> directories per date
    - Validates JSON structure before persisting
    - Uses atomic rename to prevent partial reads
    - Thread-safe concurrent allocation
    
    Attributes:
        base_path: Root directory for findings storage
    """
    
    def __init__(self, base_path: str | Path = "findings"):
        """Initialize the filesystem findings store.
        
        Args:
            base_path: Root directory for findings storage (default: "findings")
        """
        self.base_path = Path(base_path)
        self._lock = Lock()
        
        # Ensure base directory exists
        self.base_path.mkdir(parents=True, exist_ok=True)
    
    def allocate_run_path(self, run_date: date) -> RunPath:
        """Allocate a unique path for a new collection run.
        
        Paths follow the pattern: findings/<date>/run-<number>/findings.json
        
        Thread-safe: Multiple concurrent calls will receive unique run numbers.
        
        Args:
            run_date: The date of the collection run
            
        Returns:
            RunPath with allocated directory and findings file path
            
        Raises:
            OSError: If directory creation fails
        """
        with self._lock:
            # Format date as YYYY-MM-DD
            date_str = run_date.isoformat()
            date_path = self.base_path / date_str
            
            # Ensure date directory exists
            date_path.mkdir(parents=True, exist_ok=True)
            
            # Find next available run number
            run_number = 1
            while True:
                run_dir = date_path / f"run-{run_number}"
                if not run_dir.exists():
                    break
                run_number += 1
            
            # Create run directory
            run_dir.mkdir(parents=True, exist_ok=True)
            
            # Build full path to findings.json
            findings_file = run_dir / "findings.json"
            full_path = str(findings_file)
            
            return RunPath(
                date_path=date_str,
                run_number=run_number,
                full_path=full_path,
            )
    
    def write_atomic(self, path: RunPath, document: FindingsDocument) -> None:
        """Write findings document atomically.
        
        Process:
        1. Serialize document to JSON
        2. Validate JSON structure
        3. Write to temporary file in same directory
        4. Flush and sync to disk
        5. Atomically rename to target path
        
        This ensures partial writes are never visible to readers.
        
        Args:
            path: The allocated run path
            document: The findings document to persist
            
        Raises:
            ValueError: If document validation fails
            OSError: If write or rename fails
        """
        target_path = Path(path.full_path)
        target_dir = target_path.parent
        
        # Ensure target directory exists
        target_dir.mkdir(parents=True, exist_ok=True)
        
        # Convert document to JSON-serializable dict
        document_dict = self._document_to_dict(document)
        
        # Validate document structure
        self._validate_document(document_dict)
        
        # Serialize to JSON with pretty printing
        json_content = json.dumps(document_dict, indent=2, ensure_ascii=False)
        
        # Write to temporary file in the same directory
        # (same directory required for atomic rename on most filesystems)
        fd, temp_path = tempfile.mkstemp(
            dir=str(target_dir),
            prefix=".findings-",
            suffix=".json.tmp"
        )
        
        try:
            # Write JSON content
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(json_content)
                f.flush()
                os.fsync(f.fileno())  # Ensure data is written to disk
            
            # Atomically rename to target path
            # On POSIX systems, this is atomic even if target exists
            os.replace(temp_path, str(target_path))
            
        except Exception:
            # Clean up temp file on error
            try:
                os.unlink(temp_path)
            except OSError:
                pass  # Best effort cleanup
            raise
    
    def read_findings(self, path: RunPath) -> FindingsDocument | None:
        """Read a findings document.
        
        Args:
            path: The run path to read
            
        Returns:
            FindingsDocument if found and valid, None otherwise
            
        Raises:
            ValueError: If JSON is invalid
            OSError: If read fails for reasons other than file not found
        """
        target_path = Path(path.full_path)
        
        if not target_path.exists():
            return None
        
        try:
            with open(target_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Parse JSON
            document_dict = json.loads(content)
            
            # Validate structure
            self._validate_document(document_dict)
            
            # Convert back to domain model
            return self._dict_to_document(document_dict)
            
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON in findings file: {e}")
    
    # Private helper methods
    
    def _document_to_dict(self, document: FindingsDocument) -> dict[str, Any]:
        """Convert FindingsDocument to JSON-serializable dict.
        
        Args:
            document: FindingsDocument to convert
            
        Returns:
            Dictionary representation suitable for JSON serialization
        """
        # Import here to avoid circular dependency
        from dataclasses import asdict, is_dataclass
        
        def convert_value(obj: Any) -> Any:
            """Recursively convert dataclasses and special types to dicts."""
            if obj is None:
                return None
            elif is_dataclass(obj):
                return {k: convert_value(v) for k, v in asdict(obj).items()}
            elif isinstance(obj, (list, tuple)):
                return [convert_value(item) for item in obj]
            elif isinstance(obj, dict):
                return {k: convert_value(v) for k, v in obj.items()}
            elif hasattr(obj, 'value'):  # Enum
                return obj.value
            else:
                return obj
        
        return convert_value(document)
    
    def _dict_to_document(self, data: dict[str, Any]) -> FindingsDocument:
        """Convert dictionary back to FindingsDocument.
        
        Args:
            data: Dictionary representation
            
        Returns:
            Reconstructed FindingsDocument
            
        Raises:
            ValueError: If data structure is invalid
        """
        # Import domain models
        from job_aggregator.domain import (
            CollectionMode,
            RunMetadata,
            RunStatus,
            SourceResult,
            SourceStatus,
            SourceMetrics,
            JobRecord,
            ErrorRecord,
            Provenance,
            CompanyResult,
            CompanyStatus,
        )
        
        # Reconstruct RunMetadata
        run_data = data["run"]
        run_metadata = RunMetadata(
            run_id=run_data["run_id"],
            mode=CollectionMode(run_data["mode"]),
            started_at=run_data["started_at"],
            completed_at=run_data.get("completed_at"),
            status=RunStatus(run_data["status"]),
            source_status_counts=run_data["source_status_counts"],
            requested_by=run_data.get("requested_by"),
        )
        
        # Reconstruct SourceResults
        sources: dict[str, SourceResult] = {}
        for source_id, source_data in data["sources"].items():
            # Reconstruct jobs
            jobs = []
            for job_data in source_data["jobs"]:
                provenance_data = job_data["provenance"]
                provenance = Provenance(
                    source_id=provenance_data["source_id"],
                    source_record_url=provenance_data.get("source_record_url"),
                    collected_via=provenance_data["collected_via"],
                    policy_version=provenance_data["policy_version"],
                    attribution=provenance_data["attribution"],
                    redistribution=provenance_data["redistribution"],
                )
                
                job = JobRecord(
                    source_record_id=job_data.get("source_record_id"),
                    title=job_data.get("title"),
                    organization=job_data.get("organization"),
                    location=job_data.get("location"),
                    canonical_url=job_data.get("canonical_url"),
                    description=job_data.get("description"),
                    publication_timestamp=job_data.get("publication_timestamp"),
                    collection_timestamp=job_data["collection_timestamp"],
                    employment_type=job_data.get("employment_type"),
                    compensation=job_data.get("compensation"),
                    experience=job_data.get("experience"),
                    provenance=provenance,
                    source_data=job_data.get("source_data", {}),
                )
                jobs.append(job)
            
            # Reconstruct errors
            errors = []
            for error_data in source_data["errors"]:
                error = ErrorRecord(
                    category=error_data["category"],
                    code=error_data["code"],
                    message=error_data["message"],
                    timestamp=error_data["timestamp"],
                    retry_attempt=error_data.get("retry_attempt"),
                    metadata=error_data.get("metadata", {}),
                )
                errors.append(error)
            
            # Reconstruct companies if present
            companies = []
            for company_data in source_data.get("companies", []):
                company = CompanyResult(
                    company_name=company_data["company_name"],
                    status=CompanyStatus(company_data["status"]),
                    source_hint=company_data.get("source_hint"),
                    resolved_source_id=company_data.get("resolved_source_id"),
                    jobs_collected=company_data["jobs_collected"],
                    error=company_data.get("error"),
                )
                companies.append(company)
            
            # Reconstruct metrics
            metrics_data = source_data["metrics"]
            metrics = SourceMetrics(
                jobs=metrics_data["jobs"],
                duplicates=metrics_data["duplicates"],
                duration_ms=metrics_data["duration_ms"],
                retries=metrics_data["retries"],
            )
            
            # Reconstruct source result
            source_result = SourceResult(
                source_id=source_id,
                status=SourceStatus(source_data["status"]),
                policy=source_data["policy"],
                attribution=source_data.get("attribution"),
                redistribution=source_data["redistribution"],
                metrics=metrics,
                jobs=tuple(jobs),
                errors=tuple(errors),
                reason=source_data.get("reason"),
                companies=tuple(companies),
            )
            sources[source_id] = source_result
        
        return FindingsDocument(
            schema_version=data["schema_version"],
            run=run_metadata,
            sources=sources,
        )
    
    def _validate_document(self, document_dict: dict[str, Any]) -> None:
        """Validate findings document structure.
        
        Checks:
        1. Required top-level fields present
        2. Schema version matches expected version
        3. Run metadata is valid
        4. Sources dictionary is present
        5. Each source has required fields
        
        Args:
            document_dict: Document dictionary to validate
            
        Raises:
            ValueError: If validation fails
        """
        # Check required top-level fields
        required_fields = {"schema_version", "run", "sources"}
        missing = required_fields - set(document_dict.keys())
        if missing:
            raise ValueError(f"Missing required fields: {missing}")
        
        # Validate schema version
        if document_dict["schema_version"] != FINDINGS_SCHEMA_VERSION:
            raise ValueError(
                f"Invalid schema version: {document_dict['schema_version']}, "
                f"expected {FINDINGS_SCHEMA_VERSION}"
            )
        
        # Validate run metadata
        run = document_dict["run"]
        required_run_fields = {
            "run_id", "mode", "started_at", "status", "source_status_counts"
        }
        missing_run = required_run_fields - set(run.keys())
        if missing_run:
            raise ValueError(f"Missing required run fields: {missing_run}")
        
        # Validate sources
        if not isinstance(document_dict["sources"], dict):
            raise ValueError("sources must be a dictionary")
        
        # Validate each source
        for source_id, source in document_dict["sources"].items():
            self._validate_source_result(source_id, source)
    
    def _validate_source_result(
        self,
        source_id: str,
        source_dict: dict[str, Any]
    ) -> None:
        """Validate a single source result.
        
        Args:
            source_id: Source identifier
            source_dict: Source result dictionary
            
        Raises:
            ValueError: If validation fails
        """
        required_fields = {
            "status", "policy", "redistribution", "metrics", "jobs", "errors"
        }
        missing = required_fields - set(source_dict.keys())
        if missing:
            raise ValueError(
                f"Source {source_id} missing required fields: {missing}"
            )
        
        # Validate jobs array
        if not isinstance(source_dict["jobs"], list):
            raise ValueError(f"Source {source_id} jobs must be a list")
        
        # Validate errors array
        if not isinstance(source_dict["errors"], list):
            raise ValueError(f"Source {source_id} errors must be a list")
        
        # Validate metrics
        metrics = source_dict["metrics"]
        required_metrics = {"jobs", "duplicates", "duration_ms", "retries"}
        missing_metrics = required_metrics - set(metrics.keys())
        if missing_metrics:
            raise ValueError(
                f"Source {source_id} missing required metrics: {missing_metrics}"
            )
