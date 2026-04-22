"""Verify all recently saved articles have full content."""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database.operations import get_collections
from datetime import datetime, timedelta

collections = get_collections()

# Get all articles from last 10 minutes
ten_min_ago = datetime.now() - timedelta(minutes=10)

recent_articles = list(collections["news_articles"].find({
    "multi_agent": True,
    "fetched_date": {"$gte": ten_min_ago}
}).sort("fetched_date", -1))

print("="*80)
print(f"CONTENT ANALYSIS FOR {len(recent_articles)} RECENT ARTICLES")
print("="*80)

total_content_length = 0
total_summary_length = 0

for i, article in enumerate(recent_articles, 1):
    content_len = len(article.get('content', ''))
    summary_len = len(article.get('summary', ''))
    total_content_length += content_len
    total_summary_length += summary_len

    status = "✅" if content_len > 1000 else "❌"

    print(f"\n{i}. {status} {article.get('title')[:60]}...")
    print(f"   Summary: {summary_len:,} chars")
    print(f"   Content: {content_len:,} chars")
    print(f"   Source: {article.get('source')}")
    print(f"   Fetched: {article.get('fetched_date')}")

print("\n" + "="*80)
print("SUMMARY:")
print(f"  Average summary length: {total_summary_length / len(recent_articles):,.0f} chars" if recent_articles else "  No articles")
print(f"  Average content length: {total_content_length / len(recent_articles):,.0f} chars" if recent_articles else "  No articles")

articles_with_full_content = sum(1 for a in recent_articles if len(a.get('content', '')) > 1000)
print(f"  Articles with full content (>1000 chars): {articles_with_full_content}/{len(recent_articles)}")
print("="*80)

if articles_with_full_content == len(recent_articles):
    print("\n✅ ALL ARTICLES HAVE FULL SCRAPED CONTENT!")
else:
    print(f"\n⚠️  {len(recent_articles) - articles_with_full_content} articles missing full content")
