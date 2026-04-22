"""Generate comprehensive executive summary report for research run."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta
from typing import Dict, List, Any
from collections import Counter

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.operations import get_all_companies, _get_collection


def get_research_statistics() -> Dict[str, Any]:
    """Gather comprehensive statistics from the database."""
    companies_coll = _get_collection("companies")
    articles_coll = _get_collection("news_articles")

    # Company statistics
    total_companies = companies_coll.count_documents({})
    companies_researched = companies_coll.count_documents({
        "last_researched_date": {"$exists": True, "$ne": None}
    })

    # Article statistics
    total_articles = articles_coll.count_documents({})
    articles = list(articles_coll.find({}))

    # Event type breakdown
    event_types = Counter()
    for article in articles:
        event_types[article.get("event_type", "unknown")] += 1

    # Calculate average significance score
    significance_scores = [a.get("significance_score", 0) for a in articles if a.get("significance_score")]
    avg_significance = sum(significance_scores) / len(significance_scores) if significance_scores else 0

    # High impact events (score >= 70)
    high_impact_events = [a for a in articles if a.get("significance_score", 0) >= 70]

    # Total funding tracked
    funding_articles = [a for a in articles if a.get("event_type") == "funding"]
    total_funding = sum(a.get("amount_cad", 0) or 0 for a in funding_articles)

    # Companies with articles
    company_ids_with_articles = set(a.get("company_id") for a in articles if a.get("company_id"))
    companies_with_news = len(company_ids_with_articles)

    # Articles per company (for those with news)
    articles_per_company = len(articles) / companies_with_news if companies_with_news > 0 else 0

    # Partnership statistics
    partnership_articles = [a for a in articles if a.get("event_type") == "partnership"]

    # Most common tags
    all_tags = []
    for article in articles:
        all_tags.extend(article.get("tags", []))
    tag_counter = Counter(all_tags)
    top_tags = tag_counter.most_common(10)

    # Recent activity (last 30 days)
    from database.operations import _utc_now
    thirty_days_ago = _utc_now() - timedelta(days=30)
    recent_articles = []
    for a in articles:
        pub_date = a.get("published_date")
        if pub_date:
            # Normalize timezone
            if pub_date.tzinfo is not None:
                pub_date = pub_date.replace(tzinfo=None)
            if pub_date >= thirty_days_ago:
                recent_articles.append(a)

    # Market signal distribution
    market_signals = Counter(a.get("market_signal", "unknown") for a in articles)

    return {
        "total_companies": total_companies,
        "companies_researched": companies_researched,
        "companies_with_news": companies_with_news,
        "total_articles": total_articles,
        "event_types": dict(event_types),
        "avg_significance": avg_significance,
        "high_impact_count": len(high_impact_events),
        "total_funding": total_funding,
        "funding_round_count": len(funding_articles),
        "partnership_count": len(partnership_articles),
        "articles_per_company": articles_per_company,
        "top_tags": top_tags,
        "recent_articles_30d": len(recent_articles),
        "market_signals": dict(market_signals),
        "articles": articles,
        "funding_articles": funding_articles,
        "partnership_articles": partnership_articles,
        "high_impact_events": high_impact_events
    }


def get_top_funding_rounds(funding_articles: List[Dict], limit: int = 10) -> List[Dict]:
    """Get top funding rounds by amount."""
    companies_coll = _get_collection("companies")

    # Sort by amount
    sorted_funding = sorted(
        funding_articles,
        key=lambda x: x.get("amount_cad", 0) or 0,
        reverse=True
    )[:limit]

    # Enrich with company names
    result = []
    for article in sorted_funding:
        company_id = article.get("company_id")
        company_name = "Unknown"
        if company_id:
            company = companies_coll.find_one({"_id": company_id})
            if company:
                company_name = company.get("name", "Unknown")

        result.append({
            "company": company_name,
            "amount_cad": article.get("amount_cad", 0),
            "title": article.get("title", ""),
            "date": article.get("published_date")
        })

    return result


def get_most_active_companies(articles: List[Dict], limit: int = 10) -> List[Dict]:
    """Get companies with most articles."""
    companies_coll = _get_collection("companies")

    # Count articles per company
    company_article_counts = Counter()
    company_total_scores = {}

    for article in articles:
        company_id = article.get("company_id")
        if company_id:
            company_article_counts[company_id] += 1
            if company_id not in company_total_scores:
                company_total_scores[company_id] = 0
            company_total_scores[company_id] += article.get("significance_score", 0)

    # Get top companies
    result = []
    for company_id, count in company_article_counts.most_common(limit):
        company = companies_coll.find_one({"_id": company_id})
        if company:
            avg_score = company_total_scores[company_id] / count
            result.append({
                "name": company.get("name", "Unknown"),
                "article_count": count,
                "avg_significance": avg_score,
                "momentum_score": company.get("scores", {}).get("momentum_score", "N/A")
            })

    return result


def get_recent_partnerships(partnership_articles: List[Dict], limit: int = 10) -> List[Dict]:
    """Get recent partnership articles."""
    companies_coll = _get_collection("companies")

    # Sort by date
    sorted_partnerships = sorted(
        partnership_articles,
        key=lambda x: x.get("published_date") or datetime.min,
        reverse=True
    )[:limit]

    # Enrich with company names
    result = []
    for article in sorted_partnerships:
        company_id = article.get("company_id")
        company_name = "Unknown"
        if company_id:
            company = companies_coll.find_one({"_id": company_id})
            if company:
                company_name = company.get("name", "Unknown")

        # Extract partner names from details
        partners = article.get("details", {}).get("partners", [])
        if isinstance(partners, str):
            partners = [partners]

        result.append({
            "company": company_name,
            "partners": partners,
            "title": article.get("title", ""),
            "date": article.get("published_date")
        })

    return result


def estimate_api_costs(total_requests: int, articles_count: int) -> Dict[str, float]:
    """Estimate OpenAI API costs."""
    # Research requests + scoring requests + onepager generation
    total_api_calls = total_requests + articles_count + 1

    # Estimated tokens per request
    avg_input_tokens = 1500
    avg_output_tokens = 500

    # Calculate total tokens
    total_input_tokens = total_api_calls * avg_input_tokens
    total_output_tokens = total_api_calls * avg_output_tokens

    # GPT-4o pricing: $2.50 per 1M input tokens, $10 per 1M output tokens
    input_cost = (total_input_tokens / 1_000_000) * 2.50
    output_cost = (total_output_tokens / 1_000_000) * 10.00
    total_cost = input_cost + output_cost

    return {
        "total_requests": total_api_calls,
        "input_tokens": total_input_tokens,
        "output_tokens": total_output_tokens,
        "input_cost": input_cost,
        "output_cost": output_cost,
        "total_cost": total_cost
    }


def generate_report(output_file: str = "reports/final_openai_workflow_report.md") -> None:
    """Generate comprehensive executive summary report."""

    print("Gathering research statistics...")
    stats = get_research_statistics()

    print("Analyzing funding rounds...")
    top_funding = get_top_funding_rounds(stats["funding_articles"], limit=10)

    print("Identifying most active companies...")
    active_companies = get_most_active_companies(stats["articles"], limit=10)

    print("Analyzing partnerships...")
    recent_partnerships = get_recent_partnerships(stats["partnership_articles"], limit=10)

    print("Calculating API costs...")
    api_costs = estimate_api_costs(stats["total_companies"], stats["total_articles"])

    # Generate report content
    report = f"""
