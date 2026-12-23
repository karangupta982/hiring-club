"""Example demonstrating calendar scheduler usage with idempotency.

This example shows how the SimpleScheduler:
1. Registers daily and monthly collection schedules
2. Generates period-unique schedule keys for idempotency
3. Prevents duplicate runs for the same schedule/period
4. Integrates with the StateStore for submission deduplication

Requirements validated: 5.6, 5.7
"""

from datetime import datetime, timedelta, timezone

from job_aggregator.adapters.memory_state_store import InMemoryStateStore
from job_aggregator.adapters.simple_scheduler import SimpleScheduler
from job_aggregator.adapters.system_clock import SystemClock
from job_aggregator.domain import CollectionMode, CollectionRun, RunStatus
from job_aggregator.ports import ScheduleConfig


def main():
    """Demonstrate scheduler usage and idempotency."""
    
    # Create infrastructure components
    clock = SystemClock()
    scheduler = SimpleScheduler(clock)
    state_store = InMemoryStateStore()
    
    print("=" * 70)
    print("Calendar Scheduler Examples")
    print("=" * 70)
    
    # Example 1: Register daily schedule
    print("\n1. Register Daily Collection Schedule")
    print("-" * 70)
    
    daily_config = ScheduleConfig(
        schedule_key="daily-collection",
        mode=CollectionMode.DAILY,
        calendar_expression="daily",
        timezone="UTC",
        source_ids=None,  # All enabled daily sources
        overlap_policy="skip",
    )
    
    scheduler.register_schedule(daily_config)
    print(f"Registered: {daily_config.schedule_key}")
    print(f"Mode: {daily_config.mode.value}")
    print(f"Calendar: {daily_config.calendar_expression}")
    print(f"Timezone: {daily_config.timezone}")
    
    # Example 2: Register monthly schedule
    print("\n2. Register Monthly Collection Schedule")
    print("-" * 70)
    
    monthly_config = ScheduleConfig(
        schedule_key="monthly-datasets",
        mode=CollectionMode.MONTHLY,
        calendar_expression="monthly",
        timezone="UTC",
        source_ids=("open_data_source_1", "open_data_source_2"),
        overlap_policy="skip",
    )
    
    scheduler.register_schedule(monthly_config)
    print(f"Registered: {monthly_config.schedule_key}")
    print(f"Mode: {monthly_config.mode.value}")
    print(f"Sources: {monthly_config.source_ids}")
    
    # Example 3: Check which schedules are ready
    print("\n3. Check Ready Schedules")
    print("-" * 70)
    
    ready_schedules = scheduler.get_next_schedules()
    print(f"Schedules ready to execute: {len(ready_schedules)}")
    
    for config, period in ready_schedules:
        print(f"  - {config.schedule_key} for period {period}")
    
    # Example 4: Generate schedule key for idempotency
    print("\n4. Generate Schedule Keys for Idempotency")
    print("-" * 70)
    
    # For daily schedule
    should_exec, period = scheduler.should_execute("daily-collection")
    if should_exec:
        schedule_key_for_run = scheduler.generate_schedule_key_for_run(
            "daily-collection",
            period
        )
        print(f"Daily schedule key: {schedule_key_for_run}")
        print(f"Period: {period}")
    
    # For monthly schedule
    should_exec, period = scheduler.should_execute("monthly-datasets")
    if should_exec:
        schedule_key_for_run = scheduler.generate_schedule_key_for_run(
            "monthly-datasets",
            period
        )
        print(f"Monthly schedule key: {schedule_key_for_run}")
        print(f"Period: {period}")
    
    # Example 5: Create collection run with schedule key
    print("\n5. Create Collection Run with Schedule Key")
    print("-" * 70)
    
    should_exec, period = scheduler.should_execute("daily-collection")
    if should_exec:
        schedule_key_for_run = scheduler.generate_schedule_key_for_run(
            "daily-collection",
            period
        )
        
        # Create run with schedule key
        run = CollectionRun(
            run_id="run-0001",
            mode=CollectionMode.DAILY,
            status=RunStatus.QUEUED,
            created_at=clock.now(),
            source_ids=("api_source_1", "feed_source_1"),
            schedule_key=schedule_key_for_run,  # For idempotency
            metadata={"scheduled_period": period},
        )
        
        # Store the run (StateStore enforces uniqueness)
        state_store.create_run(run)
        print(f"Created run: {run.run_id}")
        print(f"Schedule key: {run.schedule_key}")
        print(f"Metadata: {run.metadata}")
        
        # Record execution success
        scheduler.record_execution("daily-collection", period, success=True)
        print("Recorded successful execution")
    
    # Example 6: Demonstrate idempotency - duplicate prevention
    print("\n6. Demonstrate Idempotency (Duplicate Prevention)")
    print("-" * 70)
    
    # Try to execute the same schedule again in the same period
    should_exec, period = scheduler.should_execute("daily-collection")
    print(f"Should execute again? {should_exec}")
    print(f"Period: {period}")
    
    if not should_exec:
        print("✓ Idempotency enforced: Schedule already executed for this period")
    
    # Try to create duplicate run with same schedule key
    try:
        duplicate_run = CollectionRun(
            run_id="run-0002",
            mode=CollectionMode.DAILY,
            status=RunStatus.QUEUED,
            created_at=clock.now(),
            source_ids=("api_source_1",),
            schedule_key=schedule_key_for_run,  # Same key
            metadata={"scheduled_period": period},
        )
        state_store.create_run(duplicate_run)
        print("✗ Duplicate run created (should not happen)")
    except ValueError as e:
        print(f"✓ StateStore prevented duplicate: {e}")
    
    # Example 7: Next period execution
    print("\n7. Execution in Next Period")
    print("-" * 70)
    
    # Simulate time advancing to next day
    print("Simulating time advance to next day...")
    
    # For demonstration, we'll check if a new period would allow execution
    # In production, the clock would actually advance
    next_period = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")
    print(f"Next period: {next_period}")
    print("In the next period, the schedule would be eligible to execute again")
    
    # Example 8: Company ATS schedule
    print("\n8. Company ATS Schedule")
    print("-" * 70)
    
    company_ats_config = ScheduleConfig(
        schedule_key="company-ats-daily",
        mode=CollectionMode.COMPANY_ATS,
        calendar_expression="daily",
        timezone="UTC",
        source_ids=None,  # Will read companies from companies.md
        overlap_policy="skip",
    )
    
    scheduler.register_schedule(company_ats_config)
    print(f"Registered: {company_ats_config.schedule_key}")
    print(f"Mode: {company_ats_config.mode.value}")
    
    should_exec, period = scheduler.should_execute("company-ats-daily")
    if should_exec:
        schedule_key = scheduler.generate_schedule_key_for_run(
            "company-ats-daily",
            period
        )
        print(f"Schedule key: {schedule_key}")
    
    # Example 9: List all registered schedules
    print("\n9. List All Registered Schedules")
    print("-" * 70)
    
    all_schedules = scheduler.list_schedules()
    print(f"Total schedules: {len(all_schedules)}")
    
    for config in all_schedules:
        print(f"\n  Schedule: {config.schedule_key}")
        print(f"    Mode: {config.mode.value}")
        print(f"    Calendar: {config.calendar_expression}")
        print(f"    Sources: {config.source_ids or 'All enabled'}")
        print(f"    Overlap Policy: {config.overlap_policy}")
    
    # Example 10: Execute all ready schedules
    print("\n10. Execute All Ready Schedules")
    print("-" * 70)
    
    execution_count = 0
    
    def execution_callback(config: ScheduleConfig, period: str) -> bool:
        """Simulate collection execution."""
        nonlocal execution_count
        execution_count += 1
        
        print(f"  Executing: {config.schedule_key} for {period}")
        
        # In production, this would:
        # 1. Generate schedule key
        # 2. Create StartCollectionCommand
        # 3. Submit to CollectionApplication
        # 4. Return True if accepted
        
        return True  # Simulate success
    
    # Clear previous executions for demonstration
    scheduler.clear()
    scheduler.register_schedule(daily_config)
    scheduler.register_schedule(monthly_config)
    
    print("Executing all ready schedules...")
    scheduler.execute_schedules(execution_callback)
    print(f"Executed {execution_count} schedules")
    
    print("\n" + "=" * 70)
    print("Scheduler Examples Completed")
    print("=" * 70)
    
    print("\nKey Features Demonstrated:")
    print("  ✓ Daily and monthly calendar scheduling")
    print("  ✓ Schedule key generation for idempotency")
    print("  ✓ Duplicate run prevention via StateStore")
    print("  ✓ Period-based execution control")
    print("  ✓ Company ATS mode scheduling")
    print("  ✓ Batch execution of ready schedules")


if __name__ == "__main__":
    main()
