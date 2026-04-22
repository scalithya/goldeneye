"""Research script for first 15 companies using Tavily + OpenAI."""

import sys
import logging
from datetime import datetime

sys.path.insert(0, '.')

from database.operations import get_all_companies
from update_company_news import research_single_company

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    handlers=[
        logging.FileHandler(f"research_15companies_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

def main():
    # Get all companies
    companies = get_all_companies()
    logger.info(f"Total companies in database: {len(companies)}")

    # Select first 15
    target_companies = companies[:15]
    logger.info(f"Researching first 15 companies...")

    results = []
    for i, company in enumerate(target_companies, 1):
        company_name = company.get('name', 'Unknown')
        logger.info(f"\n{'='*80}")
        logger.info(f"[{i}/15] Researching: {company_name}")
        logger.info(f"{'='*80}")

        try:
            events_count = research_single_company(company, days_back=2109)  # ~5 years
            results.append({
                'company': company_name,
                'events_found': events_count,
                'status': 'success'
            })
            logger.info(f"✓ Completed {company_name}: {events_count} events saved")
        except Exception as e:
            logger.error(f"✗ Error researching {company_name}: {e}")
            results.append({
                'company': company_name,
                'events_found': 0,
                'status': 'failed',
                'error': str(e)
            })

    # Summary
    logger.info(f"\n{'='*80}")
    logger.info("RESEARCH SUMMARY")
    logger.info(f"{'='*80}")

    total_events = sum(r['events_found'] for r in results)
    successful = sum(1 for r in results if r['status'] == 'success')
    failed = sum(1 for r in results if r['status'] == 'failed')

    logger.info(f"Companies processed: {len(results)}")
    logger.info(f"Successful: {successful}")
    logger.info(f"Failed: {failed}")
    logger.info(f"Total events saved: {total_events}")

    logger.info("\nPer-company results:")
    for r in results:
        status_icon = '✓' if r['status'] == 'success' else '✗'
        logger.info(f"  {status_icon} {r['company']}: {r['events_found']} events")
        if r.get('error'):
            logger.info(f"      Error: {r['error']}")

if __name__ == "__main__":
    main()
