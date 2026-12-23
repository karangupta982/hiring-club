"""Main CLI entry point for the job aggregator.

This module provides the command-line interface for running collection jobs,
checking status, resuming interrupted runs, and listing available sources.

Commands:
    jobs collect --mode MODE [options]  # Start a collection run
    jobs status RUN_ID                  # Check run status
    jobs resume RUN_ID                  # Resume interrupted run
    jobs sources [--mode MODE]          # List available sources

Examples:
    # Daily collection (all enabled daily sources)
    python -m job_aggregator.main collect --mode daily

    # Monthly collection with specific sources
    python -m job_aggregator.main collect --mode monthly --source example_monthly

    # Company ATS collection
    python -m job_aggregator.main collect --mode company-ats --companies-file companies.md

    # On-demand collection (requires explicit sources)
    python -m job_aggregator.main collect --mode on-demand --source example_ondemand

    # Check run status
    python -m job_aggregator.main status run-abc123

    # Resume interrupted run
    python -m job_aggregator.main resume run-abc123

    # List sources
    python -m job_aggregator.main sources --mode daily --status permitted
"""

import argparse
import sys
from pathlib import Path
from typing import NoReturn

from job_aggregator.composition import create_cli_application, setup_logging
from job_aggregator.domain import (
    CheckpointIncompatibleError,
    CollectionMode,
    InvalidConfigurationError,
    PolicyViolation,
)
from job_aggregator.ports import (
    GetStatusCommand,
    ListSourcesCommand,
    ResumeCollectionCommand,
    StartCollectionCommand,
)