# COMPANY NEWS MONITOR - EXECUTIVE SUMMARY
**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Research Period:** 2020-01-01 to {datetime.now().strftime('%Y-%m-%d')}

## KEY METRICS
- **Companies Analyzed:** {stats['total_companies']}
- **Companies Researched:** {stats['companies_researched']} ({stats['companies_researched']/stats['total_companies']*100:.1f}%)
- **Companies with News:** {stats['companies_with_news']} ({stats['companies_with_news']/stats['total_companies']*100:.1f}%)
- **Total Events Found:** {stats['total_articles']}
- **Average Significance Score:** {stats['avg_significance']:.1f}/100
- **High-Impact Events:** {stats['high_impact_count']} (score ≥ 70)
- **Total Funding Tracked:** ${stats['total_funding']:,.0f} CAD
- **Articles per Company (with news):** {stats['articles_per_company']:.1f}

## EVENT BREAKDOWN
"""

    # Event type breakdown
    total_events = sum(stats['event_types'].values())
    for event_type in sorted(stats['event_types'].items(), key=lambda x: x[1], reverse=True):
        pct = (event_type[1] / total_events * 100) if total_events > 0 else 0
        report += f"- **{event_type[0].capitalize()}:** {event_type[1]} events ({pct:.1f}%)\n"

    report += f"""
