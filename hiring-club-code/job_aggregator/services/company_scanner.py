"""Company file scanner and row accounting.

Task 1.2: Implement byte-accurate snapshotting and physical-row scanning.
Task 1.3: Implement row-accounting validator and work-item projection.

Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 10.3, 10.4

Design principles:
- Scan newline-terminated spans + final nonempty unterminated span
- Never drop blank rows or create synthetic trailing row
- Classify without silently repairing invalid input
- Preserve duplicates as distinct occurrence-qualified identities
- Create work items exactly for valid_company and malformed_company
"""

from dataclasses import dataclass, replace as dataclass_replace
from pathlib import Path
import re
from collections import Counter

from job_aggregator.domain.company_coverage import (
    CompaniesSnapshot,
    CompanyRow,
    CompanyWorkItem,
    RowAccountingClassification,
    RowAccountingRecord,
    RowType,
    GRAMMAR_VERSION,
    SCANNER_RULE_VERSION,
    SNAPSHOT_VERSION,
)


# ============================================================================
# Physical Row Scanner
# ============================================================================

class CompanyFileScanner:
    """Byte-accurate scanner for companies.md.
    
    - Reads newline-terminated spans + final nonempty unterminated span
    - Never drops blank rows
    - Never creates synthetic row for trailing newline
    - Classifies every physical row
    - Preserves duplicates with occurrence ordinals
    """
    
    def __init__(self, grammar_version: str = GRAMMAR_VERSION):
        self.grammar_version = grammar_version
    
    def scan_file(self, file_path: Path) -> CompaniesSnapshot:
        """Scan companies.md and produce immutable snapshot."""
        # Read raw bytes
        content_bytes = file_path.read_bytes()
        
        # Create snapshot identity
        snapshot = CompaniesSnapshot(
            relative_path=str(file_path),
            content_hash=CompaniesSnapshot(
                relative_path="", content_hash="", byte_length=0
            ).compute_hash(content_bytes),
            byte_length=len(content_bytes),
            scanner_rule_version=SCANNER_RULE_VERSION,
            grammar_version=self.grammar_version,
            snapshot_version=SNAPSHOT_VERSION,
        )
        
        # Parse physical rows
        rows = self._scan_physical_rows(content_bytes)
        
        # Return snapshot with rows
        return dataclass_replace(snapshot, rows=tuple(rows))
    
    def _scan_physical_rows(self, content_bytes: bytes) -> list[CompanyRow]:
        """Scan physical rows from byte content.
        
        Rules:
        - Each newline-terminated span is one row
        - Final nonempty unterminated span is one row
        - Empty file = zero rows
        - Trailing newline does NOT create synthetic row
        """
        if not content_bytes:
            return []
        
        # Decode to text
        content_text = content_bytes.decode('utf-8')
        
        # Split on newlines but preserve structure
        lines = content_text.split('\n')
        
        # Remove trailing empty line from split (doesn't count as row)
        if lines and lines[-1] == '':
            lines = lines[:-1]
        
        # Track fingerprint occurrences for duplicate handling
        fingerprint_counts: dict[str, int] = {}
        
        rows = []
        for line_num, raw_text in enumerate(lines, start=1):
            # Classify row
            row_type = self._classify_row(raw_text)
            
            # Parse company data if applicable
            company_name, career_url = self._parse_company_row(raw_text, row_type)
            
            # Compute fingerprint
            normalized_content = self._normalize_for_fingerprint(raw_text, row_type)
            fingerprint = CompanyRow.compute_fingerprint(
                self.grammar_version, row_type, normalized_content
            )
            
            # Track occurrence
            fingerprint_counts[fingerprint] = fingerprint_counts.get(fingerprint, 0) + 1
            occurrence = fingerprint_counts[fingerprint]
            
            # Build row ID
            row_id = CompanyRow.make_row_id(fingerprint, occurrence)
            
            # Create row
            row = CompanyRow(
                row_id=row_id,
                line_number=line_num,
                raw_text=raw_text,
                row_type=row_type,
                input_company_name=company_name,
                input_career_url=career_url,
                row_fingerprint=fingerprint,
                occurrence_ordinal=occurrence,
            )
            rows.append(row)
        
        return rows
    
    def _classify_row(self, raw_text: str) -> RowType:
        """Classify row type per grammar.
        
        Grammar:
        - blank: whitespace only
        - comment: optional whitespace + (<!-- | # | //)
        - heading: Markdown ATX heading (starts with #)
        - company: nonempty name [: absolute-http(s)-URL]
        - malformed: anything else
        """
        stripped = raw_text.strip()
        
        # Blank
        if not stripped:
            return RowType.BLANK
        
        # Comment
        if stripped.startswith('<!--') or stripped.startswith('#') or stripped.startswith('//'):
            # But if it starts with # and looks like markdown heading, classify as heading
            if stripped.startswith('#') and ' ' in stripped:
                # Could be heading like "# Section"
                # Let's check if it's ATX heading (# followed by space)
                if re.match(r'^#{1,6}\s+', stripped):
                    return RowType.HEADING
            # Otherwise it's a comment
            if stripped.startswith('<!--') or stripped.startswith('//'):
                return RowType.COMMENT
            # Single # alone could be comment
            if stripped == '#':
                return RowType.COMMENT
        
        # Heading (ATX style: # Heading)
        if re.match(r'^#{1,6}\s+', stripped):
            return RowType.HEADING
        
        # Try to parse as company
        if self._is_valid_company_format(stripped):
            return RowType.COMPANY
        
        # Otherwise malformed
        return RowType.MALFORMED
    
    def _is_valid_company_format(self, text: str) -> bool:
        """Check if text matches company format: name [: URL]"""
        if ':' not in text:
            # Just a name without URL is valid
            return bool(text.strip())
        
        # Has colon - check if it's followed by URL
        parts = text.split(':', 1)
        if len(parts) != 2:
            return False
        
        name = parts[0].strip()
        url_part = parts[1].strip()
        
        if not name:
            return False
        
        # If there's a URL part, it must be valid HTTP(S)
        if url_part:
            return url_part.startswith('http://') or url_part.startswith('https://')
        
        # Colon but no URL - this is malformed per spec
        # "A colon in a company name remains name content unless followed by a valid absolute URL"
        # So "Company:" without URL is malformed
        return False
    
    def _parse_company_row(
        self, raw_text: str, row_type: RowType
    ) -> tuple[str | None, str | None]:
        """Parse company name and career URL if applicable."""
        if row_type != RowType.COMPANY:
            return None, None
        
        text = raw_text.strip()
        
        if ':' not in text:
            # Just name, no URL
            return text, None
        
        # Split on first colon
        parts = text.split(':', 1)
        name = parts[0].strip()
        url = parts[1].strip() if len(parts) > 1 else None
        
        return name, url if url else None
    
    def _normalize_for_fingerprint(self, raw_text: str, row_type: RowType) -> str:
        """Normalize content for fingerprint computation.
        
        Normalization should preserve semantic identity while handling
        minor whitespace variations.
        """
        # For now, use stripped text as normalized content
        # This ensures "  Company  " and "Company" have same fingerprint
        # but "Company A" and "Company B" remain different
        return raw_text.strip()


