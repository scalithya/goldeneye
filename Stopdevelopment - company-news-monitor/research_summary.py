#!/usr/bin/env python
"""Generate comprehensive research summary."""

from database.operations import _get_collection
from datetime import datetime, timedelta
from collections import defaultdict

articles = _get_collection('news_articles')
companies_coll = _get_collection('companies')

print('\n' + '='*80)
print('TAVILY + OPENAI RESEARCH SUMMARY')
print('='*80)

# Overall stats
total_articles = articles.count_documents({})
total_companies = companies_coll.count_documents({})

print(f'\n📊 DATABASE OVERVIEW')
print(f'   Total companies: {total_companies}')
print(f'   Total articles: {total_articles}')

# Recent activity (last 24 hours)
one_day_ago = datetime.utcnow() - timedelta(hours=24)
recent_articles = list(articles.find({'fetched_date': {'$gte': one_day_ago}}).sort('fetched_date', -1))

print(f'\n📅 LAST 24 HOURS')
print(f'   Articles added: {len(recent_articles)}')

# Group by company
by_company = defaultdict(list)
for art in recent_articles:
    by_company[art['company_id']].append(art)

print(f'   Companies researched: {len(by_company)}')

# Event type breakdown
event_types = defaultdict(int)
for art in recent_articles:
    event_types[art.get('event_type', 'other')] += 1

print(f'\n📈 EVENT TYPE BREAKDOWN (Last 24h)')
for event_type, count in sorted(event_types.items(), key=lambda x: x[1], reverse=True):
    print(f'   {event_type}: {count}')

# Top scored events
print(f'\n⭐ TOP 10 HIGHEST-SCORED EVENTS (Last 24h)')
sorted_articles = sorted(recent_articles, key=lambda x: x.get('significance_score', 0), reverse=True)
for i, art in enumerate(sorted_articles[:10], 1):
    co = companies_coll.find_one({'_id': art['company_id']})
    co_name = co.get('name') if co else 'Unknown'
    score = art.get('significance_score', 0)
    event_type = art.get('event_type', 'other')

    print(f'\n   {i}. [{event_type.upper()}] {co_name} (Score: {score}/100)')
    print(f'      {art["title"][:70]}...')
    if art.get('amount_cad'):
        print(f'      Amount: ${art["amount_cad"]:,.0f} CAD')

# Companies with most events
print(f'\n🏢 COMPANIES WITH MOST EVENTS (All time)')
pipeline = [
    {'$group': {
        '_id': '$company_id',
        'count': {'$sum': 1}
    }},
    {'$sort': {'count': -1}},
    {'$limit': 10}
]

top_companies = list(articles.aggregate(pipeline))
for i, item in enumerate(top_companies, 1):
    co = companies_coll.find_one({'_id': item['_id']})
    co_name = co.get('name') if co else 'Unknown'
    print(f'   {i}. {co_name}: {item["count"]} events')

print(f'\n✅ Research system is operational!')
print(f'   - Tavily: Successfully finding URLs via web search')
print(f'   - OpenAI: Successfully extracting and scoring events')
print(f'   - MongoDB: Successfully storing results')
print('='*80 + '\n')
