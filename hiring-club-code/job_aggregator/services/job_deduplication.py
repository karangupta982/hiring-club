"""
Job Deduplication Service with SQLite Backend

This module provides cross-run deduplication, change tracking, and job lifecycle management.

Features:
- Database-based persistent deduplication
- Content change detection (detect job edits)
- Automatic job closure tracking
- Deduplication reports and statistics

Requirements: 1.9, 7.7, 9.5, 9.6
"""

import sqlite3
import hashlib
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Literal
from contextlib import contextmanager


@dataclass
class JobRecord:
    """Persistent job record in database"""
    job_key: str  # source_id:job_id
    source_id: str
    job_id: str
    company_name: str
    
    # Content
    title: str
    description: Optional[str]
    location: Optional[str]
    url: Optional[str]
    content_hash: str
    
    # Tracking
    first_seen: str  # ISO datetime
    last_seen: str  # ISO datetime
    times_seen: int
    
    # Status
    is_active: bool
    closed_date: Optional[str] = None
    
    # Metadata
    publication_date: Optional[str] = None
    employment_type: Optional[str] = None
    
    # Database ID (auto-generated)
    id: Optional[int] = None


@dataclass
class DeduplicationResult:
    """Result of job deduplication check"""
    action: Literal["insert", "update", "skip"]
    reason: str
    existing_record: Optional[JobRecord]
    changes_detected: list[str]


@dataclass
class DeduplicationStats:
    """Statistics for a deduplication run"""
    run_id: str
    total_jobs_processed: int
    new_jobs: int
    updated_jobs: int
    skipped_duplicates: int
    jobs_marked_closed: int
    companies_processed: int
    started_at: str
    completed_at: Optional[str] = None


