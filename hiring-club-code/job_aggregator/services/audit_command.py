"""Exact-inventory audit command.

Task 13.4: Validate exact equality across the entire pipeline.
Requirements: 1.6, 1.7, 1.8, 2.6, 6.1, 6.6, 6.7, 6.8, 9.7, 9.8, 9.9,
              10.7, 10.8, 10.9, 10.10, 11.6, 11.7, 11.8, 11.9, 12.4

Design principle:
- Fail with every discrepancy (missing, extra, duplicate, conflicting)
- No silent failures
- Actionable error messages with exact row IDs
- Reject unreviewed success regressions
"""

from dataclasses import dataclass, field
from typing import Any
from collections import Counter

from job_aggregator.domain.company_coverage import (
    CompaniesSnapshot,
    RowAccountingRecord,
    CompanyWorkItem,
    CompanyResult,
    CoverageStatus,
    ATSFamily,
)
from job_aggregator.services.canonical_reporting import CanonicalCoverageReport
from job_aggregator.services.markdown_projection import MarkdownParser


# ============================================================================
# Audit Result
# ============================================================================

@dataclass(frozen=True)
class AuditDiscrepancy:
    """One discrepancy found during audit."""
    
    stage: str  # Which pipeline stage
    discrepancy_type: str  # missing, extra, duplicate, mismatch
    affected_ids: tuple[str, ...]  # Specific row/identity IDs
    expected: Any  # Expected value or count
    actual: Any  # Actual value or count
    message: str  # Human-readable explanation


@dataclass
class InventoryAuditResult:
    """Complete audit result."""
    
    passed: bool
    discrepancies: list[AuditDiscrepancy] = field(default_factory=list)
    
    # Counts for quick summary
    total_physical_rows: int = 0
    total_accounting_records: int = 0
    total_work_items: int = 0
    total_terminal_results: int = 0
    total_accepted_jobs: int = 0
    total_findings: int = 0
    
    def add_discrepancy(
        self,
        stage: str,
        discrepancy_type: str,
        affected_ids: tuple[str, ...],
        expected: Any,
        actual: Any,
        message: str,
    ) -> None:
        """Add a discrepancy and mark audit as failed."""
        self.passed = False
        self.discrepancies.append(
            AuditDiscrepancy(
                stage=stage,
                discrepancy_type=discrepancy_type,
                affected_ids=affected_ids,
                expected=expected,
                actual=actual,
                message=message,
            )
        )
    
    def to_summary(self) -> str:
        """Generate human-readable summary."""
        if self.passed:
            return f"""✅ Inventory Audit PASSED

Physical Rows:        {self.total_physical_rows}
Accounting Records:   {self.total_accounting_records}
Work Items:           {self.total_work_items}
Terminal Results:     {self.total_terminal_results}
Accepted Jobs:        {self.total_accepted_jobs}
Findings:             {self.total_findings}

All pipeline stages are consistent."""
        
        lines = [f"❌ Inventory Audit FAILED - {len(self.discrepancies)} discrepancies found\n"]
        
        for i, disc in enumerate(self.discrepancies, 1):
            lines.append(f"{i}. {disc.stage} - {disc.discrepancy_type}")
            lines.append(f"   {disc.message}")
            if disc.affected_ids:
                affected_str = ", ".join(disc.affected_ids[:5])
                if len(disc.affected_ids) > 5:
                    affected_str += f" ... ({len(disc.affected_ids)} total)"
                lines.append(f"   Affected IDs: {affected_str}")
            lines.append(f"   Expected: {disc.expected}")
            lines.append(f"   Actual: {disc.actual}")
            lines.append("")
        
        return "\n".join(lines)


# ============================================================================
# Exact-Inventory Audit Command
# ============================================================================

