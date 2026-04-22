"""Web search client utilities for retrieving verified article URLs."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from functools import lru_cache
from typing import List, Sequence
from urllib.parse import urlparse, urlunparse

import requests
from datetime import datetime, date

logger = logging.getLogger(__name__)


class SearchClientError(RuntimeError):
    """Base exception for search client errors."""


class SearchConfigurationError(SearchClientError):
    """Raised when search client configuration is invalid."""


@dataclass
class SearchResult:
    """Container for a single search hit."""

    url: str
    title: str
    snippet: str | None = None
    published_date: str | None = None
    score: float | None = None
    source: str | None = None


class WebSearchClient:
    """Abstract base class for web search providers."""

    def search(self, query: str, *, max_results: int = 5) -> List[SearchResult]:
        """Execute a search query and return structured results."""
        raise NotImplementedError


class TavilySearchClient(WebSearchClient):
    """Search client backed by Tavily's web search API."""

    def __init__(self, api_key: str, endpoint: str | None = None):
        if not api_key:
            raise SearchConfigurationError("Missing TAVILY_API_KEY for web search")
        self.api_key = api_key
        self.endpoint = endpoint or os.getenv("TAVILY_API_URL", "https://api.tavily.com/search")
        self.search_depth = os.getenv("TAVILY_SEARCH_DEPTH", "advanced")

    def search(self, query: str, *, max_results: int = 5) -> List[SearchResult]:
        payload = {
            "query": query,
            "search_depth": self.search_depth,
            "max_results": max_results,
            "include_answer": False,
            "include_raw_content": False,
            "include_images": False,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

        try:
            response = requests.post(
                self.endpoint,
                json=payload,
                headers=headers,
                timeout=15,
            )
        except requests.RequestException as exc:
            raise SearchClientError(f"Tavily request failed: {exc}") from exc

        if response.status_code != 200:
            snippet = response.text[:200] if response.text else ""
            raise SearchClientError(
                f"Tavily search failed ({response.status_code}): {snippet}"
            )

        data = response.json()
        results: List[SearchResult] = []
        for item in data.get("results", []):
            url = item.get("url")
            if not url:
                continue
            results.append(
                SearchResult(
                    url=url,
                    title=item.get("title") or url,
                    snippet=item.get("content"),
                    published_date=item.get("published_date"),
                    score=item.get("score"),
                    source=item.get("source"),
                )
            )
        return results


@lru_cache(maxsize=1)
def get_web_search_client() -> WebSearchClient:
    """Factory for configured web search client."""
    provider = os.getenv("WEB_SEARCH_PROVIDER", "tavily").lower()

    if provider == "tavily":
        return TavilySearchClient(api_key=os.getenv("TAVILY_API_KEY", ""))

    raise SearchConfigurationError(
        f"Unsupported WEB_SEARCH_PROVIDER '{provider}'. "
        "Supported providers: tavily"
    )


def normalize_url(url: str) -> str:
    """Normalize URL for deduplication by stripping fragments/query and trailing slash."""
    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/") or "/"
    normalized = urlunparse((scheme, netloc, path, "", "", ""))
    return normalized


def extract_domain(url: str) -> str:
    """Extract domain from URL for logging/prompting."""
    parsed = urlparse(url)
    return parsed.netloc.lower()


def search_queries(
    queries: Sequence[str],
    *,
    max_results_per_query: int = 5,
    max_total_results: int = 20,
    dedupe: bool = True,
) -> List[SearchResult]:
    """Execute multiple queries and aggregate unique results."""
    if not queries:
        return []

    client = get_web_search_client()
    aggregated: List[SearchResult] = []
    seen_urls: set[str] = set()

    for query in queries:
        try:
            results = client.search(query, max_results=max_results_per_query)
        except SearchClientError as exc:
            logger.warning("Search query failed: %s", exc)
            continue

        for result in results:
            normalized = normalize_url(result.url) if dedupe else result.url
            if dedupe and normalized in seen_urls:
                continue

            aggregated.append(result)
            if dedupe:
                seen_urls.add(normalized)

            if len(aggregated) >= max_total_results:
                return aggregated

    return aggregated


def build_company_search_queries(
    company_name: str,
    *,
    website: str | None = None,
    industry: str | None = None,
    location: str | None = None,
    aliases: Sequence[str] | None = None,
    since_date: str | datetime | date | None = None,
) -> List[str]:
    """Generate focused search queries for company news."""
    terms: List[str] = []

    if company_name:
        terms.append(company_name.strip())
    if aliases:
        terms.extend(alias.strip() for alias in aliases if alias and alias.strip())

    unique_terms = []
    for term in terms:
        clean = term.strip()
        if clean and clean not in unique_terms:
            unique_terms.append(clean)

    now = datetime_now()
    current_year = now.year
    relevant_years = {current_year, current_year - 1}

    if since_date:
        if isinstance(since_date, (datetime, date)):
            relevant_years.add(since_date.year)
        else:
            try:
                relevant_years.add(int(str(since_date)[:4]))
            except (TypeError, ValueError):
                pass

    queries: List[str] = []

    categories = [
        "funding OR investment OR raised",
        "partnership OR collaboration",
        "customer OR contract OR deployment",
        "hiring OR appoints OR joins OR board",
        "product launch OR release OR platform",
        "grant OR government funding OR subsidy",
        "acquisition OR acquired OR merger",
    ]

    for term in unique_terms:
        for year in sorted(relevant_years, reverse=True):
            for category in categories:
                queries.append(f'"{term}" {category} {year}')

    # Industry specific angle
    if industry:
        queries.append(f'"{company_name}" "{industry}" news')

    if location:
        queries.append(f'"{company_name}" "{location}" news')

    if website:
        normalized_site = website if website.startswith(("http://", "https://")) else f"https://{website}"
        domain = extract_domain(normalized_site)
        queries.extend([
            f'site:{domain} press release',
            f'site:{domain} news {current_year}',
        ])

    deduped: List[str] = []
    seen_queries: set[str] = set()
    for query in queries:
        if query not in seen_queries:
            deduped.append(query)
            seen_queries.add(query)

    return deduped


def datetime_now():
    """Wrapper for datetime.now to simplify testing."""
    return datetime.now()


def search_company_news(
    company_name: str,
    *,
    website: str | None = None,
    industry: str | None = None,
    location: str | None = None,
    aliases: Sequence[str] | None = None,
    since_date: str | datetime | date | None = None,
    max_results: int = 25,
    max_results_per_query: int = 5,
) -> List[SearchResult]:
    """Search the web for company news using generated queries."""
    queries = build_company_search_queries(
        company_name,
        website=website,
        industry=industry,
        location=location,
        aliases=aliases,
        since_date=since_date,
    )

    if not queries:
        return []

    return search_queries(
        queries,
        max_results_per_query=max_results_per_query,
        max_total_results=max_results,
    )


@lru_cache(maxsize=512)
def validate_url_accessible(url: str, *, timeout: int = 10) -> bool:
    """Return True if URL responds with a successful status code."""
    if not url.lower().startswith(("http://", "https://")):
        url = f"https://{url}"

    try:
        head_response = requests.head(
            url,
            allow_redirects=True,
            timeout=timeout,
        )
        status = head_response.status_code

        if status in {405, 501} or (400 <= status < 600 and status not in {401, 403}):
            # Retry with GET for servers that disallow HEAD
            get_response = requests.get(
                url,
                allow_redirects=True,
                timeout=timeout,
                stream=True,
            )
            try:
                status = get_response.status_code
            finally:
                get_response.close()
    except requests.RequestException as exc:
        logger.warning("URL validation failed for %s: %s", url, exc)
        return False

    if 200 <= status < 400:
        return True

    if status in {401, 403}:  # Auth required but URL exists
        return True

    logger.warning("URL validation returned status %s for %s", status, url)
    return False
