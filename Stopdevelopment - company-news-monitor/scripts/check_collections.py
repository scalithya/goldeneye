"""Check what collections exist and what data they contain."""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database.operations import get_collections
import json

collections = get_collections()

print("="*80)
print("DATABASE COLLECTIONS ANALYSIS")
print("="*80)

# Check news_articles collection
print("\n1. NEWS_ARTICLES COLLECTION")
print("-"*80)
articles_count = collections["news_articles"].count_documents({})
print(f"Total articles: {articles_count}")

if articles_count > 0:
    sample_article = collections["news_articles"].find_one()
    print("\nSample article fields:")
    for key in sample_article.keys():
        if key != 'content':
            print(f"  - {key}")
        else:
            content_len = len(sample_article.get('content', ''))
            print(f"  - {key} ({content_len:,} chars)")

# Check news_events collection
print("\n\n2. NEWS_EVENTS COLLECTION")
print("-"*80)
events_count = collections["news_events"].count_documents({})
print(f"Total events: {events_count}")

if events_count > 0:
    sample_event = collections["news_events"].find_one()
    print("\nSample event fields:")
    for key in sample_event.keys():
        if key != 'content':
            print(f"  - {key}")
        else:
            content_len = len(sample_event.get('content', ''))
            print(f"  - {key} ({content_len:,} chars)")

print("\n\n" + "="*80)
print("KEY FINDING:")
print("="*80)
print("""
The system has TWO collections:
- news_articles: Where multi-agent research saves data
- news_events: Where the one-pager pulls from

These are SEPARATE collections!
""")

# Check if there's any overlap
print("\nChecking if data flows between them...")
print("-"*80)

if articles_count > 0 and events_count > 0:
    # Get a recent article
    recent_article = collections["news_articles"].find_one(sort=[("fetched_date", -1)])
    article_url = recent_article.get('url')

    # Check if same URL exists in events
    matching_event = collections["news_events"].find_one({"source_url": article_url})

    if matching_event:
        print(f"✅ Found matching event for article URL: {article_url}")
    else:
        print(f"❌ Article URL not found in news_events: {article_url}")
        print("\nThis means:")
        print("- Multi-agent research saves to news_articles")
        print("- One-pager reads from news_events")
        print("- The two collections are NOT synced!")
elif articles_count > 0:
    print("❌ news_events collection is EMPTY")
    print("One-pager writer will have NO data to work with!")
elif events_count > 0:
    print("✅ news_events has data")
    print("❌ news_articles is empty or not being used")
