"""Query research data for all companies in the database."""

from database.schema import get_collections
from datetime import datetime

def main():
    collections = get_collections()

    # Get all companies
    companies = list(collections["companies"].find({}))

    print(f"\n{'='*80}")
    print(f"RESEARCH STATUS FOR ALL COMPANIES")
    print(f"{'='*80}\n")

    for company in companies:
        company_name = company.get("name", "Unknown")
        company_id = company.get("_id")

        # Get news articles for this company
        articles = list(collections["news_articles"].find(
            {"company_id": company_id}
        ).sort("published_date", -1))

        print(f"\n{'-'*80}")
        print(f"Company: {company_name}")
        print(f"{'-'*80}")
        print(f"Company ID: {company_id}")
        print(f"Last Checked: {company.get('last_checked', 'Never')}")
        print(f"Last Researched: {company.get('last_researched_date', 'Never')}")
        print(f"Total News Articles: {len(articles)}")

        if articles:
            print(f"\nRecent Articles:")
            for i, article in enumerate(articles[:5], 1):  # Show top 5
                title = article.get("title", "No title")
                published = article.get("published_date", "Unknown date")
                url = article.get("url", "No URL")
                print(f"  {i}. {title}")
                print(f"     Published: {published}")
                print(f"     URL: {url[:80]}..." if len(url) > 80 else f"     URL: {url}")

            if len(articles) > 5:
                print(f"\n  ... and {len(articles) - 5} more articles")
        else:
            print("\nNo articles found for this company.")

    print(f"\n{'='*80}")
    print(f"SUMMARY")
    print(f"{'='*80}")
    print(f"Total Companies: {len(companies)}")

    total_articles = collections["news_articles"].count_documents({})
    print(f"Total Articles: {total_articles}")

    # Get run logs
    run_logs = list(collections["run_logs"].find({}).sort("run_date", -1).limit(5))
    if run_logs:
        print(f"\nRecent Research Runs:")
        for log in run_logs:
            run_date = log.get("run_date", "Unknown")
            status = log.get("status", "Unknown")
            companies_processed = log.get("companies_processed", 0)
            print(f"  - {run_date}: Status={status}, Companies={companies_processed}")

    print(f"\n{'='*80}\n")

if __name__ == "__main__":
    main()
