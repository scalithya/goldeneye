#!/usr/bin/env python3
"""Remove all simulated/test data from the database, keeping only real OpenAI-generated events."""

import sys
import os
from datetime import datetime
from bson import ObjectId

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database.operations import _get_collection

def cleanup_simulated_data():
    """Remove all simulated test data from articles collection."""
    
    articles_collection = _get_collection('articles')
    
    print("Analyzing articles in database...")
    
    # Identify simulated data patterns
    # Simulated data typically has:
    # 1. Generic source URLs like "https://techcrunch.com/[company-name]-funding"
    # 2. Predictable patterns in titles
    # 3. Round dollar amounts (exactly $5M, $10M etc)
    # 4. Source names that are always TechCrunch or Business Wire
    
    # Count before deletion
    total_articles = articles_collection.count_documents({})
    print(f"Total articles before cleanup: {total_articles}")
    
    # Find articles that match simulated data patterns
    simulated_patterns = {
        "$or": [
            # Pattern 1: URLs with lowercase company names (typical of simulated data)
            {"source_url": {"$regex": "https://(techcrunch|business).com/[a-z-]+-funding"}},
            {"source_url": {"$regex": "https://(techcrunch|business).com/[a-z-]+-partnership"}},
            # Pattern 2: Exact standard amounts (simulated always uses these)
            {"amount_cad": {"$in": [6500000, 5000000, 10000000]}},
            # Pattern 3: Generic titles
            {"title": {"$regex": "Raises \\$5M Series A$"}},
            {"title": {"$regex": "Partners with Microsoft for AI Integration$"}},
            # Pattern 4: Standard simulated summaries
            {"content": {"$regex": "secured Series A funding to expand their platform and accelerate growth"}},
            {"content": {"$regex": "announced a strategic partnership with Microsoft to integrate advanced AI"}}
        ]
    }
    
    simulated_count = articles_collection.count_documents(simulated_patterns)
    print(f"Found {simulated_count} simulated articles to remove")
    
    if simulated_count > 0:
        # Show sample of what will be deleted
        sample = list(articles_collection.find(simulated_patterns).limit(3))
        print("\nSample of articles to be removed:")
        for article in sample:
            print(f"  - {article.get('title', 'N/A')}")
            print(f"    Source: {article.get('source_url', 'N/A')}")
            print(f"    Amount: {article.get('amount_cad', 'N/A')}")
        
        # Confirm deletion
        response = input(f"\nDo you want to remove {simulated_count} simulated articles? (yes/no): ")
        if response.lower() == 'yes':
            result = articles_collection.delete_many(simulated_patterns)
            print(f"✓ Removed {result.deleted_count} simulated articles")
        else:
            print("Deletion cancelled")
    else:
        print("No simulated data found")
    
    # Final count
    final_count = articles_collection.count_documents({})
    print(f"\nTotal articles after cleanup: {final_count}")
    print(f"Remaining articles (real OpenAI data): {final_count}")
    
    # Also reset last_researched_date for companies to allow fresh research
    companies_collection = _get_collection('companies')
    reset = input("\nDo you want to reset last_researched_date for all companies? (yes/no): ")
    if reset.lower() == 'yes':
        result = companies_collection.update_many(
            {},
            {"$unset": {"last_researched_date": ""}}
        )
        print(f"✓ Reset research dates for {result.modified_count} companies")

if __name__ == "__main__":
    cleanup_simulated_data()