#!/usr/bin/env python3
"""Generate comprehensive report from research cycle results."""

import sys
import os
from datetime import datetime, timedelta
from collections import defaultdict, Counter

# Add the parent directory to the path so we can import our modules
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database.operations import (
    get_all_companies,
    get_latest_run_log,
    generate_report as db_generate_report,
    _get_collection
)

def get_articles_by_run(run_id=None):
    """Get all articles, optionally filtered by run_id."""
    articles_collection = _get_collection("news_articles")
    
    query = {}
    if run_id:
        from database.operations import _ensure_object_id
        query["run_id"] = _ensure_object_id(run_id, "run_id")
    
    try:
        cursor = articles_collection.find(query).sort("published_date", -1)
        return list(cursor)
    except Exception as e:
        print(f"Error fetching articles: {e}")
        return []

def generate_executive_summary(companies, articles, run_log):
    """Generate executive summary of the research cycle."""
    
    total_companies = len(companies)
    total_articles = len(articles)
    
    # Calculate event types
    event_types = Counter(article.get('event_type', 'other') for article in articles)
    
    # Calculate significance scores
    significance_scores = [article.get('significance_score', 0) for article in articles if article.get('significance_score')]
    avg_significance = sum(significance_scores) / len(significance_scores) if significance_scores else 0
    
    # High significance events (score >= 70)
    high_significance_events = [a for a in articles if a.get('significance_score', 0) >= 70]
    
    # Calculate funding totals
    funding_events = [a for a in articles if a.get('event_type') == 'funding']
    total_funding = sum(a.get('amount_cad', 0) or 0 for a in funding_events)
    
    summary = f"""
# COMPANY NEWS MONITOR - EXECUTIVE SUMMARY
**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Run ID:** {run_log.get('_id', 'N/A')}

## KEY METRICS
- **Companies Analyzed:** {total_companies}
- **Total Events Found:** {total_articles}
- **Average Significance Score:** {avg_significance:.1f}/100
- **High-Impact Events:** {len(high_significance_events)} (score ≥ 70)
- **Total Funding Tracked:** ${total_funding:,.0f} CAD

## EVENT BREAKDOWN
"""
    
    for event_type, count in event_types.most_common():
        percentage = (count / total_articles * 100) if total_articles > 0 else 0
        summary += f"- **{event_type.title()}:** {count} events ({percentage:.1f}%)\n"
    
    return summary

def generate_funding_analysis(articles):
    """Generate funding analysis section."""
    
    funding_events = [a for a in articles if a.get('event_type') == 'funding']
    
    if not funding_events:
        return "\n## FUNDING ANALYSIS\nNo funding events found in this cycle.\n"
    
    # Sort by amount
    funding_events.sort(key=lambda x: x.get('amount_cad', 0) or 0, reverse=True)
    
    analysis = "\n## FUNDING ANALYSIS\n"
    
    total_funding = sum(a.get('amount_cad', 0) or 0 for a in funding_events)
    avg_round_size = total_funding / len(funding_events)
    
    analysis += f"**Total Funding:** ${total_funding:,.0f} CAD\n"
    analysis += f"**Average Round Size:** ${avg_round_size:,.0f} CAD\n"
    analysis += f"**Number of Rounds:** {len(funding_events)}\n\n"
    
    analysis += "### TOP FUNDING ROUNDS\n"
    
    for i, event in enumerate(funding_events[:10], 1):
        company_name = get_company_name_by_id(event.get('company_id'))
        amount = event.get('amount_cad', 0) or 0
        title = event.get('title', 'Unknown funding event')
        source = event.get('source', 'Unknown')
        url = event.get('url', '')
        date = event.get('published_date')
        date_str = date.strftime('%Y-%m-%d') if date else 'Unknown date'
        
        # Get round details
        details = event.get('details', {})
        round_type = details.get('round', 'Funding')
        investors = details.get('investors', [])
        investor_str = ', '.join(investors[:3]) if investors else 'Undisclosed'
        
        # Format with URL
        analysis += f"{i}. **{company_name}** — **${amount/1_000_000:.1f}M {round_type}** ({investor_str}) — {date_str}\n"
        if url:
            analysis += f"   → [{source}]({url})\n"
        else:
            analysis += f"   → {source} (URL not available)\n"
        analysis += f"   *{title}*\n\n"
    
    return analysis

