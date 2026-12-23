"""CLI transport for the job aggregator.

This module provides command-line interface that accepts commands,
creates application commands, calls CollectionApplication, and displays results.

Commands supported:
- start: Start a new collection run
- resume: Resume an interrupted run
- status: Check status of a run
- list-sources: List available sources

The CLI translates command-line arguments into application commands and
formats application responses for terminal output.
"""

import argparse
import sys
from typing import NoReturn

from job_aggregator.domain import CollectionMode, InvalidConfigurationError, PolicyViolation
from job_aggregator.ports import (
    CollectionApplication,
    GetStatusCommand,
    ListSourcesCommand,
    ResumeCollectionCommand,
    StartCollectionCommand,
)


class CLITransport:
    """CLI interface for collection operations.

    This class:
    1. Uses argparse for command parsing
    2. Creates application commands from CLI args
    3. Calls CollectionApplication methods
    4. Formats responses for terminal output
    5. Handles errors gracefully

    All logic is in CollectionApplication - this is just command parsing
    and output formatting.
    """

    def __init__(self, application: CollectionApplication):
        """Initialize CLI transport.

        Args:
            application: The collection application service
        """
        self._application = application

    def run(self, argv: list[str] | None = None) -> int:
        """Run the CLI with given arguments.

        Args:
            argv: Command-line arguments (defaults to sys.argv[1:])

        Returns:
            Exit code (0 for success, non-zero for error)
        """
        parser = self._create_parser()
        args = parser.parse_args(argv)

        if not hasattr(args, "func"):
            parser.print_help()
            return 1

        try:
            args.func(args)
            return 0
        except KeyError as e:
            print(f"Error: Run not found: {e}", file=sys.stderr)
            return 1
        except InvalidConfigurationError as e:
            print(f"Configuration error: {e}", file=sys.stderr)
            return 1
        except PolicyViolation as e:
            print(f"Policy violation: {e}", file=sys.stderr)
            return 1
        except Exception as e:
            print(f"Unexpected error: {e}", file=sys.stderr)
            return 2

    def _create_parser(self) -> argparse.ArgumentParser:
        """Create the argument parser with all commands.

        Returns:
            Configured ArgumentParser
        """
        parser = argparse.ArgumentParser(
            prog="jobs",
            description="Job collection platform CLI",
        )

        subparsers = parser.add_subparsers(
            title="commands",
            description="Available commands",
            dest="command",
        )

        # Start command
        start_parser = subparsers.add_parser(
            "start",
            help="Start a new collection run",
            aliases=["collect"],
        )
        start_parser.add_argument(
            "--mode",
            type=str,
            required=True,
            choices=["daily", "monthly", "company-ats", "on-demand"],
            help="Collection mode",
        )
        start_parser.add_argument(
            "--source",
            type=str,
            action="append",
            dest="sources",
            help="Source identifier (can be specified multiple times)",
        )
        start_parser.add_argument(
            "--companies-file",
            type=str,
            help="Path to companies.md file (for company-ats mode)",
        )
        start_parser.set_defaults(func=self._cmd_start)

        # Resume command
        resume_parser = subparsers.add_parser(
            "resume",
            help="Resume an interrupted collection run",
        )
        resume_parser.add_argument(
            "run_id",
            type=str,
            help="Run identifier to resume",
        )
        resume_parser.set_defaults(func=self._cmd_resume)

        # Status command
        status_parser = subparsers.add_parser(
            "status",
            help="Get status of a collection run",
        )
        status_parser.add_argument(
            "run_id",
            type=str,
            help="Run identifier",
        )
        status_parser.set_defaults(func=self._cmd_status)

        # List sources command
        sources_parser = subparsers.add_parser(
            "sources",
            help="List available sources",
            aliases=["list-sources"],
        )
        sources_parser.add_argument(
            "--mode",
            type=str,
            choices=["daily", "monthly", "company-ats", "on-demand"],
            help="Filter by collection mode",
        )
        sources_parser.add_argument(
            "--status",
            type=str,
            choices=["permitted", "disabled", "excluded"],
            help="Filter by policy status",
        )
        sources_parser.set_defaults(func=self._cmd_list_sources)

        return parser

    def _cmd_start(self, args: argparse.Namespace) -> None:
        """Handle start command.

        Args:
            args: Parsed command-line arguments
        """
        # Parse mode
        mode = self._parse_mode(args.mode)

        # Parse sources
        source_ids = tuple(args.sources) if args.sources else ()

        # Validate on-demand requires explicit sources
        if mode == CollectionMode.ON_DEMAND and not source_ids:
            raise InvalidConfigurationError(
                "On-demand mode requires explicit --source arguments"
            )

        # Create command
        command = StartCollectionCommand(
            mode=mode,
            source_ids=source_ids,
            companies_file_path=args.companies_file,
        )

        # Call application
        result = self._application.start(command)

        # Display result
        self._display_run_accepted(result)

    def _cmd_resume(self, args: argparse.Namespace) -> None:
        """Handle resume command.

        Args:
            args: Parsed command-line arguments
        """
        command = ResumeCollectionCommand(run_id=args.run_id)
        result = self._application.resume(command)
        self._display_run_accepted(result)

    def _cmd_status(self, args: argparse.Namespace) -> None:
        """Handle status command.

        Args:
            args: Parsed command-line arguments
        """
        command = GetStatusCommand(run_id=args.run_id)
        status = self._application.get_status(command)
        self._display_run_status(status)

    def _cmd_list_sources(self, args: argparse.Namespace) -> None:
        """Handle list-sources command.

        Args:
            args: Parsed command-line arguments
        """
        mode = self._parse_mode(args.mode) if args.mode else None
        command = ListSourcesCommand(
            mode=mode,
            status_filter=args.status,
        )
        sources = self._application.list_sources(command)
        self._display_source_list(sources)

    def _parse_mode(self, mode_str: str) -> CollectionMode:
        """Parse mode string to CollectionMode enum.

        Args:
            mode_str: Mode string from CLI

        Returns:
            CollectionMode enum value

        Raises:
            InvalidConfigurationError: If mode is invalid
        """
        mode_map = {
            "daily": CollectionMode.DAILY,
            "monthly": CollectionMode.MONTHLY,
            "company-ats": CollectionMode.COMPANY_ATS,
            "on-demand": CollectionMode.ON_DEMAND,
        }
        mode = mode_map.get(mode_str)
        if not mode:
            raise InvalidConfigurationError(f"Invalid mode: {mode_str}")
        return mode

    def _display_run_accepted(self, result) -> None:
        """Display run accepted response.

        Args:
            result: RunAccepted from application
        """
        print(f"Collection run started successfully")
        print(f"  Run ID: {result.run_id}")
        print(f"  Mode: {result.mode.value}")
        print(f"  Sources: {result.source_count}")
        print(f"  Status: {result.status.value}")
        if result.status_url:
            print(f"  Status URL: {result.status_url}")

    def _display_run_status(self, status) -> None:
        """Display run status view.

        Args:
            status: RunStatusView from application
        """
        print(f"Run Status: {status.run_id}")
        print(f"  Mode: {status.mode.value}")
        print(f"  Status: {status.status.value}")
        print(f"  Started: {status.started_at.isoformat()}")
        if status.completed_at:
            print(f"  Completed: {status.completed_at.isoformat()}")
            duration = (status.completed_at - status.started_at).total_seconds()
            print(f"  Duration: {duration:.1f}s")

        # Display source counts
        counts = status.source_status_counts
        print(f"\nSource Status Counts:")
        print(f"  Succeeded: {counts.succeeded}")
        print(f"  Failed: {counts.failed}")
        print(f"  Blocked: {counts.blocked}")
        print(f"  Skipped: {counts.skipped}")

        # Display findings path if available
        if status.findings_path:
            print(f"\nFindings: {status.findings_path}")

        # Display individual source statuses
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
                print(f"    Retries: {source.retries}")
                if source.errors:
                    print(f"    Errors: {len(source.errors)}")
                    for error in source.errors[:3]:  # Show first 3 errors
                        print(f"      - {error}")
                    if len(source.errors) > 3:
                        print(f"      ... and {len(source.errors) - 3} more")

    def _display_source_list(self, sources) -> None:
        """Display source list view.

        Args:
            sources: SourceListView from application
        """
        if sources.filtered_by_mode:
            print(f"Sources (mode={sources.filtered_by_mode.value}):")
        elif sources.filtered_by_status:
            print(f"Sources (status={sources.filtered_by_status}):")
        else:
            print("All Sources:")

        if not sources.sources:
            print("  (none)")
            return

        # Group by policy status
        by_status = {}
        for source in sources.sources:
            status = source.policy_status
            if status not in by_status:
                by_status[status] = []
            by_status[status].append(source)

        # Display by status
        for status_name in ["permitted", "disabled", "excluded", "blocked"]:
            status_sources = by_status.get(status_name, [])
            if not status_sources:
                continue

            print(f"\n{status_name.upper()}:")
            for source in status_sources:
                modes_str = ", ".join(m.value for m in source.modes)
                enabled_str = "enabled" if source.enabled else "disabled"
                print(f"  {source.source_id} ({source.adapter})")
                print(f"    Modes: {modes_str}")
                print(f"    Config: {enabled_str}")
                if source.policy_reason:
                    print(f"    Reason: {source.policy_reason}")

        print(f"\nTotal: {sources.total_count} source(s)")


def main(argv: list[str] | None = None) -> int:
    """Main entry point for CLI.

    This would be wired up to a console_scripts entry point in setup.py.
    For now, it's a placeholder that shows the interface.

    Args:
        argv: Command-line arguments (defaults to sys.argv[1:])

    Returns:
        Exit code
    """
    # In a real setup, this would be wired through dependency injection
    # from a composition root. For now, just show the interface.
    print("CLI transport requires composition root setup", file=sys.stderr)
    print("See job_aggregator/transports/cli.py for implementation", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
