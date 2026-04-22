#!/usr/bin/env python3
"""Run full workflow on 5 random companies and generate one-pager."""

import sys
import os
import random
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database.operations import get_all_companies

# Add research directory to path
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '2_research'))

# Import research functions
from update_company_news import research_single_company, generate_onepager_report

def main():
    """Run workflow on 5 random companies."""

    print("=" * 80)
    print("RUNNING FULL WORKFLOW ON 5 RANDOM COMPANIES")
    print("=" * 80)

    # Get all companies
    print("\n1. Fetching all companies from database...")
    all_companies = get_all_companies()
    print(f"   Found {len(all_companies)} companies total")

    # Randomly select 5
    print("\n2. Randomly selecting 5 companies...")
    if len(all_companies) < 5:
        selected_companies = all_companies
        print(f"   Only {len(all_companies)} companies available, using all")
    else:
        selected_companies = random.sample(all_companies, 5)

    print("\n   Selected companies:")
    for i, company in enumerate(selected_companies, 1):
        print(f"   {i}. {company['name']}")
        print(f"      Industry: {company.get('industry', 'N/A')}")
        print(f"      Stage: {company.get('stage', 'N/A')}")
        print(f"      Location: {company.get('location', {}).get('city', 'N/A')}")

    # Run research on each company
    print("\n3. Running research on selected companies...")
    print("   (Using new model configuration: o3 for research, o3-mini for scoring)")

    total_events = 0
    for i, company in enumerate(selected_companies, 1):
        company_name = company['name']
        print(f"\n   [{i}/5] Researching {company_name}...")

        try:
            # Run research with 365 days (1 year) lookback for better coverage
            events_count = research_single_company(company, days_back=365)
            total_events += events_count
            print(f"       ✓ Found {events_count} events")
        except Exception as e:
            print(f"       ✗ Error: {e}")

    print(f"\n   Total events discovered: {total_events}")

    # Generate one-pager
    print("\n4. Generating one-pager report...")
    print("   (Using gpt-5 for report generation)")

    try:
        # Generate report for last 365 days (1 year)
        end_date = datetime.now()
        start_date = end_date - timedelta(days=365)

        report = generate_onepager_report(start_date, end_date)

        # Save report
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = f"onepager_5companies_{timestamp}.md"

        with open(output_file, 'w') as f:
            f.write(report)

        print(f"   ✓ One-pager saved to: {output_file}")

        # Also print to console
        print("\n" + "=" * 80)
        print("ONE-PAGER REPORT")
        print("=" * 80)
        print(report)

    except Exception as e:
        print(f"   ✗ Error generating report: {e}")
        import traceback
        traceback.print_exc()

    print("\n" + "=" * 80)
    print("WORKFLOW COMPLETE")
    print("=" * 80)

if __name__ == "__main__":
    main()
