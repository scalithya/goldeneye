"""Check latest research results from multi-agent system."""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database.operations import get_collections
from datetime import datetime, timedelta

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
print("LATEST MULTI-AGENT RESEARCH RESULTS")
print("="*80)

# Get articles from last hour (from the run we just did)
one_hour_ago = datetime.now() - timedelta(hours=1)

for company_name, company in companies.items():
    if not company:
        print(f"\n{company_name}: Not found in database")
        continue

    company_id = company.get("_id")

    # Get latest articles for this company
    articles = list(collections["news_articles"].find({
        "company_id": company_id,
        "fetched_date": {"$gte": one_hour_ago},
        "multi_agent": True  # Only get articles from multi-agent system
    }).sort("fetched_date", -1))

    print(f"\n{company_name}: {len(articles)} verified events")
    print("-"*80)

    for i, article in enumerate(articles, 1):
        print(f"\n{i}. {article.get('title')[:80]}...")
        print(f"   Event Type: {article.get('event_type')}")
        print(f"   URL: {article.get('url')}")
        print(f"   Source: {article.get('source')}")
        print(f"   Date: {article.get('published_date')}")
        if article.get('amount_cad'):
            print(f"   Amount: ${article.get('amount_cad'):,.0f} CAD")
        print(f"   Confidence: {article.get('confidence')}")

print("\n" + "="*80)
