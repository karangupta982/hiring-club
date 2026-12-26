"""Tests for company file scanner and row accounting.

Tests Task 1.1, 1.2, 1.3: Models, scanner, and accounting validator.
Requirements: 1.1-1.9, 10.3, 10.4
"""

import pytest
from pathlib import Path
import tempfile
from collections import Counter

from job_aggregator.domain.company_coverage import (
    CompaniesSnapshot,
    CompanyRow,
    RowAccountingClassification,
    RowAccountingRecord,
    RowType,
)
from job_aggregator.services.company_scanner import (
    CompanyFileScanner,
    RowAccountingValidator,
    CompanyWorkPlanner,
)


# ============================================================================
# Scanner Tests
# ============================================================================

class TestCompanyFileScanner:
    """Test physical row scanning."""
    
    def test_empty_file_produces_zero_rows(self, tmp_path):
        """Empty file = zero rows."""
        file_path = tmp_path / "empty.md"
        file_path.write_bytes(b"")
        
        scanner = CompanyFileScanner()
        snapshot = scanner.scan_file(file_path)
        
        assert len(snapshot.rows) == 0
        assert snapshot.byte_length == 0
    
    def test_single_line_no_newline(self, tmp_path):
        """Single line without trailing newline."""
        file_path = tmp_path / "single.md"
        file_path.write_bytes(b"Company A: https://example.com")
        
        scanner = CompanyFileScanner()
        snapshot = scanner.scan_file(file_path)
        
        assert len(snapshot.rows) == 1
        assert snapshot.rows[0].raw_text == "Company A: https://example.com"
        assert snapshot.rows[0].line_number == 1
    
    def test_trailing_newline_no_synthetic_row(self, tmp_path):
        """Trailing newline does NOT create synthetic row."""
        file_path = tmp_path / "trailing.md"
        file_path.write_bytes(b"Company A\n")
        
        scanner = CompanyFileScanner()
        snapshot = scanner.scan_file(file_path)
        
        assert len(snapshot.rows) == 1
        assert snapshot.rows[0].raw_text == "Company A"
    
    def test_blank_rows_preserved(self, tmp_path):
        """Blank rows are preserved, not dropped."""
        file_path = tmp_path / "blanks.md"
        content = "Company A\n\n\nCompany B\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        snapshot = scanner.scan_file(file_path)
        
        assert len(snapshot.rows) == 4
        assert snapshot.rows[0].raw_text == "Company A"
        assert snapshot.rows[1].raw_text == ""
        assert snapshot.rows[2].raw_text == ""
        assert snapshot.rows[3].raw_text == "Company B"
    
    def test_line_numbers_are_sequential(self, tmp_path):
        """Line numbers are 1-based and sequential."""
        file_path = tmp_path / "numbered.md"
        content = "Line 1\nLine 2\nLine 3\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        snapshot = scanner.scan_file(file_path)
        
        assert snapshot.rows[0].line_number == 1
        assert snapshot.rows[1].line_number == 2
        assert snapshot.rows[2].line_number == 3
    
    def test_classify_blank_row(self, tmp_path):
        """Blank rows classified correctly."""
        file_path = tmp_path / "blank.md"
        content = "\n   \n\t\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        snapshot = scanner.scan_file(file_path)
        
        assert all(row.row_type == RowType.BLANK for row in snapshot.rows)
    
    def test_classify_comment_rows(self, tmp_path):
        """Comment rows classified correctly."""
        file_path = tmp_path / "comments.md"
        content = "<!-- Comment -->\n# Just a hash\n// C++ style\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        snapshot = scanner.scan_file(file_path)
        
        # Note: single # could be comment or heading depending on format
        # Our grammar: # alone = comment, # + space + text = heading
        assert snapshot.rows[0].row_type == RowType.COMMENT
        assert snapshot.rows[2].row_type == RowType.COMMENT
    
    def test_classify_heading_rows(self, tmp_path):
        """ATX heading rows classified correctly."""
        file_path = tmp_path / "headings.md"
        content = "# Heading 1\n## Heading 2\n### Heading 3\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        snapshot = scanner.scan_file(file_path)
        
        assert all(row.row_type == RowType.HEADING for row in snapshot.rows)
    
    def test_classify_valid_company_rows(self, tmp_path):
        """Valid company rows classified correctly."""
        file_path = tmp_path / "companies.md"
        content = "Company A\nCompany B: https://example.com/careers\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        snapshot = scanner.scan_file(file_path)
        
        assert all(row.row_type == RowType.COMPANY for row in snapshot.rows)
        assert snapshot.rows[0].input_company_name == "Company A"
        assert snapshot.rows[0].input_career_url is None
        assert snapshot.rows[1].input_company_name == "Company B"
        assert snapshot.rows[1].input_career_url == "https://example.com/careers"
    
    def test_classify_malformed_rows(self, tmp_path):
        """Malformed rows classified correctly."""
        file_path = tmp_path / "malformed.md"
        # Colon without URL is malformed per spec
        content = "Company A:\nhttp://no-name.com\n:NoName\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        snapshot = scanner.scan_file(file_path)
        
        assert all(row.row_type == RowType.MALFORMED for row in snapshot.rows)
    
    def test_duplicate_rows_get_distinct_ids(self, tmp_path):
        """Duplicate rows preserved with distinct occurrence ordinals."""
        file_path = tmp_path / "duplicates.md"
        content = "Company A\nCompany B\nCompany A\nCompany A\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        snapshot = scanner.scan_file(file_path)
        
        # Company A appears 3 times
        company_a_rows = [r for r in snapshot.rows if r.input_company_name == "Company A"]
        assert len(company_a_rows) == 3
        
        # They should have same fingerprint but different occurrence ordinals
        fingerprints = [r.row_fingerprint for r in company_a_rows]
        assert len(set(fingerprints)) == 1  # Same fingerprint
        
        ordinals = [r.occurrence_ordinal for r in company_a_rows]
        assert ordinals == [1, 2, 3]
        
        # Row IDs should be distinct
        row_ids = [r.row_id for r in company_a_rows]
        assert len(set(row_ids)) == 3
    
    def test_snapshot_computes_content_hash(self, tmp_path):
        """Snapshot computes SHA-256 hash of content."""
        file_path = tmp_path / "hash.md"
        content = "Test content"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        snapshot = scanner.scan_file(file_path)
        
        assert snapshot.content_hash
        assert len(snapshot.content_hash) == 64  # SHA-256 hex length
    
    def test_snapshot_includes_versions(self, tmp_path):
        """Snapshot includes scanner and grammar versions."""
        file_path = tmp_path / "version.md"
        file_path.write_text("Company")
        
        scanner = CompanyFileScanner()
        snapshot = scanner.scan_file(file_path)
        
        assert snapshot.scanner_rule_version
        assert snapshot.grammar_version
        assert snapshot.snapshot_version


