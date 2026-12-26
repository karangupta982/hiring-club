"""Dataset import service for government job posting datasets.

This module handles CSV import from government open data sources like
Canada Job Bank Monthly Open Data.
"""

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterator

from job_aggregator.domain.models import JobRecord, Provenance


@dataclass(frozen=True)
class ImportResult:
    """Result of a dataset import operation."""
    
    source_id: str
    records_imported: int
    records_skipped: int
    duration_ms: int
    errors: tuple[str, ...] = ()
    
    @property
    def success(self) -> bool:
        """Check if import succeeded."""
        return len(self.errors) == 0


@dataclass(frozen=True)
class DatasetProfile:
    """Configuration profile for dataset import."""
    
    source_id: str
    csv_encoding: str = "utf-8"
    skip_header: bool = True
    delimiter: str = ","
    quote_char: str = '"'
    
    # Field mappings (CSV column name -> JobRecord field name)
    field_mappings: dict[str, str] = None
    
    # Policy metadata
    policy_version: str = "1.0"
    attribution_text: str | None = None
    attribution_url: str | None = None
    redistribution_license: str | None = None
    
    def __post_init__(self):
        """Validate profile has required fields."""
        if self.field_mappings is None:
            object.__setattr__(self, 'field_mappings', {})


# Canada Job Bank profile
CANADA_JOB_BANK_PROFILE = DatasetProfile(
    source_id="canada-job-bank-monthly-open-data",
    csv_encoding="utf-8",
    skip_header=True,
    delimiter=",",
    field_mappings={
        "job_id": "source_record_id",
        "job_title": "title",
        "employer": "organization",
        "location": "location",
        "job_url": "canonical_url",
        "description": "description",
        "posted_date": "publication_timestamp",
        "employment_type": "employment_type",
        "salary": "compensation",
        "experience_level": "experience",
    },
    policy_version="1.0",
    attribution_text="Data provided by Government of Canada Job Bank",
    attribution_url="https://www.jobbank.gc.ca/",
    redistribution_license="Open Government Licence - Canada",
)


class DatasetImporter:
    """Service for importing job records from dataset CSV files."""
    
    def __init__(self, profile: DatasetProfile):
        """Initialize importer with dataset profile.
        
        Args:
            profile: Dataset configuration profile
        """
        self.profile = profile
    
    def import_from_csv(self, csv_path: Path, max_records: int | None = None) -> ImportResult:
        """Import job records from a CSV file.
        
        Args:
            csv_path: Path to the CSV file
            max_records: Optional limit on number of records to import
        
        Returns:
            ImportResult with counts and any errors
        """
        start_time = datetime.now()
        records = []
        skipped = 0
        errors = []
        
        try:
            for record in self._read_csv(csv_path, max_records):
                if record is not None:
                    records.append(record)
                else:
                    skipped += 1
        except Exception as e:
            errors.append(f"Import failed: {str(e)}")
        
        duration_ms = int((datetime.now() - start_time).total_seconds() * 1000)
        
        return ImportResult(
            source_id=self.profile.source_id,
            records_imported=len(records),
            records_skipped=skipped,
            duration_ms=duration_ms,
            errors=tuple(errors),
        )
    
    def _read_csv(self, csv_path: Path, max_records: int | None) -> Iterator[JobRecord | None]:
        """Read and parse CSV file into job records.
        
        Args:
            csv_path: Path to CSV file
            max_records: Optional max records to read
        
        Yields:
            JobRecord or None if row should be skipped
        """
        if not csv_path.exists():
            raise FileNotFoundError(f"CSV file not found: {csv_path}")
        
        with open(csv_path, 'r', encoding=self.profile.csv_encoding) as f:
            reader = csv.DictReader(
                f,
                delimiter=self.profile.delimiter,
                quotechar=self.profile.quote_char,
            )
            
            count = 0
            for row in reader:
                if max_records is not None and count >= max_records:
                    break
                
                record = self._parse_row(row)
                if record is not None:
                    yield record
                    count += 1
                else:
                    yield None
    
    def _parse_row(self, row: dict[str, str]) -> JobRecord | None:
        """Parse a CSV row into a JobRecord.
        
        Args:
            row: CSV row as dictionary
        
        Returns:
            JobRecord or None if row should be skipped
        """
        # Skip empty rows
        if not any(row.values()):
            return None
        
        # Build provenance
        provenance = Provenance(
            source_id=self.profile.source_id,
            source_record_url=self._extract_field(row, "canonical_url"),
            collected_via="dataset_import",
            policy_version=self.profile.policy_version,
            attribution={
                "text": self.profile.attribution_text,
                "url": self.profile.attribution_url,
            },
            redistribution={
                "license": self.profile.redistribution_license,
                "status": "allowed_with_attribution",
            },
        )
        
        # Extract mapped fields
        source_record_id = self._extract_field(row, "source_record_id")
        title = self._extract_field(row, "title")
        organization = self._extract_field(row, "organization")
        location = self._extract_field(row, "location")
        canonical_url = self._extract_field(row, "canonical_url")
        description = self._extract_field(row, "description")
        publication_timestamp = self._extract_field(row, "publication_timestamp")
        employment_type = self._extract_field(row, "employment_type")
        
        # Parse compensation if present
        compensation = None
        compensation_str = self._extract_field(row, "compensation")
        if compensation_str:
            compensation = {"raw": compensation_str}
        
        # Experience field
        experience = self._extract_field(row, "experience")
        
        # Build JobRecord
        return JobRecord(
            source_record_id=source_record_id,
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
            source_data=dict(row),  # Preserve original CSV row
        )
    
    def _extract_field(self, row: dict[str, str], field_name: str) -> str | None:
        """Extract a mapped field from CSV row.
        
        Args:
            row: CSV row dictionary
            field_name: Target field name in JobRecord
        
        Returns:
            Field value or None
        """
        # Find CSV column name for this field
        csv_column = None
        for csv_col, target_field in self.profile.field_mappings.items():
            if target_field == field_name:
                csv_column = csv_col
                break
        
        if csv_column is None:
            return None
        
        value = row.get(csv_column, "").strip()
        return value if value else None


def create_canada_job_bank_importer() -> DatasetImporter:
    """Create a configured importer for Canada Job Bank dataset.
    
    Returns:
        DatasetImporter configured for Canada Job Bank
    """
    return DatasetImporter(CANADA_JOB_BANK_PROFILE)