def generate_partnership_analysis(articles):
    """Generate partnership analysis section."""
    
    partnership_events = [a for a in articles if a.get('event_type') == 'partnership']
    
    if not partnership_events:
        return "\n## PARTNERSHIP ANALYSIS\nNo partnership events found in this cycle.\n"
    
    analysis = "\n## PARTNERSHIP ANALYSIS\n"
    analysis += f"**Total Partnerships:** {len(partnership_events)}\n\n"
    
    # Extract partners from details
    all_partners = []
    for event in partnership_events:
        details = event.get('details', {})
        partners = details.get('partners', [])
        if isinstance(partners, str):
            partners = [partners]
        all_partners.extend(partners)
    
    partner_counts = Counter(all_partners)
    
    if partner_counts:
        analysis += "### MOST ACTIVE PARTNERS\n"
        for partner, count in partner_counts.most_common(5):
            analysis += f"- **{partner}:** {count} partnerships\n"
        analysis += "\n"
    
    analysis += "### RECENT PARTNERSHIPS\n"
    for event in partnership_events[:10]:
        company_name = get_company_name_by_id(event.get('company_id'))
        title = event.get('title', 'Partnership announcement')
        source = event.get('source', 'Unknown')
        url = event.get('url', '')
        date = event.get('published_date')
        date_str = date.strftime('%Y-%m-%d') if date else 'Unknown date'
        
        # Get partner details
        details = event.get('details', {})
        partners = details.get('partners', [])
        partner_str = ' × '.join(partners) if partners else ''
        
        if partner_str:
            analysis += f"- **{company_name} × {partner_str}** — {date_str}\n"
        else:
            analysis += f"- **{company_name}** — {title} — {date_str}\n"
        
        if url:
            analysis += f"  → [{source}]({url})\n"
        else:
            analysis += f"  → {source} (URL not available)\n"
    
    return analysis

def generate_company_spotlight(companies, articles):
    """Generate company spotlight section."""
    
    # Group articles by company
    articles_by_company = defaultdict(list)
    for article in articles:
        company_id = article.get('company_id')
        if company_id:
            articles_by_company[company_id].append(article)
    
    # Calculate activity scores for each company
    company_scores = []
    for company in companies:
        company_id = company['_id']
        company_articles = articles_by_company.get(company_id, [])
        
        if company_articles:
            # Calculate total significance
            total_significance = sum(a.get('significance_score', 0) for a in company_articles)
            avg_significance = total_significance / len(company_articles)
            
            # Calculate funding amount
            funding_amount = sum(
                a.get('amount_cad', 0) or 0 
                for a in company_articles 
                if a.get('event_type') == 'funding'
            )
            
            activity_score = len(company_articles) * avg_significance + (funding_amount / 1000000)
            
            company_scores.append({
                'company': company,
                'articles': company_articles,
                'activity_score': activity_score,
                'funding_amount': funding_amount,
                'avg_significance': avg_significance
            })
    
    # Sort by activity score
    company_scores.sort(key=lambda x: x['activity_score'], reverse=True)
    
    spotlight = "\n## COMPANY SPOTLIGHT\n"
    spotlight += "Companies ranked by activity and significance of recent events.\n\n"
    
    for i, data in enumerate(company_scores[:10], 1):
        company = data['company']
        articles = data['articles']
        funding = data['funding_amount']
        
        spotlight += f"### {i}. {company['name']}\n"
        spotlight += f"**Website:** {company.get('website', 'N/A')}\n"
        spotlight += f"**Description:** {company.get('description', 'N/A')[:150]}...\n"
        spotlight += f"**Recent Events:** {len(articles)}\n"
        spotlight += f"**Avg Significance Score:** {data['avg_significance']:.1f}/100\n"
        
        if funding > 0:
            spotlight += f"**Funding Raised:** ${funding:,.0f} CAD\n"
        
        spotlight += f"**Activity Score:** {data['activity_score']:.1f}\n\n"
        
        spotlight += "**Recent Activity:**\n"
        for article in articles[:5]:
            event_type = article.get('event_type', 'other').title()
            title = article.get('title', 'Unknown event')
            score = article.get('significance_score', 0)
            date = article.get('published_date')
            date_str = date.strftime('%Y-%m-%d') if date else 'Unknown'
            url = article.get('url', '')
            source = article.get('source', 'Unknown')
            
            spotlight += f"- **[{score}]** [{event_type}] {title} ({date_str})\n"
            if url:
                spotlight += f"  → [{source}]({url})\n"
        
        spotlight += "\n"
    
    return spotlight