def main() -> None:
    """Main entry point for the CLI."""
    parser = create_parser()
    args = parser.parse_args()
    
    # Setup logging
    log_level = args.log_level if hasattr(args, "log_level") else "INFO"
    setup_logging(level=log_level)
    
    # Execute the command
    if not hasattr(args, "func"):
        parser.print_help()
        sys.exit(1)
    
    try:
        args.func(args)
    except (InvalidConfigurationError, PolicyViolation) as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except KeyError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except CheckpointIncompatibleError as e:
        print(f"Error: Cannot resume - {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Unexpected error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


def create_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the CLI.
    
    Returns:
        Configured ArgumentParser
    """
    parser = argparse.ArgumentParser(
        prog="jobs",
        description="Job Aggregation Platform CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    
    parser.add_argument(
        "--config-dir",
        type=Path,
        default=Path.cwd(),
        help="Configuration directory (default: current directory)",
    )
    
    parser.add_argument(
        "--findings-dir",
        type=Path,
        default=Path.cwd() / "findings",
        help="Findings output directory (default: ./findings)",
    )
    
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level (default: INFO)",
    )
    
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    # Collect command
    collect_parser = subparsers.add_parser(
        "collect",
        help="Start a collection run",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    collect_parser.add_argument(
        "--mode",
        required=True,
        choices=["daily", "monthly", "company-ats", "on-demand"],
        help="Collection mode",
    )
    collect_parser.add_argument(
        "--source",
        action="append",
        dest="sources",
        help="Source ID to collect (can be specified multiple times)",
    )
    collect_parser.add_argument(
        "--companies-file",
        type=Path,
        help="Path to companies.md file (for company-ats mode)",
    )
    collect_parser.add_argument(
        "--requested-by",
        help="Identifier of the requester (for audit)",
    )
    collect_parser.set_defaults(func=cmd_collect)
    
    # Status command
    status_parser = subparsers.add_parser(
        "status",
        help="Check run status",
    )
    status_parser.add_argument(
        "run_id",
        help="Run identifier",
    )
    status_parser.set_defaults(func=cmd_status)
    
    # Resume command
    resume_parser = subparsers.add_parser(
        "resume",
        help="Resume an interrupted run",
    )
    resume_parser.add_argument(
        "run_id",
        help="Run identifier to resume",
    )
    resume_parser.add_argument(
        "--requested-by",
        help="Identifier of the requester (for audit)",
    )
    resume_parser.set_defaults(func=cmd_resume)
    
    # Sources command
    sources_parser = subparsers.add_parser(
        "sources",
        help="List available sources",
    )
    sources_parser.add_argument(
        "--mode",
        choices=["daily", "monthly", "company-ats", "on-demand"],
        help="Filter by collection mode",
    )
    sources_parser.add_argument(
        "--status",
        choices=["permitted", "disabled", "excluded", "blocked"],
        help="Filter by policy status",
    )
    sources_parser.set_defaults(func=cmd_sources)
    
    return parser


def cmd_collect(args: argparse.Namespace) -> None:
    """Execute the collect command.
    
    Args:
        args: Parsed command-line arguments
    """
    # Parse mode
    mode_str = args.mode.replace("-", "_").upper()
    mode = CollectionMode[mode_str]
    
    # Validate on-demand mode
    if mode == CollectionMode.ON_DEMAND and not args.sources:
        print("Error: on-demand mode requires explicit --source selection", file=sys.stderr)
        sys.exit(1)
    
    # Create application
    app = create_cli_application(
        config_dir=args.config_dir,
        findings_dir=args.findings_dir,
    )
    
    # Create command
    source_ids = tuple(args.sources) if args.sources else ()
    command = StartCollectionCommand(
        mode=mode,
        source_ids=source_ids,
        requested_by=args.requested_by,
    )
    
    # Execute
    print(f"Starting {mode.value} collection...")
    if source_ids:
        print(f"  Sources: {', '.join(source_ids)}")
    else:
        print(f"  Sources: auto-select (all enabled {mode.value} sources)")
    
    result = app.application.start(command)
    
    print(f"\nRun accepted: {result.run_id}")
    print(f"  Mode: {result.mode.value}")
    print(f"  Sources: {result.source_count}")
    print(f"  Status: {result.status.value}")
    print(f"\nCheck status: jobs status {result.run_id}")


def cmd_status(args: argparse.Namespace) -> None:
    """Execute the status command.
    
    Args:
        args: Parsed command-line arguments
    """
    # Create application
    app = create_cli_application(
        config_dir=args.config_dir,
        findings_dir=args.findings_dir,
    )
    
    # Create command
    command = GetStatusCommand(run_id=args.run_id)
    
    # Execute
    status = app.application.get_status(command)
    
    # Display status
    print(f"Run: {status.run_id}")
    print(f"  Mode: {status.mode.value}")
    print(f"  Status: {status.status.value}")
    print(f"  Started: {status.started_at.isoformat()}")
    if status.completed_at:
        print(f"  Completed: {status.completed_at.isoformat()}")
        duration = (status.completed_at - status.started_at).total_seconds()
        print(f"  Duration: {duration:.1f}s")
    
    print(f"\nSource Status:")
    print(f"  Succeeded: {status.source_status_counts.succeeded}")
    print(f"  Failed: {status.source_status_counts.failed}")
    print(f"  Blocked: {status.source_status_counts.blocked}")
    print(f"  Skipped: {status.source_status_counts.skipped}")
    
    if status.source_statuses:
        print(f"\nSource Details:")
        for source in status.source_statuses:
            print(f"  {source.source_id}:")
            print(f"    Status: {source.status.value}")
            if source.reason:
                print(f"    Reason: {source.reason}")
            print(f"    Jobs: {source.jobs_collected}")
            print(f"    Duplicates: {source.duplicates_found}")
            print(f"    Duration: {source.duration_ms}ms")
            if source.errors:
                print(f"    Errors: {len(source.errors)}")
                for error in source.errors[:3]:  # Show first 3 errors
                    print(f"      - {error}")
    
    if status.findings_path:
        print(f"\nFindings: {status.findings_path}")


def cmd_resume(args: argparse.Namespace) -> None:
    """Execute the resume command.
    
    Args:
        args: Parsed command-line arguments
    """
    # Create application
    app = create_cli_application(
        config_dir=args.config_dir,
        findings_dir=args.findings_dir,
    )
    
    # Create command
    command = ResumeCollectionCommand(
        run_id=args.run_id,
        requested_by=args.requested_by,
    )
    
    # Execute
    print(f"Resuming run {args.run_id}...")
    result = app.application.resume(command)
    
    print(f"\nResume accepted: {result.run_id}")
    print(f"  Mode: {result.mode.value}")
    print(f"  Sources: {result.source_count}")
    print(f"  Status: {result.status.value}")
    print(f"\nCheck status: jobs status {result.run_id}")


def cmd_sources(args: argparse.Namespace) -> None:
    """Execute the sources command.
    
    Args:
        args: Parsed command-line arguments
    """
    # Create application
    app = create_cli_application(
        config_dir=args.config_dir,
        findings_dir=args.findings_dir,
    )
    
    # Parse mode filter
    mode = None
    if args.mode:
        mode_str = args.mode.replace("-", "_").upper()
        mode = CollectionMode[mode_str]
    
    # Create command
    command = ListSourcesCommand(
        mode=mode,
        status_filter=args.status,
    )
    
    # Execute
    result = app.application.list_sources(command)
    
    # Display results
    print(f"Sources: {result.total_count}")
    if result.filtered_by_mode:
        print(f"  Filtered by mode: {result.filtered_by_mode.value}")
    if result.filtered_by_status:
        print(f"  Filtered by status: {result.filtered_by_status}")
    
    if result.sources:
        print(f"\nAvailable Sources:")
        for source in result.sources:
            modes_str = ", ".join(m.value for m in source.modes)
            enabled_str = "enabled" if source.enabled else "disabled"
            print(f"  {source.source_id}")
            print(f"    Adapter: {source.adapter}")
            print(f"    Modes: {modes_str}")
            print(f"    Config: {enabled_str}")
            print(f"    Policy: {source.policy_status}")
            if source.policy_reason:
                print(f"    Reason: {source.policy_reason}")
    else:
        print("\nNo sources found matching criteria.")


if __name__ == "__main__":
    main()
