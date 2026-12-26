"""Markdown projection and coverage comparison.

Task 12.1-12.3: Deterministic Markdown rendering, parsing, and comparison.
Requirements: 11.1-11.9, 12.1-12.5

Design principles:
- Deterministic rendering from canonical data
- Machine-readable markers for parsing
- Exact field-for-field validation
- Stable prior-run comparison
- Regression detection
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

from job_aggregator.services.canonical_reporting import (
    CanonicalCoverageReport,
    CanonicalStatusTotals,
    CanonicalFamilyTotals,
)


# ============================================================================
# Markdown Renderer
# ============================================================================

class MarkdownRenderer:
    """Renders canonical report to deterministic Markdown."""
    
    def render(self, report: CanonicalCoverageReport) -> str:
        """Render canonical report to Markdown.
        
        Args:
            report: Validated canonical report
        
        Returns:
            Markdown string with machine-readable markers
        """
        sections = []
        
        # Header
        sections.append(self._render_header(report))
        
        # Summary
        sections.append(self._render_summary(report))
        
        # Status breakdown
        sections.append(self._render_status_breakdown(report))
        
        # ATS family breakdown
        sections.append(self._render_family_breakdown(report))
        
        # Detailed results by status
        sections.append(self._render_detailed_results(report))
        
        return "\n\n".join(sections)
    
    def _render_header(self, report: CanonicalCoverageReport) -> str:
        """Render report header."""
        return f"""# Company Career Portal Coverage Report

**Run ID:** `{report.metadata.run_id}`  
**Generated:** {report.metadata.generated_at.strftime('%Y-%m-%d %H:%M:%S UTC')}  
**Snapshot:** `{report.metadata.snapshot_path}`  
**Snapshot Hash:** `{report.metadata.snapshot_hash}`

<!-- META:run_id={report.metadata.run_id} -->
<!-- META:snapshot_hash={report.metadata.snapshot_hash} -->"""
    
    def _render_summary(self, report: CanonicalCoverageReport) -> str:
        """Render summary statistics."""
        agg = report.aggregate_totals
        acc = report.accounting
        
        return f"""## Summary

| Metric | Count |
|--------|-------|
| Total Physical Rows | {acc.total_physical_rows} |
| Eligible Companies | {acc.eligible_rows} |
| Companies Covered | {agg.total_sources_covered} |
| Companies Empty | {agg.total_sources_empty} |
| Companies Failed | {agg.total_sources_failed} |
| **Total Jobs Accepted** | **{agg.total_jobs_accepted}** |