def generate_market_insights(articles):
    """Generate market insights section."""
    
    insights = "\n## MARKET INSIGHTS\n"
    
    # Time-based analysis
    recent_events = [a for a in articles if a.get('published_date')]
    if recent_events:
        # Sort by date
        recent_events.sort(key=lambda x: x['published_date'], reverse=True)
        
        # Events in last 30 days
        from database.operations import _utc_now, _normalize_datetime
        thirty_days_ago = _utc_now() - timedelta(days=30)
        recent_count = len([
            a for a in recent_events 
            if _normalize_datetime(a['published_date']) >= thirty_days_ago
        ])
        
        insights += f"**Recent Activity (Last 30 Days):** {recent_count} events\n"
    
    # Tag analysis
    all_tags = []
    for article in articles:
        tags = article.get('tags', [])
        if isinstance(tags, list):
            all_tags.extend(tags)
    
    tag_counts = Counter(all_tags)
    
    if tag_counts:
        insights += "\n### TRENDING THEMES\n"
        for tag, count in tag_counts.most_common(10):
            insights += f"- **{tag}:** {count} mentions\n"
    
    # Market signals
    insights += "\n### MARKET SIGNALS\n"
    strong_signals = [a for a in articles if a.get('market_signal') == 'strong']
    moderate_signals = [a for a in articles if a.get('market_signal') == 'moderate']
    weak_signals = [a for a in articles if a.get('market_signal') == 'weak']
    
    insights += f"- **Strong Signals:** {len(strong_signals)} events\n"
    insights += f"- **Moderate Signals:** {len(moderate_signals)} events\n"
    insights += f"- **Weak Signals:** {len(weak_signals)} events\n"
    
    return insights

def generate_high_impact_events(articles):
    """Generate section for high-impact events with full details."""
    
    high_impact = [a for a in articles if a.get('significance_score', 0) >= 70]
    
    if not high_impact:
        return "\n## HIGH-IMPACT EVENTS\nNo high-impact events (score ≥ 70) found in this cycle.\n"
    
    # Sort by significance score
    high_impact.sort(key=lambda x: x.get('significance_score', 0), reverse=True)
    
    section = "\n## HIGH-IMPACT EVENTS (Score ≥ 70)\n"
    section += f"Found {len(high_impact)} high-impact events.\n\n"
    
    for article in high_impact:
        company_name = get_company_name_by_id(article.get('company_id'))
        score = article.get('significance_score', 0)
        title = article.get('title', 'Unknown event')
        event_type = article.get('event_type', 'other').title()
        date = article.get('published_date')
        date_str = date.strftime('%Y-%m-%d') if date else 'Unknown date'
        url = article.get('url', '')
        source = article.get('source', 'Unknown')
        reasoning = article.get('analysis_reasoning', 'No analysis available')
        market_signal = article.get('market_signal', 'unknown').title()
        
        section += f"### [{score}/100] {company_name} — {title}\n"
        section += f"**Type:** {event_type} | **Date:** {date_str} | **Signal:** {market_signal}\n"
        
        if url:
            section += f"**Source:** [{source}]({url})\n\n"
        else:
            section += f"**Source:** {source} (URL not available)\n\n"
        
        section += f"**Analysis:** {reasoning}\n\n"
        
        # Add specific details based on event type
        details = article.get('details', {})
        if article.get('event_type') == 'funding' and article.get('amount_cad'):
            amount = article.get('amount_cad', 0)
            round_type = details.get('round', 'Unknown')
            investors = details.get('investors', [])
            section += f"**Funding Details:** ${amount/1_000_000:.1f}M {round_type}\n"
            if investors:
                section += f"**Investors:** {', '.join(investors)}\n"
            section += "\n"
        elif article.get('event_type') == 'partnership':
            partners = details.get('partners', [])
            if partners:
                section += f"**Partners:** {', '.join(partners)}\n\n"
        
        section += "---\n\n"
    
    return section

def get_company_name_by_id(company_id):
    """Get company name by ID."""
    if not company_id:
        return "Unknown Company"
    
    companies_collection = _get_collection("companies")
    try:
        from database.operations import _ensure_object_id
        object_id = _ensure_object_id(company_id, "company_id")
        company = companies_collection.find_one({"_id": object_id})
        return company.get('name', 'Unknown Company') if company else 'Unknown Company'
    except:
        return "Unknown Company"

