"""Example of using the composition root to create and run collections.

This demonstrates how to:
1. Create the application using factory functions
2. Start different types of collections
3. Check status
4. List available sources

Run this example:
    python example_composition_usage.py
"""

from pathlib import Path

from job_aggregator.composition import create_cli_application, setup_logging
from job_aggregator.domain import CollectionMode
from job_aggregator.ports import (
    GetStatusCommand,
    ListSourcesCommand,
    StartCollectionCommand,
)


def main():
    """Demonstrate composition root usage."""
    # Setup logging
    setup_logging(level="INFO")
    
    print("=" * 70)
    print("Job Aggregator - Composition Root Example")
    print("=" * 70)
    print()
    
    # Create the application using the composition root
    print("Creating application...")
    try:
        app = create_cli_application(
            config_dir=Path.cwd(),
            findings_dir=Path.cwd() / "findings",
        )
        print("✓ Application created successfully")
        print(f"  - Registered adapters: {len(app.adapters)}")
        print(f"  - Adapter IDs: {list(app.adapters.keys())}")
        print()
    except Exception as e:
        print(f"✗ Failed to create application: {e}")
        print()
        print("Make sure you have the following configuration files:")
        print("  - sources.yaml (or example_sources.yaml)")
        print("  - policies.yaml (or example_policies.yaml)")
        return
    
    # List available sources
    print("-" * 70)
    print("Listing available sources...")
    print("-" * 70)
    try:
        list_command = ListSourcesCommand(mode=None, status_filter=None)
        sources = app.application.list_sources(list_command)
        
        print(f"\nTotal sources: {sources.total_count}")
        
        if sources.sources:
            print("\nSource Details:")
            for source in sources.sources:
                modes_str = ", ".join(m.value for m in source.modes)
                print(f"\n  {source.source_id}:")
                print(f"    Adapter: {source.adapter}")
                print(f"    Modes: {modes_str}")
                print(f"    Enabled: {source.enabled}")
                print(f"    Policy: {source.policy_status}")
                if source.policy_reason:
                    print(f"    Reason: {source.policy_reason}")
        else:
            print("\nNo sources configured.")
        print()
    except Exception as e:
        print(f"✗ Failed to list sources: {e}")
        print()
    
    # Example: Start a daily collection
    print("-" * 70)
    print("Example: Starting a daily collection (dry-run, no actual execution)")
    print("-" * 70)
    try:
        # Note: This will accept the run but not execute it in this example
        # because we don't have a running event loop
        command = StartCollectionCommand(
            mode=CollectionMode.DAILY,
            source_ids=(),  # Auto-select all enabled daily sources
            requested_by="example-script",
        )
        
        print(f"\nCommand: {command.mode.value} collection")
        if command.source_ids:
            print(f"Sources: {', '.join(command.source_ids)}")
        else:
            print("Sources: auto-select (all enabled daily sources)")
        
        result = app.application.start(command)
        
        print(f"\n✓ Run accepted!")
        print(f"  Run ID: {result.run_id}")
        print(f"  Mode: {result.mode.value}")
        print(f"  Sources: {result.source_count}")
        print(f"  Status: {result.status.value}")
        print(f"\nNote: Execution requires an event loop (not available in this example)")
        print()
    except Exception as e:
        print(f"✗ Failed to start collection: {e}")
        print()
    
    # Example: List permitted sources for a specific mode
    print("-" * 70)
    print("Example: Listing permitted daily sources")
    print("-" * 70)
    try:
        list_command = ListSourcesCommand(
            mode=CollectionMode.DAILY,
            status_filter="permitted",
        )
        sources = app.application.list_sources(list_command)
        
        print(f"\nPermitted daily sources: {sources.total_count}")
        
        if sources.sources:
            for source in sources.sources:
                print(f"  - {source.source_id} (adapter: {source.adapter})")
        else:
            print("  No permitted daily sources found.")
        print()
    except Exception as e:
        print(f"✗ Failed to list sources: {e}")
        print()
    
    # Summary
    print("=" * 70)
    print("Summary")
    print("=" * 70)
    print()
    print("The composition root successfully:")
    print("  ✓ Loaded configuration files")
    print("  ✓ Created and wired all components")
    print("  ✓ Registered source adapters")
    print("  ✓ Provided a usable application service")
    print()
    print("To actually execute collections, use the CLI:")
    print("  python -m job_aggregator.main collect --mode daily")
    print()
    print("Or implement a REST transport:")
    print("  See COMPOSITION_ROOT.md for details")
    print()


if __name__ == "__main__":
    main()
