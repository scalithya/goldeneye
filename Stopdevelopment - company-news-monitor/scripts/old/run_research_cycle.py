#!/usr/bin/env python3
"""Run the complete research cycle on imported companies."""

import sys
import os
from datetime import datetime, timedelta
import json
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Add the parent directory to the path so we can import our modules
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database.operations import (
    get_all_companies, 
    save_article, 
    update_company_last_researched_date,
    update_company_scores,
    create_run_log,
    update_run_log
)

def simulate_research_for_company(company, test_mode=True):
    """Simulate research for a company (for testing without API calls)."""
    
    if test_mode:
        # Create simulated news events
        company_name = company['name']
        description = company.get('description', '')
        website = company.get('website', '')
        
        print(f"  Simulating research for {company_name}")
        print(f"  Description: {description[:60]}...")
        print(f"  Website: {website}")
        
        # Create 1-2 simulated events for each company
        events = []
        
        # Simulate a funding event for most companies
        events.append({
                "event_type": "funding",
                "title": f"{company_name} Raises $5M Series A",
                "event_date": (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d'),
                "source_url": f"https://techcrunch.com/{company_name.lower()}-funding",
                "source_name": "TechCrunch",
                "amount_cad": 6500000,
                "details": {
                    "round": "Series A",
                    "investors": ["Canadian Tech Ventures", "AI Growth Fund"],
                    "lead_investor": "Canadian Tech Ventures"
                },
                "summary": f"{company_name} secured Series A funding to expand their platform and accelerate growth in the Canadian market.",
                "tags": ["series-a", "canadian-investors", "growth-funding"]
            })
        
        # Simulate a partnership event for some companies  
        import random
        if random.choice([True, False]):
            events.append({
                "event_type": "partnership",
                "title": f"{company_name} Partners with Microsoft for AI Integration",
                "event_date": (datetime.now() - timedelta(days=15)).strftime('%Y-%m-%d'),
                "source_url": f"https://business.com/{company_name.lower()}-microsoft-partnership",
                "source_name": "Business Wire",
                "amount_cad": None,
                "details": {
                    "partners": ["Microsoft"],
                    "deal_type": "strategic"
                },
                "summary": f"{company_name} announced a strategic partnership with Microsoft to integrate advanced AI capabilities into their platform.",
                "tags": ["partnership", "microsoft", "ai-integration"]
            })
        
        # Simulate analysis scores for each event
        analyzed_events = []
        for event in events:
            analysis = {
                "significance_score": 75 if event["event_type"] == "funding" else 65,
                "reasoning": f"Significant {event['event_type']} event showing strong market validation and growth trajectory.",
                "market_signal": "strong",
                "onepager_worthy": True,
                "tags": event["tags"],
                "relevance_score": 9
            }
            analyzed_events.append((event, analysis))
        
        return analyzed_events
    
    else:
        # This would call the real research function
        # from 2_research.update_company_news import research_single_company
        # return research_single_company(company, days_back=90)
        return []

def save_simulated_events(company_id, analyzed_events):
    """Save simulated events to database."""
    saved_count = 0
    
    for event, analysis in analyzed_events:
        try:
            article_data = {
                "company_id": company_id,
                "title": event.get("title", ""),
                "url": event.get("source_url", ""),
                "source": event.get("source_name", ""),
                "published_date": datetime.fromisoformat(event.get("event_date")),
                "fetched_date": datetime.now(),
                "content": event.get("summary", ""),
                "event_type": event.get("event_type", "other"),
                "amount_cad": event.get("amount_cad"),
                "details": event.get("details", {}),
                "significance_score": analysis.get("significance_score", 0),
                "market_signal": analysis.get("market_signal", "moderate"),
                "tags": analysis.get("tags", []),
                "relevance_score": analysis.get("relevance_score", 5),
                "onepager_worthy": analysis.get("onepager_worthy", False),
                "analysis_reasoning": analysis.get("reasoning", "")
            }
            
            save_article(article_data)
            saved_count += 1
            
        except Exception as e:
            print(f"    Error saving event: {e}")
    
    return saved_count

def run_research_cycle(test_mode=True):
    """Run the complete research cycle."""
    
    print("=" * 60)
    print("STARTING RESEARCH CYCLE")
    print("=" * 60)
    
    if test_mode:
        print("🧪 RUNNING IN TEST MODE (simulated events)")
    else:
        print("🚀 RUNNING LIVE MODE (real OpenAI API calls)")
    
    # Create run log
    run_id = create_run_log({"status": "running"})
    print(f"Created run log: {run_id}")
    
    # Get all companies
    companies = get_all_companies()
    print(f"Found {len(companies)} companies to research")
    
    total_events = 0
    companies_processed = 0
    
    try:
        for i, company in enumerate(companies, 1):
            company_name = company.get("name", "Unknown")
            company_id = company.get("_id")
            
            print(f"\n[{i}/{len(companies)}] Processing {company_name}")
            
            try:
                if test_mode:
                    # Simulate research
                    analyzed_events = simulate_research_for_company(company, test_mode=True)
                    events_count = save_simulated_events(company_id, analyzed_events)
                else:
                    # Real research (would need OpenAI API key)
                    sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '2_research'))
                    from update_company_news import research_single_company
                    events_count = research_single_company(company, days_back=1825)
                
                # Update last researched date
                update_company_last_researched_date(company_id)
                
                # Update company scores
                update_company_scores(company_id)
                
                total_events += events_count
                companies_processed += 1
                
                print(f"  ✓ Found {events_count} events for {company_name}")
                
            except Exception as e:
                print(f"  ❌ Error processing {company_name}: {e}")
        
        # Update run log with completion
        update_run_log(run_id, {
            "status": "completed",
            "end_date": datetime.utcnow(),
            "companies_checked": companies_processed,
            "articles_found": total_events,
            "summary": f"Research cycle completed. Processed {companies_processed} companies, found {total_events} total events."
        })
        
        print(f"\n✅ Research cycle completed successfully!")
        print(f"   Companies processed: {companies_processed}")
        print(f"   Total events found: {total_events}")
        print(f"   Run ID: {run_id}")
        
        return run_id, companies_processed, total_events
        
    except Exception as e:
        # Update run log with error
        update_run_log(run_id, {
            "status": "failed",
            "end_date": datetime.utcnow(),
            "companies_checked": companies_processed,
            "articles_found": total_events,
            "summary": f"Research cycle failed: {str(e)}",
            "errors": [str(e)]
        })
        
        print(f"\n❌ Research cycle failed: {e}")
        raise

def main():
    """Main function."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Run research cycle on companies")
    parser.add_argument("--live", action="store_true", help="Run with real OpenAI API calls (requires API key)")
    args = parser.parse_args()
    
    test_mode = not args.live
    
    if not test_mode:
        # Check if OpenAI API key is available
        import os
        if not os.getenv("OPENAI_API_KEY"):
            print("❌ OPENAI_API_KEY environment variable not set")
            print("   Run with --live only when you have set up your OpenAI API key")
            return
    
    try:
        run_id, companies_processed, total_events = run_research_cycle(test_mode=test_mode)
        
        print(f"\n📊 RESEARCH CYCLE RESULTS:")
        print(f"   Run ID: {run_id}")
        print(f"   Companies: {companies_processed}")
        print(f"   Events: {total_events}")
        print(f"   Mode: {'Test (Simulated)' if test_mode else 'Live (Real API)'}")
        
    except Exception as e:
        print(f"❌ Failed to complete research cycle: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()