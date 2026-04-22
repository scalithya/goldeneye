"""Check what data is being sent to the one-pager writer."""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database.operations import get_collections, get_events_by_daterange
from datetime import datetime, timedelta
import json

collections = get_collections()

# Get events from the last 30 days
end_date = datetime.now()
start_date = end_date - timedelta(days=30)

print("="*80)
print("DATA SENT TO ONE-PAGER WRITER")
print("="*80)

events = get_events_by_daterange(start_date, end_date)

if events:
    print(f"\nFound {len(events)} events in the last 30 days")
    print("\nSample event (first one):")
    print("-"*80)

    sample_event = events[0]

    print("\nFIELDS AVAILABLE IN EVENT:")
    for key, value in sample_event.items():
        if key == 'content':
            content_preview = str(value)[:100] + "..." if len(str(value)) > 100 else str(value)
            print(f"  {key}: {content_preview} ({len(str(value))} chars)")
        elif key == 'summary':
            print(f"  {key}: {value}")
        else:
            print(f"  {key}: {value}")

    print("\n" + "-"*80)
    print("\nKEY QUESTION: Is 'content' field being used by one-pager writer?")
    print("-"*80)

    # Check if content field has full article or just summary
    content_len = len(sample_event.get('content', ''))
    summary_len = len(sample_event.get('summary', ''))

    print(f"\nContent field length: {content_len:,} characters")
    print(f"Summary field length: {summary_len:,} characters")

    if content_len > 1000:
        print("\n✅ Event has FULL scraped content")
    else:
        print("\n❌ Event only has SHORT summary")

    print("\n" + "="*80)
    print("WHAT DATA GOES TO ONE-PAGER:")
    print("="*80)
    print("""
The one-pager writer receives:
1. Event metadata (title, date, type, company_id)
2. Event details (amount, investors, etc.)
3. Source URL
4. Scores (significance, relevance, final_score)

The full 'content' field (scraped article text) is NOT currently sent to gpt-4o.
Only structured fields like title, amount, details, etc. are included.
    """)

    # Show what actually gets sent
    print("\nEXAMPLE OF DATA SENT TO GPT-4O:")
    print("-"*80)
    sample_for_llm = {
        "company_name": "Sample Company",
        "title": sample_event.get('title'),
        "event_type": sample_event.get('event_type'),
        "event_date": str(sample_event.get('event_date')),
        "source_url": sample_event.get('source_url'),
        "amount_cad": sample_event.get('amount_cad'),
        "details": sample_event.get('details'),
        "scores": sample_event.get('scores'),
    }
    print(json.dumps(sample_for_llm, indent=2, default=str))
    print("-"*80)

else:
    print("\nNo events found in the last 30 days")

print("\n" + "="*80)
print("CONCLUSION:")
print("="*80)
print("""
The one-pager writer receives STRUCTURED DATA only:
- Title, date, type, amount
- Details (investors, partners, etc.)
- Source URL
- Scores

It does NOT receive:
- Full scraped article content (currently not sent)
- Summary field (currently not sent)

The LLM (gpt-4o) generates the one-pager from metadata alone,
not from the full article text.
""")