def generate_data_quality_report(articles):
    """Generate section showing data quality metrics."""
    
    section = "\n## DATA QUALITY METRICS\n"
    
    total = len(articles)
    if total == 0:
        section += "No articles to analyze.\n"
        return section
    
    # Count articles with URLs
    with_urls = len([a for a in articles if a.get('url') and a.get('url').startswith('http')])
    
    # Count articles with dates
    with_dates = len([a for a in articles if a.get('published_date')])
    
    # Count articles with significance scores
    with_scores = len([a for a in articles if a.get('significance_score')])
    
    # Count articles with analysis reasoning
    with_reasoning = len([a for a in articles if a.get('analysis_reasoning')])
    
    section += f"**Total Events:** {total}\n"
    section += f"**Events with Source URLs:** {with_urls} ({with_urls/total*100:.1f}%)\n"
    section += f"**Events with Dates:** {with_dates} ({with_dates/total*100:.1f}%)\n"
    section += f"**Events with Scores:** {with_scores} ({with_scores/total*100:.1f}%)\n"
    section += f"**Events with Analysis:** {with_reasoning} ({with_reasoning/total*100:.1f}%)\n\n"
    
    # Identify events missing URLs
    missing_urls = [a for a in articles if not a.get('url') or not a.get('url').startswith('http')]
    if missing_urls:
        section += f"**⚠️ WARNING:** {len(missing_urls)} events missing valid source URLs:\n"
        for article in missing_urls[:5]:
            company_name = get_company_name_by_id(article.get('company_id'))
            title = article.get('title', 'Unknown')[:60]
            section += f"- {company_name}: {title}...\n"
        if len(missing_urls) > 5:
            section += f"- ... and {len(missing_urls) - 5} more\n"
        section += "\n"
    
    return section

def generate_comprehensive_report(run_id=None):
    """Generate a comprehensive report."""
    
    print("Generating comprehensive report...")
    
    # Get data
    companies = get_all_companies()
    articles = get_articles_by_run(run_id)
    run_log = get_latest_run_log()
    
    print(f"Found {len(companies)} companies and {len(articles)} articles")
    
    if run_id and run_log and str(run_log.get('_id')) != run_id:
        print(f"Warning: Requested run_id {run_id} doesn't match latest run {run_log.get('_id')}")
    
    # Build report sections
    report = ""
    report += generate_executive_summary(companies, articles, run_log or {})
    report += generate_funding_analysis(articles)
    report += generate_partnership_analysis(articles)
    report += generate_high_impact_events(articles)
    report += generate_company_spotlight(companies, articles)
    report += generate_market_insights(articles)
    report += generate_data_quality_report(articles)
    
    # Add raw data summary
    report += "\n## RAW DATA SUMMARY\n"
    report += f"- **Database Companies:** {len(companies)}\n"
    report += f"- **Database Articles:** {len(articles)}\n"
    
    if run_log:
        report += f"- **Run Status:** {run_log.get('status', 'unknown')}\n"
        report += f"- **Run Date:** {run_log.get('run_date', 'unknown')}\n"
        if run_log.get('end_date'):
            report += f"- **End Date:** {run_log.get('end_date')}\n"
    
    report += "\n---\n"
    report += "*Report generated by Company News Monitor*\n"
    
    return report

def save_report_to_file(report, filename=None):
    """Save report to file."""
    if not filename:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"reports/company_news_report_{timestamp}.md"
    
    # Create reports directory if it doesn't exist
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    
    with open(filename, 'w', encoding='utf-8') as f:
        f.write(report)
    
    return filename

def main():
    """Main function."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Generate comprehensive report")
    parser.add_argument("--run-id", help="Specific run ID to report on")
    parser.add_argument("--output", help="Output file path")
    parser.add_argument("--print", action="store_true", help="Print report to console")
    
    args = parser.parse_args()
    
    try:
        # Generate report
        report = generate_comprehensive_report(args.run_id)
        
        # Save to file
        output_file = save_report_to_file(report, args.output)
        print(f"Report saved to: {output_file}")
        
        # Print to console if requested
        if args.print:
            print("\n" + "="*60)
            print(report)
            print("="*60)
        
    except Exception as e:
        print(f"Error generating report: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()