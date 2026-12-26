"""
Enhanced Job Collection Pipeline

Integrates job filtering and deduplication into the collection process.

Features:
- Date-based filtering (30-day window)
- Cross-run deduplication with SQLite
- Change tracking for job updates
- Automatic job closure detection
- Comprehensive reporting

Requirements: 5.1, 5.2, 5.3, 7.7, 9.5, 9.6
"""

from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional, Literal
import json

from .job_filtering import DateBasedJobFilter, JobFilterConfig, FilterResult
from .job_deduplication import JobDeduplicationService, DeduplicationResult


@dataclass
class EnhancedCollectionConfig:
    """Configuration for enhanced collection pipeline"""
    
    # Filtering
    max_age_days: int = 30
    max_jobs_without_date: int = 100
    filtering_enabled: bool = True
    
    # Deduplication
    deduplication_enabled: bool = True
    track_changes: bool = True
    auto_close_jobs: bool = True
    
    # Database
    db_path: str = "data/job_deduplication.db"
    
    # Reporting
    generate_detailed_report: bool = True
    save_reports_to_file: bool = True
    reports_dir: str = "data/reports"


@dataclass
class CompanyCollectionResult:
    """Result of collecting jobs for one company"""
    
    company_name: str
    source_id: str
    
    # Input
    total_jobs_fetched: int
    
    # After filtering
    jobs_after_filtering: int
    filtered_by_age: int
    filtered_no_date_excess: int
    
    # After deduplication
    new_jobs: int
    updated_jobs: int
    skipped_duplicates: int
    
    # Job closure
    jobs_marked_closed: int
    
    # Output
    jobs_to_store: int  # new + updated
    
    # Timing
    started_at: str
    completed_at: str
    duration_seconds: float
    
    # Detailed results
    filter_stats: dict
    dedup_stats: dict


