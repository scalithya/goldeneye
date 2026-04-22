"""Service layer utilities for external integrations."""

from .web_search import (
    SearchClientError,
    SearchConfigurationError,
    SearchResult,
    get_web_search_client,
    search_company_news,
    search_queries,
    validate_url_accessible,
)

__all__ = [
    "SearchClientError",
    "SearchConfigurationError",
    "SearchResult",
    "get_web_search_client",
    "search_company_news",
    "search_queries",
    "validate_url_accessible",
]
