# GoldenEye v2 - SPARC Architecture Design

## Document Overview

This architecture document defines the system design for 5 key improvement areas in GoldenEye v2:
1. URL Resolution Architecture
2. Frontend Rendering Architecture
3. Standardized Report Structure
4. Global Metrics System
5. System Integration

**Version:** 1.0
**Last Updated:** 2025-10-23
**Status:** Design Phase

---

## Table of Contents

1. [URL Resolution Architecture](#1-url-resolution-architecture)
2. [Frontend Rendering Architecture](#2-frontend-rendering-architecture)
3. [Standardized Report Structure](#3-standardized-report-structure)
4. [Global Metrics System](#4-global-metrics-system)
5. [System Integration](#5-system-integration)
6. [Implementation Roadmap](#6-implementation-roadmap)

---

## 1. URL Resolution Architecture

### 1.1 Problem Statement

Current system has URL resolution issues:
- VertexAI redirect URLs (vertexaisearch.cloud.google.com) need to be resolved to final destinations
- No caching mechanism for resolved URLs
- Limited retry logic and error handling
- Sequential processing causes performance bottlenecks
- No persistence of resolved URLs

### 1.2 Solution Architecture

#### 1.2.1 Enhanced URL Resolver Service

```python
# app/services/url_resolver_service.py

from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from enum import Enum
import asyncio
import httpx
from app.core.database import get_collections
from app.core.config import settings

class ResolverStrategy(Enum):
    """URL resolution strategies"""
    DIRECT = "direct"              # Use URL as-is
    HEAD_REQUEST = "head_request"  # Follow redirects via HEAD
    GET_REQUEST = "get_request"    # Full GET request (fallback)
    CACHED = "cached"              # Retrieved from cache

class URLResolutionResult:
    """Result of URL resolution attempt"""
    def __init__(
        self,
        original_url: str,
        resolved_url: str,
        strategy: ResolverStrategy,
        success: bool,
        error: Optional[str] = None,
        redirects: int = 0,
        response_time_ms: float = 0.0,
        cached: bool = False
    ):
        self.original_url = original_url
        self.resolved_url = resolved_url
        self.strategy = strategy
        self.success = success
        self.error = error
        self.redirects = redirects
        self.response_time_ms = response_time_ms
        self.cached = cached
        self.resolved_at = datetime.utcnow()

class URLResolverService:
    """
    Enhanced URL resolver with caching, retry logic, and batch processing.

    Features:
    - Database-backed persistent cache
    - Exponential backoff retry logic
    - Batch processing with concurrency control
    - Multiple resolution strategies
    - Comprehensive error handling
    """

    def __init__(
        self,
        max_concurrent: int = 10,
        timeout: int = 15,
        max_retries: int = 3,
        cache_ttl_days: int = 30
    ):
        self.max_concurrent = max_concurrent
        self.timeout = timeout
        self.max_retries = max_retries
        self.cache_ttl_days = cache_ttl_days
        self.collections = get_collections()

    async def resolve_urls_batch(
        self,
        urls: List[str],
        use_cache: bool = True,
        force_refresh: bool = False
    ) -> Dict[str, URLResolutionResult]:
        """
        Resolve multiple URLs in parallel with caching.

        Args:
            urls: List of URLs to resolve
            use_cache: Whether to use cached results
            force_refresh: Force re-resolution even if cached

        Returns:
            Dict mapping original URL to resolution result
        """
        results = {}
        urls_to_resolve = []

        # Check cache first
        if use_cache and not force_refresh:
            cached_results = await self._get_cached_urls(urls)
            results.update(cached_results)
            urls_to_resolve = [url for url in urls if url not in results]
        else:
            urls_to_resolve = urls

        if not urls_to_resolve:
            return results

        # Process URLs in batches to limit concurrency
        semaphore = asyncio.Semaphore(self.max_concurrent)

        async def resolve_with_semaphore(url: str):
            async with semaphore:
                return await self._resolve_single_url(url)

        # Resolve all URLs concurrently
        tasks = [resolve_with_semaphore(url) for url in urls_to_resolve]
        resolved_results = await asyncio.gather(*tasks, return_exceptions=True)

        # Process results
        for url, result in zip(urls_to_resolve, resolved_results):
            if isinstance(result, Exception):
                results[url] = URLResolutionResult(
                    original_url=url,
                    resolved_url=url,
                    strategy=ResolverStrategy.DIRECT,
                    success=False,
                    error=str(result)
                )
            else:
                results[url] = result
                # Cache successful resolutions
                if result.success and use_cache:
                    await self._cache_url_resolution(result)

        return results

    async def _resolve_single_url(
        self,
        url: str
    ) -> URLResolutionResult:
        """
        Resolve a single URL with retry logic.

        Strategy:
        1. Try HEAD request (fastest, follows redirects)
        2. If HEAD fails, try GET request
        3. If both fail, return original URL with error
        """
        if not url or not url.startswith('http'):
            return URLResolutionResult(
                original_url=url,
                resolved_url=url,
                strategy=ResolverStrategy.DIRECT,
                success=False,
                error="Invalid URL format"
            )

        # Try HEAD request first
        for attempt in range(self.max_retries):
            try:
                start_time = datetime.utcnow()
                result = await self._try_head_request(url)
                response_time = (datetime.utcnow() - start_time).total_seconds() * 1000

                if result:
                    return URLResolutionResult(
                        original_url=url,
                        resolved_url=result['final_url'],
                        strategy=ResolverStrategy.HEAD_REQUEST,
                        success=True,
                        redirects=result['redirect_count'],
                        response_time_ms=response_time
                    )
            except httpx.TimeoutException:
                if attempt == self.max_retries - 1:
                    break
                await asyncio.sleep(2 ** attempt)  # Exponential backoff
            except httpx.HTTPError as e:
                # Try GET request as fallback
                try:
                    result = await self._try_get_request(url)
                    if result:
                        return URLResolutionResult(
                            original_url=url,
                            resolved_url=result['final_url'],
                            strategy=ResolverStrategy.GET_REQUEST,
                            success=True,
                            redirects=result['redirect_count'],
                            response_time_ms=0.0
                        )
                except Exception as fallback_error:
                    pass
                break

        # If all attempts fail, return original URL
        return URLResolutionResult(
            original_url=url,
            resolved_url=url,
            strategy=ResolverStrategy.DIRECT,
            success=False,
            error="All resolution attempts failed"
        )

    async def _try_head_request(self, url: str) -> Optional[Dict]:
        """Execute HEAD request and follow redirects"""
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=self.timeout
        ) as client:
            response = await client.head(url)
            return {
                'final_url': str(response.url),
                'redirect_count': len(response.history),
                'status_code': response.status_code
            }

    async def _try_get_request(self, url: str) -> Optional[Dict]:
        """Execute GET request as fallback"""
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=self.timeout
        ) as client:
            response = await client.get(url)
            return {
                'final_url': str(response.url),
                'redirect_count': len(response.history),
                'status_code': response.status_code
            }

    async def _get_cached_urls(
        self,
        urls: List[str]
    ) -> Dict[str, URLResolutionResult]:
        """Retrieve cached URL resolutions from database"""
        cutoff_date = datetime.utcnow() - timedelta(days=self.cache_ttl_days)

        cached = {}
        cursor = self.collections['url_cache'].find({
            'original_url': {'$in': urls},
            'resolved_at': {'$gte': cutoff_date},
            'success': True
        })

        async for doc in cursor:
            cached[doc['original_url']] = URLResolutionResult(
                original_url=doc['original_url'],
                resolved_url=doc['resolved_url'],
                strategy=ResolverStrategy.CACHED,
                success=True,
                redirects=doc.get('redirects', 0),
                response_time_ms=0.0,
                cached=True
            )

        return cached

    async def _cache_url_resolution(
        self,
        result: URLResolutionResult
    ):
        """Store URL resolution in database cache"""
        cache_doc = {
            'original_url': result.original_url,
            'resolved_url': result.resolved_url,
            'strategy': result.strategy.value,
            'success': result.success,
            'redirects': result.redirects,
            'resolved_at': result.resolved_at,
            'expires_at': result.resolved_at + timedelta(days=self.cache_ttl_days)
        }

        # Upsert to handle re-caching
        await self.collections['url_cache'].update_one(
            {'original_url': result.original_url},
            {'$set': cache_doc},
            upsert=True
        )

    async def get_cache_stats(self) -> Dict:
        """Get statistics about URL cache"""
        total = await self.collections['url_cache'].count_documents({})

        cutoff_date = datetime.utcnow() - timedelta(days=self.cache_ttl_days)
        valid = await self.collections['url_cache'].count_documents({
            'resolved_at': {'$gte': cutoff_date}
        })

        return {
            'total_cached_urls': total,
            'valid_cached_urls': valid,
            'expired_cached_urls': total - valid,
            'cache_ttl_days': self.cache_ttl_days
        }

    async def clear_expired_cache(self) -> int:
        """Remove expired cache entries"""
        cutoff_date = datetime.utcnow() - timedelta(days=self.cache_ttl_days)
        result = await self.collections['url_cache'].delete_many({
            'resolved_at': {'$lt': cutoff_date}
        })
        return result.deleted_count
```

#### 1.2.2 Database Schema for URL Cache

```python
# MongoDB Collection: url_cache

{
    "_id": ObjectId,
    "original_url": str,           # The redirect URL (e.g., VertexAI URL)
    "resolved_url": str,           # The final destination URL
    "strategy": str,               # Resolution strategy used
    "success": bool,               # Whether resolution succeeded
    "redirects": int,              # Number of redirects followed
    "resolved_at": datetime,       # When URL was resolved
    "expires_at": datetime,        # Cache expiration time
    "response_time_ms": float,     # Resolution time in milliseconds
    "metadata": {                  # Optional metadata
        "status_code": int,
        "content_type": str,
        "error_message": str
    }
}

# Indexes:
db.url_cache.create_index([("original_url", 1)], unique=True)
db.url_cache.create_index([("resolved_at", 1)])
db.url_cache.create_index([("expires_at", 1)])
```

#### 1.2.3 Integration in Report Generation

```python
# Updated integration in report_service.py

async def generate_onepager(
    self,
    company_id: str,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Generate one-pager with enhanced URL resolution."""

    # ... existing event fetching logic ...

    # NEW: Use enhanced URL resolver service
    from app.services.url_resolver_service import URLResolverService

    resolver = URLResolverService(
        max_concurrent=10,
        timeout=15,
        max_retries=3,
        cache_ttl_days=30
    )

    # Collect URLs that need resolution
    urls_to_resolve = []
    for event in events_json_safe:
        url = event.get("source_url", "")
        if url and "vertexaisearch.cloud.google.com" in url:
            urls_to_resolve.append(url)

    # Resolve URLs in batch with caching
    if urls_to_resolve:
        logger.info(f"🔗 Resolving {len(urls_to_resolve)} URLs with caching...")
        resolution_results = await resolver.resolve_urls_batch(
            urls_to_resolve,
            use_cache=True,
            force_refresh=False
        )

        # Update event URLs
        for event in events_json_safe:
            url = event.get("source_url", "")
            if url in resolution_results:
                result = resolution_results[url]
                event["source_url"] = result.resolved_url
                event["url_resolution_metadata"] = {
                    "strategy": result.strategy.value,
                    "success": result.success,
                    "cached": result.cached,
                    "response_time_ms": result.response_time_ms
                }

        # Log resolution statistics
        successful = sum(1 for r in resolution_results.values() if r.success)
        cached = sum(1 for r in resolution_results.values() if r.cached)
        logger.info(
            f"✅ URL Resolution: {successful}/{len(urls_to_resolve)} successful, "
            f"{cached} from cache"
        )

    # Continue with report generation...
```

#### 1.2.4 URL Resolution Monitoring

```python
# app/routes/system.py

from fastapi import APIRouter
from app.services.url_resolver_service import URLResolverService

router = APIRouter(prefix="/api/system", tags=["system"])

@router.get("/url-cache/stats")
async def get_url_cache_stats():
    """Get URL cache statistics"""
    resolver = URLResolverService()
    stats = await resolver.get_cache_stats()
    return stats

@router.post("/url-cache/clear-expired")
async def clear_expired_cache():
    """Clear expired URL cache entries"""
    resolver = URLResolverService()
    deleted = await resolver.clear_expired_cache()
    return {"deleted_count": deleted}

@router.post("/url-cache/test-resolution")
async def test_url_resolution(urls: List[str]):
    """Test URL resolution (for debugging)"""
    resolver = URLResolverService()
    results = await resolver.resolve_urls_batch(urls, use_cache=False)
    return {
        url: {
            "resolved_url": result.resolved_url,
            "success": result.success,
            "strategy": result.strategy.value,
            "error": result.error
        }
        for url, result in results.items()
    }
```

#### 1.2.5 Data Flow Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                    Report Generation Flow                        │
└─────────────────────────────────────────────────────────────────┘

1. Fetch Events from DB
         │
         ▼
2. Extract Source URLs ──────────────────────────────┐
         │                                            │
         ▼                                            │
3. Check URL Cache (MongoDB)                          │
         │                                            │
         ├─ HIT  ─────► Use Cached Resolution ───────┤
         │                                            │
         └─ MISS ────► Resolve URLs                  │
                        │                             │
                        ├─ HEAD Request (Primary)    │
                        ├─ GET Request (Fallback)    │
                        └─ Store in Cache            │
                                                      │
                                                      ▼
4. Update Event URLs with Resolved URLs ◄─────── All URLs Resolved
         │
         ▼
5. Generate Report Content
         │
         ▼
6. Save Report to DB
```

---

## 2. Frontend Rendering Architecture

### 2.1 Problem Statement

Current frontend has rendering issues:
- Raw markdown rendering without proper link handling
- No URL sanitization for security
- Inconsistent link styling across reports
- Poor mobile responsiveness
- No support for interactive elements in reports

### 2.2 Solution Architecture

#### 2.2.1 React Component Hierarchy

```
ReportContainer
├── ReportHeader
│   ├── ReportTitle
│   ├── ReportMetadata
│   └── ReportActions (Download, Share, etc.)
├── ReportContent
│   ├── MarkdownRenderer (Enhanced)
│   │   ├── SafeLink (Sanitized external links)
│   │   ├── CodeBlock (Syntax highlighting)
│   │   ├── Table (Responsive tables)
│   │   └── Citation (Inline citations)
│   └── ReportSections
│       ├── ExecutiveSummary
│       ├── KeyMetrics
│       ├── EventTimeline
│       └── SourcesSection
└── ReportFooter
    ├── GenerationInfo
    └── SourceCitations
```

#### 2.2.2 Enhanced Markdown Renderer Component

```tsx
// components/reports/MarkdownRenderer.tsx

import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeRaw from 'rehype-raw';
import rehypeSanitize, { defaultSchema } from 'rehype-sanitize';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism';
import { ExternalLinkIcon, CheckCircleIcon } from './icons';

interface MarkdownRendererProps {
  content: string;
  className?: string;
  enableCitations?: boolean;
}

// Custom sanitization schema for secure link rendering
const customSchema = {
  ...defaultSchema,
  attributes: {
    ...defaultSchema.attributes,
    a: [
      ...(defaultSchema.attributes?.a || []),
      ['target', '_blank'],
      ['rel', 'noopener', 'noreferrer'],
      ['className']
    ]
  }
};

export const MarkdownRenderer: React.FC<MarkdownRendererProps> = ({
  content,
  className = '',
  enableCitations = true
}) => {
  return (
    <div className={`markdown-content prose prose-slate dark:prose-invert max-w-none ${className}`}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[
          rehypeRaw,
          [rehypeSanitize, customSchema]
        ]}
        components={{
          // Custom link component with security and styling
          a: ({ node, children, href, ...props }) => (
            <SafeLink href={href} {...props}>
              {children}
            </SafeLink>
          ),

          // Custom code block with syntax highlighting
          code: ({ node, inline, className, children, ...props }) => {
            const match = /language-(\w+)/.exec(className || '');
            return !inline && match ? (
              <SyntaxHighlighter
                style={oneDark}
                language={match[1]}
                PreTag="div"
                {...props}
              >
                {String(children).replace(/\n$/, '')}
              </SyntaxHighlighter>
            ) : (
              <code className={className} {...props}>
                {children}
              </code>
            );
          },

          // Responsive table wrapper
          table: ({ children, ...props }) => (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-gray-200 dark:divide-gray-700" {...props}>
                {children}
              </table>
            </div>
          ),

          // Enhanced headings with anchor links
          h1: ({ children, ...props }) => (
            <h1 className="scroll-mt-20" {...props}>
              {children}
            </h1>
          ),
          h2: ({ children, ...props }) => (
            <h2 className="scroll-mt-20" {...props}>
              {children}
            </h2>
          ),
          h3: ({ children, ...props }) => (
            <h3 className="scroll-mt-20" {...props}>
              {children}
            </h3>
          ),
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
};

// Safe link component with sanitization and security
interface SafeLinkProps {
  href?: string;
  children: React.ReactNode;
  className?: string;
}

const SafeLink: React.FC<SafeLinkProps> = ({ href, children, className = '' }) => {
  // URL validation and sanitization
  const sanitizeUrl = (url: string | undefined): string | null => {
    if (!url) return null;

    // Only allow http and https protocols
    const allowedProtocols = ['http:', 'https:'];
    try {
      const parsed = new URL(url);
      if (!allowedProtocols.includes(parsed.protocol)) {
        return null;
      }
      return url;
    } catch {
      return null;
    }
  };

  const sanitizedHref = sanitizeUrl(href);

  if (!sanitizedHref) {
    return <span className="text-gray-500">{children}</span>;
  }

  const isExternal = sanitizedHref.startsWith('http');

  return (
    <a
      href={sanitizedHref}
      target={isExternal ? '_blank' : undefined}
      rel={isExternal ? 'noopener noreferrer' : undefined}
      className={`
        text-blue-600 dark:text-blue-400
        hover:text-blue-800 dark:hover:text-blue-300
        hover:underline
        inline-flex items-center gap-1
        transition-colors duration-200
        ${className}
      `}
    >
      {children}
      {isExternal && (
        <ExternalLinkIcon className="h-4 w-4 inline-block flex-shrink-0" />
      )}
    </a>
  );
};

// Citation component for inline references
interface CitationProps {
  source: {
    url: string;
    title: string;
    index: number;
  };
}

export const Citation: React.FC<CitationProps> = ({ source }) => {
  return (
    <sup className="ml-1">
      <a
        href={source.url}
        target="_blank"
        rel="noopener noreferrer"
        className="text-blue-600 dark:text-blue-400 hover:underline text-xs"
        title={source.title}
      >
        [{source.index}]
      </a>
    </sup>
  );
};
```

#### 2.2.3 Responsive Report Display Component

```tsx
// components/reports/ReportDisplay.tsx

import React, { useState } from 'react';
import { Report } from '../../types';
import { MarkdownRenderer } from './MarkdownRenderer';
import { DownloadIcon, ShareIcon, PrintIcon } from '../icons';

interface ReportDisplayProps {
  report: Report;
  onDownload?: () => void;
  onShare?: () => void;
}

export const ReportDisplay: React.FC<ReportDisplayProps> = ({
  report,
  onDownload,
  onShare
}) => {
  const [activeTab, setActiveTab] = useState<'content' | 'metadata'>('content');

  return (
    <div className="report-container max-w-5xl mx-auto p-4 sm:p-6 lg:p-8">
      {/* Report Header */}
      <header className="mb-8 border-b border-gray-200 dark:border-gray-700 pb-6">
        <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
          <div className="flex-1">
            <h1 className="text-3xl sm:text-4xl font-bold text-gray-900 dark:text-gray-100 mb-2">
              {report.title}
            </h1>
            <div className="flex flex-wrap gap-2 text-sm text-gray-600 dark:text-gray-400">
              <span className="inline-flex items-center">
                <time dateTime={report.generated_at}>
                  Generated {new Date(report.generated_at).toLocaleDateString()}
                </time>
              </span>
              <span>•</span>
              <span className="capitalize">{report.report_type}</span>
              {report.parameters?.total_events_analyzed && (
                <>
                  <span>•</span>
                  <span>{report.parameters.total_events_analyzed} events analyzed</span>
                </>
              )}
            </div>
          </div>

          {/* Action Buttons */}
          <div className="flex gap-2">
            <button
              onClick={onDownload}
              className="inline-flex items-center gap-2 px-4 py-2 bg-white dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded-md hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
            >
              <DownloadIcon className="h-4 w-4" />
              <span className="hidden sm:inline">Download</span>
            </button>
            <button
              onClick={onShare}
              className="inline-flex items-center gap-2 px-4 py-2 bg-white dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded-md hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
            >
              <ShareIcon className="h-4 w-4" />
              <span className="hidden sm:inline">Share</span>
            </button>
            <button
              onClick={() => window.print()}
              className="inline-flex items-center gap-2 px-4 py-2 bg-white dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded-md hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
            >
              <PrintIcon className="h-4 w-4" />
              <span className="hidden sm:inline">Print</span>
            </button>
          </div>
        </div>

        {/* Tabs */}
        <div className="flex gap-4 mt-6">
          <button
            onClick={() => setActiveTab('content')}
            className={`pb-2 px-1 border-b-2 transition-colors ${
              activeTab === 'content'
                ? 'border-blue-600 text-blue-600 dark:border-blue-400 dark:text-blue-400'
                : 'border-transparent text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-gray-100'
            }`}
          >
            Report Content
          </button>
          <button
            onClick={() => setActiveTab('metadata')}
            className={`pb-2 px-1 border-b-2 transition-colors ${
              activeTab === 'metadata'
                ? 'border-blue-600 text-blue-600 dark:border-blue-400 dark:text-blue-400'
                : 'border-transparent text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-gray-100'
            }`}
          >
            Metadata
          </button>
        </div>
      </header>

      {/* Report Content */}
      {activeTab === 'content' && (
        <div className="bg-white dark:bg-gray-800 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700 p-6 sm:p-8">
          <MarkdownRenderer
            content={report.content}
            enableCitations={true}
          />
        </div>
      )}

      {/* Metadata Tab */}
      {activeTab === 'metadata' && (
        <div className="bg-white dark:bg-gray-800 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700 p-6">
          <h2 className="text-xl font-semibold mb-4">Report Metadata</h2>
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <dt className="text-sm font-medium text-gray-500 dark:text-gray-400">Report ID</dt>
              <dd className="mt-1 text-sm text-gray-900 dark:text-gray-100 font-mono">{report.id}</dd>
            </div>
            <div>
              <dt className="text-sm font-medium text-gray-500 dark:text-gray-400">Report Type</dt>
              <dd className="mt-1 text-sm text-gray-900 dark:text-gray-100 capitalize">{report.report_type}</dd>
            </div>
            <div>
              <dt className="text-sm font-medium text-gray-500 dark:text-gray-400">Generated At</dt>
              <dd className="mt-1 text-sm text-gray-900 dark:text-gray-100">
                {new Date(report.generated_at).toLocaleString()}
              </dd>
            </div>
            {report.timeframe_start && (
              <div>
                <dt className="text-sm font-medium text-gray-500 dark:text-gray-400">Timeframe</dt>
                <dd className="mt-1 text-sm text-gray-900 dark:text-gray-100">
                  {new Date(report.timeframe_start).toLocaleDateString()} - {' '}
                  {report.timeframe_end ? new Date(report.timeframe_end).toLocaleDateString() : 'Present'}
                </dd>
              </div>
            )}
            {report.parameters && (
              <div className="col-span-full">
                <dt className="text-sm font-medium text-gray-500 dark:text-gray-400 mb-2">Parameters</dt>
                <dd className="mt-1">
                  <pre className="bg-gray-50 dark:bg-gray-900 p-4 rounded-md overflow-x-auto text-xs">
                    {JSON.stringify(report.parameters, null, 2)}
                  </pre>
                </dd>
              </div>
            )}
          </dl>
        </div>
      )}
    </div>
  );
};
```

#### 2.2.4 CSS Styling System

```css
/* styles/markdown.css - Consistent markdown styling */

.markdown-content {
  /* Typography */
  @apply text-gray-900 dark:text-gray-100;
  @apply leading-relaxed;

  /* Headings */
  h1, h2, h3, h4, h5, h6 {
    @apply font-bold mb-4 mt-8 text-gray-900 dark:text-gray-100;
  }

  h1 { @apply text-3xl sm:text-4xl; }
  h2 { @apply text-2xl sm:text-3xl border-b pb-2 border-gray-200 dark:border-gray-700; }
  h3 { @apply text-xl sm:text-2xl; }
  h4 { @apply text-lg sm:text-xl; }

  /* Paragraphs */
  p {
    @apply mb-4;
  }

  /* Links */
  a {
    @apply text-blue-600 dark:text-blue-400;
    @apply hover:text-blue-800 dark:hover:text-blue-300;
    @apply underline decoration-blue-400/30;
    @apply hover:decoration-blue-600/50;
    @apply transition-all duration-200;
  }

  a[target="_blank"]::after {
    content: "↗";
    @apply ml-1 text-xs opacity-60;
  }

  /* Lists */
  ul, ol {
    @apply mb-4 pl-6;
  }

  ul {
    @apply list-disc;
  }

  ol {
    @apply list-decimal;
  }

  li {
    @apply mb-2;
  }

  /* Blockquotes */
  blockquote {
    @apply border-l-4 border-blue-500 pl-4 py-2 mb-4;
    @apply bg-gray-50 dark:bg-gray-800;
    @apply italic text-gray-700 dark:text-gray-300;
  }

  /* Tables */
  table {
    @apply w-full mb-4 border-collapse;
  }

  thead {
    @apply bg-gray-50 dark:bg-gray-800;
  }

  th {
    @apply px-4 py-2 text-left font-semibold;
    @apply border-b-2 border-gray-300 dark:border-gray-600;
  }

  td {
    @apply px-4 py-2;
    @apply border-b border-gray-200 dark:border-gray-700;
  }

  /* Code */
  code {
    @apply bg-gray-100 dark:bg-gray-800;
    @apply px-1.5 py-0.5 rounded;
    @apply text-sm font-mono;
    @apply text-pink-600 dark:text-pink-400;
  }

  pre {
    @apply mb-4 overflow-x-auto;
    @apply bg-gray-900 dark:bg-gray-950;
    @apply p-4 rounded-lg;
  }

  pre code {
    @apply bg-transparent p-0;
    @apply text-gray-100;
  }

  /* Responsive images */
  img {
    @apply max-w-full h-auto;
    @apply rounded-lg;
    @apply my-4;
  }

  /* Horizontal rules */
  hr {
    @apply my-8 border-gray-200 dark:border-gray-700;
  }
}

/* Print styles */
@media print {
  .markdown-content {
    @apply text-black;
  }

  .markdown-content a {
    @apply text-black underline;
  }

  .markdown-content a::after {
    content: " (" attr(href) ")";
    @apply text-xs;
  }
}
```

#### 2.2.5 Mobile Responsiveness

```tsx
// components/reports/ResponsiveReportLayout.tsx

import React from 'react';
import { useMediaQuery } from '../../hooks/useMediaQuery';

interface ResponsiveReportLayoutProps {
  children: React.ReactNode;
  sidebar?: React.ReactNode;
}

export const ResponsiveReportLayout: React.FC<ResponsiveReportLayoutProps> = ({
  children,
  sidebar
}) => {
  const isMobile = useMediaQuery('(max-width: 768px)');
  const isTablet = useMediaQuery('(max-width: 1024px)');

  if (isMobile) {
    return (
      <div className="flex flex-col">
        {/* Mobile: Stack vertically */}
        <div className="w-full">{children}</div>
        {sidebar && (
          <div className="w-full mt-6 border-t pt-6">
            {sidebar}
          </div>
        )}
      </div>
    );
  }

  if (isTablet) {
    return (
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Tablet: Main content takes 2/3 */}
        <div className="lg:col-span-2">{children}</div>
        {sidebar && (
          <div className="lg:col-span-1">
            {sidebar}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="grid grid-cols-4 gap-8">
      {/* Desktop: Main content takes 3/4 */}
      <div className="col-span-3">{children}</div>
      {sidebar && (
        <div className="col-span-1">
          {sidebar}
        </div>
      )}
    </div>
  );
};
```

---

## 3. Standardized Report Structure

### 3.1 Problem Statement

Current report generation lacks standardization:
- Each report type has different structure
- No common metadata format
- Inconsistent section naming
- No versioning strategy
- Difficult to add new report types

### 3.2 Solution Architecture

#### 3.2.1 Universal Report Base Class

```python
# app/models/report_base.py

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Dict, List, Optional, Literal
from pydantic import BaseModel, Field
from enum import Enum

class ReportVersion(str, Enum):
    """Report schema versions"""
    V1 = "1.0"
    V2 = "2.0"

class ReportStatus(str, Enum):
    """Report generation status"""
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"

class ReportSection(BaseModel):
    """Base model for report sections"""
    section_id: str = Field(..., description="Unique section identifier")
    title: str = Field(..., description="Section title")
    content: str = Field(..., description="Section content (markdown)")
    order: int = Field(..., description="Display order")
    metadata: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Section-specific metadata"
    )

class ReportMetadata(BaseModel):
    """Standardized report metadata"""
    version: ReportVersion = Field(
        default=ReportVersion.V2,
        description="Report schema version"
    )
    generated_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="Report generation timestamp"
    )
    generated_by: str = Field(
        default="system",
        description="User or system that generated report"
    )
    generation_time_seconds: Optional[float] = Field(
        default=None,
        description="Time taken to generate report"
    )
    model_provider: Literal["gemini", "openai"] = Field(
        default="gemini",
        description="AI model provider used"
    )
    model_version: Optional[str] = Field(
        default=None,
        description="Specific model version"
    )
    total_events_analyzed: int = Field(
        default=0,
        description="Number of events analyzed"
    )
    timeframe: Optional[Dict[str, datetime]] = Field(
        default=None,
        description="Report timeframe"
    )
    filters_applied: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Filters used in generation"
    )

class ReportSource(BaseModel):
    """Citation/source for report"""
    url: str
    title: str
    snippet: Optional[str] = None
    accessed_at: datetime = Field(default_factory=datetime.utcnow)
    citation_index: Optional[int] = None

class BaseReportStructure(BaseModel, ABC):
    """
    Universal base structure for all reports.

    All report types must inherit from this base class and implement
    the required sections.
    """

    # Core identification
    id: Optional[str] = Field(default=None, alias="_id")
    report_type: str = Field(..., description="Type of report")
    title: str = Field(..., description="Report title")

    # Report metadata
    metadata: ReportMetadata = Field(
        default_factory=ReportMetadata,
        description="Report generation metadata"
    )

    # Company context (None for portfolio/global reports)
    company_id: Optional[str] = Field(
        default=None,
        description="Company ID (null for portfolio reports)"
    )
    company_name: Optional[str] = Field(
        default=None,
        description="Company name for context"
    )

    # Report structure
    sections: List[ReportSection] = Field(
        default_factory=list,
        description="Report sections in order"
    )

    # Executive summary (always required)
    executive_summary: str = Field(
        ...,
        description="Executive summary (max 500 words)"
    )

    # Sources and citations
    sources: List[ReportSource] = Field(
        default_factory=list,
        description="All sources cited in report"
    )

    # Full content (assembled from sections)
    full_content: Optional[str] = Field(
        default=None,
        description="Complete report content (markdown)"
    )

    # Status
    status: ReportStatus = Field(
        default=ReportStatus.COMPLETED,
        description="Report status"
    )

    # Event references
    event_ids: List[str] = Field(
        default_factory=list,
        description="Events referenced in report"
    )

    class Config:
        populate_by_name = True
        json_encoders = {datetime: lambda v: v.isoformat()}

    @abstractmethod
    def generate_sections(self) -> List[ReportSection]:
        """
        Generate report sections (must be implemented by subclasses).

        Returns:
            List of ReportSection objects in display order
        """
        pass

    def assemble_full_content(self) -> str:
        """
        Assemble full report content from sections.

        Returns:
            Complete markdown content
        """
        content_parts = [f"# {self.title}\n\n"]

        # Add executive summary
        content_parts.append("## Executive Summary\n\n")
        content_parts.append(f"{self.executive_summary}\n\n")

        # Add all sections in order
        sorted_sections = sorted(self.sections, key=lambda s: s.order)
        for section in sorted_sections:
            content_parts.append(f"## {section.title}\n\n")
            content_parts.append(f"{section.content}\n\n")

        # Add sources
        if self.sources:
            content_parts.append("## Sources\n\n")
            for idx, source in enumerate(self.sources, 1):
                content_parts.append(
                    f"{idx}. [{source.title}]({source.url})\n"
                )

        self.full_content = "".join(content_parts)
        return self.full_content

    def add_section(
        self,
        section_id: str,
        title: str,
        content: str,
        order: int,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """Add a section to the report"""
        section = ReportSection(
            section_id=section_id,
            title=title,
            content=content,
            order=order,
            metadata=metadata
        )
        self.sections.append(section)

    def add_source(
        self,
        url: str,
        title: str,
        snippet: Optional[str] = None
    ):
        """Add a source citation to the report"""
        source = ReportSource(
            url=url,
            title=title,
            snippet=snippet,
            citation_index=len(self.sources) + 1
        )
        self.sources.append(source)

    def to_dict(self) -> Dict[str, Any]:
        """Convert report to dictionary for database storage"""
        return self.model_dump(
            by_alias=True,
            exclude_none=False
        )
```

#### 3.2.2 Specific Report Type Implementations

```python
# app/models/onepager_report.py

from typing import List, Dict, Any, Optional
from datetime import datetime
from app.models.report_base import (
    BaseReportStructure,
    ReportSection,
    ReportMetadata
)

class OnePagerReport(BaseReportStructure):
    """
    One-pager executive summary report.

    Standard sections:
    1. Company Overview
    2. Key Metrics
    3. Recent Highlights
    4. Trajectory Assessment
    5. Risk Factors
    """

    report_type: str = "onepager"

    # OnePager-specific fields
    key_metrics: Dict[str, Any] = {}
    momentum_score: Optional[int] = None  # 0-100
    risk_level: Optional[str] = None  # low, medium, high

    def generate_sections(self) -> List[ReportSection]:
        """Generate standard one-pager sections"""
        sections = []

        # Section 1: Company Overview
        sections.append(ReportSection(
            section_id="overview",
            title="Company Overview",
            content="",  # Will be populated by AI
            order=1
        ))

        # Section 2: Key Metrics
        sections.append(ReportSection(
            section_id="metrics",
            title="Key Metrics",
            content="",
            order=2,
            metadata={"metrics": self.key_metrics}
        ))

        # Section 3: Recent Highlights
        sections.append(ReportSection(
            section_id="highlights",
            title="Recent Highlights",
            content="",
            order=3
        ))

        # Section 4: Trajectory Assessment
        sections.append(ReportSection(
            section_id="trajectory",
            title="Trajectory Assessment",
            content="",
            order=4,
            metadata={"momentum_score": self.momentum_score}
        ))

        # Section 5: Risk Factors
        sections.append(ReportSection(
            section_id="risks",
            title="Risk Factors",
            content="",
            order=5,
            metadata={"risk_level": self.risk_level}
        ))

        self.sections = sections
        return sections


# app/models/portfolio_report.py

class PortfolioReport(BaseReportStructure):
    """
    Portfolio-wide analysis report.

    Standard sections:
    1. Portfolio Overview
    2. Sector Distribution
    3. Activity Heatmap
    4. Top Movers
    5. Emerging Themes
    6. Portfolio Risk Assessment
    """

    report_type: str = "portfolio"
    company_id: None = None  # Portfolio reports are not company-specific

    # Portfolio-specific fields
    total_companies: int = 0
    active_companies: int = 0
    sector_breakdown: Dict[str, int] = {}

    def generate_sections(self) -> List[ReportSection]:
        """Generate standard portfolio sections"""
        sections = []

        sections.append(ReportSection(
            section_id="overview",
            title="Portfolio Overview",
            content="",
            order=1,
            metadata={
                "total_companies": self.total_companies,
                "active_companies": self.active_companies
            }
        ))

        sections.append(ReportSection(
            section_id="sectors",
            title="Sector Distribution",
            content="",
            order=2,
            metadata={"breakdown": self.sector_breakdown}
        ))

        sections.append(ReportSection(
            section_id="activity",
            title="Activity Heatmap",
            content="",
            order=3
        ))

        sections.append(ReportSection(
            section_id="movers",
            title="Top Movers",
            content="",
            order=4
        ))

        sections.append(ReportSection(
            section_id="themes",
            title="Emerging Themes",
            content="",
            order=5
        ))

        sections.append(ReportSection(
            section_id="risks",
            title="Portfolio Risk Assessment",
            content="",
            order=6
        ))

        self.sections = sections
        return sections


# app/models/global_ecosystem_report.py

class GlobalEcosystemReport(BaseReportStructure):
    """
    Global ecosystem intelligence report.

    Standard sections:
    1. Ecosystem Overview
    2. Category Highlights (by event type)
    3. Industry Trends
    4. Geographic Distribution
    5. Investment Landscape
    6. Outlook & Predictions
    """

    report_type: str = "global_ecosystem"
    company_id: None = None

    # Global report specific fields
    companies_analyzed: int = 0
    event_categories: Dict[str, int] = {}
    geographic_coverage: List[str] = []

    def generate_sections(self) -> List[ReportSection]:
        """Generate standard global ecosystem sections"""
        sections = []

        sections.append(ReportSection(
            section_id="ecosystem_overview",
            title="Ecosystem Overview",
            content="",
            order=1,
            metadata={"companies_count": self.companies_analyzed}
        ))

        sections.append(ReportSection(
            section_id="category_highlights",
            title="Category Highlights",
            content="",
            order=2,
            metadata={"categories": self.event_categories}
        ))

        sections.append(ReportSection(
            section_id="industry_trends",
            title="Industry Trends",
            content="",
            order=3
        ))

        sections.append(ReportSection(
            section_id="geography",
            title="Geographic Distribution",
            content="",
            order=4,
            metadata={"regions": self.geographic_coverage}
        ))

        sections.append(ReportSection(
            section_id="investment",
            title="Investment Landscape",
            content="",
            order=5
        ))

        sections.append(ReportSection(
            section_id="outlook",
            title="Outlook & Predictions",
            content="",
            order=6
        ))

        self.sections = sections
        return sections
```

#### 3.2.3 Report Template System

```python
# app/services/report_template_service.py

from typing import Dict, Any, Type
from app.models.report_base import BaseReportStructure
from app.models.onepager_report import OnePagerReport
from app.models.portfolio_report import PortfolioReport
from app.models.global_ecosystem_report import GlobalEcosystemReport

class ReportTemplateService:
    """
    Service for managing report templates and generation.
    """

    # Registry of report types
    REPORT_TYPES: Dict[str, Type[BaseReportStructure]] = {
        "onepager": OnePagerReport,
        "portfolio": PortfolioReport,
        "global_ecosystem": GlobalEcosystemReport,
    }

    @classmethod
    def create_report(
        cls,
        report_type: str,
        **kwargs
    ) -> BaseReportStructure:
        """
        Factory method to create a report of the specified type.

        Args:
            report_type: Type of report to create
            **kwargs: Report-specific parameters

        Returns:
            Instance of the appropriate report class
        """
        if report_type not in cls.REPORT_TYPES:
            raise ValueError(f"Unknown report type: {report_type}")

        report_class = cls.REPORT_TYPES[report_type]
        report = report_class(**kwargs)
        report.generate_sections()
        return report

    @classmethod
    def get_template(cls, report_type: str) -> Dict[str, Any]:
        """
        Get the template structure for a report type.

        Returns:
            Template metadata including required sections and fields
        """
        if report_type not in cls.REPORT_TYPES:
            raise ValueError(f"Unknown report type: {report_type}")

        report_class = cls.REPORT_TYPES[report_type]
        dummy_report = report_class(
            title="Template",
            executive_summary="Template"
        )
        dummy_report.generate_sections()

        return {
            "report_type": report_type,
            "required_sections": [
                {
                    "section_id": s.section_id,
                    "title": s.title,
                    "order": s.order
                }
                for s in dummy_report.sections
            ],
            "schema": report_class.model_json_schema()
        }

    @classmethod
    def register_report_type(
        cls,
        report_type: str,
        report_class: Type[BaseReportStructure]
    ):
        """
        Register a new report type.

        This allows for extensibility - new report types can be added
        without modifying core code.
        """
        cls.REPORT_TYPES[report_type] = report_class
```

#### 3.2.4 Report Versioning Strategy

```python
# app/services/report_version_service.py

from typing import Dict, Any
from app.models.report_base import ReportVersion

class ReportVersionService:
    """
    Handle report schema versioning and migrations.
    """

    @staticmethod
    def migrate_to_v2(v1_report: Dict[str, Any]) -> Dict[str, Any]:
        """
        Migrate a v1 report to v2 schema.

        Changes in v2:
        - Added standardized metadata structure
        - Added sections array
        - Added executive_summary field
        - Added sources array with citation indices
        """
        v2_report = {
            **v1_report,
            "metadata": {
                "version": ReportVersion.V2,
                "generated_at": v1_report.get("generated_at"),
                "total_events_analyzed": v1_report.get("parameters", {}).get(
                    "total_events_analyzed", 0
                ),
                "timeframe": {
                    "start": v1_report.get("timeframe_start"),
                    "end": v1_report.get("timeframe_end")
                }
            },
            "sections": [],
            "executive_summary": _extract_executive_summary(
                v1_report.get("content", "")
            ),
            "sources": _extract_sources(v1_report),
            "full_content": v1_report.get("content")
        }

        return v2_report

    @staticmethod
    def get_report_version(report: Dict[str, Any]) -> ReportVersion:
        """Detect the version of a report"""
        if "metadata" in report and "version" in report["metadata"]:
            return ReportVersion(report["metadata"]["version"])
        return ReportVersion.V1

def _extract_executive_summary(content: str) -> str:
    """Extract executive summary from markdown content"""
    lines = content.split("\n")
    summary_lines = []
    in_summary = False

    for line in lines:
        if "executive summary" in line.lower():
            in_summary = True
            continue
        if in_summary:
            if line.startswith("##"):
                break
            summary_lines.append(line)

    return "\n".join(summary_lines).strip()

def _extract_sources(report: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract sources from events in report"""
    sources = []
    event_ids = report.get("event_ids", [])

    # In practice, would fetch actual events from DB
    # For now, return empty list
    return sources
```

#### 3.2.5 Database Schema for Versioned Reports

```python
# MongoDB Collection: reports (with versioning)

{
    "_id": ObjectId,

    # Core fields (all versions)
    "report_type": str,
    "title": str,
    "company_id": Optional[ObjectId],
    "company_name": Optional[str],

    # Standardized metadata (v2+)
    "metadata": {
        "version": "2.0",
        "generated_at": datetime,
        "generated_by": str,
        "generation_time_seconds": float,
        "model_provider": "gemini" | "openai",
        "model_version": str,
        "total_events_analyzed": int,
        "timeframe": {
            "start": Optional[datetime],
            "end": Optional[datetime]
        },
        "filters_applied": dict
    },

    # Structured content (v2+)
    "executive_summary": str,
    "sections": [
        {
            "section_id": str,
            "title": str,
            "content": str,
            "order": int,
            "metadata": dict
        }
    ],

    # Sources and citations (v2+)
    "sources": [
        {
            "url": str,
            "title": str,
            "snippet": Optional[str],
            "accessed_at": datetime,
            "citation_index": int
        }
    ],

    # Full content (all versions)
    "full_content": str,  # Assembled markdown

    # Status
    "status": "generating" | "completed" | "failed",

    # Event references
    "event_ids": [ObjectId],

    # Legacy fields (v1 compatibility)
    "generated_at": datetime,  # Kept for backward compatibility
    "timeframe_start": Optional[datetime],
    "timeframe_end": Optional[datetime],
    "parameters": dict,  # Legacy parameters
    "insights": Optional[dict]
}

# Indexes:
db.reports.create_index([("company_id", 1), ("report_type", 1), ("metadata.generated_at", -1)])
db.reports.create_index([("metadata.version", 1)])
db.reports.create_index([("status", 1)])
```

---

## 4. Global Metrics System

### 4.1 Problem Statement

Current system lacks aggregated metrics:
- No portfolio-wide metrics tracking
- Metrics calculated on-demand (slow)
- No historical metric trends
- No comparative analytics across companies
- Limited insight into ecosystem health

### 4.2 Solution Architecture

#### 4.2.1 Metrics Database Schema

```python
# MongoDB Collections for Metrics

# Collection: company_metrics
{
    "_id": ObjectId,
    "company_id": ObjectId,
    "company_name": str,
    "metric_date": datetime,  # Date of metric snapshot
    "period": "daily" | "weekly" | "monthly",

    # Event metrics
    "total_events": int,
    "events_by_type": {
        "funding": int,
        "partnership": int,
        "product": int,
        # ... other event types
    },
    "avg_significance_score": float,
    "high_significance_events": int,  # score >= 75

    # Momentum indicators
    "momentum_score": float,  # 0-100
    "event_velocity": float,  # events per week
    "trending_up": bool,

    # Sentiment analysis
    "sentiment_distribution": {
        "positive": int,
        "negative": int,
        "neutral": int,
        "mixed": int
    },

    # Activity indicators
    "days_since_last_event": int,
    "active_event_types": int,

    # Comparative metrics
    "percentile_rank": float,  # Compared to portfolio
    "sector_rank": Optional[int],

    # Metadata
    "calculated_at": datetime,
    "data_quality_score": float  # 0-1
}

# Collection: portfolio_metrics
{
    "_id": ObjectId,
    "metric_date": datetime,
    "period": "daily" | "weekly" | "monthly",

    # Portfolio overview
    "total_companies": int,
    "active_companies": int,
    "total_events": int,

    # Event distribution
    "events_by_type": dict,
    "events_by_sector": dict,
    "events_by_significance": {
        "low": int,      # 0-40
        "medium": int,   # 41-75
        "high": int      # 76-100
    },

    # Top performers
    "top_companies_by_activity": [
        {
            "company_id": ObjectId,
            "company_name": str,
            "event_count": int,
            "avg_significance": float
        }
    ],

    # Trends
    "sector_momentum": {
        "Technology": float,
        "Healthcare": float,
        # ... other sectors
    },

    # Geographic distribution
    "events_by_region": dict,

    # Investment landscape
    "funding_events_total": int,
    "avg_funding_significance": float,

    # Metadata
    "calculated_at": datetime,
    "companies_included": int
}

# Collection: metric_trends
{
    "_id": ObjectId,
    "entity_type": "company" | "portfolio" | "sector",
    "entity_id": Optional[ObjectId],  # company_id or null for portfolio
    "metric_name": str,  # e.g., "momentum_score", "event_velocity"
    "timeframe": "7d" | "30d" | "90d" | "1y",

    # Trend data
    "data_points": [
        {
            "date": datetime,
            "value": float
        }
    ],

    # Trend analysis
    "trend_direction": "up" | "down" | "stable",
    "percent_change": float,
    "volatility": float,

    # Metadata
    "last_updated": datetime
}

# Indexes
db.company_metrics.create_index([("company_id", 1), ("metric_date", -1)])
db.company_metrics.create_index([("metric_date", -1)])
db.company_metrics.create_index([("period", 1), ("metric_date", -1)])

db.portfolio_metrics.create_index([("metric_date", -1)])
db.portfolio_metrics.create_index([("period", 1), ("metric_date", -1)])

db.metric_trends.create_index([("entity_type", 1), ("entity_id", 1), ("metric_name", 1)])
db.metric_trends.create_index([("last_updated", -1)])
```

#### 4.2.2 Metrics Calculation Service

```python
# app/services/metrics_service.py

from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from app.core.database import get_collections
from app.services.database_service import get_events, get_companies

class MetricsService:
    """
    Service for calculating and managing metrics.

    Handles both real-time and pre-computed metrics.
    """

    def __init__(self):
        self.collections = get_collections()

    async def calculate_company_metrics(
        self,
        company_id: str,
        period: str = "monthly"
    ) -> Dict[str, Any]:
        """
        Calculate comprehensive metrics for a company.

        Args:
            company_id: Company ID
            period: Metric period (daily, weekly, monthly)

        Returns:
            Dictionary of calculated metrics
        """
        # Define time window based on period
        time_windows = {
            "daily": timedelta(days=1),
            "weekly": timedelta(days=7),
            "monthly": timedelta(days=30)
        }

        window = time_windows.get(period, timedelta(days=30))
        cutoff_date = datetime.utcnow() - window

        # Fetch events in period
        events = await get_events({
            "company_id": company_id,
            "event_date": {"$gte": cutoff_date}
        })

        if not events:
            return await self._empty_metrics(company_id, period)

        # Calculate event distribution
        events_by_type = {}
        sentiment_distribution = {
            "positive": 0,
            "negative": 0,
            "neutral": 0,
            "mixed": 0
        }
        total_significance = 0
        high_significance_events = 0

        for event in events:
            # Count by type
            event_type = event.get("event_type", "other")
            events_by_type[event_type] = events_by_type.get(event_type, 0) + 1

            # Sentiment distribution
            sentiment = event.get("sentiment", "neutral")
            sentiment_distribution[sentiment] += 1

            # Significance
            sig_score = event.get("significance_score", 0)
            total_significance += sig_score
            if sig_score >= 75:
                high_significance_events += 1

        # Calculate derived metrics
        avg_significance = total_significance / len(events) if events else 0
        event_velocity = len(events) / (window.days / 7)  # events per week

        # Calculate momentum score (composite metric)
        momentum_score = await self._calculate_momentum_score(
            event_count=len(events),
            avg_significance=avg_significance,
            event_velocity=event_velocity,
            sentiment_distribution=sentiment_distribution
        )

        # Get last event date
        sorted_events = sorted(events, key=lambda e: e["event_date"], reverse=True)
        last_event_date = sorted_events[0]["event_date"] if sorted_events else None
        days_since_last = (datetime.utcnow() - last_event_date).days if last_event_date else 999

        # Calculate percentile rank
        percentile_rank = await self._calculate_percentile_rank(
            company_id,
            momentum_score
        )

        metrics = {
            "company_id": company_id,
            "metric_date": datetime.utcnow(),
            "period": period,
            "total_events": len(events),
            "events_by_type": events_by_type,
            "avg_significance_score": round(avg_significance, 2),
            "high_significance_events": high_significance_events,
            "momentum_score": round(momentum_score, 2),
            "event_velocity": round(event_velocity, 2),
            "trending_up": event_velocity > 1.0,  # More than 1 event per week
            "sentiment_distribution": sentiment_distribution,
            "days_since_last_event": days_since_last,
            "active_event_types": len(events_by_type),
            "percentile_rank": round(percentile_rank, 2),
            "calculated_at": datetime.utcnow(),
            "data_quality_score": self._calculate_data_quality(events)
        }

        # Store in database
        await self._store_company_metrics(metrics)

        return metrics

    async def calculate_portfolio_metrics(
        self,
        period: str = "monthly"
    ) -> Dict[str, Any]:
        """
        Calculate portfolio-wide metrics.

        Args:
            period: Metric period (daily, weekly, monthly)

        Returns:
            Portfolio metrics dictionary
        """
        time_windows = {
            "daily": timedelta(days=1),
            "weekly": timedelta(days=7),
            "monthly": timedelta(days=30)
        }

        window = time_windows.get(period, timedelta(days=30))
        cutoff_date = datetime.utcnow() - window

        # Get all companies
        companies = await get_companies()

        # Get all events in period
        all_events = await get_events({
            "event_date": {"$gte": cutoff_date}
        })

        # Calculate distributions
        events_by_type = {}
        events_by_sector = {}
        events_by_significance = {
            "low": 0,
            "medium": 0,
            "high": 0
        }

        for event in all_events:
            # By type
            event_type = event.get("event_type", "other")
            events_by_type[event_type] = events_by_type.get(event_type, 0) + 1

            # By significance
            sig_score = event.get("significance_score", 0)
            if sig_score <= 40:
                events_by_significance["low"] += 1
            elif sig_score <= 75:
                events_by_significance["medium"] += 1
            else:
                events_by_significance["high"] += 1

        # Get company sectors and calculate events by sector
        company_map = {str(c["_id"]): c for c in companies}
        for event in all_events:
            company_id = event.get("company_id")
            if company_id in company_map:
                sector = company_map[company_id].get("industry", "Other")
                events_by_sector[sector] = events_by_sector.get(sector, 0) + 1

        # Calculate top companies by activity
        company_event_counts = {}
        company_significance_sums = {}

        for event in all_events:
            company_id = event.get("company_id")
            if company_id:
                company_event_counts[company_id] = company_event_counts.get(company_id, 0) + 1
                sig = event.get("significance_score", 0)
                company_significance_sums[company_id] = company_significance_sums.get(company_id, 0) + sig

        top_companies = []
        for company_id, event_count in sorted(
            company_event_counts.items(),
            key=lambda x: x[1],
            reverse=True
        )[:10]:
            if company_id in company_map:
                avg_sig = company_significance_sums[company_id] / event_count
                top_companies.append({
                    "company_id": company_id,
                    "company_name": company_map[company_id]["name"],
                    "event_count": event_count,
                    "avg_significance": round(avg_sig, 2)
                })

        # Calculate sector momentum (change in activity)
        sector_momentum = await self._calculate_sector_momentum(events_by_sector)

        metrics = {
            "metric_date": datetime.utcnow(),
            "period": period,
            "total_companies": len(companies),
            "active_companies": len(company_event_counts),
            "total_events": len(all_events),
            "events_by_type": events_by_type,
            "events_by_sector": events_by_sector,
            "events_by_significance": events_by_significance,
            "top_companies_by_activity": top_companies,
            "sector_momentum": sector_momentum,
            "funding_events_total": events_by_type.get("funding", 0),
            "calculated_at": datetime.utcnow(),
            "companies_included": len(company_event_counts)
        }

        # Store in database
        await self._store_portfolio_metrics(metrics)

        return metrics

    async def get_company_trends(
        self,
        company_id: str,
        metric_name: str,
        timeframe: str = "30d"
    ) -> Dict[str, Any]:
        """
        Get trend data for a specific metric.

        Args:
            company_id: Company ID
            metric_name: Name of metric to track
            timeframe: Time window (7d, 30d, 90d, 1y)

        Returns:
            Trend data with analysis
        """
        # Check cache first
        cached_trend = await self.collections["metric_trends"].find_one({
            "entity_type": "company",
            "entity_id": company_id,
            "metric_name": metric_name,
            "timeframe": timeframe
        })

        # If cache is fresh (< 1 hour old), return it
        if cached_trend and (datetime.utcnow() - cached_trend["last_updated"]).seconds < 3600:
            return cached_trend

        # Otherwise, calculate fresh trends
        time_windows = {
            "7d": timedelta(days=7),
            "30d": timedelta(days=30),
            "90d": timedelta(days=90),
            "1y": timedelta(days=365)
        }

        window = time_windows.get(timeframe, timedelta(days=30))
        cutoff_date = datetime.utcnow() - window

        # Fetch historical metrics
        cursor = self.collections["company_metrics"].find({
            "company_id": company_id,
            "metric_date": {"$gte": cutoff_date}
        }).sort("metric_date", 1)

        data_points = []
        async for metric_doc in cursor:
            if metric_name in metric_doc:
                data_points.append({
                    "date": metric_doc["metric_date"],
                    "value": metric_doc[metric_name]
                })

        if not data_points:
            return {"error": "No data available"}

        # Analyze trend
        values = [dp["value"] for dp in data_points]
        first_value = values[0]
        last_value = values[-1]

        percent_change = ((last_value - first_value) / first_value * 100) if first_value > 0 else 0

        # Determine trend direction
        if percent_change > 5:
            trend_direction = "up"
        elif percent_change < -5:
            trend_direction = "down"
        else:
            trend_direction = "stable"

        # Calculate volatility (standard deviation)
        import statistics
        volatility = statistics.stdev(values) if len(values) > 1 else 0

        trend_data = {
            "entity_type": "company",
            "entity_id": company_id,
            "metric_name": metric_name,
            "timeframe": timeframe,
            "data_points": data_points,
            "trend_direction": trend_direction,
            "percent_change": round(percent_change, 2),
            "volatility": round(volatility, 2),
            "last_updated": datetime.utcnow()
        }

        # Cache the result
        await self.collections["metric_trends"].update_one(
            {
                "entity_type": "company",
                "entity_id": company_id,
                "metric_name": metric_name,
                "timeframe": timeframe
            },
            {"$set": trend_data},
            upsert=True
        )

        return trend_data

    async def _calculate_momentum_score(
        self,
        event_count: int,
        avg_significance: float,
        event_velocity: float,
        sentiment_distribution: Dict[str, int]
    ) -> float:
        """
        Calculate composite momentum score (0-100).

        Formula:
        - Event count: 30% weight
        - Avg significance: 30% weight
        - Event velocity: 20% weight
        - Positive sentiment ratio: 20% weight
        """
        # Normalize event count (cap at 20 events)
        event_score = min(event_count / 20, 1.0) * 30

        # Significance score (already 0-100)
        sig_score = (avg_significance / 100) * 30

        # Velocity score (cap at 2 events/week)
        velocity_score = min(event_velocity / 2, 1.0) * 20

        # Sentiment score
        total_events = sum(sentiment_distribution.values())
        if total_events > 0:
            positive_ratio = sentiment_distribution["positive"] / total_events
            sentiment_score = positive_ratio * 20
        else:
            sentiment_score = 0

        momentum = event_score + sig_score + velocity_score + sentiment_score
        return min(momentum, 100.0)

    async def _calculate_percentile_rank(
        self,
        company_id: str,
        momentum_score: float
    ) -> float:
        """Calculate company's percentile rank in portfolio"""
        # Get all company momentum scores
        all_metrics = await self.collections["company_metrics"].find({
            "period": "monthly"
        }).sort("metric_date", -1).limit(100).to_list(100)

        if not all_metrics:
            return 50.0  # Default to median

        # Get most recent metric for each company
        company_scores = {}
        for metric in all_metrics:
            cid = metric["company_id"]
            if cid not in company_scores:
                company_scores[cid] = metric.get("momentum_score", 0)

        # Calculate percentile
        scores = list(company_scores.values())
        scores.sort()

        rank = sum(1 for s in scores if s < momentum_score)
        percentile = (rank / len(scores)) * 100 if scores else 50.0

        return percentile

    def _calculate_data_quality(self, events: List[Dict]) -> float:
        """
        Calculate data quality score based on completeness.

        Checks:
        - Presence of sources
        - Event date accuracy
        - Completeness of fields
        """
        if not events:
            return 0.0

        quality_scores = []
        for event in events:
            score = 0.0

            # Has sources (+40%)
            if event.get("sources") and len(event["sources"]) > 0:
                score += 0.4

            # Has valid event date (+20%)
            if event.get("event_date"):
                score += 0.2

            # Has summary (+20%)
            if event.get("summary") and len(event["summary"]) > 50:
                score += 0.2

            # Has significance score (+10%)
            if event.get("significance_score", 0) > 0:
                score += 0.1

            # Has confidence rating (+10%)
            if event.get("confidence"):
                score += 0.1

            quality_scores.append(score)

        return sum(quality_scores) / len(quality_scores)

    async def _empty_metrics(
        self,
        company_id: str,
        period: str
    ) -> Dict[str, Any]:
        """Return empty metrics structure"""
        return {
            "company_id": company_id,
            "metric_date": datetime.utcnow(),
            "period": period,
            "total_events": 0,
            "events_by_type": {},
            "avg_significance_score": 0.0,
            "high_significance_events": 0,
            "momentum_score": 0.0,
            "event_velocity": 0.0,
            "trending_up": False,
            "sentiment_distribution": {
                "positive": 0,
                "negative": 0,
                "neutral": 0,
                "mixed": 0
            },
            "days_since_last_event": 999,
            "active_event_types": 0,
            "percentile_rank": 0.0,
            "calculated_at": datetime.utcnow(),
            "data_quality_score": 0.0
        }

    async def _store_company_metrics(self, metrics: Dict[str, Any]):
        """Store company metrics in database"""
        await self.collections["company_metrics"].insert_one(metrics)

    async def _store_portfolio_metrics(self, metrics: Dict[str, Any]):
        """Store portfolio metrics in database"""
        await self.collections["portfolio_metrics"].insert_one(metrics)

    async def _calculate_sector_momentum(
        self,
        current_events_by_sector: Dict[str, int]
    ) -> Dict[str, float]:
        """
        Calculate momentum for each sector by comparing to previous period.
        """
        # Get previous period metrics
        previous_date = datetime.utcnow() - timedelta(days=30)
        previous_metrics = await self.collections["portfolio_metrics"].find_one({
            "metric_date": {"$lte": previous_date}
        }, sort=[("metric_date", -1)])

        if not previous_metrics:
            return {sector: 0.0 for sector in current_events_by_sector}

        previous_events = previous_metrics.get("events_by_sector", {})

        momentum = {}
        for sector, current_count in current_events_by_sector.items():
            previous_count = previous_events.get(sector, 0)
            if previous_count > 0:
                change = ((current_count - previous_count) / previous_count) * 100
                momentum[sector] = round(change, 2)
            else:
                momentum[sector] = 100.0 if current_count > 0 else 0.0

        return momentum
```

#### 4.2.3 Metrics API Layer

```python
# app/routes/metrics.py

from fastapi import APIRouter, Query
from typing import Optional
from datetime import datetime
from app.services.metrics_service import MetricsService

router = APIRouter(prefix="/api/metrics", tags=["metrics"])

@router.get("/company/{company_id}")
async def get_company_metrics(
    company_id: str,
    period: str = Query("monthly", regex="^(daily|weekly|monthly)$"),
    refresh: bool = Query(False, description="Force recalculation")
):
    """
    Get comprehensive metrics for a company.

    If refresh=False, returns cached metrics if available.
    If refresh=True, recalculates metrics.
    """
    metrics_service = MetricsService()

    if not refresh:
        # Try to get recent cached metrics (< 1 hour old)
        cached = await metrics_service.collections["company_metrics"].find_one({
            "company_id": company_id,
            "period": period,
            "calculated_at": {"$gte": datetime.utcnow() - timedelta(hours=1)}
        })
        if cached:
            cached["_id"] = str(cached["_id"])
            return cached

    # Calculate fresh metrics
    metrics = await metrics_service.calculate_company_metrics(company_id, period)
    return metrics

@router.get("/portfolio")
async def get_portfolio_metrics(
    period: str = Query("monthly", regex="^(daily|weekly|monthly)$"),
    refresh: bool = Query(False)
):
    """Get portfolio-wide metrics"""
    metrics_service = MetricsService()

    if not refresh:
        cached = await metrics_service.collections["portfolio_metrics"].find_one({
            "period": period,
            "calculated_at": {"$gte": datetime.utcnow() - timedelta(hours=1)}
        })
        if cached:
            cached["_id"] = str(cached["_id"])
            return cached

    metrics = await metrics_service.calculate_portfolio_metrics(period)
    return metrics

@router.get("/trends/company/{company_id}")
async def get_company_trends(
    company_id: str,
    metric_name: str = Query(..., description="Metric to track"),
    timeframe: str = Query("30d", regex="^(7d|30d|90d|1y)$")
):
    """Get trend data for a specific company metric"""
    metrics_service = MetricsService()
    trends = await metrics_service.get_company_trends(
        company_id,
        metric_name,
        timeframe
    )
    return trends

@router.post("/refresh-all")
async def refresh_all_metrics():
    """
    Refresh metrics for all companies (admin endpoint).

    This can be run as a scheduled job.
    """
    from app.services.database_service import get_companies

    metrics_service = MetricsService()
    companies = await get_companies()

    results = []
    for company in companies:
        company_id = str(company["_id"])
        try:
            metrics = await metrics_service.calculate_company_metrics(
                company_id,
                "monthly"
            )
            results.append({
                "company_id": company_id,
                "success": True
            })
        except Exception as e:
            results.append({
                "company_id": company_id,
                "success": False,
                "error": str(e)
            })

    # Also refresh portfolio metrics
    try:
        await metrics_service.calculate_portfolio_metrics("monthly")
    except Exception as e:
        pass

    return {
        "total_companies": len(companies),
        "successful": sum(1 for r in results if r["success"]),
        "failed": sum(1 for r in results if not r["success"]),
        "details": results
    }
```

#### 4.2.4 Metrics Data Flow Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                    Metrics Pipeline Flow                         │
└─────────────────────────────────────────────────────────────────┘

1. Data Collection
   │
   ├── Events from DB
   ├── Company Information
   └── Historical Metrics

2. Real-time Calculation ◄─────┐
   │                            │
   ├── Calculate Company Metrics│
   ├── Calculate Portfolio Metrics
   └── Calculate Trends         │
                                │
3. Metric Storage               │
   │                            │
   ├── company_metrics ─────────┤ Cache (1 hour TTL)
   ├── portfolio_metrics ───────┤
   └── metric_trends ───────────┘

4. API Layer
   │
   ├── Check Cache First
   ├── Return Cached if Fresh
   └── Calculate if Expired

5. Frontend Display
   │
   ├── Dashboard Widgets
   ├── Company Detail Pages
   └── Trend Charts

┌─────────────────────────────────────────────────────────────────┐
│                  Scheduled Metric Updates                        │
└─────────────────────────────────────────────────────────────────┘

Daily at 2:00 AM UTC:
  ├── Refresh all company metrics (monthly period)
  ├── Refresh portfolio metrics
  ├── Calculate trend data
  └── Clean up old metrics (> 90 days)
```

---

## 5. System Integration

### 5.1 Integration Overview

This section defines how all components work together, error handling strategies, monitoring, and migration paths.

### 5.2 Service Boundaries and Interfaces

```python
# app/core/service_registry.py

from typing import Dict, Any
from app.services.url_resolver_service import URLResolverService
from app.services.metrics_service import MetricsService
from app.services.report_service import ReportService
from app.services.research_service import ResearchService
from app.services.report_template_service import ReportTemplateService

class ServiceRegistry:
    """
    Central registry for all services with dependency injection.
    """

    _instances: Dict[str, Any] = {}

    @classmethod
    def get_url_resolver(cls) -> URLResolverService:
        """Get or create URL resolver service"""
        if "url_resolver" not in cls._instances:
            cls._instances["url_resolver"] = URLResolverService(
                max_concurrent=10,
                timeout=15,
                max_retries=3,
                cache_ttl_days=30
            )
        return cls._instances["url_resolver"]

    @classmethod
    def get_metrics_service(cls) -> MetricsService:
        """Get or create metrics service"""
        if "metrics" not in cls._instances:
            cls._instances["metrics"] = MetricsService()
        return cls._instances["metrics"]

    @classmethod
    def get_report_service(cls) -> ReportService:
        """Get or create report service"""
        if "report" not in cls._instances:
            cls._instances["report"] = ReportService()
        return cls._instances["report"]

    @classmethod
    def get_research_service(cls) -> ResearchService:
        """Get or create research service"""
        if "research" not in cls._instances:
            cls._instances["research"] = ResearchService()
        return cls._instances["research"]

    @classmethod
    def get_template_service(cls) -> ReportTemplateService:
        """Get or create template service"""
        if "template" not in cls._instances:
            cls._instances["template"] = ReportTemplateService()
        return cls._instances["template"]

    @classmethod
    def reset(cls):
        """Reset all service instances (useful for testing)"""
        cls._instances = {}
```

### 5.3 Error Propagation and Handling

```python
# app/core/error_handling.py

from typing import Optional, Dict, Any
from datetime import datetime
from enum import Enum
import logging
import traceback

class ErrorSeverity(str, Enum):
    """Error severity levels"""
    LOW = "low"           # Recoverable, doesn't affect functionality
    MEDIUM = "medium"     # Affects some features, has fallback
    HIGH = "high"         # Critical feature broken
    CRITICAL = "critical" # System-wide failure

class ErrorCategory(str, Enum):
    """Error categories for classification"""
    URL_RESOLUTION = "url_resolution"
    METRICS_CALCULATION = "metrics_calculation"
    REPORT_GENERATION = "report_generation"
    RESEARCH = "research"
    DATABASE = "database"
    EXTERNAL_API = "external_api"
    VALIDATION = "validation"

class ApplicationError(Exception):
    """Base application error with structured metadata"""

    def __init__(
        self,
        message: str,
        category: ErrorCategory,
        severity: ErrorSeverity = ErrorSeverity.MEDIUM,
        details: Optional[Dict[str, Any]] = None,
        original_exception: Optional[Exception] = None
    ):
        super().__init__(message)
        self.message = message
        self.category = category
        self.severity = severity
        self.details = details or {}
        self.original_exception = original_exception
        self.timestamp = datetime.utcnow()
        self.traceback = traceback.format_exc() if original_exception else None

    def to_dict(self) -> Dict[str, Any]:
        """Convert error to dictionary for logging/API response"""
        return {
            "error": True,
            "message": self.message,
            "category": self.category.value,
            "severity": self.severity.value,
            "details": self.details,
            "timestamp": self.timestamp.isoformat(),
            "traceback": self.traceback
        }

class ErrorHandler:
    """
    Centralized error handling with logging and fallback strategies.
    """

    @staticmethod
    async def handle_error(
        error: Exception,
        context: Dict[str, Any],
        fallback_strategy: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Handle an error with appropriate logging and fallback.

        Args:
            error: The exception that occurred
            context: Context information (operation, parameters, etc.)
            fallback_strategy: Strategy to use if available

        Returns:
            Dictionary with error info and fallback result if applicable
        """
        logger = logging.getLogger(__name__)

        # Convert to ApplicationError if needed
        if not isinstance(error, ApplicationError):
            app_error = ApplicationError(
                message=str(error),
                category=ErrorCategory.from_context(context),
                severity=ErrorSeverity.MEDIUM,
                details=context,
                original_exception=error
            )
        else:
            app_error = error

        # Log based on severity
        error_dict = app_error.to_dict()
        if app_error.severity in [ErrorSeverity.HIGH, ErrorSeverity.CRITICAL]:
            logger.error(f"Error: {app_error.message}", extra=error_dict)
        else:
            logger.warning(f"Error: {app_error.message}", extra=error_dict)

        # Store error in database for analysis
        await ErrorHandler._store_error(app_error, context)

        # Apply fallback strategy if available
        fallback_result = None
        if fallback_strategy:
            fallback_result = await ErrorHandler._apply_fallback(
                fallback_strategy,
                context
            )

        return {
            "error": error_dict,
            "fallback_applied": fallback_strategy is not None,
            "fallback_result": fallback_result
        }

    @staticmethod
    async def _store_error(
        error: ApplicationError,
        context: Dict[str, Any]
    ):
        """Store error in database for monitoring"""
        from app.core.database import get_collections

        collections = get_collections()
        error_doc = {
            **error.to_dict(),
            "context": context
        }
        await collections["system_errors"].insert_one(error_doc)

    @staticmethod
    async def _apply_fallback(
        strategy: str,
        context: Dict[str, Any]
    ) -> Any:
        """Apply fallback strategy"""
        # Implement fallback strategies based on context
        if strategy == "use_cached":
            return await ErrorHandler._fallback_use_cached(context)
        elif strategy == "use_default":
            return await ErrorHandler._fallback_use_default(context)
        elif strategy == "skip_and_continue":
            return None
        return None

    @staticmethod
    async def _fallback_use_cached(context: Dict[str, Any]) -> Any:
        """Fallback: Try to use cached data"""
        # Implementation depends on context
        pass

    @staticmethod
    async def _fallback_use_default(context: Dict[str, Any]) -> Any:
        """Fallback: Use default values"""
        # Implementation depends on context
        pass

# Decorator for automatic error handling
def handle_errors(
    category: ErrorCategory,
    severity: ErrorSeverity = ErrorSeverity.MEDIUM,
    fallback_strategy: Optional[str] = None
):
    """
    Decorator to automatically handle errors in async functions.
    """
    def decorator(func):
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                context = {
                    "function": func.__name__,
                    "args": str(args),
                    "kwargs": str(kwargs)
                }
                result = await ErrorHandler.handle_error(
                    e,
                    context,
                    fallback_strategy
                )
                if result.get("fallback_result") is not None:
                    return result["fallback_result"]
                raise ApplicationError(
                    message=f"Error in {func.__name__}: {str(e)}",
                    category=category,
                    severity=severity,
                    details=context,
                    original_exception=e
                )
        return wrapper
    return decorator
```

### 5.4 Monitoring and Logging Strategy

```python
# app/core/monitoring.py

import logging
import structlog
from typing import Dict, Any
from datetime import datetime
from enum import Enum

class LogLevel(str, Enum):
    """Log levels"""
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"

class MetricType(str, Enum):
    """Types of metrics to track"""
    COUNTER = "counter"        # Incrementing counter
    GAUGE = "gauge"           # Current value
    HISTOGRAM = "histogram"   # Distribution
    TIMER = "timer"          # Timing data

def setup_logging():
    """
    Configure structured logging with structlog.
    """
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.processors.JSONRenderer()
        ],
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

class Monitor:
    """
    Application monitoring with metrics and logging.
    """

    @staticmethod
    async def record_metric(
        metric_name: str,
        value: float,
        metric_type: MetricType,
        tags: Dict[str, str] = None
    ):
        """
        Record a metric.

        Args:
            metric_name: Name of the metric
            value: Metric value
            metric_type: Type of metric
            tags: Additional tags for filtering
        """
        from app.core.database import get_collections

        collections = get_collections()
        metric_doc = {
            "metric_name": metric_name,
            "value": value,
            "type": metric_type.value,
            "tags": tags or {},
            "timestamp": datetime.utcnow()
        }

        await collections["system_metrics"].insert_one(metric_doc)

    @staticmethod
    async def record_api_call(
        endpoint: str,
        method: str,
        status_code: int,
        response_time_ms: float,
        user_id: Optional[str] = None
    ):
        """Record API call metrics"""
        await Monitor.record_metric(
            metric_name="api_call",
            value=response_time_ms,
            metric_type=MetricType.TIMER,
            tags={
                "endpoint": endpoint,
                "method": method,
                "status_code": str(status_code),
                "user_id": user_id or "anonymous"
            }
        )

    @staticmethod
    async def record_url_resolution(
        success: bool,
        cached: bool,
        response_time_ms: float
    ):
        """Record URL resolution metrics"""
        await Monitor.record_metric(
            metric_name="url_resolution",
            value=response_time_ms,
            metric_type=MetricType.TIMER,
            tags={
                "success": str(success),
                "cached": str(cached)
            }
        )

    @staticmethod
    async def record_report_generation(
        report_type: str,
        success: bool,
        generation_time_seconds: float,
        events_analyzed: int
    ):
        """Record report generation metrics"""
        await Monitor.record_metric(
            metric_name="report_generation",
            value=generation_time_seconds,
            metric_type=MetricType.TIMER,
            tags={
                "report_type": report_type,
                "success": str(success),
                "events_analyzed": str(events_analyzed)
            }
        )

    @staticmethod
    async def get_metric_summary(
        metric_name: str,
        hours: int = 24
    ) -> Dict[str, Any]:
        """Get summary statistics for a metric"""
        from app.core.database import get_collections
        from datetime import timedelta

        collections = get_collections()
        cutoff = datetime.utcnow() - timedelta(hours=hours)

        cursor = collections["system_metrics"].find({
            "metric_name": metric_name,
            "timestamp": {"$gte": cutoff}
        })

        values = []
        async for doc in cursor:
            values.append(doc["value"])

        if not values:
            return {"error": "No data available"}

        import statistics
        return {
            "metric_name": metric_name,
            "count": len(values),
            "min": min(values),
            "max": max(values),
            "avg": statistics.mean(values),
            "median": statistics.median(values),
            "std_dev": statistics.stdev(values) if len(values) > 1 else 0
        }
```

### 5.5 Migration Path for Existing Data

```python
# app/migrations/data_migration.py

from typing import List, Dict, Any
from datetime import datetime
import logging

class DataMigration:
    """
    Manage data migrations for schema changes.
    """

    def __init__(self):
        from app.core.database import get_collections
        self.collections = get_collections()
        self.logger = logging.getLogger(__name__)

    async def migrate_reports_to_v2(self, batch_size: int = 100):
        """
        Migrate existing reports to v2 schema.

        Steps:
        1. Find all v1 reports (no metadata.version field)
        2. Transform to v2 structure
        3. Update in database
        """
        self.logger.info("Starting report migration to v2 schema...")

        # Find v1 reports
        cursor = self.collections["reports"].find({
            "$or": [
                {"metadata.version": {"$exists": False}},
                {"metadata.version": "1.0"}
            ]
        })

        migrated_count = 0
        error_count = 0

        batch = []
        async for report in cursor:
            try:
                # Transform to v2
                v2_report = await self._transform_report_v1_to_v2(report)
                batch.append(v2_report)

                # Process batch
                if len(batch) >= batch_size:
                    await self._update_batch(batch)
                    migrated_count += len(batch)
                    batch = []
                    self.logger.info(f"Migrated {migrated_count} reports...")

            except Exception as e:
                self.logger.error(f"Error migrating report {report['_id']}: {e}")
                error_count += 1

        # Process remaining batch
        if batch:
            await self._update_batch(batch)
            migrated_count += len(batch)

        self.logger.info(
            f"Migration complete. Migrated: {migrated_count}, "
            f"Errors: {error_count}"
        )

        return {
            "migrated": migrated_count,
            "errors": error_count
        }

    async def _transform_report_v1_to_v2(
        self,
        v1_report: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Transform v1 report to v2 structure"""
        from app.services.report_version_service import ReportVersionService

        service = ReportVersionService()
        return service.migrate_to_v2(v1_report)

    async def _update_batch(self, batch: List[Dict[str, Any]]):
        """Update a batch of reports"""
        from pymongo import UpdateOne

        operations = [
            UpdateOne(
                {"_id": report["_id"]},
                {"$set": report}
            )
            for report in batch
        ]

        if operations:
            await self.collections["reports"].bulk_write(operations)

    async def create_missing_indexes(self):
        """Create any missing database indexes"""
        self.logger.info("Creating database indexes...")

        # URL cache indexes
        await self.collections["url_cache"].create_index([("original_url", 1)], unique=True)
        await self.collections["url_cache"].create_index([("resolved_at", 1)])
        await self.collections["url_cache"].create_index([("expires_at", 1)])

        # Company metrics indexes
        await self.collections["company_metrics"].create_index([
            ("company_id", 1),
            ("metric_date", -1)
        ])
        await self.collections["company_metrics"].create_index([("metric_date", -1)])
        await self.collections["company_metrics"].create_index([
            ("period", 1),
            ("metric_date", -1)
        ])

        # Portfolio metrics indexes
        await self.collections["portfolio_metrics"].create_index([("metric_date", -1)])
        await self.collections["portfolio_metrics"].create_index([
            ("period", 1),
            ("metric_date", -1)
        ])

        # Metric trends indexes
        await self.collections["metric_trends"].create_index([
            ("entity_type", 1),
            ("entity_id", 1),
            ("metric_name", 1)
        ])
        await self.collections["metric_trends"].create_index([("last_updated", -1)])

        # Report indexes (v2)
        await self.collections["reports"].create_index([
            ("company_id", 1),
            ("report_type", 1),
            ("metadata.generated_at", -1)
        ])
        await self.collections["reports"].create_index([("metadata.version", 1)])
        await self.collections["reports"].create_index([("status", 1)])

        # System error indexes
        await self.collections["system_errors"].create_index([("timestamp", -1)])
        await self.collections["system_errors"].create_index([
            ("category", 1),
            ("severity", 1)
        ])

        # System metrics indexes
        await self.collections["system_metrics"].create_index([
            ("metric_name", 1),
            ("timestamp", -1)
        ])

        self.logger.info("Index creation complete.")
```

### 5.6 System Architecture Diagram

```
┌────────────────────────────────────────────────────────────────────────┐
│                         GoldenEye v2 System Architecture                │
└────────────────────────────────────────────────────────────────────────┘

┌─────────────────┐
│   Frontend      │
│   (React)       │
└────────┬────────┘
         │
         │ HTTP/JSON
         ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                           FastAPI Backend                                │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  ┌────────────────────────────────────────────────────────────┐         │
│  │                    API Routes Layer                         │         │
│  ├────────────────────────────────────────────────────────────┤         │
│  │  /companies  │  /events  │  /reports  │  /research         │         │
│  │  /metrics    │  /system  │  /scheduler                     │         │
│  └────────────┬───────────────────────────────────────────────┘         │
│               │                                                          │
│               ▼                                                          │
│  ┌────────────────────────────────────────────────────────────┐         │
│  │                  Service Layer                              │         │
│  ├────────────────────────────────────────────────────────────┤         │
│  │                                                             │         │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐    │         │
│  │  │   Report     │  │  Research    │  │   Metrics    │    │         │
│  │  │   Service    │  │  Service     │  │   Service    │    │         │
│  │  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘    │         │
│  │         │                  │                  │             │         │
│  │         │                  │                  │             │         │
│  │  ┌──────▼───────┐  ┌──────▼───────┐  ┌──────▼───────┐    │         │
│  │  │  URL Resolver│  │   Gemini     │  │   Database   │    │         │
│  │  │   Service    │  │   Service    │  │   Service    │    │         │
│  │  └──────────────┘  └──────────────┘  └──────────────┘    │         │
│  │                                                             │         │
│  └────────────┬────────────────────────────────────────────┬─┘         │
│               │                                            │             │
└───────────────┼────────────────────────────────────────────┼─────────────┘
                │                                            │
                ▼                                            ▼
┌───────────────────────────┐              ┌───────────────────────────┐
│      MongoDB Database      │              │   External Services       │
├───────────────────────────┤              ├───────────────────────────┤
│                           │              │                           │
│ Collections:              │              │  • Gemini API             │
│  - companies              │              │  • Vertex AI Search       │
│  - events                 │              │  • External URLs          │
│  - reports                │              │                           │
│  - articles               │              └───────────────────────────┘
│  - url_cache              │
│  - company_metrics        │
│  - portfolio_metrics      │
│  - metric_trends          │
│  - research_runs          │
│  - research_schedules     │
│  - system_errors          │
│  - system_metrics         │
│                           │
└───────────────────────────┘

┌────────────────────────────────────────────────────────────────────────┐
│                         Data Flow: Report Generation                    │
└────────────────────────────────────────────────────────────────────────┘

1. User Request (Frontend)
         │
         ▼
2. API Route (/reports/onepager/{company_id})
         │
         ▼
3. Report Service
         │
         ├─► Fetch Events (Database Service)
         │
         ├─► Resolve URLs (URL Resolver Service)
         │    │
         │    ├─► Check Cache (MongoDB)
         │    ├─► Resolve Uncached URLs
         │    └─► Store in Cache
         │
         ├─► Calculate Metrics (Metrics Service)
         │
         ├─► Generate Content (Gemini Service)
         │
         ├─► Assemble Report (Template Service)
         │
         └─► Save Report (Database Service)

4. Return Report to Frontend
```

---

## 6. Implementation Roadmap

### 6.1 Phase 1: URL Resolution (Week 1)

**Tasks:**
- [ ] Implement URLResolverService with caching
- [ ] Create url_cache MongoDB collection and indexes
- [ ] Add URL resolution to report generation pipeline
- [ ] Create system routes for cache management
- [ ] Write unit tests for URL resolution
- [ ] Add monitoring for resolution success rates

**Deliverables:**
- Functional URL resolver with caching
- API endpoints for cache stats
- Integration in existing report generation

### 6.2 Phase 2: Frontend Rendering (Week 2)

**Tasks:**
- [ ] Create MarkdownRenderer component
- [ ] Implement SafeLink component with sanitization
- [ ] Add responsive layouts
- [ ] Create ReportDisplay component
- [ ] Style markdown content with Tailwind
- [ ] Add print and download functionality
- [ ] Test on mobile devices

**Deliverables:**
- Enhanced frontend components
- Secure link rendering
- Mobile-responsive report display

### 6.3 Phase 3: Standardized Reports (Week 3)

**Tasks:**
- [ ] Create BaseReportStructure abstract class
- [ ] Implement OnePagerReport, PortfolioReport, GlobalEcosystemReport
- [ ] Build ReportTemplateService
- [ ] Implement report versioning
- [ ] Create migration script for v1 to v2
- [ ] Update report generation services to use new structure
- [ ] Update database schema

**Deliverables:**
- Standardized report architecture
- Report templates for all types
- Migration utilities
- Updated API responses

### 6.4 Phase 4: Global Metrics (Week 4-5)

**Tasks:**
- [ ] Create metrics database collections
- [ ] Implement MetricsService
- [ ] Add company metrics calculation
- [ ] Add portfolio metrics calculation
- [ ] Implement trend tracking
- [ ] Create metrics API routes
- [ ] Build scheduled metric updates
- [ ] Add frontend metric visualizations

**Deliverables:**
- Comprehensive metrics system
- Real-time and cached metrics
- Trend analysis
- Dashboard widgets

### 6.5 Phase 5: System Integration (Week 6)

**Tasks:**
- [ ] Implement ServiceRegistry
- [ ] Add error handling middleware
- [ ] Set up structured logging
- [ ] Create monitoring system
- [ ] Add database indexes
- [ ] Run data migrations
- [ ] Integration testing
- [ ] Performance optimization

**Deliverables:**
- Integrated system
- Error handling and logging
- Monitoring dashboards
- Migrated data

### 6.6 Phase 6: Testing & Documentation (Week 7)

**Tasks:**
- [ ] Write comprehensive unit tests
- [ ] Integration testing
- [ ] End-to-end testing
- [ ] Performance testing
- [ ] API documentation
- [ ] User documentation
- [ ] Deployment guide
- [ ] Monitoring setup

**Deliverables:**
- Test coverage > 80%
- Complete documentation
- Deployment ready

---

## Appendix A: Technology Stack Summary

### Backend
- **Framework:** FastAPI 0.100+
- **Language:** Python 3.10+
- **Database:** MongoDB 7.0+
- **AI Services:**
  - Google Gemini API (gemini-2.0-flash, gemini-2.0-pro)
  - OpenAI API (gpt-4, gpt-5)
- **HTTP Client:** httpx (async)
- **Validation:** Pydantic v2
- **Logging:** structlog

### Frontend
- **Framework:** React 18+ with TypeScript
- **Build Tool:** Vite
- **Styling:** Tailwind CSS
- **UI Components:** Shadcn/ui
- **Markdown:** react-markdown, remark-gfm, rehype-sanitize
- **Syntax Highlighting:** react-syntax-highlighter
- **State Management:** React Query

### Infrastructure
- **Containerization:** Docker, Docker Compose
- **Process Management:** Uvicorn (ASGI server)

---

## Appendix B: Security Considerations

### URL Sanitization
- Only allow http/https protocols
- Use DOMPurify equivalent for link rendering
- Set `rel="noopener noreferrer"` on external links
- Implement Content Security Policy (CSP)

### API Security
- Rate limiting on all endpoints
- Input validation with Pydantic
- SQL injection prevention (MongoDB parameterized queries)
- Authentication and authorization (future enhancement)

### Data Security
- Sanitize all user inputs
- Validate file uploads
- Encrypt sensitive data at rest
- Use HTTPS in production

---

## Appendix C: Performance Targets

### URL Resolution
- **Cache hit rate:** > 80%
- **Resolution time:** < 500ms per URL
- **Batch processing:** 50+ URLs in parallel
- **Cache TTL:** 30 days

### Metrics Calculation
- **Company metrics:** < 2s
- **Portfolio metrics:** < 5s
- **Cache freshness:** 1 hour
- **Trend calculation:** < 1s

### Report Generation
- **One-pager:** < 10s
- **Portfolio report:** < 30s
- **Global ecosystem:** < 45s

### Frontend Rendering
- **Initial load:** < 2s
- **Report render:** < 500ms
- **Mobile performance:** Lighthouse score > 90

---

## Document Changelog

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2025-10-23 | SPARC Agent | Initial architecture design |

---

**End of Document**
