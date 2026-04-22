"""Check what content is actually saved in the database."""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database.operations import get_collections

collections = get_collections()

# Get one article from multi-agent system
article = collections["news_articles"].find_one({"multi_agent": True})

if article:
    print("="*80)
    print("WHAT'S STORED IN DATABASE")
    print("="*80)
    print(f"\nTitle: {article.get('title')}")
    print(f"URL: {article.get('url')}")
    print(f"\nContent field:")
    print(f"Type: {type(article.get('content'))}")
    print(f"Length: {len(article.get('content', ''))} characters")
    print(f"\nContent preview:")
    print("-"*80)
    print(article.get('content', 'NO CONTENT')[:500])
    print("-"*80)

    print("\n\nALL FIELDS IN ARTICLE:")
    print("-"*80)
    for key, value in article.items():
        if key != 'content':
            print(f"{key}: {str(value)[:100]}")

    print("\n" + "="*80)
    print("ANALYSIS:")
    print("The 'content' field contains the SUMMARIZED event description")
    print("from the synthesizer (gpt-4o), NOT the full scraped article text.")
    print("="*80)