# ============================================================================
# Row Accounting Validator
# ============================================================================

class RowAccountingValidator:
    """Validates row accounting invariants.
    
    Checks:
    - Accounting IDs equal snapshot row IDs
    - Each physical row has exactly one classification
    - Grouped classification counts equal physical-row count
    - Work items exist exactly for valid and malformed rows
    """
    
    def validate_accounting(
        self,
        snapshot: CompaniesSnapshot,
        accounting_records: list[RowAccountingRecord],
    ) -> tuple[bool, list[str]]:
        """Validate row accounting against snapshot.
        
        Returns:
            (is_valid, error_messages)
        """
        errors = []
        
        # Extract row IDs
        snapshot_row_ids = {row.row_id for row in snapshot.rows}
        accounting_row_ids = {rec.row_id for rec in accounting_records}
        
        # Check ID equality
        if snapshot_row_ids != accounting_row_ids:
            missing = snapshot_row_ids - accounting_row_ids
            extra = accounting_row_ids - snapshot_row_ids
            if missing:
                errors.append(f"Missing accounting records for rows: {missing}")
            if extra:
                errors.append(f"Extra accounting records for rows: {extra}")
        
        # Check one classification per row
        row_id_counts = Counter(rec.row_id for rec in accounting_records)
        duplicates = [row_id for row_id, count in row_id_counts.items() if count > 1]
        if duplicates:
            errors.append(f"Multiple classifications for rows: {duplicates}")
        
        # Check classification totals
        classification_counts = Counter(rec.classification for rec in accounting_records)
        total_classified = sum(classification_counts.values())
        if total_classified != len(snapshot.rows):
            errors.append(
                f"Classification total {total_classified} != physical rows {len(snapshot.rows)}"
            )
        
        # Check work items match expectations
        valid_count = classification_counts[RowAccountingClassification.VALID_COMPANY]
        malformed_count = classification_counts[RowAccountingClassification.MALFORMED_COMPANY]
        expected_work_items = valid_count + malformed_count
        
        actual_work_items = sum(1 for rec in accounting_records if rec.work_item_id is not None)
        if actual_work_items != expected_work_items:
            errors.append(
                f"Work item count {actual_work_items} != expected {expected_work_items}"
            )
        
        # Check non-company rows have no work items
        non_company_records = [
            rec for rec in accounting_records
            if rec.classification == RowAccountingClassification.NON_COMPANY
        ]
        non_company_with_work = [
            rec.row_id for rec in non_company_records if rec.work_item_id is not None
        ]
        if non_company_with_work:
            errors.append(f"Non-company rows have work items: {non_company_with_work}")
        
        return len(errors) == 0, errors
    
    def create_accounting_records(
        self, snapshot: CompaniesSnapshot
    ) -> list[RowAccountingRecord]:
        """Create accounting records from snapshot."""
        records = []
        
        for row in snapshot.rows:
            # Determine classification
            if row.row_type == RowType.COMPANY:
                classification = RowAccountingClassification.VALID_COMPANY
            elif row.row_type in (RowType.BLANK, RowType.COMMENT, RowType.HEADING):
                classification = RowAccountingClassification.NON_COMPANY
            else:  # MALFORMED
                classification = RowAccountingClassification.MALFORMED_COMPANY
            
            # Create work item ID if needed
            work_item_id = None
            if classification in (
                RowAccountingClassification.VALID_COMPANY,
                RowAccountingClassification.MALFORMED_COMPANY,
            ):
                work_item_id = f"work:{row.row_id}"
            
            record = RowAccountingRecord(
                row_id=row.row_id,
                line_number=row.line_number,
                row_type=row.row_type.value,
                classification=classification,
                work_item_id=work_item_id,
            )
            records.append(record)
        
        return records


# ============================================================================
# Work Item Planner
# ============================================================================

class CompanyWorkPlanner:
    """Creates work items from accounting records."""
    
    def create_work_items(
        self,
        snapshot: CompaniesSnapshot,
        accounting_records: list[RowAccountingRecord],
    ) -> list[CompanyWorkItem]:
        """Create work items for valid and malformed company rows."""
        work_items = []
        
        # Build row lookup
        row_map = {row.row_id: row for row in snapshot.rows}
        
        for record in accounting_records:
            if record.work_item_id is None:
                continue
            
            row = row_map[record.row_id]
            
            work_item = CompanyWorkItem(
                work_item_id=record.work_item_id,
                row_id=record.row_id,
                company_name=row.input_company_name,
                career_url=row.input_career_url,
            )
            work_items.append(work_item)
        
        return work_items
