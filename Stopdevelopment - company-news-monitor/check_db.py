#!/usr/bin/env python
"""Quick script to check database status."""

from database.operations import _get_collection
from datetime import datetime, timedelta

articles = _get_collection('news_articles')
companies = _get_collection('companies')

# Check total
total = articles.count_documents({})
print(f'\n📊 DATABASE STATUS')
print(f'='*80)
print(f'Total articles: {total}')
print(f'Total companies: {companies.count_documents({})}')

# Check recent (last 2 hours)
two_hours_ago = datetime.utcnow() - timedelta(hours=2)
recent = list(articles.find({'fetched_date': {'$gte': two_hours_ago}}).sort('fetched_date', -1))

print(f'\nArticles added in last 2 hours: {len(recent)}')

if recent:
    print('\nRecently added events:')
    print('-'*80)
    for i, art in enumerate(recent, 1):
        co = companies.find_one({'_id': art['company_id']})
        co_name = co.get('name') if co else 'Unknown'
        score = art.get('significance_score', 0)
        event_type = art.get('event_type', 'other')
        print(f'{i}. [{event_type.upper()}] {co_name}')
        print(f'   Title: {art["title"][:70]}...')
        print(f'   Score: {score}/100')
        print(f'   URL: {art.get("url", "N/A")[:70]}...')
        print()
else:
    print('\n⚠️  No articles added recently')

    # Check if there are ANY articles
    if total > 0:
        print(f'\nShowing most recent {min(5, total)} articles:')
        print('-'*80)
        for i, art in enumerate(articles.find().sort('fetched_date', -1).limit(5), 1):
            co = companies.find_one({'_id': art['company_id']})
            co_name = co.get('name') if co else 'Unknown'
            print(f'{i}. {co_name}: {art.get("title", "No title")[:60]}')
            print(f'   Fetched: {art.get("fetched_date")}')
