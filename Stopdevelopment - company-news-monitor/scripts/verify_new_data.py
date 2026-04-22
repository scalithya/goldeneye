"""Verify we're looking at brand new data from the multi-agent run."""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database.operations import get_collections
from datetime import datetime

collections = get_collections()

# Get companies
companies = {
    "1Password": None,
    "Cohere": None,
    "Shopify": None
}

for company_name in companies.keys():
    company = collections["companies"].find_one({"name": company_name})
    if company:
        companies[company_name] = company

print("="*80)
print("VERIFYING DATA IS FROM LATEST RUN")
print("="*80)
print(f"Current time: {datetime.now()}")
print()

# The multi-agent run completed at approximately 15:08:34
# Let's check articles with multi_agent flag = True

for company_name, company in companies.items():
    if not company:
        print(f"\n{company_name}: Not found in database")
        continue

    company_id = company.get("_id")

    # Get ALL articles with multi_agent flag
    multi_agent_articles = list(collections["news_articles"].find({
        "company_id": company_id,
        "multi_agent": True
    }).sort("fetched_date", -1))

    # Get ALL articles without multi_agent flag
    other_articles = list(collections["news_articles"].find({
        "company_id": company_id,
        "multi_agent": {"$ne": True}
    }).sort("fetched_date", -1))

    print(f"\n{company_name}")
    print("-"*80)
    print(f"Total multi_agent articles: {len(multi_agent_articles)}")
    print(f"Total other articles: {len(other_articles)}")

    if multi_agent_articles:
        print(f"\nMulti-agent articles fetched dates:")
        for article in multi_agent_articles[:5]:
            print(f"  - {article.get('fetched_date')} | {article.get('title')[:60]}")

    if other_articles:
        print(f"\nOther articles fetched dates (for comparison):")
        for article in other_articles[:3]:
            print(f"  - {article.get('fetched_date')} | {article.get('title')[:60]}")

print("\n" + "="*80)
print("CONCLUSION:")
print("If multi_agent articles have fetched_date around 15:05-15:08 today,")
print("then they are from the run we just completed.")
print("="*80)
