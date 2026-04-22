# SPARC Specification: GoldenEye v2 System Improvements

**Document Version:** 1.0
**Date:** 2025-10-23
**System:** GoldenEye v2 - Venture Intelligence Platform
**Scope:** URL Resolution, HTML Rendering, Report Standardization, Global Metrics, Integration

---

## Executive Summary

This specification defines five critical improvements to the GoldenEye v2 venture intelligence platform, addressing URL resolution bugs, HTML link rendering issues, report format inconsistencies, and the need for global metrics tracking. These improvements will enhance system reliability, user experience, and analytical capabilities while maintaining backward compatibility.

**Impact Assessment:**
- **Critical:** URL Resolution Fixes (P0)
- **High:** HTML Link Rendering (P1)
- **High:** Report Format Standardization (P1)
- **Medium:** Global Metrics Dashboard (P2)
- **Low:** Integration Requirements (P3 - continuous)

---

## Table of Contents

1. [URL Resolution Fixes](#1-url-resolution-fixes)
2. [HTML Link Rendering Improvements](#2-html-link-rendering-improvements)
3. [Report Format Standardization](#3-report-format-standardization)
4. [Global Metrics Dashboard](#4-global-metrics-dashboard)
5. [Integration Requirements](#5-integration-requirements)
6. [Testing Strategy](#6-testing-strategy)
7. [Implementation Timeline](#7-implementation-timeline)
8. [Appendices](#8-appendices)

---

## 1. URL Resolution Fixes

### 1.1 Current State Analysis

**Location:** `/newdev/backend/app/utils/url_resolver.py`

**Current Implementation:**
```python
async def resolve_url(url: str, timeout: int = 10) -> str:
    """Resolve a URL by following redirects to get the final destination."""
    if not url or not url.startswith("http"):
        return url

    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=timeout) as client:
            response = await client.head(url)
            final_url = str(response.url)
            return final_url
    except (httpx.TimeoutException, httpx.HTTPError, Exception) as e:
        logger.warning(f"Error resolving URL {url}: {e}")
        return url  # Return original URL on failure
```

**Usage Locations in report_service.py:**
1. Line 119-140: `generate_onepager()` - Resolves VertexAI URLs for significant events
2. Line 441-463: `generate_onepager_with_filters()` - Same pattern for filtered reports
3. Line 601-623: `generate_dual_onepager()` - URL resolution for dual model comparison
4. Line 819-841: `generate_global_onepager()` - Global ecosystem URL resolution

**Pattern Observed:**
```python
# Collect VertexAI URLs
urls_to_resolve = []
for event in events_json_safe:
    url = event.get("source_url", "")
    if url and "vertexaisearch.cloud.google.com" in url:
        urls_to_resolve.append(url)

# Resolve in batch
if urls_to_resolve:
    url_mapping = await resolve_urls_batch(urls_to_resolve, timeout=15)
    for event in events_json_safe:
        url = event.get("source_url", "")
        if url in url_mapping:
            event["source_url"] = url_mapping[url]
```

### 1.2 Problem Statement

**Identified Issues:**

1. **HEAD Request Limitations:**
   - Some servers don't support HEAD requests properly
   - May return 405 Method Not Allowed or 403 Forbidden
   - Redirects may not work identically to GET requests

2. **Timeout Handling:**
   - Fixed 10-second timeout may be too short for some redirects
   - Batch operations use 15 seconds but individual calls use 10
   - No exponential backoff for retry logic

3. **Error Recovery:**
   - Silent failures return original URL without differentiating error types
   - No distinction between temporary failures (retry) vs permanent failures
   - Logging is minimal - difficult to debug issues in production

4. **VertexAI Specific Issues:**
   - Only checks for "vertexaisearch.cloud.google.com" in hostname
   - May miss variations or future domain changes
   - No validation that resolved URL is actually different/valid

5. **Race Conditions in Batch Processing:**
   - `asyncio.gather()` doesn't handle partial failures well
   - Exception handling converts exceptions to strings but loses type info
   - No retry mechanism for failed resolutions

6. **Caching Absence:**
   - Same URLs resolved multiple times across report generations
   - No TTL-based caching for resolved URLs
   - Performance impact on report generation time

### 1.3 Requirements

#### Functional Requirements

**FR-URL-1:** Fallback Mechanism for HEAD Requests
- **Priority:** P0 (Critical)
- **Description:** If HEAD request fails, automatically retry with GET request
- **Acceptance Criteria:**
  - HEAD request attempted first for performance
  - If HEAD fails with 4xx/5xx, retry with GET request
  - Maximum body size limit (1MB) to prevent excessive data transfer
  - Only read headers from GET response, abort body download

**FR-URL-2:** Enhanced Error Classification
- **Priority:** P0 (Critical)
- **Description:** Differentiate between temporary and permanent failures
- **Acceptance Criteria:**
  - Temporary failures (timeout, network error): mark for retry
  - Permanent failures (404, 410): don't retry, return original
  - Client errors (403, 401): log warning but return original
  - Track error types in metrics for monitoring

**FR-URL-3:** Retry Logic with Exponential Backoff
- **Priority:** P1 (High)
- **Description:** Implement retry mechanism for transient failures
- **Acceptance Criteria:**
  - Maximum 3 retry attempts
  - Exponential backoff: 1s, 2s, 4s delays
  - Only retry temporary failures (timeouts, 5xx errors)
  - Circuit breaker pattern after consecutive failures

**FR-URL-4:** URL Validation
- **Priority:** P1 (High)
- **Description:** Validate resolved URLs meet quality criteria
- **Acceptance Criteria:**
  - Check resolved URL is valid HTTP/HTTPS
  - Verify resolved URL differs from original (actual redirect occurred)
  - Validate hostname is not localhost/internal IP
  - Reject suspicious patterns (data URIs, javascript: schemes)

**FR-URL-5:** Intelligent Caching
- **Priority:** P2 (Medium)
- **Description:** Cache resolved URLs to reduce redundant network calls
- **Acceptance Criteria:**
  - In-memory cache with TTL (24 hours default)
  - LRU eviction policy (max 10,000 entries)
  - Cache key: original URL + hash of resolution parameters
  - Cache invalidation API for manual clearing
  - Redis integration for distributed caching (optional)

**FR-URL-6:** Batch Processing Improvements
- **Priority:** P1 (High)
- **Description:** Enhanced batch URL resolution with better error handling
- **Acceptance Criteria:**
  - Partial success handling - don't fail entire batch on single error
  - Configurable concurrency limit (default: 10 concurrent requests)
  - Progress tracking for large batches
  - Return detailed results including error info per URL

#### Non-Functional Requirements

**NFR-URL-1:** Performance
- URL resolution shouldn't add more than 2 seconds to report generation
- Batch processing should handle 100 URLs in under 10 seconds
- Cache hit rate should exceed 70% after system warm-up

**NFR-URL-2:** Reliability
- 99.5% success rate for URL resolution (excluding invalid URLs)
- Graceful degradation - system continues with original URLs on failure
- No cascading failures if URL resolver is down

**NFR-URL-3:** Observability
- Structured logging with correlation IDs
- Metrics: success rate, avg resolution time, cache hit rate, error types
- Alerts for: high failure rate (>10%), slow resolution (>5s avg)

**NFR-URL-4:** Security
- Prevent SSRF attacks via URL validation
- No resolution of internal/private IP ranges
- Rate limiting per domain to avoid abuse detection
- Timeout limits to prevent resource exhaustion

### 1.4 Proposed Solution Architecture

```python
# Enhanced url_resolver.py
from typing import Optional, Dict, Tuple, List
from enum import Enum
import asyncio
from datetime import datetime, timedelta
from cachetools import TTLCache
import httpx

class ResolutionStatus(Enum):
    SUCCESS = "success"
    TEMP_FAILURE = "temporary_failure"  # Retry
    PERM_FAILURE = "permanent_failure"  # Don't retry
    INVALID_URL = "invalid_url"
    CACHED = "cached"

class URLResolutionResult:
    def __init__(self,
                 original_url: str,
                 resolved_url: str,
                 status: ResolutionStatus,
                 error: Optional[str] = None,
                 attempts: int = 1,
                 resolution_time_ms: float = 0.0):
        self.original_url = original_url
        self.resolved_url = resolved_url
        self.status = status
        self.error = error
        self.attempts = attempts
        self.resolution_time_ms = resolution_time_ms

# Global cache: 24h TTL, max 10k entries
_url_cache = TTLCache(maxsize=10000, ttl=86400)

async def resolve_url_enhanced(
    url: str,
    timeout: int = 10,
    max_retries: int = 3,
    use_cache: bool = True
) -> URLResolutionResult:
    """
    Enhanced URL resolver with retry logic, caching, and error classification.

    Args:
        url: URL to resolve
        timeout: Request timeout in seconds
        max_retries: Maximum retry attempts for temporary failures
        use_cache: Whether to use cached results

    Returns:
        URLResolutionResult with resolved URL and metadata
    """
    start_time = datetime.now()

    # Validate input
    if not url or not url.startswith(("http://", "https://")):
        return URLResolutionResult(
            url, url, ResolutionStatus.INVALID_URL,
            "Invalid URL format", 0
        )

    # Check cache
    if use_cache and url in _url_cache:
        cached_result = _url_cache[url]
        logger.debug(f"Cache hit for URL: {url}")
        return URLResolutionResult(
            url, cached_result, ResolutionStatus.CACHED, None, 0,
            (datetime.now() - start_time).total_seconds() * 1000
        )

    # Validate URL isn't internal/private
    if not _is_safe_url(url):
        return URLResolutionResult(
            url, url, ResolutionStatus.INVALID_URL,
            "URL points to private/internal network", 0
        )

    # Attempt resolution with retry
    for attempt in range(1, max_retries + 1):
        result = await _attempt_resolution(url, timeout, attempt)

        if result.status == ResolutionStatus.SUCCESS:
            # Cache successful resolution
            if use_cache:
                _url_cache[url] = result.resolved_url
            result.resolution_time_ms = (datetime.now() - start_time).total_seconds() * 1000
            return result

        # Don't retry permanent failures
        if result.status == ResolutionStatus.PERM_FAILURE:
            result.resolution_time_ms = (datetime.now() - start_time).total_seconds() * 1000
            return result

        # Exponential backoff for temporary failures
        if attempt < max_retries:
            backoff = 2 ** (attempt - 1)  # 1s, 2s, 4s
            logger.info(f"Retry {attempt}/{max_retries} for {url} after {backoff}s")
            await asyncio.sleep(backoff)

    # All retries exhausted
    result.resolution_time_ms = (datetime.now() - start_time).total_seconds() * 1000
    return result

async def _attempt_resolution(
    url: str,
    timeout: int,
    attempt: int
) -> URLResolutionResult:
    """Single resolution attempt with HEAD fallback to GET."""
    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=timeout,
            limits=httpx.Limits(max_connections=50)
        ) as client:
            # Try HEAD first
            try:
                response = await client.head(url)
                final_url = str(response.url)

                # Validate resolution
                if final_url == url:
                    logger.debug(f"No redirect for URL: {url}")

                return URLResolutionResult(
                    url, final_url, ResolutionStatus.SUCCESS,
                    None, attempt
                )

            except httpx.HTTPStatusError as e:
                if e.response.status_code in (405, 403):
                    # HEAD not supported, fallback to GET
                    logger.debug(f"HEAD failed, trying GET for: {url}")
                    response = await client.get(url, stream=True)
                    final_url = str(response.url)

                    # Close stream immediately
                    await response.aclose()

                    return URLResolutionResult(
                        url, final_url, ResolutionStatus.SUCCESS,
                        None, attempt
                    )
                else:
                    # Permanent failure
                    return URLResolutionResult(
                        url, url, ResolutionStatus.PERM_FAILURE,
                        f"HTTP {e.response.status_code}", attempt
                    )

    except httpx.TimeoutException:
        return URLResolutionResult(
            url, url, ResolutionStatus.TEMP_FAILURE,
            "Timeout", attempt
        )

    except httpx.NetworkError as e:
        return URLResolutionResult(
            url, url, ResolutionStatus.TEMP_FAILURE,
            f"Network error: {str(e)}", attempt
        )

    except Exception as e:
        logger.error(f"Unexpected error resolving {url}: {e}")
        return URLResolutionResult(
            url, url, ResolutionStatus.PERM_FAILURE,
            f"Unexpected error: {str(e)}", attempt
        )

async def resolve_urls_batch_enhanced(
    urls: List[str],
    timeout: int = 10,
    max_concurrency: int = 10
) -> Dict[str, URLResolutionResult]:
    """
    Batch URL resolution with concurrency control.

    Args:
        urls: List of URLs to resolve
        timeout: Per-request timeout
        max_concurrency: Maximum concurrent requests

    Returns:
        Dict mapping original URLs to resolution results
    """
    semaphore = asyncio.Semaphore(max_concurrency)

    async def resolve_with_semaphore(url: str):
        async with semaphore:
            return await resolve_url_enhanced(url, timeout)

    # Execute with concurrency limit
    tasks = [resolve_with_semaphore(url) for url in urls]
    results = await asyncio.gather(*tasks, return_exceptions=False)

    # Build result map
    result_map = {}
    for url, result in zip(urls, results):
        result_map[url] = result

        # Log failures
        if result.status in (ResolutionStatus.TEMP_FAILURE, ResolutionStatus.PERM_FAILURE):
            logger.warning(
                f"Failed to resolve URL: {url}",
                extra={
                    "status": result.status.value,
                    "error": result.error,
                    "attempts": result.attempts
                }
            )

    return result_map

def _is_safe_url(url: str) -> bool:
    """Validate URL isn't pointing to internal/private networks (SSRF prevention)."""
    from urllib.parse import urlparse
    import ipaddress

    parsed = urlparse(url)
    hostname = parsed.hostname

    if not hostname:
        return False

    # Check for localhost
    if hostname in ("localhost", "127.0.0.1", "0.0.0.0"):
        return False

    # Check for private IP ranges
    try:
        ip = ipaddress.ip_address(hostname)
        if ip.is_private or ip.is_loopback or ip.is_link_local:
            return False
    except ValueError:
        # Not an IP address, check for .local and internal TLDs
        if hostname.endswith((".local", ".internal", ".lan")):
            return False

    return True
```

### 1.5 Success Criteria

- [ ] 95%+ resolution success rate for valid VertexAI URLs
- [ ] Average resolution time < 1.5 seconds
- [ ] Cache hit rate > 70% in production
- [ ] Zero SSRF vulnerabilities
- [ ] Comprehensive error logging with actionable alerts
- [ ] Backward compatible - no breaking changes to existing API

### 1.6 Dependencies

- **External:** `httpx`, `cachetools` (add to requirements.txt)
- **Internal:** Logging infrastructure, metrics collection system
- **Infrastructure:** Optional Redis for distributed caching

### 1.7 Risk Assessment

| Risk | Probability | Impact | Mitigation |
|------|------------|--------|------------|
| HEAD requests still fail after GET fallback | Medium | Medium | Always return original URL as fallback |
| Cache poisoning with incorrect URLs | Low | High | Implement cache invalidation API, add URL validation |
| Performance regression on cold cache | Medium | Low | Pre-warm cache on startup, async background refresh |
| SSRF vulnerabilities | Low | Critical | Strict URL validation, IP range checking |
| Timeout cascades in batch operations | Medium | Medium | Implement circuit breaker, per-domain rate limiting |

---

## 2. HTML Link Rendering Improvements

### 2.1 Current State Analysis

**Location:**
- `/newdev/gemini-company-reporter (1)/components/ReportDisplay.tsx`
- `/newdev/gemini-company-reporter (1)/components/DualReportDisplay.tsx`

**Current Implementation:**

**ReportDisplay.tsx:**
```tsx
// Direct HTML rendering without markdown
<div className="space-y-8 p-4">
  {/* Events with direct <a> tags */}
  <a href={event.source_url} target="_blank" rel="noopener noreferrer"
     className="inline-flex items-center text-sm text-blue-600 hover:underline">
    Source <ExternalLinkIcon />
  </a>
</div>
```

**DualReportDisplay.tsx:**
```tsx
// Using ReactMarkdown with rehypeRaw
<ReactMarkdown
  remarkPlugins={[remarkGfm]}
  rehypePlugins={[rehypeRaw]}
  components={{
    a: ({ node, ...props }) => (
      <a {...props}
         className="text-blue-600 hover:underline"
         target="_blank"
         rel="noopener noreferrer" />
    ),
  }}
>
  {content}
</ReactMarkdown>
```

**Report Generation Pattern (gemini_service.py, openai_service.py):**
```python
# Reports are instructed to use HTML <a> tags
CRITICAL REQUIREMENTS:
✅ EVERY event must have a clickable source URL as HTML hyperlink: <a href="URL">Source Name</a>
✅ NO markdown links - ONLY HTML <a href> tags
```

### 2.2 Problem Statement

**Identified Issues:**

1. **Inconsistent Link Rendering:**
   - ReportDisplay.tsx doesn't use markdown, renders events directly
   - DualReportDisplay.tsx uses ReactMarkdown with rehypeRaw
   - No standardization on link format across components

2. **Security Concerns with rehypeRaw:**
   - `rehypeRaw` allows arbitrary HTML in markdown
   - Opens potential XSS vectors if report content is compromised
   - No sanitization of HTML attributes

3. **Limited Link Styling:**
   - Basic blue color and underline
   - No visual distinction for external vs internal links
   - No indication of link security (HTTPS vs HTTP)
   - Missing accessibility features

4. **Mobile UX Issues:**
   - Small click targets on mobile devices
   - Links in dense text are hard to tap accurately
   - No touch-optimized styling

5. **Source Attribution Formatting:**
   - Inconsistent placement of source links (inline vs separate lines)
   - "→ <a href>" pattern in prompts but not consistently rendered
   - Multiple sources not visually grouped

6. **Link Validation Client-Side:**
   - No client-side validation of href values
   - Malformed URLs may render as broken links
   - No fallback for missing URLs

### 2.3 Requirements

#### Functional Requirements

**FR-LINK-1:** Standardized Markdown Link Component
- **Priority:** P1 (High)
- **Description:** Create unified link renderer for all markdown content
- **Acceptance Criteria:**
  - Single component handles all link rendering
  - Supports both inline and standalone links
  - Consistent styling across all report types
  - Accessible with proper ARIA labels

**FR-LINK-2:** Safe HTML Rendering
- **Priority:** P0 (Critical)
- **Description:** Sanitize HTML content to prevent XSS
- **Acceptance Criteria:**
  - Use DOMPurify or similar sanitization library
  - Whitelist allowed HTML tags: <a>, <strong>, <em>, <h1-h6>, <p>, <ul>, <ol>, <li>
  - Sanitize all href attributes to prevent javascript: schemes
  - Remove onclick and other event handlers

**FR-LINK-3:** Enhanced Link Styling
- **Priority:** P2 (Medium)
- **Description:** Improve visual design of links
- **Acceptance Criteria:**
  - Distinct hover and active states
  - External link icon (ExternalLinkIcon) consistently shown
  - Security indicator for HTTP vs HTTPS
  - Dark mode support
  - Touch-friendly minimum size (44x44px on mobile)

**FR-LINK-4:** Source Attribution Component
- **Priority:** P1 (High)
- **Description:** Dedicated component for rendering source citations
- **Acceptance Criteria:**
  - Groups multiple sources visually
  - Shows source publication name and domain
  - Indicates date if available
  - Supports "→" prefix for narrative-style citations
  - Collapsible for long source lists

**FR-LINK-5:** Link Validation and Fallback
- **Priority:** P2 (Medium)
- **Description:** Client-side validation of link URLs
- **Acceptance Criteria:**
  - Validate href is proper URL before rendering
  - Show warning icon for invalid/missing URLs
  - Fallback to displaying raw URL text if malformed
  - Log validation failures for debugging

**FR-LINK-6:** Accessibility Enhancements
- **Priority:** P1 (High)
- **Description:** Ensure links meet WCAG 2.1 AA standards
- **Acceptance Criteria:**
  - Sufficient color contrast (4.5:1 ratio)
  - Focus indicators visible and clear
  - Screen reader support with descriptive labels
  - Keyboard navigation (Tab, Enter)
  - "Opens in new window" announcement for screen readers

#### Non-Functional Requirements

**NFR-LINK-1:** Performance
- Link rendering shouldn't impact page load time
- Support rendering 100+ links per page without lag
- Lazy loading for off-screen source lists

**NFR-LINK-2:** Browser Compatibility
- Support latest 2 versions of Chrome, Firefox, Safari, Edge
- Progressive enhancement for older browsers
- Graceful degradation if ExternalLinkIcon fails to load

**NFR-LINK-3:** Maintainability
- Single source of truth for link styles (Tailwind classes)
- Storybook documentation for link component
- Unit tests for link validation logic

### 2.4 Proposed Solution Architecture

```tsx
// components/SafeMarkdownLink.tsx
import React from 'react';
import DOMPurify from 'isomorphic-dompurify';
import { ExternalLinkIcon, ShieldIcon, AlertTriangleIcon } from './icons';

interface MarkdownLinkProps {
  href: string;
  children: React.ReactNode;
  title?: string;
  className?: string;
}

export const SafeMarkdownLink: React.FC<MarkdownLinkProps> = ({
  href,
  children,
  title,
  className = ''
}) => {
  // Validate and sanitize URL
  const sanitizedHref = DOMPurify.sanitize(href, {
    ALLOWED_TAGS: [],
    ALLOWED_ATTR: []
  });

  // Check URL validity
  const isValidUrl = isValidURL(sanitizedHref);
  const isHttps = sanitizedHref.startsWith('https://');
  const isExternal = isValidUrl && !isInternalLink(sanitizedHref);

  if (!isValidUrl) {
    return (
      <span className="text-gray-500 dark:text-gray-400 inline-flex items-center gap-1">
        <AlertTriangleIcon className="h-3 w-3 text-yellow-500" />
        <span className="text-xs" title="Invalid URL">
          {children || sanitizedHref}
        </span>
      </span>
    );
  }

  return (
    <a
      href={sanitizedHref}
      target={isExternal ? "_blank" : undefined}
      rel={isExternal ? "noopener noreferrer" : undefined}
      className={`
        inline-flex items-center gap-1
        text-blue-600 dark:text-blue-400
        hover:text-blue-800 dark:hover:text-blue-300
        hover:underline
        focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2
        transition-colors duration-150
        min-h-[44px] min-w-[44px] sm:min-h-0 sm:min-w-0
        ${className}
      `}
      title={title || `Open ${extractDomain(sanitizedHref)}`}
      aria-label={`${children}${isExternal ? ' (opens in new window)' : ''}`}
    >
      {!isHttps && (
        <ShieldIcon
          className="h-3 w-3 text-yellow-500"
          title="Unencrypted connection (HTTP)"
        />
      )}
      <span>{children || sanitizedHref}</span>
      {isExternal && (
        <ExternalLinkIcon
          className="h-4 w-4 flex-shrink-0"
          aria-hidden="true"
        />
      )}
    </a>
  );
};

// Helper functions
function isValidURL(url: string): boolean {
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'http:' || parsed.protocol === 'https:';
  } catch {
    return false;
  }
}

function isInternalLink(url: string): boolean {
  try {
    const parsed = new URL(url);
    return parsed.hostname === window.location.hostname;
  } catch {
    return false;
  }
}

function extractDomain(url: string): string {
  try {
    return new URL(url).hostname;
  } catch {
    return url;
  }
}

// components/SourceCitation.tsx
interface Source {
  url: string;
  title: string;
  date?: string;
  domain?: string;
}

interface SourceCitationProps {
  sources: Source[];
  variant?: 'inline' | 'list' | 'narrative';
  maxVisible?: number;
}

export const SourceCitation: React.FC<SourceCitationProps> = ({
  sources,
  variant = 'list',
  maxVisible = 5
}) => {
  const [expanded, setExpanded] = React.useState(false);
  const displaySources = expanded ? sources : sources.slice(0, maxVisible);
  const hasMore = sources.length > maxVisible;

  if (variant === 'narrative') {
    return (
      <div className="space-y-1 text-sm">
        {displaySources.map((source, idx) => (
          <div key={idx} className="flex items-start gap-2">
            <span className="text-gray-400 mt-1">→</span>
            <SafeMarkdownLink href={source.url}>
              {source.title || extractDomain(source.url)}
            </SafeMarkdownLink>
          </div>
        ))}
        {hasMore && !expanded && (
          <button
            onClick={() => setExpanded(true)}
            className="text-blue-600 hover:underline text-sm ml-4"
          >
            + {sources.length - maxVisible} more sources
          </button>
        )}
      </div>
    );
  }

  if (variant === 'inline') {
    return (
      <span className="inline-flex flex-wrap gap-2 items-center text-sm">
        <span className="text-gray-500">Sources:</span>
        {displaySources.map((source, idx) => (
          <React.Fragment key={idx}>
            <SafeMarkdownLink href={source.url} className="text-xs">
              {source.title || extractDomain(source.url)}
            </SafeMarkdownLink>
            {idx < displaySources.length - 1 && <span className="text-gray-400">•</span>}
          </React.Fragment>
        ))}
      </span>
    );
  }

  // List variant (default)
  return (
    <div className="border-t border-gray-200 dark:border-gray-700 pt-4 mt-4">
      <h4 className="font-semibold text-sm text-gray-700 dark:text-gray-300 mb-2">
        Sources ({sources.length})
      </h4>
      <ul className="space-y-2">
        {displaySources.map((source, idx) => (
          <li key={idx} className="text-sm flex items-center gap-2">
            <span className="text-gray-400 text-xs">{idx + 1}.</span>
            <SafeMarkdownLink href={source.url}>
              {source.title || extractDomain(source.url)}
            </SafeMarkdownLink>
            {source.domain && (
              <span className="text-gray-400 text-xs">
                ({source.domain})
              </span>
            )}
          </li>
        ))}
      </ul>
      {hasMore && !expanded && (
        <button
          onClick={() => setExpanded(true)}
          className="text-blue-600 hover:underline text-sm mt-2"
        >
          Show all {sources.length} sources
        </button>
      )}
    </div>
  );
};

// Updated DualReportDisplay.tsx
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeSanitize from 'rehype-sanitize';
import { SafeMarkdownLink } from './SafeMarkdownLink';

const renderReportContent = (content: string) => {
  return (
    <div className="prose dark:prose-invert max-w-none">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeSanitize]}  // Replace rehypeRaw with sanitize
        components={{
          a: ({ node, href, children, ...props }) => (
            <SafeMarkdownLink href={href || ''} {...props}>
              {children}
            </SafeMarkdownLink>
          ),
          h1: ({ node, ...props }) => (
            <h1 {...props} className="text-3xl font-bold mt-8 mb-4" />
          ),
          // ... other components
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
};
```

**Key Changes:**
1. Replace `rehypeRaw` with `rehypeSanitize` for security
2. Implement `SafeMarkdownLink` with validation and accessibility
3. Create `SourceCitation` component for consistent source display
4. Add HTTPS indicators and invalid URL warnings
5. Mobile-optimized touch targets

### 2.5 Success Criteria

- [ ] All links sanitized and XSS-proof
- [ ] WCAG 2.1 AA compliance for all interactive elements
- [ ] 100% of external links open in new tabs with proper rel attributes
- [ ] Mobile tap targets meet 44x44px minimum
- [ ] Source citations visually consistent across all report types
- [ ] Zero accessibility violations in automated testing (axe-core)

### 2.6 Dependencies

- **External:** `isomorphic-dompurify`, `rehype-sanitize` (replace rehypeRaw)
- **Internal:** Icons library, Tailwind CSS
- **Testing:** axe-core for accessibility testing

### 2.7 Risk Assessment

| Risk | Probability | Impact | Mitigation |
|------|------------|--------|------------|
| Breaking changes to existing reports | High | Medium | Comprehensive testing, gradual rollout with feature flag |
| Performance impact from sanitization | Low | Low | Memoize sanitization results, benchmark performance |
| Accessibility regressions | Medium | High | Automated testing with axe-core, manual screen reader testing |
| Browser compatibility issues | Low | Medium | Polyfills for older browsers, graceful degradation |

---

## 3. Report Format Standardization

### 3.1 Current State Analysis

**Location:** `/newdev/backend/app/services/report_service.py`

**Current Report Types:**

1. **generate_onepager** (Lines 21-170)
   - Basic one-pager with caching
   - Filters events with significance >= 40
   - No custom formatting options

2. **generate_onepager_with_filters** (Lines 345-507)
   - Advanced filtering: event types, keywords, min score
   - Supports custom prompts
   - Can use OpenAI or Gemini
   - No caching (too many parameter combinations)

3. **generate_dual_onepager** (Lines 509-689)
   - Generates reports with both Gemini and OpenAI
   - Parallel execution
   - Comparison metadata included
   - Not saved to database

4. **generate_global_onepager** (Lines 691-889)
   - Ecosystem-wide report across all companies
   - Selects top N events per category
   - Uses GPT-5 for narrative style
   - Industry/sub-industry filtering

5. **generate_program_impact_report** (Lines 172-225)
   - Before/after analysis for Scale AI program
   - Requires program_join_date on company
   - Compares metrics pre and post-program

6. **generate_portfolio_report** (Lines 227-299)
   - Portfolio-wide analysis
   - Aggregates events by company
   - Simple prompt-based generation

**Common Issues Observed:**

1. **Inconsistent Metadata Structure:**
```python
# onepager
"parameters": {
    "total_events_analyzed": len(significant_events),
    "total_events_before_filter": len(events),
    "min_significance_score": 40,
    "metrics": metrics,
}

# onepager_with_filters
"parameters": {
    "total_events_analyzed": len(filtered_events),
    "total_events_before_filter": len(events),
    "metrics": metrics,
    "filters": {...},
    "generation_metadata": generation_metadata,
}

# global_onepager
"parameters": {
    "total_companies_analyzed": len(companies),
    "total_events_analyzed": len(selected_events),
    "metrics": metrics,
    "category_summary": category_summary,
    "filters": {...},
    "generation_metadata": {...},
}
```

2. **Inconsistent Error Handling:**
   - Some functions raise ValueError, others return error dicts
   - No standardized error response format
   - Missing error codes for client-side handling

3. **Duplicate URL Resolution Code:**
   - Same URL resolution pattern copied across 4 methods
   - Lines 119-140, 441-463, 601-623, 819-841

4. **No Versioning:**
   - Report schema changes could break clients
   - No version field in report objects
   - No migration strategy for format changes

5. **Missing Timestamps:**
   - Not all reports have timeframe_start/timeframe_end
   - Inconsistent datetime handling (some ISO strings, some datetime objects)

6. **Output Format Variations:**
   - Some return saved report from DB
   - generate_dual_onepager returns dict (not saved)
   - Inconsistent response structure

### 3.2 Problem Statement

The current report generation system lacks standardization, leading to:

1. **Developer Friction:** Each report type has different interfaces and behaviors
2. **Testing Complexity:** Each format needs separate test cases
3. **Client Confusion:** Frontend must handle multiple response structures
4. **Maintenance Burden:** Duplicate code across methods
5. **Extensibility Issues:** Adding new report types requires reimplementing common patterns

**Impact:**
- Increased bug risk from code duplication
- Slower feature development
- Poor API discoverability
- Difficult to maintain backward compatibility

### 3.3 Requirements

#### Functional Requirements

**FR-REPORT-1:** Standard Report Schema
- **Priority:** P0 (Critical)
- **Description:** Define canonical report structure for all report types
- **Acceptance Criteria:**
  - Single Pydantic model for report responses
  - Version field for schema evolution
  - Consistent metadata structure
  - Standardized error format
  - All datetime fields in ISO 8601 format

**FR-REPORT-2:** Common Report Generation Pipeline
- **Priority:** P1 (High)
- **Description:** Extract shared logic into base class/utility functions
- **Acceptance Criteria:**
  - Base report generator class
  - Shared pre-processing (event filtering, URL resolution)
  - Shared post-processing (metadata enrichment, caching)
  - Hook points for report-specific logic
  - DRY principle applied to URL resolution

**FR-REPORT-3:** Unified Error Handling
- **Priority:** P1 (High)
- **Description:** Standardize error responses across all report types
- **Acceptance Criteria:**
  - Custom exception classes for different error types
  - Error codes for programmatic handling
  - Structured error messages
  - HTTP status code mapping
  - Error metadata (timestamp, request ID, details)

**FR-REPORT-4:** Report Metadata Standardization
- **Priority:** P1 (High)
- **Description:** Consistent metadata structure for all reports
- **Acceptance Criteria:**
  - Standard fields: generation_time, model_used, event_count, company_count
  - Optional fields clearly documented
  - Nested structure for filters and parameters
  - Performance metrics included
  - Source attribution (which API/model generated each section)

**FR-REPORT-5:** Report Type Registry
- **Priority:** P2 (Medium)
- **Description:** Centralized registry of available report types
- **Acceptance Criteria:**
  - Enum or registry pattern for report types
  - Metadata per type (description, required params, optional params)
  - API endpoint to list available report types
  - Documentation auto-generated from registry

**FR-REPORT-6:** Report Caching Strategy
- **Priority:** P2 (Medium)
- **Description:** Consistent caching rules across report types
- **Acceptance Criteria:**
  - Cache key generation algorithm documented
  - TTL configuration per report type
  - Cache invalidation hooks
  - Cache hit/miss metrics
  - Option to bypass cache per request

#### Non-Functional Requirements

**NFR-REPORT-1:** Backward Compatibility
- Reports generated with old format remain readable
- Version negotiation for API clients
- Deprecation warnings for old formats

**NFR-REPORT-2:** Performance
- Report generation time documented per type
- SLA: 95th percentile < 30 seconds
- Timeout handling consistent across types

**NFR-REPORT-3:** Testability
- Shared test fixtures for common scenarios
- Integration tests cover all report types
- Mock strategies documented

### 3.4 Proposed Solution Architecture

```python
# models/report.py
from enum import Enum
from typing import Optional, Dict, Any, List
from datetime import datetime
from pydantic import BaseModel, Field

class ReportType(str, Enum):
    ONEPAGER = "onepager"
    ONEPAGER_FILTERED = "onepager_filtered"
    DUAL_COMPARISON = "dual_comparison"
    GLOBAL_ECOSYSTEM = "global_ecosystem"
    PROGRAM_IMPACT = "program_impact"
    PORTFOLIO = "portfolio"

class ReportStatus(str, Enum):
    PENDING = "pending"
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"
    CACHED = "cached"

class GenerationMetadata(BaseModel):
    """Metadata about how report was generated."""
    model: str  # "gemini-2.5-pro", "gpt-4o"
    provider: str  # "gemini", "openai"
    temperature: Optional[float] = None
    generation_time_seconds: float
    tokens_used: Optional[Dict[str, int]] = None  # prompt, completion, total
    finish_reason: Optional[str] = None

class FilterParameters(BaseModel):
    """Filter parameters applied to events."""
    event_types: Optional[List[str]] = None
    min_score: Optional[int] = None
    keywords: Optional[List[str]] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    industry: Optional[str] = None
    sub_industries: Optional[List[str]] = None

class ReportMetrics(BaseModel):
    """Metrics about the data analyzed."""
    total_events_analyzed: int
    total_events_before_filter: int
    companies_analyzed: int = 1  # Default to 1 for single-company reports
    avg_significance_score: float
    event_type_breakdown: Dict[str, int]
    date_range_analyzed: Optional[Dict[str, str]] = None  # start, end

class StandardReportResponse(BaseModel):
    """Standard response format for all report types."""
    # Core fields
    report_id: str = Field(..., description="Unique report identifier")
    report_type: ReportType
    version: str = Field(default="1.0", description="Schema version")
    status: ReportStatus

    # Content
    title: str
    content: str  # Markdown content
    summary: Optional[str] = None  # Brief executive summary

    # Metadata
    company_id: Optional[str] = None  # null for multi-company reports
    company_name: Optional[str] = None
    generated_at: datetime

    # Generation details
    generation_metadata: GenerationMetadata
    metrics: ReportMetrics
    filters: Optional[FilterParameters] = None

    # Sources and events
    event_ids: List[str] = Field(default_factory=list)
    source_count: int = 0

    # Additional context
    insights: Optional[Dict[str, Any]] = None
    parameters: Optional[Dict[str, Any]] = None  # Report-specific params

    # Error handling
    error: Optional[str] = None
    error_code: Optional[str] = None

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }

# services/base_report_service.py
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
import logging
import time
from datetime import datetime

logger = logging.getLogger(__name__)

class BaseReportGenerator(ABC):
    """Base class for all report generators."""

    def __init__(self, gemini_service, openai_service, research_service):
        self.gemini = gemini_service
        self.openai = openai_service
        self.research = research_service

    async def generate_report(
        self,
        report_type: ReportType,
        **kwargs
    ) -> StandardReportResponse:
        """Main report generation pipeline."""
        start_time = time.time()

        try:
            # 1. Validate inputs
            self._validate_inputs(**kwargs)

            # 2. Fetch data
            logger.info(f"Fetching data for {report_type}")
            data = await self._fetch_data(**kwargs)

            # 3. Pre-process events
            logger.info(f"Pre-processing events")
            processed_data = await self._preprocess_events(data, **kwargs)

            # 4. Resolve URLs (common step)
            logger.info(f"Resolving URLs")
            await self._resolve_urls(processed_data)

            # 5. Generate report content (implemented by subclasses)
            logger.info(f"Generating report content")
            content = await self._generate_content(processed_data, **kwargs)

            # 6. Post-process and format
            logger.info(f"Formatting response")
            response = self._format_response(
                report_type=report_type,
                content=content,
                data=processed_data,
                generation_time=time.time() - start_time,
                **kwargs
            )

            # 7. Save to database (if needed)
            if kwargs.get('save_to_db', True):
                await self._save_report(response)

            return response

        except Exception as e:
            logger.error(f"Report generation failed: {e}", exc_info=True)
            return self._format_error_response(
                report_type=report_type,
                error=str(e),
                generation_time=time.time() - start_time,
                **kwargs
            )

    @abstractmethod
    async def _validate_inputs(self, **kwargs):
        """Validate report-specific inputs."""
        pass

    @abstractmethod
    async def _fetch_data(self, **kwargs) -> Dict[str, Any]:
        """Fetch required data for report generation."""
        pass

    async def _preprocess_events(
        self,
        data: Dict[str, Any],
        **kwargs
    ) -> Dict[str, Any]:
        """Common event preprocessing: filtering, sorting, deduplication."""
        events = data.get('events', [])

        # Apply filters
        filters = kwargs.get('filters', {})
        if filters.get('min_score'):
            events = [e for e in events if e.get('significance_score', 0) >= filters['min_score']]

        if filters.get('event_types'):
            events = [e for e in events if e.get('event_type') in filters['event_types']]

        if filters.get('keywords'):
            events = self._filter_by_keywords(events, filters['keywords'])

        # Convert datetime fields
        for event in events:
            if isinstance(event.get('event_date'), datetime):
                event['event_date'] = event['event_date'].isoformat()
            if isinstance(event.get('discovered_at'), datetime):
                event['discovered_at'] = event['discovered_at'].isoformat()

        data['events'] = events
        data['original_event_count'] = len(data.get('original_events', events))

        return data

    async def _resolve_urls(self, data: Dict[str, Any]):
        """Resolve VertexAI redirect URLs to final destinations."""
        from app.utils.url_resolver import resolve_urls_batch_enhanced

        events = data.get('events', [])

        # Collect URLs to resolve
        urls_to_resolve = []
        for event in events:
            url = event.get('source_url', '')
            if url and 'vertexaisearch.cloud.google.com' in url:
                urls_to_resolve.append(url)

        if not urls_to_resolve:
            return

        # Batch resolve
        logger.info(f"Resolving {len(urls_to_resolve)} URLs")
        url_results = await resolve_urls_batch_enhanced(urls_to_resolve)

        # Update events with resolved URLs
        for event in events:
            url = event.get('source_url', '')
            if url in url_results:
                result = url_results[url]
                if result.status == ResolutionStatus.SUCCESS:
                    event['source_url'] = result.resolved_url
                    event['_url_resolution_status'] = 'resolved'
                else:
                    event['_url_resolution_status'] = result.status.value
                    logger.warning(f"Failed to resolve URL for event {event.get('title')}: {result.error}")

    @abstractmethod
    async def _generate_content(
        self,
        data: Dict[str, Any],
        **kwargs
    ) -> str:
        """Generate report content. Implemented by subclasses."""
        pass

    def _format_response(
        self,
        report_type: ReportType,
        content: str,
        data: Dict[str, Any],
        generation_time: float,
        **kwargs
    ) -> StandardReportResponse:
        """Format standard report response."""
        events = data.get('events', [])

        # Calculate metrics
        metrics = ReportMetrics(
            total_events_analyzed=len(events),
            total_events_before_filter=data.get('original_event_count', len(events)),
            companies_analyzed=data.get('companies_analyzed', 1),
            avg_significance_score=sum(e.get('significance_score', 0) for e in events) / len(events) if events else 0,
            event_type_breakdown=self._calculate_event_breakdown(events),
            date_range_analyzed=self._calculate_date_range(events)
        )

        # Build response
        return StandardReportResponse(
            report_id=str(data.get('_id', '')),
            report_type=report_type,
            status=ReportStatus.COMPLETED,
            title=data.get('title', f'{report_type.value} Report'),
            content=content,
            company_id=kwargs.get('company_id'),
            company_name=data.get('company_name'),
            generated_at=datetime.utcnow(),
            generation_metadata=GenerationMetadata(
                model=kwargs.get('model', 'gemini-2.5-pro'),
                provider=kwargs.get('provider', 'gemini'),
                generation_time_seconds=round(generation_time, 2)
            ),
            metrics=metrics,
            filters=kwargs.get('filters'),
            event_ids=[str(e.get('_id', '')) for e in events],
            source_count=len(set(e.get('source_url') for e in events if e.get('source_url'))),
            insights=data.get('insights'),
            parameters=kwargs.get('parameters')
        )

    def _format_error_response(
        self,
        report_type: ReportType,
        error: str,
        generation_time: float,
        **kwargs
    ) -> StandardReportResponse:
        """Format error response."""
        return StandardReportResponse(
            report_id="",
            report_type=report_type,
            status=ReportStatus.FAILED,
            title="Report Generation Failed",
            content="",
            generated_at=datetime.utcnow(),
            generation_metadata=GenerationMetadata(
                model="",
                provider="",
                generation_time_seconds=round(generation_time, 2)
            ),
            metrics=ReportMetrics(
                total_events_analyzed=0,
                total_events_before_filter=0,
                companies_analyzed=0,
                avg_significance_score=0.0,
                event_type_breakdown={}
            ),
            error=error,
            error_code=self._classify_error(error)
        )

    def _calculate_event_breakdown(self, events: List[Dict]) -> Dict[str, int]:
        """Calculate event type distribution."""
        breakdown = {}
        for event in events:
            event_type = event.get('event_type', 'other')
            breakdown[event_type] = breakdown.get(event_type, 0) + 1
        return breakdown

    def _calculate_date_range(self, events: List[Dict]) -> Optional[Dict[str, str]]:
        """Calculate date range of events."""
        if not events:
            return None

        dates = [e.get('event_date') for e in events if e.get('event_date')]
        if not dates:
            return None

        return {
            'start': min(dates),
            'end': max(dates)
        }

    def _classify_error(self, error: str) -> str:
        """Classify error into error code."""
        error_lower = error.lower()

        if 'not found' in error_lower:
            return 'RESOURCE_NOT_FOUND'
        elif 'no events' in error_lower:
            return 'NO_DATA_AVAILABLE'
        elif 'timeout' in error_lower:
            return 'GENERATION_TIMEOUT'
        elif 'api key' in error_lower or 'authentication' in error_lower:
            return 'API_AUTH_FAILED'
        elif 'rate limit' in error_lower:
            return 'RATE_LIMIT_EXCEEDED'
        else:
            return 'INTERNAL_ERROR'

    async def _save_report(self, response: StandardReportResponse):
        """Save report to database."""
        from app.services.database_service import create_report

        report_data = {
            "company_id": response.company_id,
            "report_type": response.report_type.value,
            "title": response.title,
            "content": response.content,
            "insights": response.insights,
            "event_ids": response.event_ids,
            "parameters": {
                "metrics": response.metrics.dict(),
                "filters": response.filters.dict() if response.filters else None,
                "generation_metadata": response.generation_metadata.dict()
            }
        }

        saved = await create_report(report_data)
        response.report_id = str(saved['_id'])

# Concrete implementations
class OnePagerGenerator(BaseReportGenerator):
    """Generates standard one-pager reports."""

    async def _validate_inputs(self, **kwargs):
        company_id = kwargs.get('company_id')
        if not company_id:
            raise ValueError("company_id is required for one-pager report")

    async def _fetch_data(self, **kwargs) -> Dict[str, Any]:
        company_id = kwargs['company_id']
        start_date = kwargs.get('start_date')
        end_date = kwargs.get('end_date')

        company = await get_company_by_id(company_id)
        if not company:
            raise ValueError(f"Company {company_id} not found")

        events = await self.research.get_company_events_in_timeframe(
            company_id, start_date, end_date
        )

        return {
            'company': company,
            'events': events,
            'original_events': events.copy(),
            'company_name': company['name']
        }

    async def _generate_content(self, data: Dict[str, Any], **kwargs) -> str:
        company_name = data['company_name']
        events = data['events']
        insights = data.get('insights', {})

        return await self.gemini.generate_onepager_report(
            company_name, events, insights
        )

# Update report_service.py to use new architecture
class ReportService:
    def __init__(self):
        self.gemini = GeminiService()
        self.openai = OpenAIService()
        self.research = ResearchService()

        # Instantiate generators
        self.onepager_gen = OnePagerGenerator(self.gemini, self.openai, self.research)
        # ... other generators

    async def generate_onepager(
        self,
        company_id: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> StandardReportResponse:
        """Generate standard one-pager report."""
        return await self.onepager_gen.generate_report(
            report_type=ReportType.ONEPAGER,
            company_id=company_id,
            start_date=start_date,
            end_date=end_date,
            filters=FilterParameters(
                min_score=40,
                start_date=start_date,
                end_date=end_date
            )
        )
```

### 3.5 Success Criteria

- [ ] All 6 report types use StandardReportResponse
- [ ] URL resolution code deduplicated (single implementation)
- [ ] 90%+ code coverage for BaseReportGenerator
- [ ] API documentation auto-generated from Pydantic models
- [ ] Backward compatibility maintained for existing clients
- [ ] Report generation time unchanged or improved
- [ ] All error responses include error codes and structured details

### 3.6 Dependencies

- **Internal:** Pydantic models, database service, Gemini/OpenAI services
- **External:** None (uses existing libraries)

### 3.7 Risk Assessment

| Risk | Probability | Impact | Mitigation |
|------|------------|--------|------------|
| Breaking changes to API contracts | High | Critical | Versioned API endpoints, deprecation warnings |
| Performance regression from abstraction | Low | Medium | Benchmarking, profiling, async optimization |
| Incomplete migration of all report types | Medium | Medium | Phased rollout, feature flags |
| Database schema incompatibility | Low | High | Migration scripts, backward-compatible schema changes |

---

## 4. Global Metrics Dashboard

### 4.1 Current State Analysis

**Location:** `/newdev/backend/app/services/report_service.py` (Lines 691-889)

**Current Implementation:**

```python
async def generate_global_onepager(
    self,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    industry: Optional[str] = None,
    sub_industries: Optional[List[str]] = None,
    event_types: Optional[List[str]] = None,
    min_score: Optional[int] = None,
    top_n_per_category: int = 3,
) -> Dict[str, Any]:
    """Generate a global ecosystem one-pager across all companies using GPT-5."""

    # Get all companies (filtered by industry)
    companies = await get_companies(company_filters)

    # Get all events from these companies
    all_events = []
    for company in companies:
        events = await self.research.get_company_events_in_timeframe(...)
        all_events.extend(events)

    # Filter and select top N per category
    filtered_events = self.filter_events(all_events, ...)
    events_by_type = defaultdict(list)
    for event in filtered_events:
        events_by_type[event.get("event_type")].append(event)

    # Select top N by significance score
    selected_events = []
    for event_type in all_event_types:
        sorted_events = sorted(events_in_category, key=lambda x: x.get("significance_score"), reverse=True)
        top_events = sorted_events[:top_n_per_category]
        selected_events.extend(top_events)

    # Generate NYT-style report using GPT-5
    content = await self.openai.generate_global_onepager_report(...)

    # Save report
    saved_report = await create_report(report_data)
    return saved_report
```

**Frontend:**
- `/newdev/gemini-company-reporter (1)/components/GlobalOnePager.tsx`
- Provides filter UI: date range, industry, event types, min score, top N

**Current Behavior:**
- On-demand report generation only
- No persistent metrics tracking
- Re-aggregates all data each time
- No real-time updates
- No historical trends
- No comparative analysis

### 4.2 Problem Statement

**Key Limitations:**

1. **No Persistent Metrics:**
   - Ecosystem metrics calculated only during report generation
   - No historical tracking of portfolio health
   - Cannot see trends over time (month-over-month growth)

2. **Performance at Scale:**
   - Queries all companies and events each time
   - Expensive aggregations repeated for each report request
   - No pre-computed rollups for common queries

3. **Limited Visualization:**
   - Reports are static markdown text
   - No interactive charts or graphs
   - No drill-down capability from ecosystem → company level

4. **Missing Real-Time Capabilities:**
   - No dashboard showing current state at a glance
   - No alerts for significant changes (e.g., sudden increase in funding events)
   - No streaming updates as new events are discovered

5. **Lack of Comparative Analysis:**
   - Cannot compare current quarter vs previous quarter
   - No cohort analysis (e.g., companies joined in 2024 vs 2023)
   - No peer benchmarking

6. **No Exportable Data:**
   - Metrics locked in narrative text format
   - Cannot export to CSV/Excel for further analysis
   - No API endpoints for programmatic access to raw metrics

### 4.3 Requirements

#### Functional Requirements

**FR-METRICS-1:** Persistent Metrics Store
- **Priority:** P1 (High)
- **Description:** Database collection to store pre-computed ecosystem metrics
- **Acceptance Criteria:**
  - Daily/weekly/monthly rollups of key metrics
  - Metrics: total companies, active companies, events by type, avg significance, funding totals
  - Historical data retained for trend analysis
  - Efficient queries with proper indexing

**FR-METRICS-2:** Real-Time Aggregation Service
- **Priority:** P2 (Medium)
- **Description:** Background service to update metrics as events are added
- **Acceptance Criteria:**
  - Incremental updates on new event insertion
  - Scheduled full recalculation (daily at midnight)
  - Event-driven updates using MongoDB change streams
  - Idempotent operations (safe to retry)

**FR-METRICS-3:** Dashboard API Endpoints
- **Priority:** P1 (High)
- **Description:** REST API for fetching dashboard metrics
- **Acceptance Criteria:**
  - GET /api/metrics/ecosystem - Overall stats
  - GET /api/metrics/trends - Time-series data
  - GET /api/metrics/companies/top - Top performers
  - GET /api/metrics/events/distribution - Event type breakdown
  - Support for date range and filtering
  - Response time < 500ms (cached)

**FR-METRICS-4:** Interactive Dashboard UI
- **Priority:** P2 (Medium)
- **Description:** React dashboard component with charts and filters
- **Acceptance Criteria:**
  - Overview cards: total companies, events this month, avg significance
  - Time-series charts: events over time, funding trends
  - Event type distribution pie chart
  - Top companies by activity table
  - Date range selector and filter controls
  - Responsive design (mobile-friendly)

**FR-METRICS-5:** Comparative Analytics
- **Priority:** P2 (Medium)
- **Description:** Compare metrics across different time periods or cohorts
- **Acceptance Criteria:**
  - Month-over-month growth percentages
  - Year-over-year comparisons
  - Cohort analysis (companies by join date)
  - Industry/sector comparisons
  - Visual indicators (up/down arrows, color coding)

**FR-METRICS-6:** Data Export
- **Priority:** P3 (Low)
- **Description:** Export metrics and raw data in various formats
- **Acceptance Criteria:**
  - CSV export for all dashboard data
  - JSON export for programmatic access
  - PDF export of dashboard snapshot
  - Scheduled email reports (optional)

#### Non-Functional Requirements

**NFR-METRICS-1:** Performance
- Dashboard loads in < 2 seconds
- Metrics API responds in < 500ms (p95)
- Real-time updates without page refresh (WebSocket or polling)

**NFR-METRICS-2:** Scalability
- Support 1000+ companies without performance degradation
- Handle 10,000+ events per month
- Metrics calculation doesn't block event insertion

**NFR-METRICS-3:** Reliability
- Metrics service downtime doesn't affect core functionality
- Graceful degradation if metrics unavailable
- Automatic recovery from calculation failures

### 4.4 Proposed Solution Architecture

```python
# models/metrics.py
from datetime import datetime
from typing import Dict, List
from pydantic import BaseModel

class EcosystemMetrics(BaseModel):
    """Snapshot of ecosystem-wide metrics."""
    # Metadata
    snapshot_date: datetime
    period_start: datetime
    period_end: datetime

    # Company metrics
    total_companies: int
    active_companies: int  # Companies with events in period
    new_companies: int  # Added in period

    # Event metrics
    total_events: int
    events_by_type: Dict[str, int]
    avg_significance_score: float

    # Funding metrics
    total_funding_amount_cad: float
    funding_events_count: int
    largest_funding_round: float

    # Activity metrics
    events_per_company_avg: float
    most_active_companies: List[Dict[str, any]]  # Top 10

    # Trend data
    mom_growth_pct: float  # Month-over-month event growth
    yoy_growth_pct: float  # Year-over-year

class TimeSeriesMetrics(BaseModel):
    """Time-series data for charting."""
    labels: List[str]  # Date labels
    events_count: List[int]
    funding_amount: List[float]
    companies_active: List[int]

# services/metrics_service.py
from datetime import datetime, timedelta
from typing import Dict, Any
import logging

logger = logging.getLogger(__name__)

class MetricsService:
    """Service for calculating and storing ecosystem metrics."""

    async def calculate_daily_snapshot(self) -> EcosystemMetrics:
        """Calculate and store daily ecosystem metrics."""
        today = datetime.now().date()
        period_start = datetime(today.year, today.month, 1)  # First of month
        period_end = datetime(today.year, today.month, today.day, 23, 59, 59)

        # Get all companies
        companies = await get_companies()

        # Get events in current period
        events = await get_events({
            "event_date": {
                "$gte": period_start,
                "$lte": period_end
            }
        })

        # Calculate metrics
        metrics = EcosystemMetrics(
            snapshot_date=datetime.now(),
            period_start=period_start,
            period_end=period_end,
            total_companies=len(companies),
            active_companies=len(set(e['company_id'] for e in events)),
            new_companies=await self._count_new_companies(period_start, period_end),
            total_events=len(events),
            events_by_type=self._calculate_event_breakdown(events),
            avg_significance_score=self._calculate_avg_score(events),
            total_funding_amount_cad=self._calculate_total_funding(events),
            funding_events_count=len([e for e in events if e['event_type'] == 'funding']),
            largest_funding_round=self._get_largest_funding(events),
            events_per_company_avg=len(events) / len(companies) if companies else 0,
            most_active_companies=await self._get_top_companies(events),
            mom_growth_pct=await self._calculate_mom_growth(events),
            yoy_growth_pct=await self._calculate_yoy_growth(events)
        )

        # Save to database
        await self._save_metrics_snapshot(metrics)

        logger.info(f"Daily metrics calculated: {metrics.total_events} events, {metrics.total_companies} companies")
        return metrics

    async def get_ecosystem_metrics(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> EcosystemMetrics:
        """Get latest ecosystem metrics or calculate fresh."""
        # Try to fetch from cache/database
        cached = await self._get_cached_metrics(start_date, end_date)
        if cached:
            return cached

        # Calculate fresh if no cache
        return await self.calculate_daily_snapshot()

    async def get_time_series(
        self,
        period: str = "30d",  # 7d, 30d, 90d, 1y
        granularity: str = "daily"  # daily, weekly, monthly
    ) -> TimeSeriesMetrics:
        """Get time-series data for charts."""
        end_date = datetime.now()

        # Calculate start date
        if period == "7d":
            start_date = end_date - timedelta(days=7)
        elif period == "30d":
            start_date = end_date - timedelta(days=30)
        elif period == "90d":
            start_date = end_date - timedelta(days=90)
        elif period == "1y":
            start_date = end_date - timedelta(days=365)
        else:
            start_date = end_date - timedelta(days=30)

        # Fetch metrics snapshots in date range
        snapshots = await self._get_metrics_snapshots(start_date, end_date, granularity)

        # Format for time-series
        return TimeSeriesMetrics(
            labels=[s.snapshot_date.strftime("%Y-%m-%d") for s in snapshots],
            events_count=[s.total_events for s in snapshots],
            funding_amount=[s.total_funding_amount_cad for s in snapshots],
            companies_active=[s.active_companies for s in snapshots]
        )

    async def _save_metrics_snapshot(self, metrics: EcosystemMetrics):
        """Save metrics snapshot to database."""
        metrics_collection = get_database()['ecosystem_metrics']

        await metrics_collection.insert_one({
            "snapshot_date": metrics.snapshot_date,
            "period_start": metrics.period_start,
            "period_end": metrics.period_end,
            "metrics": metrics.dict()
        })

    # ... helper methods

# routes/metrics.py
from fastapi import APIRouter, Query
from app.services.metrics_service import MetricsService
from app.models.metrics import EcosystemMetrics, TimeSeriesMetrics

router = APIRouter()
metrics_service = MetricsService()

@router.get("/ecosystem", response_model=EcosystemMetrics)
async def get_ecosystem_metrics():
    """Get current ecosystem metrics."""
    return await metrics_service.get_ecosystem_metrics()

@router.get("/trends", response_model=TimeSeriesMetrics)
async def get_trends(
    period: str = Query("30d", regex="^(7d|30d|90d|1y)$"),
    granularity: str = Query("daily", regex="^(daily|weekly|monthly)$")
):
    """Get time-series metrics for charting."""
    return await metrics_service.get_time_series(period, granularity)

@router.get("/companies/top")
async def get_top_companies(
    limit: int = Query(10, ge=1, le=50),
    metric: str = Query("events", regex="^(events|funding|significance)$")
):
    """Get top companies by various metrics."""
    return await metrics_service.get_top_companies(limit, metric)

@router.get("/events/distribution")
async def get_event_distribution():
    """Get event type distribution."""
    metrics = await metrics_service.get_ecosystem_metrics()
    return metrics.events_by_type

@router.post("/recalculate")
async def trigger_recalculation():
    """Manually trigger metrics recalculation (admin only)."""
    await metrics_service.calculate_daily_snapshot()
    return {"message": "Metrics recalculation triggered"}

# Frontend: components/Dashboard.tsx
import React, { useEffect, useState } from 'react';
import { Line, Pie } from 'react-chartjs-2';
import { api } from '../services/api';

interface DashboardProps {}

export const Dashboard: React.FC<DashboardProps> = () => {
  const [metrics, setMetrics] = useState(null);
  const [trends, setTrends] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadDashboardData();
  }, []);

  const loadDashboardData = async () => {
    try {
      const [metricsData, trendsData] = await Promise.all([
        api.get('/metrics/ecosystem'),
        api.get('/metrics/trends?period=30d')
      ]);

      setMetrics(metricsData);
      setTrends(trendsData);
    } catch (error) {
      console.error('Failed to load dashboard:', error);
    } finally {
      setLoading(false);
    }
  };

  if (loading) return <LoadingSpinner />;

  return (
    <div className="p-6 space-y-6">
      {/* Overview Cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <MetricCard
          title="Total Companies"
          value={metrics.total_companies}
          change={metrics.mom_growth_pct}
          changeLabel="from last month"
        />
        <MetricCard
          title="Events This Month"
          value={metrics.total_events}
          change={metrics.mom_growth_pct}
        />
        <MetricCard
          title="Avg Significance"
          value={metrics.avg_significance_score.toFixed(1)}
        />
        <MetricCard
          title="Total Funding"
          value={`$${(metrics.total_funding_amount_cad / 1e6).toFixed(1)}M`}
        />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Events Over Time */}
        <div className="bg-white dark:bg-gray-800 p-6 rounded-lg shadow">
          <h3 className="text-lg font-semibold mb-4">Events Over Time</h3>
          <Line
            data={{
              labels: trends.labels,
              datasets: [{
                label: 'Events',
                data: trends.events_count,
                borderColor: 'rgb(59, 130, 246)',
                tension: 0.3
              }]
            }}
          />
        </div>

        {/* Event Type Distribution */}
        <div className="bg-white dark:bg-gray-800 p-6 rounded-lg shadow">
          <h3 className="text-lg font-semibold mb-4">Event Types</h3>
          <Pie
            data={{
              labels: Object.keys(metrics.events_by_type),
              datasets: [{
                data: Object.values(metrics.events_by_type),
                backgroundColor: [
                  '#3B82F6', '#10B981', '#F59E0B', '#EF4444',
                  '#8B5CF6', '#EC4899', '#14B8A6'
                ]
              }]
            }}
          />
        </div>
      </div>

      {/* Top Companies */}
      <div className="bg-white dark:bg-gray-800 p-6 rounded-lg shadow">
        <h3 className="text-lg font-semibold mb-4">Most Active Companies</h3>
        <table className="w-full">
          <thead>
            <tr className="border-b">
              <th className="text-left p-2">Company</th>
              <th className="text-right p-2">Events</th>
              <th className="text-right p-2">Avg Score</th>
              <th className="text-right p-2">Latest Activity</th>
            </tr>
          </thead>
          <tbody>
            {metrics.most_active_companies.map(company => (
              <tr key={company.id} className="border-b hover:bg-gray-50">
                <td className="p-2">{company.name}</td>
                <td className="text-right p-2">{company.event_count}</td>
                <td className="text-right p-2">{company.avg_score.toFixed(1)}</td>
                <td className="text-right p-2 text-sm text-gray-500">
                  {formatDate(company.latest_event_date)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
```

### 4.5 Success Criteria

- [ ] Dashboard loads in < 2 seconds
- [ ] Metrics API responds in < 500ms
- [ ] Daily metrics calculation completes in < 5 seconds
- [ ] Time-series charts render smoothly (60fps)
- [ ] Export to CSV functional for all data tables
- [ ] Mobile-responsive dashboard layout
- [ ] Real-time updates via polling (30-second interval)

### 4.6 Dependencies

- **Backend:** MongoDB for metrics storage, FastAPI for API endpoints
- **Frontend:** Chart.js or Recharts for visualizations
- **Infrastructure:** Background job scheduler (cron or Celery) for daily calculations

### 4.7 Risk Assessment

| Risk | Probability | Impact | Mitigation |
|------|------------|--------|------------|
| Performance degradation with large datasets | Medium | High | Implement pagination, indexing, data rollups |
| Metrics calculation failures | Low | Medium | Retry logic, alerting, manual recalculation endpoint |
| Chart rendering performance issues | Low | Low | Virtual scrolling, lazy loading, data sampling |
| Real-time update overhead | Low | Medium | Debouncing, WebSocket optimization, fallback to polling |

---

## 5. Integration Requirements

### 5.1 Cross-Component Dependencies

**Integration Matrix:**

| Improvement | Depends On | Impacts |
|-------------|-----------|---------|
| URL Resolution | None | All report generation functions |
| HTML Rendering | URL Resolution (resolved URLs) | ReportDisplay, DualReportDisplay |
| Report Standardization | URL Resolution | All report types, API contracts |
| Global Metrics | Report Standardization (metrics models) | Dashboard UI, Report generation |

**Critical Path:**
1. URL Resolution (foundational)
2. Report Standardization (enables consistency)
3. HTML Rendering & Global Metrics (parallel, independent)

### 5.2 API Versioning Strategy

**Approach:** URL-based versioning with backward compatibility

```python
# v1 endpoints (current)
@router.post("/api/reports/onepager/{company_id}")
async def generate_onepager_v1(company_id: str):
    # Old format
    return legacy_format()

# v2 endpoints (new standardized format)
@router.post("/api/v2/reports/onepager/{company_id}")
async def generate_onepager_v2(company_id: str):
    # New StandardReportResponse format
    return standardized_format()
```

**Migration Plan:**
1. Deploy v2 endpoints alongside v1
2. Update frontend to use v2 progressively
3. Deprecate v1 after 3 months (with warnings)
4. Remove v1 after 6 months

### 5.3 Database Migration Strategy

**New Collections:**
- `ecosystem_metrics` - For global metrics dashboard
- `url_resolution_cache` - For URL resolution caching (optional, can use Redis)

**Schema Changes:**
- `reports` collection: Add `version` field (default "1.0")
- `events` collection: Add `_url_resolution_status` field (optional metadata)

**Migration Script:**
```python
# migrations/add_report_version.py
async def migrate():
    reports = get_database()['reports']
    result = await reports.update_many(
        {"version": {"$exists": False}},
        {"$set": {"version": "1.0"}}
    )
    print(f"Updated {result.modified_count} reports")
```

### 5.4 Backward Compatibility Requirements

**Critical Requirements:**
1. Existing API endpoints continue to work unchanged
2. Old report format readable by new system
3. Frontend gracefully handles both old and new response formats

**Strategy:**
- Adapter pattern for old → new format conversion
- Feature flags to enable/disable new features incrementally
- Comprehensive integration tests for both formats

### 5.5 Testing Requirements

**Unit Tests:**
- URL resolver: test all error cases, caching, batch processing
- Report generators: test each report type with standard inputs
- Metrics service: test calculation logic, edge cases

**Integration Tests:**
- End-to-end report generation with real Gemini/OpenAI calls (mocked)
- URL resolution with real HTTP requests (record/replay with VCR)
- Dashboard API with real database queries

**Performance Tests:**
- Load test: 100 concurrent report generation requests
- Stress test: 1000 companies, 10,000 events
- Latency test: p50, p95, p99 for all API endpoints

**Accessibility Tests:**
- axe-core for automated WCAG compliance
- Manual screen reader testing (NVDA, JAWS)
- Keyboard navigation testing

### 5.6 Deployment Strategy

**Phased Rollout:**

**Phase 1: URL Resolution (Week 1)**
- Deploy enhanced url_resolver.py
- Monitor error rates and resolution times
- Rollback plan: revert to simple HEAD-only version

**Phase 2: Report Standardization (Week 2-3)**
- Deploy base report generator classes
- Migrate onepager first (most used)
- Gradual migration of remaining report types
- Feature flag: `USE_STANDARD_FORMAT` (default false)

**Phase 3: HTML Rendering (Week 3)**
- Deploy SafeMarkdownLink component
- Replace rehypeRaw with rehypeSanitize
- Update all report displays
- Feature flag: `USE_SAFE_LINKS` (default true)

**Phase 4: Global Metrics (Week 4)**
- Deploy metrics service
- Run initial metrics calculation
- Deploy dashboard UI
- Feature flag: `ENABLE_DASHBOARD` (default true for admins)

**Phase 5: Validation & Stabilization (Week 5)**
- Monitor all systems in production
- Collect user feedback
- Fix bugs and performance issues
- Prepare for general availability

### 5.7 Monitoring and Alerting

**Key Metrics:**
- URL resolution success rate (target: >95%)
- Report generation latency (target: p95 < 30s)
- API error rate (target: <1%)
- Dashboard load time (target: <2s)
- Cache hit rate (target: >70%)

**Alerts:**
- Critical: URL resolution failure rate > 10%
- Critical: Report generation failures > 5%
- Warning: Dashboard latency > 5s
- Warning: Cache hit rate < 50%

### 5.8 Documentation Requirements

**Developer Documentation:**
- API reference for all new endpoints
- Migration guide for v1 → v2
- Architecture decision records (ADRs)

**User Documentation:**
- Feature guide for global metrics dashboard
- Report interpretation guide
- Troubleshooting common issues

---

## 6. Testing Strategy

### 6.1 Test Coverage Requirements

**Target Coverage:**
- Unit tests: 90%+ coverage for business logic
- Integration tests: Critical user paths covered
- E2E tests: Smoke tests for all major features

### 6.2 Test Scenarios

**URL Resolution:**
```python
# test_url_resolver.py
async def test_resolve_vertexai_redirect():
    url = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/ABC123"
    result = await resolve_url_enhanced(url)
    assert result.status == ResolutionStatus.SUCCESS
    assert result.resolved_url != url
    assert "techcrunch.com" in result.resolved_url

async def test_resolve_with_head_failure_fallback():
    url = "https://example.com/no-head-support"
    result = await resolve_url_enhanced(url)
    assert result.status == ResolutionStatus.SUCCESS
    assert result.attempts == 1

async def test_batch_resolution_partial_failure():
    urls = [
        "https://valid.com/article",
        "https://invalid-domain-12345.com",
        "https://timeout.com/slow"
    ]
    results = await resolve_urls_batch_enhanced(urls, timeout=5)
    assert results["https://valid.com/article"].status == ResolutionStatus.SUCCESS
    assert results["https://invalid-domain-12345.com"].status in [
        ResolutionStatus.PERM_FAILURE, ResolutionStatus.TEMP_FAILURE
    ]
```

**Report Standardization:**
```python
# test_report_service.py
async def test_onepager_standard_format():
    response = await report_service.generate_onepager(company_id="test123")
    assert isinstance(response, StandardReportResponse)
    assert response.version == "1.0"
    assert response.report_type == ReportType.ONEPAGER
    assert response.metrics.total_events_analyzed > 0

async def test_error_response_format():
    response = await report_service.generate_onepager(company_id="nonexistent")
    assert response.status == ReportStatus.FAILED
    assert response.error_code == "RESOURCE_NOT_FOUND"
    assert response.error is not None
```

**HTML Rendering:**
```typescript
// SafeMarkdownLink.test.tsx
describe('SafeMarkdownLink', () => {
  it('sanitizes javascript: URLs', () => {
    const { container } = render(
      <SafeMarkdownLink href="javascript:alert('XSS')">Click</SafeMarkdownLink>
    );
    expect(container.querySelector('a')).toBeNull();
    expect(container.querySelector('span')).toBeInTheDocument();
  });

  it('shows HTTPS indicator for secure links', () => {
    const { getByTitle } = render(
      <SafeMarkdownLink href="https://secure.com">Link</SafeMarkdownLink>
    );
    expect(getByTitle(/Open secure.com/)).toBeInTheDocument();
  });

  it('meets accessibility standards', async () => {
    const { container } = render(
      <SafeMarkdownLink href="https://example.com">Link</SafeMarkdownLink>
    );
    const results = await axe(container);
    expect(results).toHaveNoViolations();
  });
});
```

**Global Metrics:**
```python
# test_metrics_service.py
async def test_daily_snapshot_calculation():
    metrics = await metrics_service.calculate_daily_snapshot()
    assert metrics.total_companies > 0
    assert metrics.total_events >= 0
    assert metrics.avg_significance_score >= 0
    assert len(metrics.events_by_type) > 0

async def test_time_series_30_days():
    trends = await metrics_service.get_time_series(period="30d")
    assert len(trends.labels) <= 30
    assert len(trends.events_count) == len(trends.labels)
```

### 6.3 Performance Benchmarks

```python
# benchmark_url_resolution.py
import asyncio
import time

async def benchmark_url_resolution():
    urls = ["https://vertexaisearch.cloud.google.com/redirect/..." for _ in range(100)]

    start = time.time()
    results = await resolve_urls_batch_enhanced(urls, max_concurrency=10)
    duration = time.time() - start

    success_count = sum(1 for r in results.values() if r.status == ResolutionStatus.SUCCESS)

    print(f"Resolved {len(urls)} URLs in {duration:.2f}s")
    print(f"Success rate: {success_count}/{len(urls)} ({success_count/len(urls)*100:.1f}%)")
    print(f"Avg time per URL: {duration/len(urls)*1000:.1f}ms")

asyncio.run(benchmark_url_resolution())
```

---

## 7. Implementation Timeline

### 7.1 Gantt Chart

```
Week 1: URL Resolution Fixes
├── Day 1-2: Implement enhanced resolver with retry logic
├── Day 3: Add caching and batch improvements
├── Day 4: Integration testing
└── Day 5: Deploy and monitor

Week 2: Report Standardization (Part 1)
├── Day 1-2: Create StandardReportResponse model and BaseReportGenerator
├── Day 3: Migrate generate_onepager to new format
├── Day 4: Migrate generate_program_impact_report
└── Day 5: Testing and bug fixes

Week 3: Report Standardization (Part 2) & HTML Rendering
├── Day 1-2: Migrate remaining report types (dual, global, portfolio)
├── Day 3: Implement SafeMarkdownLink component
├── Day 4: Update ReportDisplay and DualReportDisplay
└── Day 5: Accessibility testing

Week 4: Global Metrics Dashboard
├── Day 1-2: Implement metrics service and database models
├── Day 3: Create API endpoints
├── Day 4-5: Build dashboard UI with charts

Week 5: Integration, Testing & Polish
├── Day 1-2: End-to-end integration testing
├── Day 3: Performance optimization
├── Day 4: Documentation updates
└── Day 5: Final deployment and monitoring setup
```

### 7.2 Resource Allocation

**Backend Development:** 2 developers
- URL Resolution & Report Standardization: Developer 1
- Metrics Service & API: Developer 2

**Frontend Development:** 1 developer
- HTML Rendering improvements
- Dashboard UI implementation

**QA/Testing:** 1 tester (part-time)
- Test case development
- Automated testing
- Manual testing and validation

**DevOps:** 1 engineer (part-time)
- Deployment pipeline
- Monitoring setup
- Database migrations

---

## 8. Appendices

### 8.1 Glossary

- **VertexAI URL:** Temporary redirect URL from Google's Vertex AI Search service
- **URL Resolution:** Process of following redirects to obtain final destination URL
- **SSRF:** Server-Side Request Forgery - security vulnerability
- **Rehype:** HTML processor for React Markdown
- **DOMPurify:** Library for sanitizing HTML to prevent XSS
- **WCAG:** Web Content Accessibility Guidelines
- **Pydantic:** Python data validation library
- **TTL:** Time To Live (cache expiration)

### 8.2 References

- [httpx Documentation](https://www.python-httpx.org/)
- [React Markdown](https://github.com/remarkjs/react-markdown)
- [DOMPurify](https://github.com/cure53/DOMPurify)
- [Pydantic V2](https://docs.pydantic.dev/)
- [WCAG 2.1 Guidelines](https://www.w3.org/WAI/WCAG21/quickref/)
- [FastAPI Best Practices](https://fastapi.tiangolo.com/tutorial/)
- [MongoDB Indexing Strategies](https://www.mongodb.com/docs/manual/indexes/)

### 8.3 Change Log

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2025-10-23 | SPARC Agent | Initial specification document |

---

## Approval & Sign-off

**Document Status:** Draft
**Review Status:** Pending Technical Review
**Approval Required From:**
- [ ] Backend Lead
- [ ] Frontend Lead
- [ ] Product Manager
- [ ] QA Lead
- [ ] Security Engineer

**Target Approval Date:** 2025-10-30
**Implementation Start Date:** 2025-11-01

---

**END OF SPECIFICATION**
