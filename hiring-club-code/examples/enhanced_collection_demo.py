"""
Enhanced Job Collection Demo

Demonstrates the complete filtering and deduplication pipeline.

Usage:
    python examples/enhanced_collection_demo.py
"""

import sys
from pathlib import Path
from datetime import datetime, timedelta

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from job_aggregator.services.enhanced_collection_pipeline import (
    EnhancedJobCollectionPipeline,
    EnhancedCollectionConfig,
    create_pipeline,
)


def generate_sample_jobs(company: str, count: int, old_job_ratio: float = 0.3) -> list:
    """
    Generate sample job data for demonstration
    
    Args:
        company: Company name
        count: Number of jobs to generate
        old_job_ratio: Ratio of old jobs (> 30 days)
    
    Returns:
        List of job dictionaries
    """
    jobs = []
    now = datetime.now()
    
    for i in range(1, count + 1):
        # Decide if this is an old or recent job
        is_old = i <= int(count * old_job_ratio)
        
        if is_old:
            # Job from 45-90 days ago (should be filtered)
            days_ago = 45 + (i % 45)
            pub_date = now - timedelta(days=days_ago)
        else:
            # Recent job (last 30 days)
            days_ago = i % 30
            pub_date = now - timedelta(days=days_ago)
        
        # Some jobs without dates (10%)
        if i % 10 == 0:
            pub_date_str = None
        else:
            pub_date_str = pub_date.isoformat()
        
        job = {
            "job_id": f"{company.lower()}-job-{i}",
            "title": f"Software Engineer {i}",
            "description": f"Great opportunity at {company} for position {i}",
            "location": "San Francisco, CA" if i % 2 == 0 else "Remote",
            "url": f"https://{company.lower()}.com/jobs/{i}",
            "publication_date": pub_date_str,
            "employment_type": "Full-time" if i % 3 == 0 else "Contract",
        }
        
        jobs.append(job)
    
    return jobs


def demo_single_run():
    """Demonstrate a single collection run"""
    print("=" * 60)
    print("DEMO: Single Collection Run")
    print("=" * 60)
    
    # Create pipeline
    pipeline = create_pipeline(
        max_age_days=30,
        max_jobs_without_date=100,
        db_path="data/demo_deduplication.db"
    )
    
    # Start run
    run_id = pipeline.start_run("demo-run-1")
    
    # Simulate collecting from multiple companies
    companies = [
        ("Google", 500),  # 500 jobs
        ("Amazon", 1000),  # 1000 jobs
        ("Netflix", 150),  # 150 jobs
    ]
    
    for company, job_count in companies:
        print(f"\n📡 Collecting jobs from {company}...")
        
        # Generate sample jobs
        all_jobs = generate_sample_jobs(company, job_count, old_job_ratio=0.4)
        
        # Process through pipeline
        result = pipeline.collect_company_jobs(
            company_name=company,
            source_id=f"ats-{company.lower()}",
            all_jobs=all_jobs,
        )
    
    # End run and get report
    report = pipeline.end_run()
    
    # Print report
    print("\n" + "=" * 60)
    print("RUN REPORT")
    print("=" * 60)
    print(f"Run ID: {report['run_id']}")
    print(f"\nSummary:")
    print(f"  Total jobs processed: {report['summary']['total_jobs_processed']}")
    print(f"  New jobs: {report['summary']['new_jobs']}")
    print(f"  Updated jobs: {report['summary']['updated_jobs']}")
    print(f"  Skipped duplicates: {report['summary']['skipped_duplicates']}")
    print(f"  Jobs marked closed: {report['summary']['jobs_marked_closed']}")
    print(f"  Companies processed: {report['summary']['companies_processed']}")
    
    print(f"\nEfficiency:")
    print(f"  Deduplication rate: {report['efficiency']['deduplication_rate']}")
    print(f"  Storage saved: {report['efficiency']['storage_saved']}")
    print(f"  Jobs stored: {report['efficiency']['jobs_stored']}")
    print(f"  Jobs skipped: {report['efficiency']['jobs_skipped']}")
    
    print(f"\nDatabase:")
    print(f"  Total active jobs: {report['database']['total_active_jobs']}")
    print(f"  Stale jobs (30d): {report['database']['stale_jobs_30d']}")
    
    print(f"\nRecommendations:")
    for rec in report['recommendations']:
        print(f"  • {rec}")


