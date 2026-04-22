# Research Workflow Documentation

## Overview

The research system uses **intelligent incremental research** to efficiently track company news over time while avoiding duplicate work.

- **Step 1:** Tavily (or configured provider) performs real web search to gather verifiable URLs.
- **Step 2:** OpenAI o-series models extract structured events from those URLs.
- **Step 3:** Events are validated, deduplicated, and stored in MongoDB.

## Research Date Logic

### For NEW Companies (Never Researched Before)
When a company has NO `last_researched_date`:
- **Lookback Period:** 2020 to present (~5 years)
- **Default:** `--days 1825` (5 years × 365 days)
- **Purpose:** Capture full historical context

**Example:**
```bash
python 2_research/update_company_news.py --company "Cohere"
# Will search from 2020-01-01 to 2025-10-10 (if never researched before)
```

### For EXISTING Companies (Previously Researched)
When a company HAS `last_researched_date`:
- **Lookback Period:** From `last_researched_date` to present
- **Purpose:** Only capture NEW events since last research
- **Efficiency:** Avoids re-processing old news

**Example:**
```bash
# Company last researched on 2025-09-01
python 2_research/update_company_news.py --company "Cohere"
# Will only search from 2025-09-01 to 2025-10-10 (incremental)
```

## Database Behavior

### Events Storage
- **All events** are stored permanently in `news_events` collection
- **No expiration:** Old events remain in database
- **No duplicates:** System checks for existing events by URL

### Company Metadata
Each company tracks:
```javascript
{
  "name": "Cohere",
  "last_researched_date": "2025-10-10T15:30:00Z",  // Updated after each research run
  "scores": {
    "momentum_score": 85,
    "market_position": "strong"
  },
  "latest_insights": { /* AI-generated insights from last research */ }
}
```

## Report Generation

### One-Pager Reports
```bash
python 3_reports/generate_onepager.py --days 365
```

**Data Source:**
- ✅ Includes ALL events in database within the date range
- ✅ Combines old researched events + newly discovered events
- ✅ Filters by `published_date` NOT `fetched_date`

**Example:**
- Company A: researched 2025-01-01 (found 5 events from 2024)
- Company B: researched 2025-10-01 (found 3 events from 2025)
- **One-pager for last 365 days:** Shows ALL 8 events

### Trajectory Reports
```bash
python 3_reports/generate_trajectory.py --company "Cohere" --months 12
```

**Data Source:**
- ✅ Uses ALL events for that company in database
- ✅ Analyzes complete timeline regardless of when research was performed

## Typical Workflow

### Initial Setup (First Time)
```bash
# Research all companies from 2020 to present
python 2_research/update_company_news.py --all --days 1825

# This will take ~4-5 minutes for 48 companies
# Each company gets full 5-year historical research
```

### Weekly/Monthly Updates
```bash
# Research all companies incrementally
python 2_research/update_company_news.py --all

# This is fast (~2-3 minutes) because it only looks for NEW events
# since last research date
```

### Generate Reports (Anytime)
```bash
# Last 90 days
python 3_reports/generate_onepager.py --days 90

# Last year
python 3_reports/generate_onepager.py --days 365

# Custom date range
python 3_reports/generate_onepager.py --start-date 2024-01-01 --end-date 2024-12-31
```

## Resetting Research Dates

If you need to **force full re-research** (e.g., after improving prompts):

```bash
# Reset all companies to trigger full 2020-2025 research
python -c "
from database.schema import get_database
db = get_database()
result = db['companies'].update_many({}, {'\$unset': {'last_researched_date': 1}})
print(f'Reset {result.modified_count} companies')
"

# Then run full research
python 2_research/update_company_news.py --all --days 1825
```

## Key Parameters

### `--days` Parameter
Controls the **maximum lookback window**:
- `--days 1825`: ~5 years (back to 2020)
- `--days 365`: 1 year
- `--days 90`: 3 months

**Important:** This is only used for companies with NO `last_researched_date`. For companies already researched, the system uses `last_researched_date` automatically.

### Recommended Values
- **Initial research:** `--days 1825` (5 years to 2020)
- **Weekly updates:** `--days 7` (ignored for existing companies, but safe default)
- **Monthly updates:** `--days 30` (ignored for existing companies)

## Data Integrity

### The System Ensures:
1. ✅ No duplicate events (checks by source URL)
2. ✅ All events have verified source URLs
3. ✅ Event dates validated (not future dates)
4. ✅ Company identity verified (no name confusion)
5. ✅ Incremental research prevents redundant API calls

### Reports Always Show:
1. ✅ **Complete data** from database (old + new)
2. ✅ **Filtered by event date** (published_date)
3. ✅ **Not filtered by research date** (when we found it)

## Example Timeline

**Day 1: Initial Setup**
```bash
python 2_research/update_company_news.py --all --days 1825
# Researches 48 companies from 2020-2025
# Saves 150 events to database
# Sets last_researched_date = 2025-10-10
```

**Day 8: Weekly Update**
```bash
python 2_research/update_company_news.py --all
# Only searches 2025-10-10 to 2025-10-17 (7 days)
# Saves 5 new events
# Updates last_researched_date = 2025-10-17
```

**Day 8: Generate Report**
```bash
python 3_reports/generate_onepager.py --days 365
# Shows ALL 155 events (150 old + 5 new) from last year
# Doesn't matter when research was performed
```

## Troubleshooting

### "Why am I getting 0 events?"

**Check 1:** Is the company already researched today?
```bash
python -c "
from database.schema import get_database
db = get_database()
company = db['companies'].find_one({'name': 'Cohere'})
print(f'Last researched: {company.get(\"last_researched_date\")}')
"
```

If it shows today's date, that's why! No new news since this morning.

**Check 2:** Are there events in the database?
```bash
python -c "
from database.schema import get_database
db = get_database()
count = db['news_events'].count_documents({})
print(f'Total events in database: {count}')
"
```

**Solution:** Reset research dates to force full re-research:
```bash
# See "Resetting Research Dates" section above
```

### "Reports are empty but database has events"

Check the date range:
```bash
python -c "
from database.schema import get_database
from datetime import datetime, timedelta
db = get_database()

# Get date range of events
oldest = db['news_events'].find().sort('published_date', 1).limit(1)
newest = db['news_events'].find().sort('published_date', -1).limit(1)

for event in oldest:
    print(f'Oldest event: {event.get(\"published_date\")}')
for event in newest:
    print(f'Newest event: {event.get(\"published_date\")}')
"
```

Adjust your report date range accordingly.

## Best Practices

1. **Initial setup:** Use `--days 1825` to get full history
2. **Regular updates:** Run weekly/monthly without `--days` (uses incremental)
3. **Reports:** Generate anytime with appropriate `--days` for date range
4. **Monitoring:** Check logs for API errors or validation failures
5. **Quality:** Review a sample of discovered events to ensure accuracy

## Architecture Note

This incremental approach is **cost-efficient** and **rate-limit friendly**:
- Initial research: 48 companies × 1 call = 48 API calls
- Weekly updates: 48 companies × 1 call = 48 API calls (but faster, only recent news)
- Without incremental: Would need 48 calls every time even for old news
- Savings: ~75% fewer tokens over time

The system is designed to **balance completeness with efficiency**.