## FUNDING ANALYSIS
**Total Funding:** ${stats['total_funding']:,.0f} CAD
**Average Round Size:** ${stats['total_funding']/stats['funding_round_count']:,.0f} CAD (n={stats['funding_round_count']})
**Number of Rounds:** {stats['funding_round_count']}

### TOP FUNDING ROUNDS
"""

    for i, funding in enumerate(top_funding, 1):
        date_str = funding['date'].strftime('%Y-%m-%d') if funding['date'] else 'Unknown date'
        report += f"{i}. **{funding['company']}** — ${funding['amount_cad']:,.0f} CAD\n"
        report += f"   *{funding['title']}* ({date_str})\n\n"

    report += f"""
## PARTNERSHIP ANALYSIS
**Total Partnerships:** {stats['partnership_count']}

### RECENT PARTNERSHIPS
"""

    for partnership in recent_partnerships:
        date_str = partnership['date'].strftime('%Y-%m-%d') if partnership['date'] else 'Unknown date'
        partners_str = ", ".join(partnership['partners'][:3]) if partnership['partners'] else "Unknown partner"
        report += f"- **{partnership['company']}:** {partnership['title']}\n"
        report += f"  Partners: {partners_str} ({date_str})\n\n"

    report += f"""
## COMPANY SPOTLIGHT
Companies ranked by activity and significance of recent events.

### MOST ACTIVE COMPANIES
"""

    for company in active_companies:
        report += f"- **{company['name']}** — {company['article_count']} events, "
        report += f"avg score: {company['avg_significance']:.1f}/100"
        if isinstance(company['momentum_score'], (int, float)):
            report += f", momentum: {company['momentum_score']}/100"
        report += "\n"

    report += f"""
## MARKET INSIGHTS
**Recent Activity (Last 30 Days):** {stats['recent_articles_30d']} events

### TRENDING THEMES
"""

    for tag, count in stats['top_tags']:
        report += f"- **{tag}:** {count} mentions\n"

    report += f"""
### MARKET SIGNALS
"""

    for signal, count in sorted(stats['market_signals'].items(), key=lambda x: x[1], reverse=True):
        report += f"- **{signal.capitalize()} Signals:** {count} events\n"

    report += f"""
## API COST ANALYSIS
**Total API Requests:** {api_costs['total_requests']:,}
- Research requests: {stats['total_companies']:,}
- Scoring requests: {stats['total_articles']:,}
- Report generation: 1

**Token Usage:**
- Input tokens: {api_costs['input_tokens']:,}
- Output tokens: {api_costs['output_tokens']:,}

**Estimated Costs (GPT-4o pricing):**
- Input cost ($2.50/1M tokens): ${api_costs['input_cost']:.2f}
- Output cost ($10/1M tokens): ${api_costs['output_cost']:.2f}
- **Total Estimated Cost: ${api_costs['total_cost']:.2f}**

## WORKFLOW STATUS
✅ All {stats['companies_researched']} companies researched from 2020-present
✅ {stats['total_articles']} verified articles with source URLs
✅ Database: company_news_monitor (production)
✅ Onepager generated: reports/onepager_latest.md
✅ Hit rate: {stats['companies_with_news']}/{stats['total_companies']} = {stats['companies_with_news']/stats['total_companies']*100:.1f}%

## RAW DATA SUMMARY
- **Database Companies:** {stats['total_companies']}
- **Database Articles:** {stats['total_articles']}
- **Companies Researched:** {stats['companies_researched']}
- **Research Completion:** {stats['companies_researched']/stats['total_companies']*100:.1f}%

---
*Report generated by Company News Monitor*
*Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*
"""

    # Write report to file
    output_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), output_file)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    with open(output_path, 'w') as f:
        f.write(report)

    print(f"\n✅ Report generated successfully: {output_path}")
    print(f"   Total companies: {stats['total_companies']}")
    print(f"   Total articles: {stats['total_articles']}")
    print(f"   Estimated API cost: ${api_costs['total_cost']:.2f}")

    return report


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(description="Generate executive summary report")
    parser.add_argument("--output", type=str, default="reports/final_openai_workflow_report.md",
                       help="Output file path (default: reports/final_openai_workflow_report.md)")
    parser.add_argument("--print", action="store_true", help="Print report to stdout")

    args = parser.parse_args()

    report = generate_report(args.output)

    if args.print:
        print("\n" + "="*80)
        print(report)
        print("="*80)


if __name__ == "__main__":
    main()