# ============================================================================
# Row Accounting Tests
# ============================================================================

class TestRowAccountingValidator:
    """Test row accounting validation."""
    
    def test_valid_accounting_passes(self, tmp_path):
        """Valid accounting with matching IDs passes."""
        file_path = tmp_path / "valid.md"
        content = "Company A\nCompany B\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        validator = RowAccountingValidator()
        
        snapshot = scanner.scan_file(file_path)
        records = validator.create_accounting_records(snapshot)
        
        is_valid, errors = validator.validate_accounting(snapshot, records)
        assert is_valid
        assert len(errors) == 0
    
    def test_missing_accounting_record_fails(self, tmp_path):
        """Missing accounting record fails validation."""
        file_path = tmp_path / "test.md"
        content = "Company A\nCompany B\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        validator = RowAccountingValidator()
        
        snapshot = scanner.scan_file(file_path)
        records = validator.create_accounting_records(snapshot)
        
        # Remove one record
        incomplete_records = records[:-1]
        
        is_valid, errors = validator.validate_accounting(snapshot, incomplete_records)
        assert not is_valid
        assert any("Missing" in err for err in errors)
    
    def test_extra_accounting_record_fails(self, tmp_path):
        """Extra accounting record fails validation."""
        file_path = tmp_path / "test.md"
        content = "Company A\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        validator = RowAccountingValidator()
        
        snapshot = scanner.scan_file(file_path)
        records = validator.create_accounting_records(snapshot)
        
        # Add fake record
        fake_record = RowAccountingRecord(
            row_id="fake:row",
            line_number=99,
            row_type="company",
            classification=RowAccountingClassification.VALID_COMPANY,
            work_item_id="work:fake",
        )
        extended_records = records + [fake_record]
        
        is_valid, errors = validator.validate_accounting(snapshot, extended_records)
        assert not is_valid
        assert any("Extra" in err for err in errors)
    
    def test_duplicate_classification_fails(self, tmp_path):
        """Duplicate classification for same row fails."""
        file_path = tmp_path / "test.md"
        content = "Company A\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        validator = RowAccountingValidator()
        
        snapshot = scanner.scan_file(file_path)
        records = validator.create_accounting_records(snapshot)
        
        # Duplicate first record
        duplicated_records = records + [records[0]]
        
        is_valid, errors = validator.validate_accounting(snapshot, duplicated_records)
        assert not is_valid
        assert any("Multiple classifications" in err for err in errors)
    
    def test_classification_counts_validated(self, tmp_path):
        """Classification counts must equal physical rows."""
        file_path = tmp_path / "test.md"
        content = "Company A\nCompany B\n# Heading\n\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        validator = RowAccountingValidator()
        
        snapshot = scanner.scan_file(file_path)
        records = validator.create_accounting_records(snapshot)
        
        # Count classifications
        counts = Counter(rec.classification for rec in records)
        
        assert counts[RowAccountingClassification.VALID_COMPANY] == 2
        assert counts[RowAccountingClassification.NON_COMPANY] == 2
        assert sum(counts.values()) == len(snapshot.rows)
    
    def test_work_items_only_for_valid_and_malformed(self, tmp_path):
        """Work items created only for valid_company and malformed_company."""
        file_path = tmp_path / "mixed.md"
        content = "Company A\n\n# Heading\nBad:\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        validator = RowAccountingValidator()
        
        snapshot = scanner.scan_file(file_path)
        records = validator.create_accounting_records(snapshot)
        
        # Company A: valid -> should have work item
        # Blank: non-company -> no work item
        # Heading: non-company -> no work item
        # Bad:: malformed -> should have work item
        
        with_work = [r for r in records if r.work_item_id is not None]
        without_work = [r for r in records if r.work_item_id is None]
        
        assert len(with_work) == 2  # valid + malformed
        assert len(without_work) == 2  # blank + heading
    
    def test_non_company_rows_cannot_have_work_items(self, tmp_path):
        """Non-company rows with work items fail validation."""
        file_path = tmp_path / "test.md"
        content = "Company A\n\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        validator = RowAccountingValidator()
        
        snapshot = scanner.scan_file(file_path)
        records = validator.create_accounting_records(snapshot)
        
        # Corrupt: assign work item to blank row
        corrupted = []
        for rec in records:
            if rec.classification == RowAccountingClassification.NON_COMPANY:
                rec = RowAccountingRecord(
                    row_id=rec.row_id,
                    line_number=rec.line_number,
                    row_type=rec.row_type,
                    classification=rec.classification,
                    work_item_id="fake:work",
                )
            corrupted.append(rec)
        
        is_valid, errors = validator.validate_accounting(snapshot, corrupted)
        assert not is_valid
        assert any("Non-company rows have work items" in err for err in errors)


