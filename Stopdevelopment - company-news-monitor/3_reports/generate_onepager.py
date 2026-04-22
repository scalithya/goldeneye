#!/usr/bin/env python3
"""Generate one-pager executive summaries using LLM analysis."""

import argparse
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

# Add parent directory to path
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dotenv import load_dotenv
load_dotenv()

# Import after path setup
sys.path.insert(0, str(REPO_ROOT / "2_research"))
from update_company_news import generate_onepager_report  # type: ignore


def parse_date(date_str: str) -> datetime:
    """Parse a date string in YYYY-MM-DD format."""
    try:
        return datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError as e:
        raise ValueError(f"Invalid date format: {date_str}. Expected YYYY-MM-DD") from e


def save_report(content: str, output_path: str | None = None) -> str:
    """Save report to file and return the path."""
    if output_path is None:
        # Create default filename with timestamp
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_path = f"reports/onepager_{timestamp}.md"

    # Ensure directory exists
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(content)

    return output_path


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Generate one-pager executive summaries",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Generate one-pager for last 90 days
  python 3_reports/generate_onepager.py --days 90

  # Generate one-pager for specific date range
  python 3_reports/generate_onepager.py --start-date 2025-01-01 --end-date 2025-03-31

  # Print to console instead of saving
  python 3_reports/generate_onepager.py --days 90 --print

  # Save to specific file
  python 3_reports/generate_onepager.py --days 90 --output reports/my_onepager.md
        """
    )

    # Date range options
    date_group = parser.add_mutually_exclusive_group(required=True)
    date_group.add_argument(
        '--days',
        type=int,
        help='Generate report for last N days from today'
    )
    date_group.add_argument(
        '--start-date',
        type=str,
        help='Start date (YYYY-MM-DD). Requires --end-date'
    )

    parser.add_argument(
        '--end-date',
        type=str,
        help='End date (YYYY-MM-DD). Used with --start-date'
    )

    # Output options
    parser.add_argument(
        '--output',
        '-o',
        type=str,
        help='Output file path (default: reports/onepager_TIMESTAMP.md)'
    )
    parser.add_argument(
        '--print',
        action='store_true',
        help='Print report to console instead of saving to file'
    )

    args = parser.parse_args()

    # Determine date range
    if args.days:
        end_date = datetime.now()
        start_date = end_date - timedelta(days=args.days)
    else:
        if not args.end_date:
            parser.error('--end-date is required when using --start-date')
        start_date = parse_date(args.start_date)
        end_date = parse_date(args.end_date)

    if start_date >= end_date:
        parser.error('Start date must be before end date')

    # Generate report
    print(f"Generating one-pager for {start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}...")
    print("(This may take a minute as it calls the OpenAI API)")

    try:
        content = generate_onepager_report(start_date, end_date)

        if args.print:
            # Print to console
            print("\n" + "="*80)
            print(content)
            print("="*80)
        else:
            # Save to file
            output_path = save_report(content, args.output)
            print(f"\n✓ One-pager saved to: {output_path}")

    except Exception as e:
        print(f"\n✗ Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
