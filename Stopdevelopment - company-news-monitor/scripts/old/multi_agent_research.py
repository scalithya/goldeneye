"""Multi-agent research system with parallel web search agents."""

import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List

import openai
from dotenv import load_dotenv

load_dotenv()

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from agents.verification_agent import VerificationAgent
from database.operations import (
    get_all_companies,
    save_article,
    update_company_scores,
    update_company_last_researched_date,
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s [%(name)s] %(message)s',
    handlers=[
        logging.FileHandler(f"multi_agent_research_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

client = openai.OpenAI()


# ============================================================================
# STEP 1: RESEARCH ORCHESTRATOR (generates search queries)
# ============================================================================

ORCHESTRATOR_PROMPT = """You are a research orchestrator for venture intelligence.

Your task: Generate specific web search queries to find company news.

Given a company, generate 5-8 targeted search queries that will find:
1. Recent funding rounds
2. Major partnerships
3. Product launches
4. Leadership changes
5. Acquisitions/exits
6. Government contracts

Return JSON array of search queries:
{
  "search_queries": [
    {
      "query": "Cohere funding round 2024 2025",
      "focus": "funding",
      "priority": "high"
    },
    {
      "query": "Cohere partnership announcement 2024",
      "focus": "partnership",
      "priority": "high"
    }
  ]
}

IMPORTANT:
- Be specific with company name
- Include year ranges (2024-2025)
- Use site: operators for authoritative sources
- Prioritize high-value event types
"""


class ResearchOrchestrator:
    """Generates search queries for a company."""

    def __init__(self):
        self.client = client
        self.logger = logger

    async def generate_search_queries(
        self, company: Dict, since_date: datetime
    ) -> List[Dict]:
        """Generate targeted search queries for a company."""
        company_name = company.get("name")
        website = company.get("website", "")
        current_year = datetime.now().year

        prompt = f"""Generate web search queries for: {company_name}

Company Info:
- Name: {company_name}
- Website: {website}
- Industry: {company.get("industry", "N/A")}

Time Range: {since_date.strftime("%Y-%m-%d")} to now

Generate 6-8 specific search queries to find:
- Recent funding rounds
- Major partnerships
- Product launches
- Acquisitions/exits
- Government contracts

Return as JSON with search_queries array.
"""

        try:
            response = await asyncio.to_thread(
                self.client.chat.completions.create,
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": ORCHESTRATOR_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.3,
            )

            content = response.choices[0].message.content
            data = json.loads(content)
            queries = data.get("search_queries", [])

            self.logger.info(f"Generated {len(queries)} search queries for {company_name}")
            return queries

        except Exception as e:
            self.logger.error(f"Failed to generate queries: {e}")
            # Fallback queries
            return [
                {"query": f"{company_name} funding {current_year}", "focus": "funding"},
                {"query": f"{company_name} partnership {current_year}", "focus": "partnership"},
                {"query": f"site:{website} press release {current_year}" if website else f"{company_name} news {current_year}", "focus": "news"},
            ]


# ============================================================================
# STEP 2: WEB SEARCH AGENTS (gpt-4o-mini-search-preview)
# ============================================================================

class WebSearchAgent:
    """Executes a single web search query using gpt-4o-mini-search-preview."""

    def __init__(self):
        self.client = client
        self.logger = logger

    async def execute_search(self, query_info: Dict, company_name: str) -> Dict:
        """Execute web search and return results with citations."""
        query = query_info.get("query")
        focus = query_info.get("focus", "general")

        self.logger.info(f"[{company_name}] Searching: {query}")

        try:
            # Use gpt-4o-mini-search-preview for web search
            # Note: search preview models have web search built-in, don't support response_format or temperature
            response = await asyncio.to_thread(
                self.client.chat.completions.create,
                model="gpt-4o-mini-search-preview",
                messages=[
                    {
                        "role": "user",
                        "content": f"Search the web for recent news about: {query}\n\nList each result with:\n- URL\n- Title\n- Brief snippet\n- Date (if available)\n\nFocus on authoritative sources from {datetime.now().year-1}-{datetime.now().year}."
                    }
                ],
            )

            content = response.choices[0].message.content

            # Parse natural language response to extract URLs
            # Look for markdown links [title](url) or plain URLs
            import re
            urls_found = re.findall(r'https?://[^\s\)]+', content)

            # Create results from found URLs
            results = []
            for url in urls_found[:10]:  # Max 10 URLs per search
                # Try to extract context around the URL
                url_index = content.find(url)
                context_start = max(0, url_index - 100)
                context_end = min(len(content), url_index + len(url) + 100)
                snippet = content[context_start:context_end].strip()

                results.append({
                    "url": url,
                    "title": snippet[:100] if snippet else "Found via web search",
                    "snippet": snippet,
                    "date": None,
                })

            self.logger.info(f"[{company_name}] Found {len(results)} results for: {query}")

            return {
                "query": query,
                "focus": focus,
                "results": results,
                "success": True,
            }

        except Exception as e:
            self.logger.error(f"[{company_name}] Search failed for '{query}': {e}")
            return {
                "query": query,
                "focus": focus,
                "results": [],
                "success": False,
                "error": str(e),
            }


# ============================================================================
# STEP 3: RESEARCH SYNTHESIZER (o3 model analyzes all search results)
# ============================================================================

SYNTHESIZER_PROMPT = """You are an elite venture intelligence analyst.

Your task: Analyze web search results and extract structured events.

You will receive search results from multiple web searches about a company.
Extract ONLY verified events with real URLs.

For each event found, extract:
- Event type (funding, partnership, exit, product, etc.)
- Title (exact headline)
- Date (YYYY-MM-DD)
- Source URL (the actual URL from search results)
- Details (amounts, investors, partners, etc.)

CRITICAL:
- Only include events with valid source URLs from the search results
- Cross-reference multiple sources when available
- Be conservative - if uncertain, exclude
- No speculation or assumptions

Return JSON:
{
  "events": [
    {
      "event_type": "funding|partnership|exit|product|other",
      "title": "Exact headline from source",
      "event_date": "YYYY-MM-DD",
      "source_url": "https://actual-url-from-search",
      "source_name": "Source name",
      "summary": "Brief analytical summary",
      "amount_cad": 50000000,
      "details": {},
      "confidence": "high|medium|low"
    }
  ],
  "synthesis_notes": "Key findings and patterns across all searches"
}
"""


class ResearchSynthesizer:
    """Synthesizes search results into structured events."""

    def __init__(self):
        self.client = client
        self.logger = logger

    async def synthesize_results(
        self, company: Dict, search_results: List[Dict], since_date: datetime
    ) -> List[Dict]:
        """Synthesize all search results into structured events."""
        company_name = company.get("name")

        # Format search results for analysis
        formatted_results = []
        for result in search_results:
            if result.get("success"):
                formatted_results.append({
                    "query": result["query"],
                    "focus": result["focus"],
                    "findings": result["results"],
                })

        prompt = f"""Analyze web search results for: {company_name}

Company Info:
- Name: {company_name}
- Website: {company.get("website", "N/A")}
- Industry: {company.get("industry", "N/A")}

Date Range: Events since {since_date.strftime("%Y-%m-%d")}

Search Results (from multiple web searches):
{json.dumps(formatted_results, indent=2)}

Extract structured events from these search results.
Only include events with real URLs from the search results.
Return as JSON with events array.
"""

        try:
            # Check if Responses API is available for o3
            if hasattr(self.client, 'responses'):
                self.logger.info(f"[{company_name}] Using Responses API with o3 for synthesis")
                response = await asyncio.to_thread(
                    self.client.responses.create,
                    model="o3",
                    reasoning={"effort": "medium"},
                    input=[
                        {"role": "developer", "content": SYNTHESIZER_PROMPT},
                        {"role": "user", "content": prompt}
                    ],
                    response_format={"type": "json_object"},
                    max_output_tokens=8000,
                )

                # Handle Responses API format
                if hasattr(response, 'output_text'):
                    content = response.output_text
                elif hasattr(response, 'output'):
                    content = response.output[0].content[0].text
                else:
                    content = str(response)
            else:
                # Fallback to Chat Completions
                self.logger.info(f"[{company_name}] Using gpt-4o for synthesis")
                response = await asyncio.to_thread(
                    self.client.chat.completions.create,
                    model="gpt-4o",
                    messages=[
                        {"role": "system", "content": SYNTHESIZER_PROMPT},
                        {"role": "user", "content": prompt},
                    ],
                    response_format={"type": "json_object"},
                    temperature=0.2,
                )
                content = response.choices[0].message.content

            data = json.loads(content)
            events = data.get("events", [])

            self.logger.info(f"[{company_name}] Synthesized {len(events)} events from search results")

            if data.get("synthesis_notes"):
                self.logger.info(f"[{company_name}] Synthesis notes: {data['synthesis_notes'][:200]}")

            return events

        except Exception as e:
            self.logger.error(f"[{company_name}] Synthesis failed: {e}", exc_info=True)
            return []


# ============================================================================
# STEP 4: MAIN WORKFLOW
# ============================================================================

class MultiAgentResearchSystem:
    """Orchestrates the multi-agent research workflow."""

    def __init__(self):
        self.orchestrator = ResearchOrchestrator()
        self.verification_agent = VerificationAgent(timeout=15)
        self.synthesizer = ResearchSynthesizer()
        self.logger = logger

    async def research_company(
        self, company: Dict, since_date: datetime
    ) -> List[Dict]:
        """Execute full multi-agent research workflow."""
        company_name = company.get("name")

        self.logger.info(f"\n{'='*80}")
        self.logger.info(f"Starting multi-agent research: {company_name}")
        self.logger.info(f"{'='*80}")

        # STEP 1: Generate search queries
        self.logger.info(f"[{company_name}] STEP 1: Generating search queries...")
        queries = await self.orchestrator.generate_search_queries(company, since_date)

        if not queries:
            self.logger.warning(f"[{company_name}] No search queries generated")
            return []

        # STEP 2: Execute web searches in parallel
        self.logger.info(f"[{company_name}] STEP 2: Executing {len(queries)} web searches in parallel...")
        search_tasks = [
            self._execute_search_with_agent(query, company_name)
            for query in queries
        ]
        search_results = await asyncio.gather(*search_tasks)

        successful_searches = sum(1 for r in search_results if r.get("success"))
        self.logger.info(f"[{company_name}] Completed {successful_searches}/{len(queries)} searches successfully")

        # STEP 3: Synthesize results
        self.logger.info(f"[{company_name}] STEP 3: Synthesizing search results...")
        events = await self.synthesizer.synthesize_results(company, search_results, since_date)

        if not events:
            self.logger.info(f"[{company_name}] No events extracted from search results")
            return []

        # STEP 4: Verify events
        self.logger.info(f"[{company_name}] STEP 4: Verifying {len(events)} events...")
        feedback = await self.verification_agent.verify_events(
            company_name, events, iteration=1
        )

        # Attach scraped content to verified events
        verified_events = []
        for item in feedback.verified_events:
            event = item["event"].copy()
            verification = item["verification"]
            # Add scraped content from verification
            event["scraped_content"] = verification.get("content_text", "")
            verified_events.append(event)

        self.logger.info(f"[{company_name}] Verification: {len(verified_events)}/{len(events)} verified ({feedback.success_rate:.1%})")

        if feedback.url_404_events:
            self.logger.warning(f"[{company_name}] ✗ {len(feedback.url_404_events)} URL 404s")
        if feedback.wrong_company_events:
            self.logger.warning(f"[{company_name}] ✗ {len(feedback.wrong_company_events)} wrong company")

        self.logger.info(f"[{company_name}] Final: {len(verified_events)} verified events")
        return verified_events

    async def _execute_search_with_agent(self, query_info: Dict, company_name: str) -> Dict:
        """Execute a single search with a web search agent."""
        agent = WebSearchAgent()
        return await agent.execute_search(query_info, company_name)


# ============================================================================
# MAIN EXECUTION
# ============================================================================

async def research_companies(company_names: List[str] = None, days_back: int = 365):
    """Research specified companies or all companies."""
    companies = get_all_companies()

    # Filter to specific companies if requested
    if company_names:
        companies = [c for c in companies if c.get("name") in company_names]

    if not companies:
        logger.error("No companies found")
        return

    since_date = datetime.now() - timedelta(days=days_back)

    logger.info(f"\n{'#'*80}")
    logger.info(f"MULTI-AGENT RESEARCH SYSTEM")
    logger.info(f"{'#'*80}")
    logger.info(f"Companies: {len(companies)}")
    logger.info(f"Date range: {since_date.strftime('%Y-%m-%d')} to now")
    logger.info(f"{'#'*80}\n")

    system = MultiAgentResearchSystem()
    results_summary = []

    for company in companies:
        company_name = company.get("name")
        try:
            verified_events = await system.research_company(company, since_date)

            # Save events to database (simplified - add scoring later)
            saved_count = 0
            for event in verified_events:
                try:
                    # Simple save without full analysis for now
                    company_id = company.get("_id") or company.get("id")
                    article_data = {
                        "company_id": company_id,
                        "title": event.get("title"),
                        "url": event.get("source_url"),
                        "source": event.get("source_name"),
                        "published_date": datetime.fromisoformat(event.get("event_date")),
                        "fetched_date": datetime.now(),
                        "content": event.get("scraped_content", ""),  # Full scraped article content
                        "summary": event.get("summary", ""),  # Keep synthesizer's summary separately
                        "event_type": event.get("event_type"),
                        "amount_cad": event.get("amount_cad"),
                        "details": event.get("details", {}),
                        "confidence": event.get("confidence", "medium"),
                        "significance_score": 70,  # Default for now
                        "enhanced_research": True,
                        "multi_agent": True,  # Flag for new system
                    }
                    save_article(article_data)
                    saved_count += 1
                except Exception as e:
                    logger.error(f"Failed to save event: {e}")

            # Update company status
            if company.get("_id"):
                update_company_last_researched_date(company.get("_id"))

            results_summary.append({
                "company": company_name,
                "events_verified": len(verified_events),
                "events_saved": saved_count,
                "status": "success"
            })

        except Exception as e:
            logger.error(f"Research failed for {company_name}: {e}", exc_info=True)
            results_summary.append({
                "company": company_name,
                "events_verified": 0,
                "events_saved": 0,
                "status": "failed",
                "error": str(e)
            })

    # Print summary
    logger.info(f"\n{'#'*80}")
    logger.info(f"RESEARCH COMPLETE")
    logger.info(f"{'#'*80}")
    for result in results_summary:
        status_icon = "✓" if result["status"] == "success" else "✗"
        logger.info(f"{status_icon} {result['company']}: {result['events_saved']} events saved")
    logger.info(f"{'#'*80}\n")

    return results_summary


if __name__ == "__main__":
    # Test with a few companies
    test_companies = ["Cohere", "Shopify", "1Password"]

    results = asyncio.run(research_companies(
        company_names=test_companies,
        days_back=365
    ))
