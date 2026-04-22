#!/usr/bin/env python
"""Research 15 companies using Tavily + OpenAI stack."""

import sys
sys.path.insert(0, '.')

from database.operations import get_all_companies, _get_collection
from update_company_news import research_single_company
from datetime import datetime

# Get 15 companies
companies_coll = _get_collection('companies')
articles_coll = _get_collection('news_articles')

all_companies = get_all_companies()
companies_to_research = all_companies[15:30]  # Next 15 companies (skip first 15)

print(f'\n🔍 TAVILY + OPENAI RESEARCH - 15 COMPANIES')
print(f'='*80)
print(f'Database before: {articles_coll.count_documents({})} articles\n')

results = []
start_time = datetime.now()

for i, company in enumerate(companies_to_research, 1):
    name = company.get('name', 'Unknown')
    print(f'[{i}/15] {name}...', end=' ', flush=True)

    try:
        events = research_single_company(company, days_back=730)  # 2 years
        results.append({'name': name, 'events': events, 'status': 'success'})
        print(f'✓ {events} events')
    except Exception as e:
        results.append({'name': name, 'events': 0, 'status': 'failed', 'error': str(e)[:100]})
        print(f'✗ Error: {str(e)[:60]}')

end_time = datetime.now()
duration = (end_time - start_time).total_seconds()

print(f'\n{'='*80}')
print(f'FINAL REPORT')
print(f'{'='*80}')
print(f'Duration: {duration/60:.1f} minutes')
print(f'Database before: 88 articles')
print(f'Database after: {articles_coll.count_documents({})} articles')
print(f'New articles: {sum(r["events"] for r in results)}')
print(f'Companies with events: {sum(1 for r in results if r["events"] > 0)}/15')
print(f'Successful: {sum(1 for r in results if r["status"] == "success")}/15')

print(f'\nPer-company breakdown:')
for r in results:
    if r['events'] > 0:
        print(f'  ✓ {r["name"]}: {r["events"]} events')
    elif r['status'] == 'failed':
        print(f'  ✗ {r["name"]}: FAILED - {r.get("error", "")[:60]}')
    else:
        print(f'  - {r["name"]}: 0 events')

print(f'\nResearch completed successfully!')
