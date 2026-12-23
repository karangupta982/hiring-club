"""Example usage of the CLI transport.

This demonstrates how to wire up the CLI transport with the application service
and use it to execute collection commands from the command line.
"""

from job_aggregator.transports.cli import CLITransport


def example_cli_commands():
    """Show example CLI commands.

    These would be run from the command line once the CLI is wired up
    through a console_scripts entry point in setup.py.
    """
    print("Example CLI Commands:")
    print()

    print("1. Start daily collection for all enabled sources:")
    print("   $ jobs start --mode daily")
    print()

    print("2. Start daily collection for specific sources:")
    print("   $ jobs start --mode daily --source source1 --source source2")
    print()

    print("3. Start monthly collection:")
    print("   $ jobs start --mode monthly")
    print()

    print("4. Start company ATS collection:")
    print("   $ jobs start --mode company-ats --companies-file companies.md")
    print()

    print("5. Start on-demand collection (requires explicit sources):")
    print("   $ jobs start --mode on-demand --source opportunity_source")
    print()

    print("6. Use 'collect' alias:")
    print("   $ jobs collect --mode daily")
    print()

    print("7. Resume an interrupted run:")
    print("   $ jobs resume run-123")
    print()

    print("8. Check status of a run:")
    print("   $ jobs status run-123")
    print()

    print("9. List all sources:")
    print("   $ jobs sources")
    print()

    print("10. List sources filtered by mode:")
    print("   $ jobs sources --mode daily")
    print()

    print("11. List sources filtered by policy status:")
    print("   $ jobs sources --status permitted")
    print()

    print("12. Use 'list-sources' alias:")
    print("   $ jobs list-sources --mode monthly")
    print()


def example_cli_wiring():
    """Show how to wire up the CLI transport.

    In a real application, this would be done in a composition root
    that constructs all dependencies and wires them together.
    """
    print("CLI Wiring Example:")
    print()
    print("from job_aggregator.application.collection_application import (")
    print("    CollectionApplicationService")
    print(")")
    print("from job_aggregator.transports.cli import CLITransport")
    print()
    print("# Wire up dependencies (in composition root)")
    print("application = CollectionApplicationService(")
    print("    source_registry=source_registry,")
    print("    policy_registry=policy_registry,")
    print("    policy_enforcement=policy_enforcement,")
    print("    run_planner=run_planner,")
    print("    orchestrator=orchestrator,")
    print("    state_store=state_store,")
    print("    clock=clock,")
    print(")")
    print()
    print("# Create CLI transport")
    print("cli = CLITransport(application)")
    print()
    print("# Run with command-line arguments")
    print("import sys")
    print("exit_code = cli.run(sys.argv[1:])")
    print("sys.exit(exit_code)")
    print()


def example_cli_output():
    """Show example CLI output."""
    print("Example CLI Output:")
    print()

    print("1. Start command output:")
    print("-" * 60)
    print("$ jobs start --mode daily --source example_daily_api")
    print("Collection run started successfully")
    print("  Run ID: run-20260101-120000-abc123")
    print("  Mode: daily")
    print("  Sources: 1")
    print("  Status: queued")
    print()

    print("2. Status command output:")
    print("-" * 60)
    print("$ jobs status run-20260101-120000-abc123")
    print("Run Status: run-20260101-120000-abc123")
    print("  Mode: daily")
    print("  Status: completed")
    print("  Started: 2026-01-01T12:00:00")
    print("  Completed: 2026-01-01T12:02:30")
    print("  Duration: 150.0s")
    print()
    print("Source Status Counts:")
    print("  Succeeded: 1")
    print("  Failed: 0")
    print("  Blocked: 0")
    print("  Skipped: 0")
    print()
    print("Findings: findings/2026-01-01/run-20260101-120000-abc123/findings.json")
    print()
    print("Source Details:")
    print("  example_daily_api:")
    print("    Status: succeeded")
    print("    Jobs: 50")
    print("    Duplicates: 5")
    print("    Duration: 30000ms")
    print("    Retries: 0")
    print()

    print("3. List sources output:")
    print("-" * 60)
    print("$ jobs sources")
    print("All Sources:")
    print()
    print("PERMITTED:")
    print("  example_daily_api (example_daily_api)")
    print("    Modes: daily")
    print("    Config: enabled")
    print()
    print("  example_monthly_opendata (example_monthly_opendata)")
    print("    Modes: monthly")
    print("    Config: enabled")
    print()
    print("DISABLED:")
    print("  disabled_source (some_adapter)")
    print("    Modes: daily")
    print("    Config: disabled")
    print("    Reason: Missing verification evidence")
    print()
    print("Total: 3 source(s)")
    print()


def main():
    """Run all examples."""
    example_cli_commands()
    print()
    print("=" * 60)
    print()
    example_cli_wiring()
    print()
    print("=" * 60)
    print()
    example_cli_output()


if __name__ == "__main__":
    main()