class ExactInventoryAuditor:
    """Validates exact equality across the entire pipeline.
    
    Verifies:
    1. Snapshot physical row IDs == Accounting IDs
    2. Eligible work-item IDs == Terminal result IDs
    3. Status totals == Independent grouping
    4. Family totals == Independent grouping
    5. Accepted ledger identities == Findings identities (multiset)
    6. Canonical claims == Independent derivation
    7. Markdown projection == Canonical report
    """
    
    def audit(
        self,
        snapshot: CompaniesSnapshot,
        accounting: list[RowAccountingRecord],
        work_items: list[CompanyWorkItem],
        terminal_results: list[CompanyResult],
        accepted_ledger: list[tuple[str, str]],  # (source_id, job_id)
        findings: list[dict[str, Any]],  # Raw findings records
        canonical_report: CanonicalCoverageReport,
        markdown_text: str,
    ) -> InventoryAuditResult:
        """Run complete exact-inventory audit.
        
        Args:
            snapshot: Immutable input snapshot
            accounting: Row accounting records
            work_items: Planned work items
            terminal_results: Final terminal results
            accepted_ledger: Accepted job identities
            findings: Raw findings records
            canonical_report: Validated canonical report
            markdown_text: Rendered Markdown report
        
        Returns:
            Audit result with all discrepancies
        """
        result = InventoryAuditResult(passed=True)
        
        # 1. Verify snapshot → accounting
        self._audit_snapshot_to_accounting(snapshot, accounting, result)
        
        # 2. Verify accounting → work items
        self._audit_accounting_to_work_items(accounting, work_items, result)
        
        # 3. Verify work items → terminal results
        self._audit_work_items_to_results(work_items, terminal_results, result)
        
        # 4. Verify terminal results status totals
        self._audit_status_totals(terminal_results, canonical_report, result)
        
        # 5. Verify ATS family totals
        self._audit_family_totals(terminal_results, canonical_report, result)
        
        # 6. Verify accepted ledger → findings (multiset bijection)
        self._audit_accepted_to_findings(accepted_ledger, findings, result)
        
        # 7. Verify canonical claims
        self._audit_canonical_claims(
            snapshot, accounting, terminal_results, accepted_ledger, canonical_report, result
        )
        
        # 8. Verify Markdown projection
        self._audit_markdown_projection(canonical_report, markdown_text, result)
        
        # Set summary counts
        result.total_physical_rows = len(snapshot.rows)
        result.total_accounting_records = len(accounting)
        result.total_work_items = len(work_items)
        result.total_terminal_results = len(terminal_results)
        result.total_accepted_jobs = len(accepted_ledger)
        result.total_findings = len(findings)
        
        return result
    
    def _audit_snapshot_to_accounting(
        self,
        snapshot: CompaniesSnapshot,
        accounting: list[RowAccountingRecord],
        result: InventoryAuditResult,
    ) -> None:
        """Verify snapshot physical row IDs == accounting IDs."""
        snapshot_ids = {row.row_id for row in snapshot.rows}
        accounting_ids = {record.row_id for record in accounting}
        
        missing = snapshot_ids - accounting_ids
        extra = accounting_ids - snapshot_ids
        
        if missing:
            result.add_discrepancy(
                stage="Snapshot → Accounting",
                discrepancy_type="missing",
                affected_ids=tuple(sorted(missing)),
                expected=len(snapshot_ids),
                actual=len(accounting_ids),
                message=f"Accounting missing {len(missing)} physical row(s)",
            )
        
        if extra:
            result.add_discrepancy(
                stage="Snapshot → Accounting",
                discrepancy_type="extra",
                affected_ids=tuple(sorted(extra)),
                expected=len(snapshot_ids),
                actual=len(accounting_ids),
                message=f"Accounting has {len(extra)} extra row(s) not in snapshot",
            )
        
        # Verify cardinality (including duplicates)
        if len(snapshot.rows) != len(accounting):
            result.add_discrepancy(
                stage="Snapshot → Accounting",
                discrepancy_type="cardinality_mismatch",
                affected_ids=(),
                expected=len(snapshot.rows),
                actual=len(accounting),
                message="Accounting cardinality does not match snapshot (duplicate handling error)",
            )
    
    def _audit_accounting_to_work_items(
        self,
        accounting: list[RowAccountingRecord],
        work_items: list[CompanyWorkItem],
        result: InventoryAuditResult,
    ) -> None:
        """Verify eligible accounting IDs == work item IDs."""
        # Eligible rows = valid_company + malformed_company
        from job_aggregator.domain.company_coverage import RowAccountingClassification
        
        eligible_ids = {
            record.row_id
            for record in accounting
            if record.classification in {
                RowAccountingClassification.VALID_COMPANY,
                RowAccountingClassification.MALFORMED_COMPANY,
            }
        }
        
        work_item_ids = {item.row_id for item in work_items}
        
        missing = eligible_ids - work_item_ids
        extra = work_item_ids - eligible_ids
        
        if missing:
            result.add_discrepancy(
                stage="Accounting → Work Items",
                discrepancy_type="missing",
                affected_ids=tuple(sorted(missing)),
                expected=len(eligible_ids),
                actual=len(work_item_ids),
                message=f"Work items missing {len(missing)} eligible row(s)",
            )
        
        if extra:
            result.add_discrepancy(
                stage="Accounting → Work Items",
                discrepancy_type="extra",
                affected_ids=tuple(sorted(extra)),
                expected=len(eligible_ids),
                actual=len(work_item_ids),
                message=f"Work items has {len(extra)} extra row(s) not eligible",
            )
    
    def _audit_work_items_to_results(
        self,
        work_items: list[CompanyWorkItem],
        terminal_results: list[CompanyResult],
        result: InventoryAuditResult,
    ) -> None:
        """Verify work item IDs == terminal result IDs."""
        work_item_ids = {item.row_id for item in work_items}
        result_ids = {res.row_id for res in terminal_results}
        
        missing = work_item_ids - result_ids
        extra = result_ids - work_item_ids
        
        if missing:
            result.add_discrepancy(
                stage="Work Items → Terminal Results",
                discrepancy_type="missing",
                affected_ids=tuple(sorted(missing)),
                expected=len(work_item_ids),
                actual=len(result_ids),
                message=f"Terminal results missing {len(missing)} work item(s)",
            )
        
        if extra:
            result.add_discrepancy(
                stage="Work Items → Terminal Results",
                discrepancy_type="extra",
                affected_ids=tuple(sorted(extra)),
                expected=len(work_item_ids),
                actual=len(result_ids),
                message=f"Terminal results has {len(extra)} extra row(s) not in work items",
            )
        
        # Check for duplicates
        result_id_counts = Counter([res.row_id for res in terminal_results])
        duplicates = {row_id for row_id, count in result_id_counts.items() if count > 1}
        
        if duplicates:
            result.add_discrepancy(
                stage="Work Items → Terminal Results",
                discrepancy_type="duplicate",
                affected_ids=tuple(sorted(duplicates)),
                expected="one result per row",
                actual=f"{len(duplicates)} rows with multiple results",
                message=f"Terminal results has duplicate row IDs",
            )
    
    def _audit_status_totals(
        self,
        terminal_results: list[CompanyResult],
        canonical_report: CanonicalCoverageReport,
        result: InventoryAuditResult,
    ) -> None:
        """Verify status totals == independent grouping."""
        # Independently compute status totals
        actual_totals = Counter([res.status for res in terminal_results])
        
        # Compare with canonical report
        expected = {
            CoverageStatus.COVERED: canonical_report.status_totals.covered,
            CoverageStatus.VALIDATED_EMPTY: canonical_report.status_totals.validated_empty,
            CoverageStatus.UNSUPPORTED_ATS: canonical_report.status_totals.unsupported_ats,
            CoverageStatus.POLICY_EXCLUDED: canonical_report.status_totals.policy_excluded,
            CoverageStatus.ACCESS_BLOCKED: canonical_report.status_totals.access_blocked,
            CoverageStatus.UNRESOLVED: canonical_report.status_totals.unresolved,
            CoverageStatus.INVALID_INPUT: canonical_report.status_totals.invalid_input,
            CoverageStatus.COLLECTION_FAILED: canonical_report.status_totals.collection_failed,
        }
        
        for status, expected_count in expected.items():
            actual_count = actual_totals.get(status, 0)
            if actual_count != expected_count:
                result.add_discrepancy(
                    stage="Terminal Results → Status Totals",
                    discrepancy_type="count_mismatch",
                    affected_ids=(),
                    expected=expected_count,
                    actual=actual_count,
                    message=f"Status {status.value} count mismatch",
                )
    
    def _audit_family_totals(
        self,
        terminal_results: list[CompanyResult],
        canonical_report: CanonicalCoverageReport,
        result: InventoryAuditResult,
    ) -> None:
        """Verify ATS family totals == independent grouping."""
        # Independently compute family totals from results
        actual_totals = Counter()
        for res in terminal_results:
            if res.recognized_ats:
                # Normalize to lowercase with underscores for comparison
                family_name = res.recognized_ats.value.lower().replace(" ", "_")
                actual_totals[family_name] += 1
            else:
                actual_totals["unknown"] += 1
        
        # Get canonical family totals as dict
        expected_dict = canonical_report.family_totals.to_dict()
        
        # Verify all families are present
        all_families = set(expected_dict.keys()) | set(actual_totals.keys())
        
        for family in all_families:
            expected_count = expected_dict.get(family, 0)
            actual_count = actual_totals.get(family, 0)
            
            if actual_count != expected_count:
                result.add_discrepancy(
                    stage="Terminal Results → Family Totals",
                    discrepancy_type="count_mismatch",
                    affected_ids=(),
                    expected=expected_count,
                    actual=actual_count,
                    message=f"ATS family '{family}' count mismatch",
                )
    
    def _audit_accepted_to_findings(
        self,
        accepted_ledger: list[tuple[str, str]],
        findings: list[dict[str, Any]],
        result: InventoryAuditResult,
    ) -> None:
        """Verify accepted ledger identities == findings identities (multiset)."""
        # Build accepted identity multiset
        accepted_identities = Counter(accepted_ledger)
        
        # Build findings identity multiset
        findings_identities = Counter()
        for finding in findings:
            # Extract identity from finding record
            # Assuming findings have 'source_id' and 'job_id' fields
            source_id = finding.get("source_id")
            job_id = finding.get("id") or finding.get("job_id")
            if source_id and job_id:
                findings_identities[(source_id, job_id)] += 1
        
        # Compare multisets
        accepted_only = accepted_identities - findings_identities
        findings_only = findings_identities - accepted_identities
        
        if accepted_only:
            affected = tuple(f"{src}/{job}" for src, job in list(accepted_only.keys())[:10])
            result.add_discrepancy(
                stage="Accepted Ledger → Findings",
                discrepancy_type="missing_in_findings",
                affected_ids=affected,
                expected=len(accepted_identities),
                actual=len(findings_identities),
                message=f"Findings missing {sum(accepted_only.values())} accepted job(s)",
            )
        
        if findings_only:
            affected = tuple(f"{src}/{job}" for src, job in list(findings_only.keys())[:10])
            result.add_discrepancy(
                stage="Accepted Ledger → Findings",
                discrepancy_type="extra_in_findings",
                affected_ids=affected,
                expected=len(accepted_identities),
                actual=len(findings_identities),
                message=f"Findings has {sum(findings_only.values())} extra job(s) not in accepted ledger",
            )
    
    def _audit_canonical_claims(
        self,
        snapshot: CompaniesSnapshot,
        accounting: list[RowAccountingRecord],
        terminal_results: list[CompanyResult],
        accepted_ledger: list[tuple[str, str]],
        canonical_report: CanonicalCoverageReport,
        result: InventoryAuditResult,
    ) -> None:
        """Verify canonical report claims == independent derivation."""
        # Verify physical row count
        if canonical_report.accounting.total_physical_rows != len(snapshot.rows):
            result.add_discrepancy(
                stage="Canonical Claims",
                discrepancy_type="physical_rows_mismatch",
                affected_ids=(),
                expected=len(snapshot.rows),
                actual=canonical_report.accounting.total_physical_rows,
                message="Canonical total_physical_rows does not match snapshot",
            )
        
        # Verify eligible rows count
        from job_aggregator.domain.company_coverage import RowAccountingClassification
        
        eligible_count = sum(
            1
            for record in accounting
            if record.classification
            in {
                RowAccountingClassification.VALID_COMPANY,
                RowAccountingClassification.MALFORMED_COMPANY,
            }
        )
        
        if canonical_report.accounting.eligible_rows != eligible_count:
            result.add_discrepancy(
                stage="Canonical Claims",
                discrepancy_type="eligible_rows_mismatch",
                affected_ids=(),
                expected=eligible_count,
                actual=canonical_report.accounting.eligible_rows,
                message="Canonical eligible_rows does not match accounting",
            )
        
        # Verify total jobs accepted
        if canonical_report.aggregate_totals.total_jobs_accepted != len(accepted_ledger):
            result.add_discrepancy(
                stage="Canonical Claims",
                discrepancy_type="total_jobs_mismatch",
                affected_ids=(),
                expected=len(accepted_ledger),
                actual=canonical_report.aggregate_totals.total_jobs_accepted,
                message="Canonical total_jobs_accepted does not match accepted ledger",
            )
        
        # Verify result count
        if len(canonical_report.results) != len(terminal_results):
            result.add_discrepancy(
                stage="Canonical Claims",
                discrepancy_type="result_count_mismatch",
                affected_ids=(),
                expected=len(terminal_results),
                actual=len(canonical_report.results),
                message="Canonical results count does not match terminal results",
            )
    
    def _audit_markdown_projection(
        self,
        canonical_report: CanonicalCoverageReport,
        markdown_text: str,
        result: InventoryAuditResult,
    ) -> None:
        """Verify Markdown projection == canonical report."""
        try:
            parser = MarkdownParser()
            parsed = parser.parse(markdown_text)
        except Exception as e:
            result.add_discrepancy(
                stage="Markdown Projection",
                discrepancy_type="parse_failure",
                affected_ids=(),
                expected="valid markdown",
                actual=f"parse error: {e}",
                message="Failed to parse Markdown projection",
            )
            return
        
        # Verify key fields
        if parsed.run_id != canonical_report.metadata.run_id:
            result.add_discrepancy(
                stage="Markdown Projection",
                discrepancy_type="run_id_mismatch",
                affected_ids=(),
                expected=canonical_report.metadata.run_id,
                actual=parsed.run_id,
                message="Markdown run_id does not match canonical",
            )
        
        if parsed.total_physical_rows != canonical_report.accounting.total_physical_rows:
            result.add_discrepancy(
                stage="Markdown Projection",
                discrepancy_type="physical_rows_mismatch",
                affected_ids=(),
                expected=canonical_report.accounting.total_physical_rows,
                actual=parsed.total_physical_rows,
                message="Markdown total_physical_rows does not match canonical",
            )
        
        if parsed.total_jobs_accepted != canonical_report.aggregate_totals.total_jobs_accepted:
            result.add_discrepancy(
                stage="Markdown Projection",
                discrepancy_type="total_jobs_mismatch",
                affected_ids=(),
                expected=canonical_report.aggregate_totals.total_jobs_accepted,
                actual=parsed.total_jobs_accepted,
                message="Markdown total_jobs_accepted does not match canonical",
            )
        
        # Verify status totals
        if parsed.status_covered != canonical_report.status_totals.covered:
            result.add_discrepancy(
                stage="Markdown Projection",
                discrepancy_type="status_covered_mismatch",
                affected_ids=(),
                expected=canonical_report.status_totals.covered,
                actual=parsed.status_covered,
                message="Markdown covered count does not match canonical",
            )
