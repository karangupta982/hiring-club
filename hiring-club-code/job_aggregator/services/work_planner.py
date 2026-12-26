"""Work item planner.

Task 1.3: Create exactly one work item for each valid or malformed row.
Requirements: 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9
"""

from job_aggregator.domain.company_coverage import (
    RowAccountingRecord,
    RowAccountingClassification,
    CompanyWorkItem,
    CompaniesSnapshot,
)


class WorkPlanner:
    """Plans work items from accounting records."""
    
    def plan_work_items(
        self, accounting: list[RowAccountingRecord], snapshot: CompaniesSnapshot
    ) -> list[CompanyWorkItem]:
        """Create work items for valid and malformed company rows.
        
        Args:
            accounting: Row accounting records
            snapshot: Companies snapshot (to access row details)
        
        Returns:
            List of work items (one per eligible row)
        """
        # Build row lookup
        row_map = {row.row_id: row for row in snapshot.rows}
        
        work_items = []
        
        for record in accounting:
            # Only create work items for company rows (valid or malformed)
            if record.classification in (
                RowAccountingClassification.VALID_COMPANY,
                RowAccountingClassification.MALFORMED_COMPANY,
            ):
                # Get corresponding row
                row = row_map.get(record.row_id)
                if not row:
                    continue
                
                work_item = CompanyWorkItem(
                    work_item_id=record.work_item_id or f"work:{record.row_id}",
                    row_id=record.row_id,
                    company_name=row.input_company_name,
                    career_url=row.input_career_url,
                )
                work_items.append(work_item)
        
        return work_items
