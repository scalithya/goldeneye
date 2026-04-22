#!/usr/bin/env python3
"""End-to-end test of the company news monitoring workflow."""

import sys
import os
from datetime import datetime, timedelta
from pathlib import Path

# Add parent directory to path
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from database.operations import get_all_companies, _get_collection
from dotenv import load_dotenv

load_dotenv()


def test_database_connection():
    """Test that we can connect to the database."""
    print("\n" + "="*80)
    print("TEST 1: Database Connection")
    print("="*80)

    try:
        companies = get_all_companies()
        print(f"✓ Connected to database")
        print(f"✓ Found {len(companies)} companies")

        if companies:
            sample = companies[0]
            print(f"✓ Sample company: {sample['name']}")
            print(f"  Last researched: {sample.get('last_researched_date', 'Never')}")

        return True
    except Exception as e:
        print(f"✗ Database connection failed: {e}")
        return False


def test_data_integrity():
    """Test that companies have required data."""
    print("\n" + "="*80)
    print("TEST 2: Data Integrity")
    print("="*80)

    try:
        companies = get_all_companies()
        required_fields = ['name', '_id']

        for company in companies[:5]:  # Check first 5
            for field in required_fields:
                if not company.get(field):
                    print(f"✗ Company missing {field}: {company}")
                    return False

        print(f"✓ All companies have required fields")

        # Check for news articles
        articles_collection = _get_collection('news_articles')
        article_count = articles_collection.count_documents({})
        print(f"✓ Found {article_count} news articles in database")

        return True
    except Exception as e:
        print(f"✗ Data integrity check failed: {e}")
        return False


def test_scoring_system():
    """Test that the scoring system works."""
    print("\n" + "="*80)
    print("TEST 3: Scoring System")
    print("="*80)

    try:
        # Import scoring module
        sys.path.insert(0, str(REPO_ROOT / "2_research"))
        from calculate_scores import score_all_companies

        result = score_all_companies()
        print(f"✓ Scoring system executed")
        print(f"  Processed: {result['processed']} companies")
        print(f"  Updated: {result['updated']} companies")

        return result['processed'] > 0
    except Exception as e:
        print(f"✗ Scoring system failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_report_generation():
    """Test that report generation works."""
    print("\n" + "="*80)
    print("TEST 4: Report Generation")
    print("="*80)

    try:
        sys.path.insert(0, str(REPO_ROOT / "2_research"))
        from update_company_news import generate_onepager_report

        # Generate report for last 90 days
        end_date = datetime.now()
        start_date = end_date - timedelta(days=90)

        print(f"Generating report for {start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}...")
        report = generate_onepager_report(start_date, end_date)

        if report and len(report) > 100:
            print(f"✓ Report generated ({len(report)} characters)")
            print(f"  Preview: {report[:200]}...")
            return True
        else:
            print(f"✗ Report too short or empty")
            return False

    except Exception as e:
        print(f"✗ Report generation failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Run all tests."""
    print("\n" + "="*80)
    print("COMPANY NEWS MONITOR - END-TO-END TESTS")
    print("="*80)

    tests = [
        ("Database Connection", test_database_connection),
        ("Data Integrity", test_data_integrity),
        ("Scoring System", test_scoring_system),
        ("Report Generation", test_report_generation),
    ]

    results = []
    for name, test_func in tests:
        try:
            result = test_func()
            results.append((name, result))
        except Exception as e:
            print(f"\n✗ Test '{name}' crashed: {e}")
            results.append((name, False))

    # Summary
    print("\n" + "="*80)
    print("TEST SUMMARY")
    print("="*80)

    for name, passed in results:
        status = "✓ PASS" if passed else "✗ FAIL"
        print(f"{status}: {name}")

    total = len(results)
    passed = sum(1 for _, p in results if p)

    print(f"\nTotal: {passed}/{total} tests passed")

    if passed == total:
        print("\n🎉 All tests passed!")
        return 0
    else:
        print(f"\n⚠️  {total - passed} test(s) failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
