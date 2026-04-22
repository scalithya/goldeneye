#!/usr/bin/env python3
"""Generate detailed company trajectory analysis using LLM."""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

# Add parent directory to path
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dotenv import load_dotenv
load_dotenv()

# Import after path setup
sys.path.insert(0, str(REPO_ROOT / "2_research"))
from update_company_news import generate_company_trajectory_report  # type: ignore
from database.operations import get_all_companies  # type: ignore


def find_company_id(company_name: str) -> str | None:
    """Find company ID by name (case-insensitive partial match)."""
    companies = get_all_companies()
    company_name_lower = company_name.lower()

    # Try exact match first
    for company in companies:
        if company['name'].lower() == company_name_lower:
            return company['_id']

    # Try partial match
    matches = []
    for company in companies:
        if company_name_lower in company['name'].lower():
            matches.append(company)

    if len(matches) == 1:
        return matches[0]['_id']
    elif len(matches) > 1:
        print(f"\nMultiple companies match '{company_name}':")
        for i, company in enumerate(matches, 1):
            print(f"  {i}. {company['name']}")
        print("\nPlease be more specific.")
        return None

    return None


def save_report(content: str, company_name: str, output_path: str | None = None) -> str:
    """Save report to file and return the path."""
    if output_path is None:
        # Create default filename with company name and timestamp
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        # Sanitize company name for filename
        safe_name = "".join(c for c in company_name if c.isalnum() or c in (' ', '-', '_')).strip()
        safe_name = safe_name.replace(' ', '_')
        output_path = f"reports/trajectory_{safe_name}_{timestamp}.md"

    # Ensure directory exists
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(content)

    return output_path


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Generate detailed company trajectory analysis",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Generate trajectory for a company (last 12 months)
  python 3_reports/generate_trajectory.py --company "Cohere"

  # Generate trajectory for last 18 months
  python 3_reports/generate_trajectory.py --company "Cohere" --months 18

  # List all companies
  python 3_reports/generate_trajectory.py --list

  # Print to console instead of saving
  python 3_reports/generate_trajectory.py --company "Cohere" --print

  # Save to specific file
  python 3_reports/generate_trajectory.py --company "Cohere" --output reports/cohere_analysis.md
        """
    )

    parser.add_argument(
        '--company',
        type=str,
        help='Company name (partial match supported)'
    )
    parser.add_argument(
        '--months',
        type=int,
        default=12,
        help='Number of months to analyze (default: 12)'
    )
    parser.add_argument(
        '--list',
        action='store_true',
        help='List all companies in database'
    )
    parser.add_argument(
        '--output',
        '-o',
        type=str,
        help='Output file path (default: reports/trajectory_COMPANY_TIMESTAMP.md)'
    )
    parser.add_argument(
        '--print',
        action='store_true',
        help='Print report to console instead of saving to file'
    )

    args = parser.parse_args()

    # Handle --list option
    if args.list:
        print("\nCompanies in database:")
        companies = get_all_companies()
        for i, company in enumerate(companies, 1):
            print(f"  {i}. {company['name']}")
        print(f"\nTotal: {len(companies)} companies")
        return

    # Validate required arguments
    if not args.company:
        parser.error('--company is required (or use --list to see all companies)')

    # Find company
    print(f"Searching for company: {args.company}")
    company_id = find_company_id(args.company)

    if not company_id:
        print(f"\n✗ Company '{args.company}' not found.", file=sys.stderr)
        print("\nUse --list to see all companies in the database.")
        sys.exit(1)

    # Get company name for display
    companies = get_all_companies()
    company = next(c for c in companies if c['_id'] == company_id)
    company_name = company['name']

    # Generate report
    print(f"\nGenerating trajectory analysis for: {company_name}")
    print(f"Analysis period: Last {args.months} months")
    print("(This may take a minute as it calls the OpenAI API)\n")

    try:
        content = generate_company_trajectory_report(company_id, months=args.months)

        if args.print:
            # Print to console
            print("\n" + "="*80)
            print(content)
            print("="*80)
        else:
            # Save to file
            output_path = save_report(content, company_name, args.output)
            print(f"\n✓ Trajectory analysis saved to: {output_path}")

    except Exception as e:
        print(f"\n✗ Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