class JobDeduplicationDatabase:
    """
    SQLite database for job deduplication
    
    Schema:
    - jobs: Main job records with deduplication tracking
    - collection_runs: Run history and statistics
    - job_appearances: Many-to-many job-run relationship
    """
    
    def __init__(self, db_path: str = "data/job_deduplication.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize_database()
    
    def _initialize_database(self):
        """Create database schema if it doesn't exist"""
        with self._get_connection() as conn:
            # Jobs table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS jobs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_key TEXT UNIQUE NOT NULL,
                    source_id TEXT NOT NULL,
                    job_id TEXT NOT NULL,
                    company_name TEXT NOT NULL,
                    
                    -- Content
                    title TEXT NOT NULL,
                    description TEXT,
                    location TEXT,
                    url TEXT,
                    content_hash TEXT NOT NULL,
                    
                    -- Tracking
                    first_seen TEXT NOT NULL,
                    last_seen TEXT NOT NULL,
                    times_seen INTEGER DEFAULT 1,
                    
                    -- Status
                    is_active BOOLEAN DEFAULT TRUE,
                    closed_date TEXT,
                    
                    -- Metadata
                    publication_date TEXT,
                    employment_type TEXT,
                    
                    UNIQUE(source_id, job_id)
                )
            """)
            
            # Indexes for performance
            conn.execute("CREATE INDEX IF NOT EXISTS idx_job_key ON jobs(job_key)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_company_active ON jobs(company_name, is_active)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_last_seen ON jobs(last_seen)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_source ON jobs(source_id)")
            
            # Collection runs table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS collection_runs (
                    run_id TEXT PRIMARY KEY,
                    started_at TEXT NOT NULL,
                    completed_at TEXT,
                    companies_processed INTEGER DEFAULT 0,
                    total_jobs_processed INTEGER DEFAULT 0,
                    new_jobs INTEGER DEFAULT 0,
                    updated_jobs INTEGER DEFAULT 0,
                    skipped_duplicates INTEGER DEFAULT 0,
                    jobs_marked_closed INTEGER DEFAULT 0
                )
            """)
            
            # Job appearances (many-to-many)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS job_appearances (
                    job_key TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    appeared_at TEXT NOT NULL,
                    PRIMARY KEY (job_key, run_id),
                    FOREIGN KEY (job_key) REFERENCES jobs(job_key),
                    FOREIGN KEY (run_id) REFERENCES collection_runs(run_id)
                )
            """)
            
            conn.commit()
    
    @contextmanager
    def _get_connection(self):
        """Context manager for database connections"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()
    
    def insert_job(self, record: JobRecord) -> int:
        """Insert new job record"""
        with self._get_connection() as conn:
            cursor = conn.execute("""
                INSERT INTO jobs (
                    job_key, source_id, job_id, company_name,
                    title, description, location, url, content_hash,
                    first_seen, last_seen, times_seen,
                    is_active, publication_date, employment_type
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                record.job_key, record.source_id, record.job_id, record.company_name,
                record.title, record.description, record.location, record.url,
                record.content_hash, record.first_seen, record.last_seen,
                record.times_seen, record.is_active, record.publication_date,
                record.employment_type
            ))
            conn.commit()
            return cursor.lastrowid
    
    def get_job(self, job_key: str) -> Optional[JobRecord]:
        """Fetch job by key"""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM jobs WHERE job_key = ?", (job_key,)
            ).fetchone()
            
            if row:
                return JobRecord(**dict(row))
            return None
    
    def update_last_seen(self, job_key: str, timestamp: str):
        """Update last_seen and increment times_seen"""
        with self._get_connection() as conn:
            conn.execute("""
                UPDATE jobs 
                SET last_seen = ?,
                    times_seen = times_seen + 1
                WHERE job_key = ?
            """, (timestamp, job_key))
            conn.commit()
    
    def update_job_content(self, job_key: str, record: JobRecord):
        """Update job content when changes detected"""
        with self._get_connection() as conn:
            conn.execute("""
                UPDATE jobs 
                SET title = ?,
                    description = ?,
                    location = ?,
                    url = ?,
                    content_hash = ?,
                    last_seen = ?,
                    times_seen = times_seen + 1,
                    publication_date = ?,
                    employment_type = ?
                WHERE job_key = ?
            """, (
                record.title, record.description, record.location, record.url,
                record.content_hash, record.last_seen, record.publication_date,
                record.employment_type, job_key
            ))
            conn.commit()
    
    def mark_jobs_as_closed(self, company_name: str, active_job_keys: set[str]) -> int:
        """
        Mark jobs as closed if they're no longer in current listings
        
        Returns: Number of jobs marked as closed
        """
        with self._get_connection() as conn:
            # Get currently active jobs for this company
            rows = conn.execute("""
                SELECT job_key FROM jobs 
                WHERE company_name = ? AND is_active = TRUE
            """, (company_name,)).fetchall()
            
            current_keys = {row['job_key'] for row in rows}
            closed_keys = current_keys - active_job_keys
            
            if closed_keys:
                placeholders = ','.join('?' * len(closed_keys))
                conn.execute(f"""
                    UPDATE jobs
                    SET is_active = FALSE,
                        closed_date = ?
                    WHERE job_key IN ({placeholders})
                """, (datetime.now().isoformat(), *closed_keys))
                conn.commit()
            
            return len(closed_keys)
    
    def record_job_appearance(self, job_key: str, run_id: str):
        """Record that a job appeared in a run"""
        with self._get_connection() as conn:
            conn.execute("""
                INSERT OR IGNORE INTO job_appearances (job_key, run_id, appeared_at)
                VALUES (?, ?, ?)
            """, (job_key, run_id, datetime.now().isoformat()))
            conn.commit()
    
    def create_run(self, run_id: str) -> str:
        """Create a new collection run record"""
        with self._get_connection() as conn:
            conn.execute("""
                INSERT INTO collection_runs (run_id, started_at)
                VALUES (?, ?)
            """, (run_id, datetime.now().isoformat()))
            conn.commit()
        return run_id
    
    def update_run_stats(self, stats: DeduplicationStats):
        """Update run statistics"""
        with self._get_connection() as conn:
            conn.execute("""
                UPDATE collection_runs
                SET completed_at = ?,
                    companies_processed = ?,
                    total_jobs_processed = ?,
                    new_jobs = ?,
                    updated_jobs = ?,
                    skipped_duplicates = ?,
                    jobs_marked_closed = ?
                WHERE run_id = ?
            """, (
                stats.completed_at, stats.companies_processed,
                stats.total_jobs_processed, stats.new_jobs,
                stats.updated_jobs, stats.skipped_duplicates,
                stats.jobs_marked_closed, stats.run_id
            ))
            conn.commit()
    
    def get_active_job_count(self, company_name: str = None) -> int:
        """Get count of active jobs"""
        with self._get_connection() as conn:
            if company_name:
                result = conn.execute("""
                    SELECT COUNT(*) as count FROM jobs 
                    WHERE is_active = TRUE AND company_name = ?
                """, (company_name,)).fetchone()
            else:
                result = conn.execute("""
                    SELECT COUNT(*) as count FROM jobs WHERE is_active = TRUE
                """).fetchone()
            return result['count']
    
    def get_jobs_by_age(self, days: int) -> list[JobRecord]:
        """Get jobs not seen in X days"""
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        with self._get_connection() as conn:
            rows = conn.execute("""
                SELECT * FROM jobs 
                WHERE last_seen < ? AND is_active = TRUE
                ORDER BY last_seen
            """, (cutoff,)).fetchall()
            return [JobRecord(**dict(row)) for row in rows]


class JobDeduplicationService:
    """
    Main deduplication service with change tracking
    
    Responsibilities:
    - Check if job is duplicate across runs
    - Detect content changes
    - Track job lifecycle (new, updated, closed)
    - Generate deduplication reports
    """
    
    def __init__(self, db_path: str = "data/job_deduplication.db"):
        self.db = JobDeduplicationDatabase(db_path)
        self.current_run_id: Optional[str] = None
        self.run_stats: Optional[DeduplicationStats] = None
    
    def start_run(self, run_id: str) -> str:
        """Start a new deduplication run"""
        self.current_run_id = run_id
        self.db.create_run(run_id)
        self.run_stats = DeduplicationStats(
            run_id=run_id,
            total_jobs_processed=0,
            new_jobs=0,
            updated_jobs=0,
            skipped_duplicates=0,
            jobs_marked_closed=0,
            companies_processed=0,
            started_at=datetime.now().isoformat()
        )
        return run_id
    
    def end_run(self):
        """Complete the current run and save statistics"""
        if self.run_stats:
            self.run_stats.completed_at = datetime.now().isoformat()
            self.db.update_run_stats(self.run_stats)
        self.current_run_id = None
    
    def process_job(self, job_data: dict, run_id: str = None) -> DeduplicationResult:
        """
        Process a job and determine action (insert/update/skip)
        
        Args:
            job_data: Dict with job information
            run_id: Optional run ID (uses current_run_id if not provided)
        
        Returns:
            DeduplicationResult with action and details
        """
        if run_id is None:
            run_id = self.current_run_id
        
        if not run_id:
            raise ValueError("No run_id provided and no current run active")
        
        # Create job key
        job_key = self._make_job_key(job_data)
        
        # Check if exists
        existing = self.db.get_job(job_key)
        
        if not existing:
            # Brand new job
            record = self._create_job_record(job_data)
            self.db.insert_job(record)
            self.db.record_job_appearance(job_key, run_id)
            
            if self.run_stats:
                self.run_stats.new_jobs += 1
                self.run_stats.total_jobs_processed += 1
            
            return DeduplicationResult(
                action="insert",
                reason="new_job",
                existing_record=None,
                changes_detected=[]
            )
        
        # Job exists - check for changes
        new_hash = self._compute_content_hash(job_data)
        changes = self._detect_changes(existing, job_data)
        
        if new_hash == existing.content_hash:
            # No changes - just update tracking
            self.db.update_last_seen(job_key, datetime.now().isoformat())
            self.db.record_job_appearance(job_key, run_id)
            
            if self.run_stats:
                self.run_stats.skipped_duplicates += 1
                self.run_stats.total_jobs_processed += 1
            
            return DeduplicationResult(
                action="skip",
                reason="duplicate_no_changes",
                existing_record=existing,
                changes_detected=[]
            )
        else:
            # Content changed - update job
            updated_record = self._create_job_record(job_data)
            updated_record.first_seen = existing.first_seen
            updated_record.times_seen = existing.times_seen + 1
            
            self.db.update_job_content(job_key, updated_record)
            self.db.record_job_appearance(job_key, run_id)
            
            if self.run_stats:
                self.run_stats.updated_jobs += 1
                self.run_stats.total_jobs_processed += 1
            
            return DeduplicationResult(
                action="update",
                reason="job_content_changed",
                existing_record=existing,
                changes_detected=changes
            )
    
    def mark_closed_jobs(self, company_name: str, current_job_keys: set[str]) -> int:
        """
        Mark jobs as closed if they're no longer in current listings
        
        Returns: Number of jobs marked as closed
        """
        count = self.db.mark_jobs_as_closed(company_name, current_job_keys)
        
        if self.run_stats:
            self.run_stats.jobs_marked_closed += count
        
        return count
    
    def increment_company_count(self):
        """Increment processed company count"""
        if self.run_stats:
            self.run_stats.companies_processed += 1
    
    def get_stats(self) -> Optional[DeduplicationStats]:
        """Get current run statistics"""
        return self.run_stats
    
    def generate_report(self) -> dict:
        """
        Generate comprehensive deduplication report
        
        Returns:
            Dict with statistics and insights
        """
        stats = self.run_stats or DeduplicationStats(
            run_id="unknown",
            total_jobs_processed=0,
            new_jobs=0,
            updated_jobs=0,
            skipped_duplicates=0,
            jobs_marked_closed=0,
            companies_processed=0,
            started_at=datetime.now().isoformat()
        )
        
        # Calculate efficiency metrics
        total = stats.total_jobs_processed
        if total > 0:
            dedup_rate = (stats.skipped_duplicates / total) * 100
            efficiency = ((stats.skipped_duplicates) / total) * 100
        else:
            dedup_rate = 0
            efficiency = 0
        
        # Get stale jobs
        stale_jobs_7d = len(self.db.get_jobs_by_age(7))
        stale_jobs_30d = len(self.db.get_jobs_by_age(30))
        
        return {
            "run_id": stats.run_id,
            "timestamp": stats.completed_at or datetime.now().isoformat(),
            
            "summary": {
                "total_jobs_processed": stats.total_jobs_processed,
                "new_jobs": stats.new_jobs,
                "updated_jobs": stats.updated_jobs,
                "skipped_duplicates": stats.skipped_duplicates,
                "jobs_marked_closed": stats.jobs_marked_closed,
                "companies_processed": stats.companies_processed,
            },
            
            "efficiency": {
                "deduplication_rate": f"{dedup_rate:.1f}%",
                "storage_saved": f"{efficiency:.1f}%",
                "jobs_stored": stats.new_jobs + stats.updated_jobs,
                "jobs_skipped": stats.skipped_duplicates,
            },
            
            "database": {
                "total_active_jobs": self.db.get_active_job_count(),
                "stale_jobs_7d": stale_jobs_7d,
                "stale_jobs_30d": stale_jobs_30d,
            },
            
            "recommendations": self._generate_recommendations(stats, stale_jobs_30d),
        }
    
    def _make_job_key(self, job_data: dict) -> str:
        """Create unique job key: source_id:job_id"""
        source_id = job_data.get("source_id", "unknown")
        job_id = job_data.get("job_id") or job_data.get("id", "unknown")
        return f"{source_id}:{job_id}"
    
    def _compute_content_hash(self, job_data: dict) -> str:
        """Hash job content to detect changes"""
        content_parts = [
            str(job_data.get("title", "")),
            str(job_data.get("description", "")),
            str(job_data.get("location", "")),
        ]
        content = "|".join(content_parts)
        return hashlib.sha256(content.encode()).hexdigest()
    
    def _create_job_record(self, job_data: dict) -> JobRecord:
        """Create JobRecord from job data"""
        job_key = self._make_job_key(job_data)
        now = datetime.now().isoformat()
        
        return JobRecord(
            job_key=job_key,
            source_id=job_data.get("source_id", "unknown"),
            job_id=job_data.get("job_id") or job_data.get("id", "unknown"),
            company_name=job_data.get("company_name", "unknown"),
            title=job_data.get("title", ""),
            description=job_data.get("description"),
            location=job_data.get("location"),
            url=job_data.get("url"),
            content_hash=self._compute_content_hash(job_data),
            first_seen=now,
            last_seen=now,
            times_seen=1,
            is_active=True,
            publication_date=job_data.get("publication_date"),
            employment_type=job_data.get("employment_type"),
        )
    
    def _detect_changes(self, existing: JobRecord, new_data: dict) -> list[str]:
        """Detect what changed between existing and new job"""
        changes = []
        
        if existing.title != new_data.get("title"):
            changes.append("title")
        if existing.description != new_data.get("description"):
            changes.append("description")
        if existing.location != new_data.get("location"):
            changes.append("location")
        if existing.url != new_data.get("url"):
            changes.append("url")
        if existing.employment_type != new_data.get("employment_type"):
            changes.append("employment_type")
        
        return changes
    
    def _generate_recommendations(self, stats: DeduplicationStats, stale_count: int) -> list[str]:
        """Generate recommendations based on statistics"""
        recommendations = []
        
        if stats.total_jobs_processed > 0:
            dedup_rate = (stats.skipped_duplicates / stats.total_jobs_processed) * 100
            
            if dedup_rate > 80:
                recommendations.append(
                    "High deduplication rate (>80%) - Consider running less frequently"
                )
            elif dedup_rate < 20:
                recommendations.append(
                    "Low deduplication rate (<20%) - Many new jobs, consider running more frequently"
                )
        
        if stale_count > 100:
            recommendations.append(
                f"{stale_count} jobs haven't been seen in 30 days - Consider cleanup"
            )
        
        if stats.updated_jobs > stats.new_jobs * 0.3:
            recommendations.append(
                "High job update rate - Jobs are being modified frequently"
            )
        
        return recommendations or ["System is operating efficiently"]


# Convenience function
def create_deduplication_service(db_path: str = "data/job_deduplication.db") -> JobDeduplicationService:
    """Create a new deduplication service instance"""
    return JobDeduplicationService(db_path)