# ============================================================================
# Work Item Planning Tests
# ============================================================================

class TestCompanyWorkPlanner:
    """Test work item creation."""
    
    def test_work_items_created_for_valid_companies(self, tmp_path):
        """Work items created for valid company rows."""
        file_path = tmp_path / "companies.md"
        content = "Company A: https://a.com\nCompany B\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        validator = RowAccountingValidator()
        planner = CompanyWorkPlanner()
        
        snapshot = scanner.scan_file(file_path)
        records = validator.create_accounting_records(snapshot)
        work_items = planner.create_work_items(snapshot, records)
        
        assert len(work_items) == 2
        assert work_items[0].company_name == "Company A"
        assert work_items[0].career_url == "https://a.com"
        assert work_items[1].company_name == "Company B"
        assert work_items[1].career_url is None
    
    def test_work_items_created_for_malformed_rows(self, tmp_path):
        """Work items created for malformed rows."""
        file_path = tmp_path / "malformed.md"
        content = "Bad:\nCompany A\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        validator = RowAccountingValidator()
        planner = CompanyWorkPlanner()
        
        snapshot = scanner.scan_file(file_path)
        records = validator.create_accounting_records(snapshot)
        work_items = planner.create_work_items(snapshot, records)
        
        # Both rows should have work items
        # First is malformed, second is valid
        assert len(work_items) == 2
    
    def test_no_work_items_for_non_company_rows(self, tmp_path):
        """No work items for blank/comment/heading rows."""
        file_path = tmp_path / "non_company.md"
        content = "\n# Heading\n<!-- comment -->\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        validator = RowAccountingValidator()
        planner = CompanyWorkPlanner()
        
        snapshot = scanner.scan_file(file_path)
        records = validator.create_accounting_records(snapshot)
        work_items = planner.create_work_items(snapshot, records)
        
        assert len(work_items) == 0
    
    def test_work_item_ids_match_row_ids(self, tmp_path):
        """Work item IDs reference correct row IDs."""
        file_path = tmp_path / "test.md"
        content = "Company A\nCompany B\n"
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        validator = RowAccountingValidator()
        planner = CompanyWorkPlanner()
        
        snapshot = scanner.scan_file(file_path)
        records = validator.create_accounting_records(snapshot)
        work_items = planner.create_work_items(snapshot, records)
        
        for work_item in work_items:
            # Work item ID should be work:<row_id>
            expected_id = f"work:{work_item.row_id}"
            assert work_item.work_item_id == expected_id