<!-- SUMMARY:total_physical_rows={acc.total_physical_rows} -->
<!-- SUMMARY:eligible_rows={acc.eligible_rows} -->
<!-- SUMMARY:total_jobs_accepted={agg.total_jobs_accepted} -->"""
    
    def _render_status_breakdown(self, report: CanonicalCoverageReport) -> str:
        """Render status breakdown."""
        st = report.status_totals
        
        lines = ["## Status Breakdown", "", "| Status | Count |", "|--------|-------|"]
        
        lines.append(f"| ✅ Covered | {st.covered} |")
        lines.append(f"| ⚪ Validated Empty | {st.validated_empty} |")
        lines.append(f"| ❌ Unsupported ATS | {st.unsupported_ats} |")
        lines.append(f"| 🚫 Policy Excluded | {st.policy_excluded} |")
        lines.append(f"| 🔒 Access Blocked | {st.access_blocked} |")
        lines.append(f"| ❓ Unresolved | {st.unresolved} |")
        lines.append(f"| ⚠️ Invalid Input | {st.invalid_input} |")
        lines.append(f"| 💥 Collection Failed | {st.collection_failed} |")
        lines.append(f"| **Total** | **{st.total}** |")
        
        lines.append("")
        lines.append(f"<!-- STATUS:covered={st.covered} -->")
        lines.append(f"<!-- STATUS:validated_empty={st.validated_empty} -->")
        lines.append(f"<!-- STATUS:unsupported_ats={st.unsupported_ats} -->")
        lines.append(f"<!-- STATUS:policy_excluded={st.policy_excluded} -->")
        lines.append(f"<!-- STATUS:access_blocked={st.access_blocked} -->")
        lines.append(f"<!-- STATUS:unresolved={st.unresolved} -->")
        lines.append(f"<!-- STATUS:invalid_input={st.invalid_input} -->")
        lines.append(f"<!-- STATUS:collection_failed={st.collection_failed} -->")
        
        return "\n".join(lines)
    
    def _render_family_breakdown(self, report: CanonicalCoverageReport) -> str:
        """Render ATS family breakdown."""
        ft = report.family_totals.to_dict()
        
        lines = ["## ATS Family Breakdown", "", "| Family | Count |", "|--------|-------|"]
        
        # Sort by count descending, then by name
        sorted_families = sorted(ft.items(), key=lambda x: (-x[1], x[0]))
        
        for family, count in sorted_families:
            if count > 0 or family == "unknown":  # Always show non-zero and unknown
                lines.append(f"| {family.replace('_', ' ').title()} | {count} |")
        
        lines.append("")
        for family, count in ft.items():
            lines.append(f"<!-- FAMILY:{family}={count} -->")
        
        return "\n".join(lines)
    
    def _render_detailed_results(self, report: CanonicalCoverageReport) -> str:
        """Render detailed results grouped by status."""
        sections = []
        
        # Group results by status
        from collections import defaultdict
        by_status = defaultdict(list)
        for result in report.results:
            by_status[result.status].append(result)
        
        # Render each status group
        from job_aggregator.domain.company_coverage import CoverageStatus
        
        status_order = [
            (CoverageStatus.COVERED, "✅ Covered Companies"),
            (CoverageStatus.VALIDATED_EMPTY, "⚪ Validated Empty"),
            (CoverageStatus.UNSUPPORTED_ATS, "❌ Unsupported ATS"),
            (CoverageStatus.POLICY_EXCLUDED, "🚫 Policy Excluded"),
            (CoverageStatus.ACCESS_BLOCKED, "🔒 Access Blocked"),
            (CoverageStatus.UNRESOLVED, "❓ Unresolved"),
            (CoverageStatus.INVALID_INPUT, "⚠️ Invalid Input"),
            (CoverageStatus.COLLECTION_FAILED, "💥 Collection Failed"),
        ]
        
        for status, title in status_order:
            results = by_status.get(status, [])
            if results:
                sections.append(self._render_status_section(title, status, results, report))
        
        return "\n\n".join(sections)
    
    def _render_status_section(
        self,
        title: str,
        status,
        results: list,
        report: CanonicalCoverageReport,
    ) -> str:
        """Render one status section."""
        lines = [f"## {title}", f"", f"**Count:** {len(results)}", ""]
        
        if len(results) > 0:
            lines.append("| Row ID | Company | Jobs | Reason |")
            lines.append("|--------|---------|------|--------|")
            
            for result in results:
                company = result.company_name or "(malformed)"
                jobs = result.jobs_accepted
                reason = result.reason_code
                
                lines.append(f"| `{result.row_id}` | {company} | {jobs} | {reason} |")
                lines.append(f"<!-- RESULT:row_id={result.row_id},status={status.value},jobs={jobs} -->")
        
        return "\n".join(lines)


# ============================================================================
# Markdown Parser
# ============================================================================

@dataclass
class ParsedMarkdownReport:
    """Parsed data from Markdown report."""
    
    run_id: str
    snapshot_hash: str
    
    # Accounting
    total_physical_rows: int
    eligible_rows: int
    
    # Status totals
    status_covered: int
    status_validated_empty: int
    status_unsupported_ats: int
    status_policy_excluded: int
    status_access_blocked: int
    status_unresolved: int
    status_invalid_input: int
    status_collection_failed: int
    
    # Aggregate
    total_jobs_accepted: int
    
    # Family totals
    family_totals: dict[str, int] = field(default_factory=dict)
    
    # Results
    results: list[tuple[str, str, int]] = field(default_factory=list)  # (row_id, status, jobs)


class MarkdownParser:
    """Parses machine-readable markers from Markdown."""
    
    def parse(self, markdown: str) -> ParsedMarkdownReport:
        """Parse Markdown report back into structured data.
        
        Args:
            markdown: Markdown string with markers
        
        Returns:
            Parsed report data
        """
        lines = markdown.split("\n")
        
        # Extract metadata
        run_id = self._extract_marker(lines, "META:run_id")
        snapshot_hash = self._extract_marker(lines, "META:snapshot_hash")
        
        # Extract summary
        total_physical_rows = int(self._extract_marker(lines, "SUMMARY:total_physical_rows"))
        eligible_rows = int(self._extract_marker(lines, "SUMMARY:eligible_rows"))
        total_jobs = int(self._extract_marker(lines, "SUMMARY:total_jobs_accepted"))
        
        # Extract status totals
        status_covered = int(self._extract_marker(lines, "STATUS:covered"))
        status_validated_empty = int(self._extract_marker(lines, "STATUS:validated_empty"))
        status_unsupported_ats = int(self._extract_marker(lines, "STATUS:unsupported_ats"))
        status_policy_excluded = int(self._extract_marker(lines, "STATUS:policy_excluded"))
        status_access_blocked = int(self._extract_marker(lines, "STATUS:access_blocked"))
        status_unresolved = int(self._extract_marker(lines, "STATUS:unresolved"))
        status_invalid_input = int(self._extract_marker(lines, "STATUS:invalid_input"))
        status_collection_failed = int(self._extract_marker(lines, "STATUS:collection_failed"))
        
        # Extract family totals
        family_totals = {}
        for family in [
            "greenhouse", "lever", "ashby", "workable", "recruitee",
            "smartrecruiters", "workday", "taleo", "icims", "successfactors",
            "darwinbox", "keka", "zoho_recruit", "eightfold", "phenom",
            "oracle_cloud", "jobvite", "bamboohr", "unknown"
        ]:
            count = int(self._extract_marker(lines, f"FAMILY:{family}"))
            family_totals[family] = count
        
        # Extract results
        results = []
        for line in lines:
            if "<!-- RESULT:row_id=" in line:
                result = self._parse_result_marker(line)
                if result:
                    results.append(result)
        
        return ParsedMarkdownReport(
            run_id=run_id,
            snapshot_hash=snapshot_hash,
            total_physical_rows=total_physical_rows,
            eligible_rows=eligible_rows,
            status_covered=status_covered,
            status_validated_empty=status_validated_empty,
            status_unsupported_ats=status_unsupported_ats,
            status_policy_excluded=status_policy_excluded,
            status_access_blocked=status_access_blocked,
            status_unresolved=status_unresolved,
            status_invalid_input=status_invalid_input,
            status_collection_failed=status_collection_failed,
            total_jobs_accepted=total_jobs,
            family_totals=family_totals,
            results=results,
        )
    
    def _extract_marker(self, lines: list[str], marker: str) -> str:
        """Extract value from marker comment."""
        for line in lines:
            if f"<!-- {marker}=" in line:
                start = line.find(f"{marker}=") + len(marker) + 1
                end = line.find(" -->", start)
                if end == -1:
                    end = line.find("-->", start)
                return line[start:end].strip()
        return ""
    
    def _parse_result_marker(self, line: str) -> tuple[str, str, int] | None:
        """Parse result marker."""
        try:
            # Extract values from <!-- RESULT:row_id=X,status=Y,jobs=Z -->
            start = line.find("row_id=") + 7
            end = line.find(",", start)
            row_id = line[start:end]
            
            start = line.find("status=") + 7
            end = line.find(",", start)
            status = line[start:end]
            
            start = line.find("jobs=") + 5
            end = line.find(" -->", start)
            if end == -1:
                end = line.find("-->", start)
            jobs = int(line[start:end])
            
            return (row_id, status, jobs)
        except:
            return None


# ============================================================================
# Markdown Validator
# ============================================================================

class MarkdownValidator:
    """Validates Markdown projection against canonical data."""
    
    def validate(
        self,
        canonical: CanonicalCoverageReport,
        markdown: str,
    ) -> tuple[bool, list[str]]:
        """Validate Markdown against canonical report.
        
        Args:
            canonical: Canonical report (authoritative)
            markdown: Markdown string to validate
        
        Returns:
            (is_valid, error_list)
        """
        parser = MarkdownParser()
        
        try:
            parsed = parser.parse(markdown)
        except Exception as e:
            return False, [f"Failed to parse Markdown: {e}"]
        
        errors = []
        
        # Validate metadata
        if parsed.run_id != canonical.metadata.run_id:
            errors.append(f"Run ID mismatch: {parsed.run_id} != {canonical.metadata.run_id}")
        
        # Validate accounting
        if parsed.total_physical_rows != canonical.accounting.total_physical_rows:
            errors.append("Total physical rows mismatch")
        
        if parsed.eligible_rows != canonical.accounting.eligible_rows:
            errors.append("Eligible rows mismatch")
        
        # Validate status totals
        if parsed.status_covered != canonical.status_totals.covered:
            errors.append("Covered count mismatch")
        
        # Validate aggregate
        if parsed.total_jobs_accepted != canonical.aggregate_totals.total_jobs_accepted:
            errors.append("Total jobs mismatch")
        
        # Validate family totals
        canonical_families = canonical.family_totals.to_dict()
        for family, count in canonical_families.items():
            if parsed.family_totals.get(family, -1) != count:
                errors.append(f"Family {family} count mismatch")
        
        # Validate result count
        if len(parsed.results) != len(canonical.results):
            errors.append(f"Result count mismatch: {len(parsed.results)} != {len(canonical.results)}")
        
        return len(errors) == 0, errors


# ============================================================================
# Coverage Comparison
# ============================================================================

class ChangeType(str, Enum):
    """Type of change between runs."""
    
    ADDITION = "addition"
    REMOVAL = "removal"
    REORDER = "reorder"
    EDIT = "edit"
    STATUS_CHANGE = "status_change"
    JOBS_CHANGE = "jobs_change"
    REGRESSION = "regression"
    RESOLUTION = "resolution"


@dataclass(frozen=True)
class CoverageChange:
    """One change between prior and current run."""
    
    change_type: ChangeType
    row_id: str
    
    # Prior state
    prior_status: str | None = None
    prior_jobs: int | None = None
    
    # Current state
    current_status: str | None = None
    current_jobs: int | None = None
    
    # Details
    description: str = ""


class CoverageComparison:
    """Compares coverage between two runs."""
    
    def compare(
        self,
        prior: CanonicalCoverageReport,
        current: CanonicalCoverageReport,
    ) -> list[CoverageChange]:
        """Compare two canonical reports.
        
        Args:
            prior: Prior run report
            current: Current run report
        
        Returns:
            List of changes (additions, removals, regressions, resolutions)
        """
        changes = []
        
        # Build lookup maps
        prior_by_id = {r.row_id: r for r in prior.results}
        current_by_id = {r.row_id: r for r in current.results}
        
        # Find additions
        for row_id in current_by_id:
            if row_id not in prior_by_id:
                changes.append(CoverageChange(
                    change_type=ChangeType.ADDITION,
                    row_id=row_id,
                    current_status=current_by_id[row_id].status.value,
                    current_jobs=current_by_id[row_id].jobs_accepted,
                    description="New company added",
                ))
        
        # Find removals
        for row_id in prior_by_id:
            if row_id not in current_by_id:
                changes.append(CoverageChange(
                    change_type=ChangeType.REMOVAL,
                    row_id=row_id,
                    prior_status=prior_by_id[row_id].status.value,
                    prior_jobs=prior_by_id[row_id].jobs_accepted,
                    description="Company removed",
                ))
        
        # Find changes in common rows
        for row_id in set(prior_by_id.keys()) & set(current_by_id.keys()):
            prior_result = prior_by_id[row_id]
            current_result = current_by_id[row_id]
            
            # Status change
            if prior_result.status != current_result.status:
                # Determine if regression or resolution
                from job_aggregator.domain.company_coverage import CoverageStatus
                
                is_regression = (
                    prior_result.status == CoverageStatus.COVERED and
                    current_result.status != CoverageStatus.COVERED
                )
                
                is_resolution = (
                    prior_result.status != CoverageStatus.COVERED and
                    current_result.status == CoverageStatus.COVERED
                )
                
                if is_regression:
                    change_type = ChangeType.REGRESSION
                    desc = f"Regression: {prior_result.status.value} → {current_result.status.value}"
                elif is_resolution:
                    change_type = ChangeType.RESOLUTION
                    desc = f"Resolution: {prior_result.status.value} → {current_result.status.value}"
                else:
                    change_type = ChangeType.STATUS_CHANGE
                    desc = f"Status changed: {prior_result.status.value} → {current_result.status.value}"
                
                changes.append(CoverageChange(
                    change_type=change_type,
                    row_id=row_id,
                    prior_status=prior_result.status.value,
                    current_status=current_result.status.value,
                    prior_jobs=prior_result.jobs_accepted,
                    current_jobs=current_result.jobs_accepted,
                    description=desc,
                ))
            
            # Jobs change (without status change)
            elif prior_result.jobs_accepted != current_result.jobs_accepted:
                changes.append(CoverageChange(
                    change_type=ChangeType.JOBS_CHANGE,
                    row_id=row_id,
                    prior_status=prior_result.status.value,
                    current_status=current_result.status.value,
                    prior_jobs=prior_result.jobs_accepted,
                    current_jobs=current_result.jobs_accepted,
                    description=f"Jobs changed: {prior_result.jobs_accepted} → {current_result.jobs_accepted}",
                ))
        
        return changes
    
    def get_regressions(self, changes: list[CoverageChange]) -> list[CoverageChange]:
        """Get only regression changes."""
        return [c for c in changes if c.change_type == ChangeType.REGRESSION]
    
    def get_resolutions(self, changes: list[CoverageChange]) -> list[CoverageChange]:
        """Get only resolution changes."""
        return [c for c in changes if c.change_type == ChangeType.RESOLUTION]
