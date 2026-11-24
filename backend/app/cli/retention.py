"""Retention and safe cleanup maintenance CLI.

Provides dry-run inspection and manual batch purge commands for expired activities
and their derived context records (progress reports, events, proposals, focus, conversation turns).
"""

import argparse
import json
import logging
import sys
import uuid
from datetime import datetime

from app.core.database import SessionLocal
from app.modules.planner.retention_service import (
    RetentionCleanupService,
    RetentionCleanupStats,
)

logger = logging.getLogger(__name__)


def setup_cli_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def run_inspection(
    household_id: uuid.UUID | None = None,
    limit: int = 100,
    as_json: bool = False,
) -> None:
    """Inspect purge-eligible records without mutating any data."""
    db = SessionLocal()
    try:
        stats: RetentionCleanupStats = RetentionCleanupService.inspect_purge_eligibility(
            db=db,
            household_id=household_id,
            limit=limit,
        )
        if as_json:
            print(stats.model_dump_json(indent=2))
        else:
            print("=" * 60)
            print("RETENTION PURGE INSPECTION (DRY RUN)")
            print("=" * 60)
            print(f"Timestamp:              {datetime.now().isoformat()}")
            print(f"Household Filter:       {household_id or 'All Households'}")
            print(f"Purge-Eligible Items:   {stats.purged_activities_count}")
            print(f"Progress Reports:       {stats.purged_progress_reports_count}")
            print(f"Activity Events:        {stats.purged_activity_events_count}")
            print(f"Assistant Focuses:      {stats.deactivated_focuses_count}")
            print(f"Proposals to Sanitize:  {stats.cleaned_proposals_count}")
            print(f"Clarifications to Clean:{stats.cleaned_clarifications_count}")
            print(f"Conversation Turns:     {stats.pruned_conversation_turns_count}")
            print(f"Idempotency Records:    {stats.cleaned_idempotency_keys_count}")
            print("-" * 60)
            if stats.purged_activities_count > 0:
                print(f"Found {stats.purged_activities_count} activities eligible for purge.")
            else:
                print("No activities are currently eligible for purge.")
            print("=" * 60)
    finally:
        db.close()


def run_purge(
    household_id: uuid.UUID | None = None,
    batch_size: int = 50,
    limit: int = 500,
    as_json: bool = False,
) -> None:
    """Perform bounded, transactional cleanup of expired activities and derived data."""
    db = SessionLocal()
    try:
        stats: RetentionCleanupStats = RetentionCleanupService.purge_eligible_activities(
            db=db,
            household_id=household_id,
            batch_size=batch_size,
            limit=limit,
        )
        if as_json:
            print(stats.model_dump_json(indent=2))
        else:
            print("=" * 60)
            print("RETENTION PURGE EXECUTION SUMMARY")
            print("=" * 60)
            print(f"Timestamp:              {datetime.now().isoformat()}")
            print(f"Household Filter:       {household_id or 'All Households'}")
            print(f"Purged Activities:      {stats.purged_activities_count}")
            print(f"Progress Reports Del:   {stats.purged_progress_reports_count}")
            print(f"Activity Events Del:    {stats.purged_activity_events_count}")
            print(f"Assistant Focuses Del:  {stats.deactivated_focuses_count}")
            print(f"Proposals Sanitized:    {stats.cleaned_proposals_count}")
            print(f"Clarifications Cleaned: {stats.cleaned_clarifications_count}")
            print(f"Conversation Turns Del: {stats.pruned_conversation_turns_count}")
            print(f"Idempotency Recs Del:   {stats.cleaned_idempotency_keys_count}")
            print(f"Errors Encountered:     {len(stats.errors)}")
            print("-" * 60)
            if stats.errors:
                print("Error Details:")
                for err in stats.errors:
                    print(f"  ! {err}")
            elif stats.purged_activities_count == 0:
                print("No purge-eligible activities were found or purged.")
            print("=" * 60)
    finally:
        db.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli.retention",
        description="BreatheWise retention and cleanup maintenance CLI.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose debug logging.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output structured JSON instead of human-readable text.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # Inspect (dry-run) command
    inspect_parser = subparsers.add_parser(
        "inspect",
        help="Inspect purge eligibility without modifying or deleting data (dry run).",
    )
    inspect_parser.add_argument(
        "--household-id",
        type=uuid.UUID,
        default=None,
        help="Filter inspection by household UUID.",
    )
    inspect_parser.add_argument(
        "--limit",
        type=int,
        default=100,
        help="Maximum eligible activities to inspect (default: 100).",
    )

    # Purge execution command
    purge_parser = subparsers.add_parser(
        "purge",
        help="Execute bounded, transactional purge of expired activities and derived data.",
    )
    purge_parser.add_argument(
        "--household-id",
        type=uuid.UUID,
        default=None,
        help="Filter purge by household UUID.",
    )
    purge_parser.add_argument(
        "--batch-size",
        type=int,
        default=50,
        help="Batch size per transaction chunk (default: 50).",
    )
    purge_parser.add_argument(
        "--limit",
        type=int,
        default=500,
        help="Maximum activities to purge in this execution run (default: 500).",
    )

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    setup_cli_logging(args.verbose)

    if args.command == "inspect":
        run_inspection(
            household_id=args.household_id,
            limit=args.limit,
            as_json=args.json,
        )
    elif args.command == "purge":
        run_purge(
            household_id=args.household_id,
            batch_size=args.batch_size,
            limit=args.limit,
            as_json=args.json,
        )
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()