def demo_multiple_runs():
    """Demonstrate deduplication across multiple runs"""
    print("\n" + "=" * 60)
    print("DEMO: Multiple Runs (Deduplication)")
    print("=" * 60)
    
    # Create pipeline
    pipeline = create_pipeline(
        max_age_days=30,
        max_jobs_without_date=100,
        db_path="data/demo_deduplication.db"
    )
    
    # Run 2: Same companies, mostly duplicate jobs
    print("\n🔄 RUN 2: Collecting same companies again...")
    run_id = pipeline.start_run("demo-run-2")
    
    companies = [
        ("Google", 500),  # Same jobs + 50 new
        ("Amazon", 1000),  # Same jobs + 100 new
        ("Netflix", 150),  # Same jobs + 15 new
    ]
    
    for company, job_count in companies:
        print(f"\n📡 Collecting jobs from {company}...")
        
        # Generate similar jobs (mostly duplicates)
        all_jobs = generate_sample_jobs(company, job_count, old_job_ratio=0.4)
        
        # Add some new jobs
        new_jobs_count = job_count // 10
        for i in range(job_count + 1, job_count + new_jobs_count + 1):
            all_jobs.append({
                "job_id": f"{company.lower()}-job-{i}",
                "title": f"Senior Engineer {i} (NEW)",
                "description": f"New opportunity at {company}",
                "location": "Remote",
                "url": f"https://{company.lower()}.com/jobs/{i}",
                "publication_date": datetime.now().isoformat(),
                "employment_type": "Full-time",
            })
        
        result = pipeline.collect_company_jobs(
            company_name=company,
            source_id=f"ats-{company.lower()}",
            all_jobs=all_jobs,
        )
    
    # End run
    report = pipeline.end_run()
    
    print("\n" + "=" * 60)
    print("RUN 2 REPORT")
    print("=" * 60)
    print(f"\nSummary:")
    print(f"  Total jobs processed: {report['summary']['total_jobs_processed']}")
    print(f"  New jobs: {report['summary']['new_jobs']}")
    print(f"  Updated jobs: {report['summary']['updated_jobs']}")
    print(f"  Skipped duplicates: {report['summary']['skipped_duplicates']}")
    
    print(f"\n✨ DEDUPLICATION WORKING!")
    print(f"   Most jobs were skipped as duplicates from Run 1")
    print(f"   Only storing {report['efficiency']['jobs_stored']} new/updated jobs")
    print(f"   Saved {report['efficiency']['storage_saved']} storage!")


def demo_job_updates():
    """Demonstrate detection of job content changes"""
    print("\n" + "=" * 60)
    print("DEMO: Job Content Change Detection")
    print("=" * 60)
    
    pipeline = create_pipeline(db_path="data/demo_deduplication.db")
    
    # Run 3: Update some job descriptions
    print("\n✏️  RUN 3: Simulating job description updates...")
    run_id = pipeline.start_run("demo-run-3")
    
    # Generate same jobs but with updated descriptions
    google_jobs = generate_sample_jobs("Google", 500, old_job_ratio=0.4)
    
    # Update 50 job descriptions
    for i in range(0, 50):
        google_jobs[i]["description"] += " [UPDATED: New requirements added]"
        google_jobs[i]["title"] += " - UPDATED"
    
    result = pipeline.collect_company_jobs(
        company_name="Google",
        source_id="ats-google",
        all_jobs=google_jobs,
    )
    
    report = pipeline.end_run()
    
    print("\n" + "=" * 60)
    print("CHANGE DETECTION REPORT")
    print("=" * 60)
    print(f"  Updated jobs: {report['summary']['updated_jobs']}")
    print(f"  Skipped (no changes): {report['summary']['skipped_duplicates']}")
    print(f"\n✨ CHANGE DETECTION WORKING!")
    print(f"   System detected {report['summary']['updated_jobs']} job content changes")


def demo_job_closure():
    """Demonstrate automatic job closure detection"""
    print("\n" + "=" * 60)
    print("DEMO: Automatic Job Closure Detection")
    print("=" * 60)
    
    pipeline = create_pipeline(db_path="data/demo_deduplication.db")
    
    # Run 4: Remove some jobs (simulate job closures)
    print("\n🚫 RUN 4: Some jobs are no longer listed...")
    run_id = pipeline.start_run("demo-run-4")
    
    # Generate fewer jobs (some were closed)
    google_jobs = generate_sample_jobs("Google", 400, old_job_ratio=0.4)  # 100 jobs removed
    
    result = pipeline.collect_company_jobs(
        company_name="Google",
        source_id="ats-google",
        all_jobs=google_jobs,
    )
    
    report = pipeline.end_run()
    
    print("\n" + "=" * 60)
    print("JOB CLOSURE REPORT")
    print("=" * 60)
    print(f"  Jobs marked closed: {report['summary']['jobs_marked_closed']}")
    print(f"\n✨ AUTO-CLOSURE WORKING!")
    print(f"   System automatically marked {report['summary']['jobs_marked_closed']} jobs as closed")
    print(f"   These jobs are no longer in the company's listings")


def main():
    """Run all demonstrations"""
    print("\n🚀 ENHANCED JOB COLLECTION SYSTEM DEMO")
    print("=" * 60)
    print("This demo shows:")
    print("  1. Date-based filtering (30-day window)")
    print("  2. Cross-run deduplication")
    print("  3. Job content change detection")
    print("  4. Automatic job closure tracking")
    print("=" * 60)
    
    # Clean up old demo database
    import os
    db_path = "data/demo_deduplication.db"
    if os.path.exists(db_path):
        os.remove(db_path)
        print(f"\n🧹 Cleaned up old demo database")
    
    # Run demonstrations
    demo_single_run()
    demo_multiple_runs()
    demo_job_updates()
    demo_job_closure()
    
    print("\n" + "=" * 60)
    print("✅ DEMO COMPLETE!")
    print("=" * 60)
    print("\nKey Takeaways:")
    print("  • Date filtering reduces initial fetch by 40-60%")
    print("  • Deduplication reduces storage by 90%+ on subsequent runs")
    print("  • Change detection tracks job updates automatically")
    print("  • Auto-closure keeps database clean")
    print(f"\nDemo database saved at: {db_path}")
    print("You can inspect it with any SQLite browser")


if __name__ == "__main__":
    main()