class EnhancedJobCollectionPipeline:
    """
    Main pipeline integrating filtering and deduplication
    
    Flow:
    1. Fetch all jobs from source (existing pagination logic)
    2. Apply date-based filtering
    3. Fetch details for filtered jobs (existing detail logic)
    4. Apply cross-run deduplication
    5. Mark closed jobs
    6. Return only new/updated jobs for storage
    """
    
    def __init__(self, config: EnhancedCollectionConfig = None):
        self.config = config or EnhancedCollectionConfig()
        
        # Initialize services
        self.filter_service = self._create_filter_service()
        self.dedup_service = self._create_dedup_service()
        
        # State
        self.current_run_id: Optional[str] = None
        self.companies_processed = 0
    
    def _create_filter_service(self) -> DateBasedJobFilter:
        """Create filter service from config"""
        filter_config = JobFilterConfig(
            max_age_days=self.config.max_age_days,
            max_jobs_without_date=self.config.max_jobs_without_date,
            enabled=self.config.filtering_enabled,
        )
        return DateBasedJobFilter(filter_config)
    
    def _create_dedup_service(self) -> JobDeduplicationService:
        """Create deduplication service from config"""
        return JobDeduplicationService(self.config.db_path)
    
    def start_run(self, run_id: str = None) -> str:
        """
        Start a new collection run
        
        Args:
            run_id: Optional run ID (auto-generated if not provided)
        
        Returns:
            Run ID
        """
        if run_id is None:
            run_id = f"run-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        
        self.current_run_id = run_id
        self.companies_processed = 0
        
        if self.config.deduplication_enabled:
            self.dedup_service.start_run(run_id)
        
        print(f"✅ Started collection run: {run_id}")
        return run_id
    
    def end_run(self) -> dict:
        """
        Complete the current run and generate reports
        
        Returns:
            Run summary with statistics
        """
        if not self.current_run_id:
            raise ValueError("No active run to end")
        
        if self.config.deduplication_enabled:
            self.dedup_service.end_run()
        
        # Generate reports
        report = self.generate_run_report()
        
        if self.config.save_reports_to_file:
            self._save_report(report)
        
        print(f"✅ Completed collection run: {self.current_run_id}")
        print(f"   Companies processed: {self.companies_processed}")
        
        self.current_run_id = None
        return report
    
    def collect_company_jobs(
        self,
        company_name: str,
        source_id: str,
        all_jobs: list,
        fetch_details_callback = None
    ) -> CompanyCollectionResult:
        """
        Process jobs for one company through the full pipeline
        
        Args:
            company_name: Company name
            source_id: Source identifier
            all_jobs: All jobs fetched from pagination
            fetch_details_callback: Optional function to fetch job details
        
        Returns:
            CompanyCollectionResult with statistics
        """
        if not self.current_run_id:
            raise ValueError("No active run - call start_run() first")
        
        start_time = datetime.now()
        
        # Step 1: Date-based filtering
        filter_result = self._apply_filtering(all_jobs)
        filtered_jobs = self.filter_service.get_accepted_jobs(filter_result)
        
        print(f"📊 {company_name}: {len(all_jobs)} fetched → {len(filtered_jobs)} after filtering")
        
        # Step 2: Fetch details for filtered jobs (if callback provided)
        if fetch_details_callback and filtered_jobs:
            filtered_jobs = fetch_details_callback(filtered_jobs)
        
        # Step 3: Normalize job data
        normalized_jobs = self._normalize_jobs(filtered_jobs, company_name, source_id)
        
        # Step 4: Apply deduplication
        dedup_results = self._apply_deduplication(normalized_jobs)
        
        # Step 5: Mark closed jobs
        closed_count = self._mark_closed_jobs(company_name, source_id, normalized_jobs)
        
        # Step 6: Filter results for storage
        jobs_to_store = [
            job for job, result in zip(normalized_jobs, dedup_results)
            if result.action in ["insert", "update"]
        ]
        
        # Statistics
        new_count = sum(1 for r in dedup_results if r.action == "insert")
        updated_count = sum(1 for r in dedup_results if r.action == "update")
        skipped_count = sum(1 for r in dedup_results if r.action == "skip")
        
        # Track company processing
        self.companies_processed += 1
        if self.config.deduplication_enabled:
            self.dedup_service.increment_company_count()
        
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        result = CompanyCollectionResult(
            company_name=company_name,
            source_id=source_id,
            total_jobs_fetched=len(all_jobs),
            jobs_after_filtering=len(filtered_jobs),
            filtered_by_age=len(filter_result.filtered_too_old),
            filtered_no_date_excess=len(filter_result.filtered_excess_no_date),
            new_jobs=new_count,
            updated_jobs=updated_count,
            skipped_duplicates=skipped_count,
            jobs_marked_closed=closed_count,
            jobs_to_store=len(jobs_to_store),
            started_at=start_time.isoformat(),
            completed_at=end_time.isoformat(),
            duration_seconds=duration,
            filter_stats=filter_result.stats,
            dedup_stats={
                "new": new_count,
                "updated": updated_count,
                "skipped": skipped_count,
            }
        )
        
        self._print_company_summary(result)
        
        return result
    
    def _apply_filtering(self, jobs: list) -> FilterResult:
        """Apply date-based filtering"""
        if not self.config.filtering_enabled:
            # Return dummy result with all jobs accepted
            return FilterResult(
                total_input=len(jobs),
                accepted_with_date=jobs,
                accepted_without_date=[],
                filtered_too_old=[],
                filtered_closed=[],
                filtered_excess_no_date=[],
                stats={"filtering_enabled": False}
            )
        
        return self.filter_service.filter_jobs(jobs)
    
    def _normalize_jobs(self, jobs: list, company_name: str, source_id: str) -> list:
        """
        Normalize job data format for deduplication
        
        Ensures consistent field names and adds tracking metadata
        """
        normalized = []
        
        for job in jobs:
            # Handle different job data formats
            if isinstance(job, dict):
                normalized_job = job.copy()
            else:
                # Convert object to dict
                normalized_job = {
                    "job_id": getattr(job, "job_id", None) or getattr(job, "id", None),
                    "title": getattr(job, "title", ""),
                    "description": getattr(job, "description", None),
                    "location": getattr(job, "location", None),
                    "url": getattr(job, "url", None),
                    "publication_date": getattr(job, "publication_date", None),
                    "employment_type": getattr(job, "employment_type", None),
                }
            
            # Ensure required fields
            normalized_job["company_name"] = company_name
            normalized_job["source_id"] = source_id
            
            # Ensure job_id exists
            if "job_id" not in normalized_job and "id" in normalized_job:
                normalized_job["job_id"] = normalized_job["id"]
            
            normalized.append(normalized_job)
        
        return normalized
    
    def _apply_deduplication(self, jobs: list) -> list[DeduplicationResult]:
        """Apply cross-run deduplication"""
        if not self.config.deduplication_enabled:
            # Return dummy results indicating all are new
            from .job_deduplication import DeduplicationResult
            return [
                DeduplicationResult(
                    action="insert",
                    reason="deduplication_disabled",
                    existing_record=None,
                    changes_detected=[]
                )
                for _ in jobs
            ]
        
        results = []
        for job in jobs:
            result = self.dedup_service.process_job(job, self.current_run_id)
            results.append(result)
        
        return results
    
    def _mark_closed_jobs(self, company_name: str, source_id: str, current_jobs: list) -> int:
        """Mark jobs as closed if they're no longer in listings"""
        if not self.config.auto_close_jobs or not self.config.deduplication_enabled:
            return 0
        
        # Build set of current job keys
        current_job_keys = set()
        for job in current_jobs:
            job_id = job.get("job_id") or job.get("id")
            if job_id:
                job_key = f"{source_id}:{job_id}"
                current_job_keys.add(job_key)
        
        # Mark closed
        closed_count = self.dedup_service.mark_closed_jobs(company_name, current_job_keys)
        
        if closed_count > 0:
            print(f"   🚫 Marked {closed_count} jobs as closed")
        
        return closed_count
    
    def _print_company_summary(self, result: CompanyCollectionResult):
        """Print summary for one company"""
        print(f"""
   📈 {result.company_name} Summary:
      Fetched: {result.total_jobs_fetched}
      After filtering: {result.jobs_after_filtering}
      New: {result.new_jobs}
      Updated: {result.updated_jobs}
      Duplicates skipped: {result.skipped_duplicates}
      Closed: {result.jobs_marked_closed}
      → Storing: {result.jobs_to_store} jobs
      Duration: {result.duration_seconds:.1f}s
        """.strip())
    
    def generate_run_report(self) -> dict:
        """
        Generate comprehensive report for the run
        
        Returns:
            Dict with all statistics and insights
        """
        base_report = {
            "run_id": self.current_run_id or "unknown",
            "timestamp": datetime.now().isoformat(),
            "companies_processed": self.companies_processed,
        }
        
        # Add deduplication report if enabled
        if self.config.deduplication_enabled:
            dedup_report = self.dedup_service.generate_report()
            base_report.update(dedup_report)
        
        return base_report
    
    def _save_report(self, report: dict):
        """Save report to file"""
        from pathlib import Path
        
        reports_dir = Path(self.config.reports_dir)
        reports_dir.mkdir(parents=True, exist_ok=True)
        
        report_file = reports_dir / f"{report['run_id']}_report.json"
        
        with open(report_file, 'w') as f:
            json.dump(report, f, indent=2)
        
        print(f"💾 Report saved to: {report_file}")