# ============================================================================
# Integration Tests
# ============================================================================

class TestScannerIntegration:
    """End-to-end scanner integration tests."""
    
    def test_complete_pipeline_from_file_to_work_items(self, tmp_path):
        """Complete pipeline: file -> snapshot -> accounting -> work items."""
        file_path = tmp_path / "companies.md"
        content = """
Company A: https://a.com
Company B

# Tech Companies
Company C: https://c.com

<!-- Comment -->
Malformed:
Company D
"""
        file_path.write_text(content.strip())
        
        scanner = CompanyFileScanner()
        validator = RowAccountingValidator()
        planner = CompanyWorkPlanner()
        
        # Scan
        snapshot = scanner.scan_file(file_path)
        
        # Create accounting
        records = validator.create_accounting_records(snapshot)
        
        # Validate
        is_valid, errors = validator.validate_accounting(snapshot, records)
        assert is_valid, f"Validation failed: {errors}"
        
        # Create work items
        work_items = planner.create_work_items(snapshot, records)
        
        # Verify counts
        # Rows: Company A, Company B, blank, # Tech Companies, Company C, blank, <!-- Comment -->, Malformed:, Company D
        assert len(snapshot.rows) == 9
        assert len(records) == 9
        # Valid: A, B, C, D = 4
        # Malformed: "Malformed:" = 1
        # Total work items = 5
        assert len(work_items) == 5
    
    def test_real_project_file_format(self, tmp_path):
        """Test with realistic project-1/companies.md format."""
        file_path = tmp_path / "companies.md"
        content = """Coinbase: https://www.coinbase.com/careers/positions
Airbnb: https://careers.airbnb.com/
Dropbox: https://jobs.dropbox.com/"""
        file_path.write_text(content)
        
        scanner = CompanyFileScanner()
        snapshot = scanner.scan_file(file_path)
        
        assert len(snapshot.rows) == 3
        assert all(row.row_type == RowType.COMPANY for row in snapshot.rows)
        assert all(row.input_company_name for row in snapshot.rows)
        assert all(row.input_career_url for row in snapshot.rows)
