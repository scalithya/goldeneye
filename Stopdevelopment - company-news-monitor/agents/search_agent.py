"""SearchAgent for finding news URLs using real web search APIs."""

from __future__ import annotations

import asyncio
from typing import List

from services.web_search import (
    SearchClientError,
    SearchConfigurationError,
    SearchResult,
    search_company_news,
    validate_url_accessible,
)

from .base_agent import AgentResult, BaseAgent, CompanyResearchRequest, URLCandidate


def _normalize(url: str) -> str:
    """Normalize URL for deduplication."""
    cleaned = url.split("#", 1)[0]
    if cleaned.endswith("/"):
        cleaned = cleaned[:-1]
    return cleaned.lower()


def _filter_accessible(results: List[SearchResult], validate_urls: bool = True) -> List[SearchResult]:
    """Filter search results to unique, accessible URLs."""
    if not results:
        return []

    filtered: List[SearchResult] = []
    seen: set[str] = set()

    for result in results:
        url = (result.url or "").strip()
        if not url.lower().startswith(("http://", "https://")):
            continue

        normalized = _normalize(url)
        if normalized in seen:
            continue

        if validate_urls and not validate_url_accessible(url):
            continue

        filtered.append(result)
        seen.add(normalized)

    return filtered


class SearchAgent(BaseAgent[CompanyResearchRequest, List[URLCandidate]]):
    """Agent responsible for finding news URLs via Tavily (or configured provider)."""

    def __init__(self, *, max_results: int = 30, validate_urls: bool = True):
        """Initialize SearchAgent.

        Args:
            max_results: Maximum total URLs to return per company.
            validate_urls: Whether to validate URL reachability before returning.
        """
        super().__init__(name="SearchAgent")
        self.max_results = max_results
        self.validate_urls = validate_urls

    async def process(
        self, input_data: CompanyResearchRequest
    ) -> AgentResult[List[URLCandidate]]:
        """Find URLs for company news."""
        self.log_info(f"Starting web search for {input_data.company_name}")

        if not input_data.company_name:
            return self._failure("Missing company name for search")

        max_results = min(input_data.max_results or self.max_results, self.max_results)

        # Execute search in a background thread to avoid blocking event loop
        try:
            results = await asyncio.to_thread(
                search_company_news,
                input_data.company_name,
                website=input_data.company_website,
                industry=input_data.industry,
                location=input_data.location,
                aliases=None,
                since_date=input_data.since_date,
                max_results=max_results,
                max_results_per_query=5,
            )
        except SearchConfigurationError as exc:
            self.log_error(f"Search configuration error: {exc}")
            return self._failure(str(exc))
        except SearchClientError as exc:
            self.log_error(f"Search API error for {input_data.company_name}: {exc}")
            return self._failure(f"Search API error: {exc}")
        except Exception as exc:  # pragma: no cover - guardrail
            self.log_error(f"Unexpected search failure: {exc}", exc_info=True)
            return self._failure(f"Unexpected search failure: {exc}")

        accessible_results = _filter_accessible(results, validate_urls=self.validate_urls)

        candidates: List[URLCandidate] = []
        for result in accessible_results:
            candidates.append(
                URLCandidate(
                    url=result.url,
                    title=result.title or "No title",
                    snippet=result.snippet,
                    source=result.source or "web_search",
                    date_published=result.published_date,
                )
            )

        metadata = {
            "urls_found": len(candidates),
            "total_results": len(results),
            "search_backend": "web_search_service",
        }

        self.log_info(
            f"Search completed for {input_data.company_name}: "
            f"{metadata['urls_found']} accessible URLs (raw results: {metadata['total_results']})"
        )

        return self._success(candidates, **metadata)


class ParallelSearchAgent(SearchAgent):
    """Compatibility wrapper that currently proxies to SearchAgent."""

    async def process(
        self, input_data: CompanyResearchRequest
    ) -> AgentResult[List[URLCandidate]]:
        """Delegate to SearchAgent's Tavily-backed search."""
        return await super().process(input_data)