# Convenience functions
def create_pipeline(
    max_age_days: int = 30,
    max_jobs_without_date: int = 100,
    db_path: str = "data/job_deduplication.db"
) -> EnhancedJobCollectionPipeline:
    """
    Create an enhanced collection pipeline with custom settings
    
    Args:
        max_age_days: Maximum job age in days
        max_jobs_without_date: Maximum jobs without publication dates
        db_path: Path to SQLite database
    
    Returns:
        Configured pipeline
    """
    config = EnhancedCollectionConfig(
        max_age_days=max_age_days,
        max_jobs_without_date=max_jobs_without_date,
        db_path=db_path,
    )
    return EnhancedJobCollectionPipeline(config)


def process_company_simple(
    company_name: str,
    all_jobs: list,
    pipeline: EnhancedJobCollectionPipeline = None
) -> dict:
    """
    Simplified company processing function
    
    Args:
        company_name: Company name
        all_jobs: All jobs fetched from source
        pipeline: Optional pipeline (creates new if not provided)
    
    Returns:
        Dict with filtered and deduplicated jobs
    """
    if pipeline is None:
        pipeline = create_pipeline()
        needs_start = True
    else:
        needs_start = False
    
    if needs_start:
        pipeline.start_run()
    
    result = pipeline.collect_company_jobs(
        company_name=company_name,
        source_id=f"company-{company_name.lower().replace(' ', '-')}",
        all_jobs=all_jobs,
    )
    
    if needs_start:
        pipeline.end_run()
    
    return {
        "company": company_name,
        "total_fetched": result.total_jobs_fetched,
        "new_jobs": result.new_jobs,
        "updated_jobs": result.updated_jobs,
        "jobs_to_store": result.jobs_to_store,
    }
