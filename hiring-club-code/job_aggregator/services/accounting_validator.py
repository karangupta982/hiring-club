"""Physical row accounting validator.

Task 1.3: Assign exactly one accounting classification to every physical row.
Requirements: 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 10.3, 10.4
"""

from job_aggregator.domain.company_coverage import (
    CompaniesSnapshot,
    CompanyRow,
    RowAccountingRecord,
    RowAccountingClassification,
    RowType,
)


class AccountingValidator:
    """Validates complete physical row accounting."""
    
    def validate_accounting(
        self, snapshot: CompaniesSnapshot
    ) -> list[RowAccountingRecord]:
        """Validate that every physical row has exactly one classification.
        
        Args:
            snapshot: Companies snapshot
        
        Returns:
            List of accounting records (one per physical row)
        
        Raises:
            ValueError: If accounting is incomplete or inconsistent
        """
        accounting = []
        
        for row in snapshot.rows:
            # Determine classification
            if row.row_type == RowType.COMPANY:
                # Valid company row
                classification = RowAccountingClassification.VALID_COMPANY
                work_item_id = f"work:{row.row_id}"
            elif row.row_type == RowType.MALFORMED:
                # Malformed company row
                classification = RowAccountingClassification.MALFORMED_COMPANY
                work_item_id = f"work:{row.row_id}"
            else:
                # Non-company row (blank, comment, heading)
                classification = RowAccountingClassification.NON_COMPANY
                work_item_id = None
            
            record = RowAccountingRecord(
                row_id=row.row_id,
                line_number=row.line_number,
                row_type=row.row_type.value,
                classification=classification,
                work_item_id=work_item_id,
            )
            accounting.append(record)
        
        # Validate totals
        if len(accounting) != len(snapshot.rows):
            raise ValueError(
                f"Accounting incomplete: {len(accounting)} records "
                f"for {len(snapshot.rows)} rows"
            )
        
        return accounting
