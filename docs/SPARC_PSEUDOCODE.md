# GoldenEye v2: SPARC Pseudocode Design

## Document Metadata
- **Version**: 2.0
- **Created**: 2025-10-23
- **Purpose**: Detailed algorithmic designs for GoldenEye v2 improvements
- **Scope**: 5 major improvement areas with complexity analysis

---

## Table of Contents
1. [Enhanced URL Resolution Algorithm](#1-enhanced-url-resolution-algorithm)
2. [Link Rendering Pipeline](#2-link-rendering-pipeline)
3. [Report Standardization](#3-report-standardization)
4. [Global Metrics Calculation](#4-global-metrics-calculation)
5. [Integration Orchestration](#5-integration-orchestration)

---

## 1. Enhanced URL Resolution Algorithm

### 1.1 Smart Retry with Exponential Backoff

```pseudocode
FUNCTION resolve_url_with_retry(url, max_retries=3, base_timeout=5)
    /**
     * Resolves a URL with exponential backoff retry strategy.
     *
     * @param url: string - URL to resolve
     * @param max_retries: int - Maximum retry attempts
     * @param base_timeout: int - Initial timeout in seconds
     * @return: string - Final resolved URL or original URL on failure
     *
     * Time Complexity: O(1) amortized per URL
     * Space Complexity: O(1)
     */

    // Input validation
    IF NOT is_valid_url(url) THEN
        LOG_WARNING("Invalid URL format: " + url)
        RETURN url
    END IF

    // Initialize retry state
    attempt = 0
    last_error = NULL

    WHILE attempt < max_retries DO
        // Calculate exponential backoff timeout
        current_timeout = base_timeout * (2 ^ attempt)

        TRY
            // Create HTTP client with redirect following
            client = create_async_http_client(
                follow_redirects=TRUE,
                timeout=current_timeout,
                max_redirects=10
            )

            // Use HEAD request (faster, no body download)
            response = await client.head(url)

            // Extract final URL after redirects
            final_url = response.final_url

            // Log resolution if URL changed
            IF final_url != url THEN
                LOG_INFO("URL resolved: " + truncate(url, 80) +
                        " -> " + truncate(final_url, 80))
            END IF

            RETURN final_url

        CATCH TimeoutException AS e
            last_error = "Timeout after " + current_timeout + "s"
            LOG_WARNING("Attempt " + (attempt + 1) + "/" + max_retries +
                       ": " + last_error)
            attempt = attempt + 1

            // Add jitter to prevent thundering herd
            IF attempt < max_retries THEN
                jitter = random(0, 0.5 * current_timeout)
                await sleep(jitter)
            END IF

        CATCH HTTPError AS e
            last_error = "HTTP error: " + e.status_code

            // Don't retry on client errors (4xx)
            IF 400 <= e.status_code < 500 THEN
                LOG_WARNING("Client error, not retrying: " + e.message)
                RETURN url
            END IF

            // Retry on server errors (5xx)
            LOG_WARNING("Attempt " + (attempt + 1) + "/" + max_retries +
                       ": " + last_error)
            attempt = attempt + 1

        CATCH Exception AS e
            last_error = "Unexpected error: " + str(e)
            LOG_ERROR(last_error)
            RETURN url
        END TRY
    END WHILE

    // All retries exhausted
    LOG_ERROR("Failed to resolve URL after " + max_retries +
             " attempts: " + last_error)
    RETURN url
END FUNCTION
```

**Complexity Analysis:**
- **Time**: O(1) amortized (network I/O dominates)
- **Space**: O(1) - constant memory for state
- **Network Calls**: O(log n) where n is retry count

**Example Usage:**
```
Input: "https://vertexaisearch.cloud.google.com/redirect/ABC123"
Output: "https://techcrunch.com/2024/10/15/actual-article"

Trace:
  Attempt 1: timeout=5s  -> Success
  Result: Resolved in 2.3s
```

---

### 1.2 Caching Layer with TTL

```pseudocode
CLASS URLCache
    /**
     * In-memory cache with time-to-live (TTL) for resolved URLs.
     * Uses LRU eviction policy when capacity is reached.
     *
     * Space Complexity: O(n) where n is cache capacity
     */

    PRIVATE cache_map: HashMap<string, CacheEntry>
    PRIVATE lru_queue: DoublyLinkedList<string>
    PRIVATE max_capacity: int
    PRIVATE default_ttl: int  // seconds

    CONSTRUCTOR(max_capacity=1000, default_ttl=900)  // 15 min TTL
        this.cache_map = new HashMap()
        this.lru_queue = new DoublyLinkedList()
        this.max_capacity = max_capacity
        this.default_ttl = default_ttl
    END CONSTRUCTOR


    FUNCTION get(url)
        /**
         * Retrieve cached URL if valid.
         *
         * Time Complexity: O(1) average
         * Space Complexity: O(1)
         */

        IF NOT cache_map.contains(url) THEN
            RETURN NULL
        END IF

        entry = cache_map.get(url)

        // Check if entry has expired
        IF current_timestamp() > entry.expiry_time THEN
            // Remove expired entry
            remove(url)
            RETURN NULL
        END IF

        // Move to front of LRU queue (most recently used)
        lru_queue.move_to_front(entry.lru_node)

        // Update access statistics
        entry.access_count = entry.access_count + 1
        entry.last_accessed = current_timestamp()

        RETURN entry.resolved_url
    END FUNCTION


    FUNCTION set(original_url, resolved_url, ttl=NULL)
        /**
         * Store resolved URL in cache.
         *
         * Time Complexity: O(1) average
         * Space Complexity: O(1)
         */

        // Use default TTL if not specified
        IF ttl IS NULL THEN
            ttl = this.default_ttl
        END IF

        // Check capacity and evict if needed
        IF cache_map.size() >= max_capacity AND NOT cache_map.contains(original_url) THEN
            evict_lru()
        END IF

        // Create or update cache entry
        entry = new CacheEntry(
            original_url=original_url,
            resolved_url=resolved_url,
            cached_at=current_timestamp(),
            expiry_time=current_timestamp() + ttl,
            access_count=0,
            last_accessed=current_timestamp()
        )

        // Update cache and LRU queue
        IF cache_map.contains(original_url) THEN
            // Update existing entry
            old_entry = cache_map.get(original_url)
            lru_queue.remove(old_entry.lru_node)
        END IF

        entry.lru_node = lru_queue.push_front(original_url)
        cache_map.set(original_url, entry)
    END FUNCTION


    PRIVATE FUNCTION evict_lru()
        /**
         * Remove least recently used entry.
         *
         * Time Complexity: O(1)
         */

        IF lru_queue.is_empty() THEN
            RETURN
        END IF

        // Remove from back of queue (least recently used)
        lru_url = lru_queue.pop_back()
        cache_map.remove(lru_url)

        LOG_DEBUG("Evicted LRU cache entry: " + lru_url)
    END FUNCTION


    FUNCTION get_statistics()
        /**
         * Return cache performance metrics.
         */

        total_entries = cache_map.size()
        total_accesses = 0
        expired_count = 0

        FOR EACH entry IN cache_map.values() DO
            total_accesses = total_accesses + entry.access_count
            IF current_timestamp() > entry.expiry_time THEN
                expired_count = expired_count + 1
            END IF
        END FOR

        RETURN {
            "total_entries": total_entries,
            "total_accesses": total_accesses,
            "expired_entries": expired_count,
            "capacity_utilization": total_entries / max_capacity,
            "avg_accesses_per_entry": total_accesses / max(1, total_entries)
        }
    END FUNCTION
END CLASS


STRUCTURE CacheEntry
    original_url: string
    resolved_url: string
    cached_at: timestamp
    expiry_time: timestamp
    access_count: int
    last_accessed: timestamp
    lru_node: ListNode
END STRUCTURE
```

**Example Usage:**
```
cache = new URLCache(max_capacity=1000, default_ttl=900)

// First access - cache miss
resolved = cache.get("https://short.url/abc")  // NULL
resolved = resolve_url_with_retry("https://short.url/abc")
cache.set("https://short.url/abc", resolved)

// Second access - cache hit
resolved = cache.get("https://short.url/abc")  // "https://full.url/article"
```

---

### 1.3 Batch Processing with Concurrency

```pseudocode
FUNCTION resolve_urls_batch(urls, max_concurrency=10, timeout=15)
    /**
     * Resolve multiple URLs in parallel with concurrency control.
     *
     * @param urls: list<string> - URLs to resolve
     * @param max_concurrency: int - Maximum parallel requests
     * @param timeout: int - Timeout per URL in seconds
     * @return: dict<string, string> - Mapping of original to resolved URLs
     *
     * Time Complexity: O(n/c) where n=number of URLs, c=concurrency
     * Space Complexity: O(n) for result mapping
     */

    // Initialize cache and result storage
    cache = get_global_url_cache()
    url_mapping = new HashMap<string, string>()
    pending_urls = new Queue<string>()
    semaphore = new Semaphore(max_concurrency)

    // Step 1: Check cache for existing resolutions
    cache_hits = 0
    FOR EACH url IN urls DO
        cached_result = cache.get(url)
        IF cached_result IS NOT NULL THEN
            url_mapping[url] = cached_result
            cache_hits = cache_hits + 1
        ELSE
            pending_urls.enqueue(url)
        END IF
    END FOR

    LOG_INFO("Cache hits: " + cache_hits + "/" + urls.length)

    // Step 2: Resolve pending URLs in parallel
    IF NOT pending_urls.is_empty() THEN
        tasks = []

        FOR EACH url IN pending_urls DO
            task = async_task(resolve_url_task(url, timeout, semaphore, cache, url_mapping))
            tasks.append(task)
        END FOR

        // Wait for all tasks to complete
        results = await gather_with_exceptions(tasks)

        // Log failures
        failure_count = 0
        FOR EACH result IN results DO
            IF result IS Exception THEN
                failure_count = failure_count + 1
                LOG_WARNING("URL resolution failed: " + result.message)
            END IF
        END FOR

        LOG_INFO("Batch resolution complete: " +
                (pending_urls.size() - failure_count) + " succeeded, " +
                failure_count + " failed")
    END IF

    RETURN url_mapping
END FUNCTION


ASYNC FUNCTION resolve_url_task(url, timeout, semaphore, cache, url_mapping)
    /**
     * Worker task for resolving a single URL with semaphore control.
     */

    // Acquire semaphore slot (blocks if max concurrency reached)
    await semaphore.acquire()

    TRY
        // Resolve URL with retry logic
        resolved = await resolve_url_with_retry(url, max_retries=3, base_timeout=timeout)

        // Update cache and mapping
        cache.set(url, resolved, ttl=900)
        url_mapping[url] = resolved

        RETURN resolved

    CATCH Exception AS e
        // On failure, map to original URL
        url_mapping[url] = url
        RAISE e

    FINALLY
        // Always release semaphore
        semaphore.release()
    END FINALLY
END FUNCTION
```

**Performance Example:**
```
Input: 100 VertexAI redirect URLs
Concurrency: 10
Timeout per URL: 15s

Sequential time: 100 URLs × 5s = 500s
Parallel time: (100 URLs / 10 concurrent) × 5s = 50s
Speedup: 10x improvement
```

---

## 2. Link Rendering Pipeline

### 2.1 Markdown Parsing with HTML Support

```pseudocode
FUNCTION parse_markdown_to_ast(markdown_text)
    /**
     * Parse markdown text into Abstract Syntax Tree (AST).
     * Supports standard markdown + HTML tags.
     *
     * @param markdown_text: string - Raw markdown content
     * @return: ASTNode - Root node of parsed tree
     *
     * Time Complexity: O(n) where n is text length
     * Space Complexity: O(n) for AST nodes
     */

    // Initialize parser with extensions
    parser = new MarkdownParser(
        extensions=[
            "tables",           // GitHub-style tables
            "fenced_code",      // ```code blocks```
            "autolink",         // Auto-detect URLs
            "strikethrough",    // ~~text~~
            "task_lists",       // - [ ] checkbox
            "html_blocks",      // Embedded HTML
        ],
        options={
            "safe_mode": TRUE,  // Escape dangerous HTML
            "smart_quotes": TRUE,
            "heading_ids": TRUE
        }
    )

    // Parse into AST
    ast_root = parser.parse(markdown_text)

    // Post-processing: validate and sanitize
    ast_root = sanitize_ast(ast_root)

    RETURN ast_root
END FUNCTION


FUNCTION sanitize_ast(node)
    /**
     * Recursively sanitize AST nodes to prevent XSS.
     *
     * Time Complexity: O(n) where n is number of nodes
     * Space Complexity: O(h) for recursion depth h
     */

    SWITCH node.type
        CASE "html_block", "html_inline":
            // Parse HTML and sanitize
            html_tree = parse_html(node.content)
            node.content = sanitize_html(html_tree)

        CASE "link", "image":
            // Validate URL protocols
            IF NOT is_safe_protocol(node.url) THEN
                LOG_WARNING("Blocked unsafe URL: " + node.url)
                node.url = "#"  // Neutralize
            END IF

        CASE "code_block":
            // Escape code content (no execution)
            node.content = html_escape(node.content)
    END SWITCH

    // Recursively sanitize children
    IF node.has_children() THEN
        FOR EACH child IN node.children DO
            sanitize_ast(child)
        END FOR
    END IF

    RETURN node
END FUNCTION
```

---

### 2.2 Link Extraction and Validation

```pseudocode
FUNCTION extract_links_from_ast(ast_node)
    /**
     * Extract all links from markdown AST.
     * Returns both explicit links and auto-detected URLs.
     *
     * Time Complexity: O(n) where n is number of nodes
     * Space Complexity: O(m) where m is number of links
     */

    links = []

    FUNCTION traverse(node, depth=0)
        // Process current node
        IF node.type == "link" THEN
            link_info = {
                "type": "explicit",
                "url": node.url,
                "text": extract_text_content(node),
                "title": node.title OR NULL,
                "position": node.source_position,
                "depth": depth
            }
            links.append(link_info)

        ELSE IF node.type == "autolink" THEN
            link_info = {
                "type": "autolink",
                "url": node.url,
                "text": node.url,
                "title": NULL,
                "position": node.source_position,
                "depth": depth
            }
            links.append(link_info)

        ELSE IF node.type == "image" THEN
            link_info = {
                "type": "image",
                "url": node.url,
                "alt_text": node.alt_text,
                "title": node.title OR NULL,
                "position": node.source_position,
                "depth": depth
            }
            links.append(link_info)
        END IF

        // Recursively traverse children
        IF node.has_children() THEN
            FOR EACH child IN node.children DO
                traverse(child, depth + 1)
            END FOR
        END IF
    END FUNCTION

    // Start traversal
    traverse(ast_node)

    RETURN links
END FUNCTION


FUNCTION validate_and_categorize_links(links)
    /**
     * Validate URLs and categorize by type.
     *
     * Time Complexity: O(n) where n is number of links
     */

    validated_links = {
        "valid": [],
        "invalid": [],
        "internal": [],
        "external": [],
        "needs_resolution": []
    }

    FOR EACH link IN links DO
        url = link.url

        // Validation checks
        IF NOT is_valid_url_format(url) THEN
            link.validation_error = "Invalid URL format"
            validated_links.invalid.append(link)
            CONTINUE
        END IF

        // Protocol check
        protocol = extract_protocol(url)
        IF protocol NOT IN ["http", "https", "mailto"] THEN
            link.validation_error = "Unsupported protocol: " + protocol
            validated_links.invalid.append(link)
            CONTINUE
        END IF

        // Categorize
        IF is_internal_url(url) THEN
            validated_links.internal.append(link)
        ELSE
            validated_links.external.append(link)
        END IF

        // Check if needs resolution (redirect URL)
        IF needs_url_resolution(url) THEN
            validated_links.needs_resolution.append(link)
        END IF

        validated_links.valid.append(link)
    END FOR

    RETURN validated_links
END FUNCTION


FUNCTION needs_url_resolution(url)
    /**
     * Determine if URL is a redirect that needs resolution.
     */

    redirect_patterns = [
        "vertexaisearch.cloud.google.com",
        "bit.ly",
        "tinyurl.com",
        "t.co",
        "goo.gl"
    ]

    FOR EACH pattern IN redirect_patterns DO
        IF url.contains(pattern) THEN
            RETURN TRUE
        END IF
    END FOR

    RETURN FALSE
END FUNCTION
```

**Example Output:**
```json
{
  "valid": [
    {
      "type": "explicit",
      "url": "https://techcrunch.com/article",
      "text": "TechCrunch Article",
      "position": {"line": 5, "column": 10}
    }
  ],
  "needs_resolution": [
    {
      "type": "autolink",
      "url": "https://vertexaisearch.cloud.google.com/redirect/XYZ",
      "text": "https://vertexaisearch.cloud.google.com/redirect/XYZ"
    }
  ]
}
```

---

### 2.3 Security Sanitization (XSS Prevention)

```pseudocode
FUNCTION sanitize_html(html_tree)
    /**
     * Sanitize HTML to prevent XSS attacks.
     * Uses allowlist approach for tags and attributes.
     *
     * Time Complexity: O(n) where n is number of HTML nodes
     * Space Complexity: O(n) for cleaned tree
     */

    // Define allowlists
    ALLOWED_TAGS = [
        "p", "br", "span", "div",
        "h1", "h2", "h3", "h4", "h5", "h6",
        "strong", "em", "u", "s", "code",
        "ul", "ol", "li",
        "blockquote", "pre",
        "table", "thead", "tbody", "tr", "th", "td",
        "a", "img"
    ]

    ALLOWED_ATTRIBUTES = {
        "a": ["href", "title", "target", "rel"],
        "img": ["src", "alt", "title", "width", "height"],
        "div": ["class", "id"],
        "span": ["class"],
        "code": ["class"],  // For syntax highlighting
        "table": ["class"],
        "*": []  // Default: no attributes
    }

    ALLOWED_PROTOCOLS = ["http", "https", "mailto"]


    FUNCTION clean_node(node)
        /**
         * Recursively clean HTML node.
         */

        // Remove if tag not allowed
        IF node.tag NOT IN ALLOWED_TAGS THEN
            LOG_WARNING("Removed disallowed tag: " + node.tag)
            RETURN NULL
        END IF

        // Filter attributes
        cleaned_attrs = {}
        allowed_attrs = ALLOWED_ATTRIBUTES.get(node.tag, [])

        FOR EACH attr_name, attr_value IN node.attributes DO
            IF attr_name IN allowed_attrs THEN
                // Special handling for URLs
                IF attr_name IN ["href", "src"] THEN
                    protocol = extract_protocol(attr_value)
                    IF protocol NOT IN ALLOWED_PROTOCOLS THEN
                        LOG_WARNING("Blocked unsafe protocol in " + attr_name +
                                   ": " + attr_value)
                        CONTINUE  // Skip this attribute
                    END IF

                    // Sanitize URL
                    attr_value = sanitize_url(attr_value)
                END IF

                // Sanitize attribute value
                cleaned_attrs[attr_name] = html_escape(attr_value)
            ELSE
                LOG_DEBUG("Removed attribute: " + attr_name)
            END IF
        END FOR

        node.attributes = cleaned_attrs

        // Add security attributes to links
        IF node.tag == "a" THEN
            // Prevent tabnabbing
            IF node.attributes.get("target") == "_blank" THEN
                node.attributes["rel"] = "noopener noreferrer"
            END IF
        END IF

        // Recursively clean children
        cleaned_children = []
        FOR EACH child IN node.children DO
            IF child.is_element() THEN
                cleaned_child = clean_node(child)
                IF cleaned_child IS NOT NULL THEN
                    cleaned_children.append(cleaned_child)
                END IF
            ELSE IF child.is_text() THEN
                // HTML escape text content
                child.content = html_escape(child.content)
                cleaned_children.append(child)
            END IF
        END FOR

        node.children = cleaned_children
        RETURN node
    END FUNCTION

    // Clean the tree
    cleaned_tree = clean_node(html_tree.root)
    RETURN cleaned_tree
END FUNCTION


FUNCTION sanitize_url(url)
    /**
     * Sanitize URL to prevent javascript: and data: exploits.
     */

    // Normalize whitespace and decode
    url = url.trim().decode_url()

    // Block javascript: protocol
    IF url.lowercase().starts_with("javascript:") THEN
        RETURN "#"
    END IF

    // Block data: protocol (except safe types)
    IF url.lowercase().starts_with("data:") THEN
        // Only allow images
        IF NOT url.starts_with("data:image/") THEN
            RETURN "#"
        END IF
    END IF

    // Remove HTML entities from URL
    url = decode_html_entities(url)

    RETURN url
END FUNCTION


FUNCTION html_escape(text)
    /**
     * Escape HTML special characters.
     */

    replacements = {
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#x27;",
        "/": "&#x2F;"
    }

    FOR EACH char, replacement IN replacements DO
        text = text.replace(char, replacement)
    END FOR

    RETURN text
END FUNCTION
```

**Security Test Cases:**
```
Input: <a href="javascript:alert('XSS')">Click</a>
Output: <a href="#">Click</a>

Input: <script>alert('XSS')</script>
Output: [removed]

Input: <img src=x onerror="alert('XSS')">
Output: <img src="x" alt="">

Input: <a href="https://example.com" onclick="steal()">Link</a>
Output: <a href="https://example.com">Link</a>
```

---

### 2.4 Icon Injection and Styling

```pseudocode
FUNCTION inject_link_icons(html_tree, link_metadata)
    /**
     * Inject icons and styling into links based on type.
     *
     * Time Complexity: O(n) where n is number of links
     * Space Complexity: O(1) - modifies tree in-place
     */

    FUNCTION get_link_icon(url, link_type)
        /**
         * Determine appropriate icon for link.
         */

        domain = extract_domain(url)

        // Special domains
        IF domain.contains("github.com") THEN
            RETURN "icon-github"
        ELSE IF domain.contains("linkedin.com") THEN
            RETURN "icon-linkedin"
        ELSE IF domain.contains("twitter.com") OR domain.contains("x.com") THEN
            RETURN "icon-twitter"
        ELSE IF domain.contains("youtube.com") THEN
            RETURN "icon-youtube"
        END IF

        // By file extension
        extension = extract_extension(url)
        IF extension IN ["pdf"] THEN
            RETURN "icon-pdf"
        ELSE IF extension IN ["doc", "docx"] THEN
            RETURN "icon-document"
        ELSE IF extension IN ["xls", "xlsx", "csv"] THEN
            RETURN "icon-spreadsheet"
        END IF

        // By link type
        IF link_type == "internal" THEN
            RETURN "icon-internal-link"
        ELSE IF link_type == "external" THEN
            RETURN "icon-external-link"
        END IF

        // Default
        RETURN "icon-link"
    END FUNCTION


    FUNCTION traverse_and_inject(node)
        /**
         * Recursively find and enhance links.
         */

        IF node.tag == "a" THEN
            url = node.attributes.get("href", "")

            // Get link metadata
            metadata = link_metadata.get(url, {})
            link_type = metadata.get("type", "external")

            // Determine icon
            icon_class = get_link_icon(url, link_type)

            // Add CSS classes
            existing_classes = node.attributes.get("class", "")
            new_classes = existing_classes + " enhanced-link " + link_type + "-link"
            node.attributes["class"] = new_classes.trim()

            // Add data attributes for JavaScript hooks
            node.attributes["data-link-type"] = link_type
            IF metadata.get("resolved_url") THEN
                node.attributes["data-resolved-url"] = metadata.resolved_url
            END IF

            // Create icon element
            icon_node = create_element("span", {
                "class": "link-icon " + icon_class,
                "aria-hidden": "true"
            })

            // Insert icon as first child
            node.children.insert_at(0, icon_node)

            // Add tooltip if available
            IF metadata.get("title") THEN
                node.attributes["title"] = metadata.title
            END IF

            // Add visual indicator for resolved redirects
            IF url != metadata.get("resolved_url") THEN
                badge_node = create_element("span", {
                    "class": "link-badge redirect-badge",
                    "title": "Resolved from: " + truncate(url, 50)
                })
                badge_node.text_content = "↗"
                node.children.append(badge_node)
            END IF
        END IF

        // Recursively process children
        IF node.has_children() THEN
            FOR EACH child IN node.children DO
                IF child.is_element() THEN
                    traverse_and_inject(child)
                END IF
            END FOR
        END IF
    END FUNCTION

    // Start injection
    traverse_and_inject(html_tree.root)

    RETURN html_tree
END FUNCTION


FUNCTION generate_link_styles()
    /**
     * Generate CSS for enhanced links.
     */

    RETURN """
    .enhanced-link {
        position: relative;
        display: inline-flex;
        align-items: center;
        gap: 0.25rem;
        text-decoration: underline;
        text-decoration-color: var(--link-color, #3b82f6);
        text-underline-offset: 2px;
        transition: all 0.2s ease;
    }

    .enhanced-link:hover {
        text-decoration-color: var(--link-hover-color, #2563eb);
        text-decoration-thickness: 2px;
    }

    .link-icon {
        display: inline-block;
        width: 1em;
        height: 1em;
        opacity: 0.7;
    }

    .external-link::after {
        content: "↗";
        font-size: 0.75em;
        opacity: 0.5;
        margin-left: 0.15em;
    }

    .link-badge {
        display: inline-block;
        padding: 0.125rem 0.25rem;
        font-size: 0.625rem;
        background-color: var(--badge-bg, #e5e7eb);
        border-radius: 0.25rem;
        margin-left: 0.25rem;
    }

    .redirect-badge {
        background-color: var(--warning-bg, #fef3c7);
        color: var(--warning-text, #92400e);
    }
    """
END FUNCTION
```

**Example Output:**
```html
<!-- Before -->
<a href="https://techcrunch.com/article">Article</a>

<!-- After -->
<a href="https://techcrunch.com/article"
   class="enhanced-link external-link"
   data-link-type="external"
   title="TechCrunch Article">
  <span class="link-icon icon-external-link" aria-hidden="true"></span>
  Article
</a>
```

---

## 3. Report Standardization

### 3.1 Base Report Generation Template

```pseudocode
ABSTRACT CLASS BaseReportGenerator
    /**
     * Abstract base class for all report types.
     * Enforces consistent structure and metadata.
     */

    PROTECTED company_id: string
    PROTECTED timeframe_start: datetime
    PROTECTED timeframe_end: datetime
    PROTECTED generation_metadata: dict


    ABSTRACT METHOD collect_data()
        /**
         * Collect data required for report.
         * Must be implemented by subclasses.
         *
         * @return: dict - Raw data for report
         */
    END METHOD


    ABSTRACT METHOD generate_content(data)
        /**
         * Generate report content from data.
         *
         * @param data: dict - Data from collect_data()
         * @return: string - Formatted report content (markdown)
         */
    END METHOD


    FUNCTION generate_report(company_id, start_date, end_date, options={})
        /**
         * Main report generation pipeline.
         * Template method pattern.
         *
         * Time Complexity: Depends on subclass implementation
         * Space Complexity: O(n) where n is amount of data
         */

        // Initialize
        this.company_id = company_id
        this.timeframe_start = start_date
        this.timeframe_end = end_date
        this.generation_metadata = {
            "started_at": current_timestamp(),
            "generator_version": "2.0",
            "options": options
        }

        TRY
            // Step 1: Validate inputs
            validate_inputs()

            // Step 2: Check cache
            cached_report = check_cache(company_id, start_date, end_date)
            IF cached_report IS NOT NULL AND NOT options.get("force_refresh") THEN
                LOG_INFO("Returning cached report")
                RETURN cached_report
            END IF

            // Step 3: Collect data
            LOG_INFO("Collecting data for report...")
            data = collect_data()  // Abstract method

            IF data.is_empty() THEN
                RAISE InsufficientDataError("No data available for report")
            END IF

            // Step 4: Enrich data
            enriched_data = enrich_data(data)

            // Step 5: Generate content
            LOG_INFO("Generating report content...")
            content = generate_content(enriched_data)  // Abstract method

            // Step 6: Add metadata
            report = create_report_object(
                content=content,
                data=enriched_data,
                metadata=this.generation_metadata
            )

            // Step 7: Post-process
            report = post_process_report(report)

            // Step 8: Save to database
            saved_report = save_report(report)

            // Step 9: Cache result
            cache_report(saved_report)

            // Update metadata
            this.generation_metadata["completed_at"] = current_timestamp()
            this.generation_metadata["duration_seconds"] =
                this.generation_metadata.completed_at - this.generation_metadata.started_at

            LOG_INFO("Report generated successfully in " +
                    this.generation_metadata.duration_seconds + "s")

            RETURN saved_report

        CATCH InsufficientDataError AS e
            LOG_WARNING("Insufficient data: " + e.message)
            RAISE e

        CATCH Exception AS e
            LOG_ERROR("Report generation failed: " + e.message)
            this.generation_metadata["error"] = e.message
            this.generation_metadata["failed_at"] = current_timestamp()
            RAISE e
        END TRY
    END FUNCTION


    PROTECTED FUNCTION validate_inputs()
        /**
         * Validate report parameters.
         */

        IF company_id IS NULL OR company_id.is_empty() THEN
            RAISE ValidationError("company_id is required")
        END IF

        IF timeframe_start > timeframe_end THEN
            RAISE ValidationError("start_date must be before end_date")
        END IF

        // Check if timeframe is too large
        max_days = 365
        days_diff = (timeframe_end - timeframe_start).days
        IF days_diff > max_days THEN
            RAISE ValidationError("Timeframe exceeds maximum of " + max_days + " days")
        END IF
    END FUNCTION


    PROTECTED FUNCTION enrich_data(data)
        /**
         * Enrich raw data with additional context.
         * Hook method for subclasses to override.
         */

        enriched = data.copy()

        // Add company information
        company = get_company_by_id(this.company_id)
        enriched["company"] = company

        // Calculate metrics
        IF enriched.contains("events") THEN
            enriched["metrics"] = calculate_event_metrics(enriched.events)
        END IF

        // Resolve URLs
        IF enriched.contains("events") THEN
            enriched["events"] = resolve_event_urls(enriched.events)
        END IF

        // Add industry benchmarks (if available)
        IF company.get("industry") THEN
            enriched["industry_benchmarks"] = get_industry_benchmarks(
                company.industry,
                this.timeframe_start,
                this.timeframe_end
            )
        END IF

        RETURN enriched
    END FUNCTION


    PROTECTED FUNCTION post_process_report(report)
        /**
         * Post-process generated report.
         * Hook method for subclasses.
         */

        // Standardize markdown formatting
        report.content = normalize_markdown(report.content)

        // Add table of contents if long enough
        IF count_words(report.content) > 500 THEN
            toc = generate_table_of_contents(report.content)
            report.content = toc + "\n\n" + report.content
        END IF

        // Add generation timestamp footer
        footer = "\n\n---\n" +
                "Generated on: " + format_datetime(current_timestamp()) + "\n" +
                "Timeframe: " + format_date(this.timeframe_start) +
                " to " + format_date(this.timeframe_end)
        report.content = report.content + footer

        RETURN report
    END FUNCTION


    PROTECTED FUNCTION create_report_object(content, data, metadata)
        /**
         * Create standardized report object.
         */

        RETURN {
            "company_id": this.company_id,
            "report_type": this.get_report_type(),  // Abstract
            "title": this.get_report_title(),       // Abstract
            "content": content,
            "timeframe_start": this.timeframe_start,
            "timeframe_end": this.timeframe_end,
            "generated_at": current_timestamp(),
            "parameters": {
                "events_analyzed": data.get("events", []).length,
                "metrics": data.get("metrics", {}),
                "options": metadata.options
            },
            "metadata": metadata,
            "version": "2.0"
        }
    END FUNCTION


    ABSTRACT METHOD get_report_type()
    ABSTRACT METHOD get_report_title()

END CLASS
```

---

### 3.2 Content Section Composition

```pseudocode
CLASS OnePagerReportGenerator EXTENDS BaseReportGenerator
    /**
     * Concrete implementation for one-pager reports.
     */

    OVERRIDE METHOD collect_data()
        /**
         * Collect events and insights for one-pager.
         */

        // Get events in timeframe
        events = get_company_events_in_timeframe(
            this.company_id,
            this.timeframe_start,
            this.timeframe_end
        )

        // Filter significant events (score >= 40)
        significant_events = filter_by_min_score(events, min_score=40)

        // Sort by significance
        significant_events.sort(key=lambda e: e.significance_score, reverse=TRUE)

        // Get company insights (from latest research)
        insights = get_latest_company_insights(this.company_id)

        RETURN {
            "events": significant_events,
            "insights": insights,
            "total_events_before_filter": events.length
        }
    END METHOD


    OVERRIDE METHOD generate_content(data)
        /**
         * Generate one-pager markdown content.
         *
         * Structure:
         * 1. Executive Summary
         * 2. Key Metrics
         * 3. Recent Highlights
         * 4. Momentum Indicators
         * 5. Risk Factors
         * 6. Sources
         */

        company = data.company
        events = data.events
        metrics = data.metrics
        insights = data.insights

        sections = []

        // Section 1: Title and Overview
        sections.append(compose_title_section(company))
        sections.append(compose_overview_section(company, metrics))

        // Section 2: Key Metrics
        sections.append(compose_metrics_section(metrics, events.length))

        // Section 3: Recent Highlights (top 5 events)
        top_events = events[:5]
        sections.append(compose_highlights_section(top_events))

        // Section 4: Momentum Indicators
        IF insights.get("momentum_indicators") THEN
            sections.append(compose_momentum_section(insights.momentum_indicators))
        END IF

        // Section 5: Risk Factors
        IF insights.get("risk_indicators") THEN
            sections.append(compose_risk_section(insights.risk_indicators))
        END IF

        // Section 6: Competitive Position
        IF insights.get("competitive_position") THEN
            sections.append(compose_competitive_section(
                insights.competitive_position,
                insights.next_likely_milestone
            ))
        END IF

        // Section 7: Sources
        sources = extract_unique_sources(events)
        sections.append(compose_sources_section(sources))

        // Join all sections
        content = join_sections(sections)

        RETURN content
    END METHOD


    FUNCTION compose_title_section(company)
        /**
         * Generate title and company header.
         */

        RETURN """
# {company.name} - Executive Summary

**Industry**: {company.industry}
**Location**: {company.headquarters}
**Website**: [{company.website}]({company.website})
"""
    END FUNCTION


    FUNCTION compose_overview_section(company, metrics)
        /**
         * Generate executive overview.
         */

        // Determine sentiment
        sentiment = determine_overall_sentiment(metrics.sentiment_breakdown)

        // Determine trajectory
        trajectory = determine_trajectory(metrics)

        RETURN """
## Overview

{company.name} is a {company.industry} company based in {company.headquarters}.
Over the analyzed period, the company has shown **{trajectory}** momentum with
**{metrics.total_events} significant events** recorded.

**Overall Sentiment**: {sentiment}
**Average Significance Score**: {metrics.avg_significance}/100
"""
    END FUNCTION


    FUNCTION compose_metrics_section(metrics, event_count)
        /**
         * Generate metrics table.
         */

        RETURN """
## Key Metrics

| Metric | Value |
|--------|-------|
| Total Events | {event_count} |
| Avg Significance | {metrics.avg_significance}/100 |
| Total Funding (CAD) | ${format_currency(metrics.total_funding_cad)} |
| Funding Events | {metrics.event_types.funding} |
| Partnerships | {metrics.event_types.partnership} |
| Product Launches | {metrics.event_types.product} |
| Positive Sentiment | {calculate_percentage(metrics.sentiment_breakdown.positive, event_count)}% |
"""
    END FUNCTION


    FUNCTION compose_highlights_section(top_events)
        /**
         * Generate highlights from top events.
         */

        content = "## Recent Highlights\n\n"

        FOR index, event IN enumerate(top_events) DO
            content += "### {index + 1}. {event.title}\n\n"
            content += "**Date**: {format_date(event.event_date)}\n"
            content += "**Significance**: {event.significance_score}/100\n"
            content += "**Type**: {capitalize(event.event_type)}\n\n"
            content += "{event.summary}\n\n"

            // Add source link if available
            IF event.source_url THEN
                content += "[Read more]({event.source_url})\n\n"
            END IF

            content += "---\n\n"
        END FOR

        RETURN content
    END FUNCTION


    FUNCTION compose_sources_section(sources)
        /**
         * Generate sources list with resolved URLs.
         */

        content = "## Sources\n\n"

        FOR index, source IN enumerate(sources) DO
            content += "{index + 1}. [{source.title}]({source.url})\n"
        END FOR

        RETURN content
    END FUNCTION


    OVERRIDE METHOD get_report_type()
        RETURN "onepager"
    END METHOD


    OVERRIDE METHOD get_report_title()
        company = get_company_by_id(this.company_id)
        RETURN company.name + " - Executive Summary"
    END METHOD

END CLASS
```

**Complexity Analysis:**
- **collect_data()**: O(n) where n is number of events
- **generate_content()**: O(n) for processing events
- **Total**: O(n) linear time complexity

---

### 3.3 Metadata Enrichment

```pseudocode
FUNCTION enrich_report_metadata(report, data)
    /**
     * Add comprehensive metadata to report.
     *
     * Time Complexity: O(1)
     * Space Complexity: O(1)
     */

    metadata = report.metadata

    // Add data quality metrics
    metadata["data_quality"] = {
        "total_events_collected": data.total_events_before_filter,
        "events_after_filtering": data.events.length,
        "filter_ratio": data.events.length / max(1, data.total_events_before_filter),
        "avg_confidence": calculate_avg_confidence(data.events),
        "sources_count": count_unique_sources(data.events)
    }

    // Add event type distribution
    metadata["event_distribution"] = calculate_event_type_distribution(data.events)

    // Add temporal distribution
    metadata["temporal_distribution"] = calculate_temporal_distribution(
        data.events,
        this.timeframe_start,
        this.timeframe_end
    )

    // Add sentiment analysis
    metadata["sentiment_analysis"] = {
        "positive_count": count_by_sentiment(data.events, "positive"),
        "negative_count": count_by_sentiment(data.events, "negative"),
        "neutral_count": count_by_sentiment(data.events, "neutral"),
        "mixed_count": count_by_sentiment(data.events, "mixed"),
        "overall_sentiment": determine_overall_sentiment(data.metrics.sentiment_breakdown)
    }

    // Add AI model information
    metadata["ai_models_used"] = {
        "research": "gemini-2.0-flash",
        "scoring": "gemini-2.0-flash",
        "report_generation": "gemini-2.0-flash-thinking",
        "grounding": "google_search_retrieval"
    }

    // Add industry context (if available)
    IF data.get("industry_benchmarks") THEN
        metadata["industry_context"] = {
            "industry": data.company.industry,
            "company_vs_benchmark_score": compare_to_benchmark(
                data.metrics.avg_significance,
                data.industry_benchmarks.avg_significance
            ),
            "company_vs_benchmark_events": compare_to_benchmark(
                data.events.length,
                data.industry_benchmarks.avg_events_per_company
            )
        }
    END IF

    RETURN report
END FUNCTION


FUNCTION calculate_temporal_distribution(events, start_date, end_date)
    /**
     * Calculate event distribution over time.
     * Divides timeframe into buckets.
     */

    // Determine bucket size based on timeframe length
    days_total = (end_date - start_date).days

    IF days_total <= 30 THEN
        bucket_size = 7  // Weekly buckets
    ELSE IF days_total <= 180 THEN
        bucket_size = 30  // Monthly buckets
    ELSE
        bucket_size = 90  // Quarterly buckets
    END IF

    num_buckets = ceil(days_total / bucket_size)
    buckets = initialize_array(num_buckets, 0)

    FOR EACH event IN events DO
        days_from_start = (event.event_date - start_date).days
        bucket_index = floor(days_from_start / bucket_size)

        IF 0 <= bucket_index < num_buckets THEN
            buckets[bucket_index] = buckets[bucket_index] + 1
        END IF
    END FOR

    RETURN {
        "bucket_size_days": bucket_size,
        "num_buckets": num_buckets,
        "distribution": buckets,
        "peak_bucket": argmax(buckets),
        "peak_bucket_count": max(buckets)
    }
END FUNCTION
```

---

### 3.4 Format Conversion (JSON to Markdown)

```pseudocode
FUNCTION convert_json_to_markdown(json_data, template="default")
    /**
     * Convert structured JSON data to formatted markdown.
     *
     * @param json_data: dict - Structured data
     * @param template: string - Template style
     * @return: string - Markdown content
     *
     * Time Complexity: O(n) where n is data size
     */

    markdown_builder = new MarkdownBuilder()

    SWITCH template
        CASE "default":
            // Standard format
            markdown_builder.add_heading(json_data.title, level=1)
            markdown_builder.add_paragraph(json_data.summary)

            // Add sections recursively
            FOR EACH section IN json_data.sections DO
                add_section_recursive(markdown_builder, section, level=2)
            END FOR

        CASE "compact":
            // Compact format (no subsections)
            markdown_builder.add_heading(json_data.title, level=1)
            FOR EACH section IN json_data.sections DO
                markdown_builder.add_heading(section.title, level=2)
                markdown_builder.add_paragraph(section.content)
            END FOR

        CASE "detailed":
            // Detailed format (with metadata)
            markdown_builder.add_heading(json_data.title, level=1)
            markdown_builder.add_metadata_table(json_data.metadata)
            markdown_builder.add_horizontal_rule()

            FOR EACH section IN json_data.sections DO
                add_section_detailed(markdown_builder, section)
            END FOR
    END SWITCH

    RETURN markdown_builder.to_string()
END FUNCTION


CLASS MarkdownBuilder
    /**
     * Builder pattern for constructing markdown.
     */

    PRIVATE content: string[]
    PRIVATE indent_level: int

    CONSTRUCTOR()
        this.content = []
        this.indent_level = 0
    END CONSTRUCTOR


    METHOD add_heading(text, level=1)
        prefix = repeat("#", level)
        this.content.append(prefix + " " + text + "\n\n")
        RETURN this
    END METHOD


    METHOD add_paragraph(text)
        this.content.append(text + "\n\n")
        RETURN this
    END METHOD


    METHOD add_list_item(text, ordered=FALSE)
        indent = repeat("  ", this.indent_level)
        prefix = IF ordered THEN "1. " ELSE "- "
        this.content.append(indent + prefix + text + "\n")
        RETURN this
    END METHOD


    METHOD add_code_block(code, language="")
        this.content.append("```" + language + "\n")
        this.content.append(code + "\n")
        this.content.append("```\n\n")
        RETURN this
    END METHOD


    METHOD add_table(headers, rows)
        // Add header row
        header_row = "| " + join(headers, " | ") + " |"
        this.content.append(header_row + "\n")

        // Add separator
        separator = "| " + join(repeat("---", headers.length), " | ") + " |"
        this.content.append(separator + "\n")

        // Add data rows
        FOR EACH row IN rows DO
            data_row = "| " + join(row, " | ") + " |"
            this.content.append(data_row + "\n")
        END FOR

        this.content.append("\n")
        RETURN this
    END METHOD


    METHOD add_metadata_table(metadata)
        rows = []
        FOR EACH key, value IN metadata DO
            rows.append([key, stringify(value)])
        END FOR

        this.add_table(["Property", "Value"], rows)
        RETURN this
    END METHOD


    METHOD add_horizontal_rule()
        this.content.append("---\n\n")
        RETURN this
    END METHOD


    METHOD add_link(text, url, title=NULL)
        link = "[" + text + "](" + url
        IF title THEN
            link += ' "' + title + '"'
        END IF
        link += ")"
        this.content.append(link)
        RETURN this
    END METHOD


    METHOD increase_indent()
        this.indent_level = this.indent_level + 1
        RETURN this
    END METHOD


    METHOD decrease_indent()
        this.indent_level = max(0, this.indent_level - 1)
        RETURN this
    END METHOD


    METHOD to_string()
        RETURN join(this.content, "")
    END METHOD
END CLASS
```

**Example Usage:**
```pseudocode
builder = new MarkdownBuilder()
builder.add_heading("Report Title", 1)
       .add_paragraph("This is the introduction.")
       .add_heading("Metrics", 2)
       .add_table(["Metric", "Value"], [["Events", "15"], ["Avg Score", "72"]])
       .add_horizontal_rule()

markdown = builder.to_string()
```

---

## 4. Global Metrics Calculation

### 4.1 Event Aggregation Across Companies

```pseudocode
FUNCTION aggregate_events_across_companies(
    company_ids,
    start_date,
    end_date,
    filters={}
)
    /**
     * Aggregate events from multiple companies.
     *
     * @param company_ids: list<string> - Companies to analyze
     * @param start_date: datetime - Start of timeframe
     * @param end_date: datetime - End of timeframe
     * @param filters: dict - Additional filters (event_type, min_score, etc.)
     * @return: dict - Aggregated event data
     *
     * Time Complexity: O(n*m) where n=companies, m=avg events per company
     * Space Complexity: O(n*m) for storing all events
     */

    all_events = []
    company_event_map = new HashMap<string, list>()

    // Step 1: Collect events from all companies
    FOR EACH company_id IN company_ids DO
        // Get company metadata
        company = get_company_by_id(company_id)

        // Get events in timeframe
        events = get_company_events_in_timeframe(
            company_id,
            start_date,
            end_date
        )

        // Apply filters
        IF filters.get("min_score") THEN
            events = filter_by_min_score(events, filters.min_score)
        END IF

        IF filters.get("event_types") THEN
            events = filter_by_event_types(events, filters.event_types)
        END IF

        // Enrich events with company context
        FOR EACH event IN events DO
            event["company_name"] = company.name
            event["company_industry"] = company.industry
            event["company_sub_industry"] = company.get("sub_industry", [])
        END FOR

        // Store events
        company_event_map[company_id] = events
        all_events.extend(events)
    END FOR

    // Step 2: Calculate aggregate statistics
    aggregation = {
        "total_companies": company_ids.length,
        "total_events": all_events.length,
        "timeframe_start": start_date,
        "timeframe_end": end_date,
        "events_by_company": company_event_map,
        "filters_applied": filters
    }

    // Step 3: Add derived metrics
    aggregation["metrics"] = calculate_aggregate_metrics(all_events)
    aggregation["rankings"] = rank_companies_by_events(company_event_map)
    aggregation["trends"] = analyze_temporal_trends(all_events, start_date, end_date)
    aggregation["distributions"] = calculate_distributions(all_events)

    RETURN aggregation
END FUNCTION


FUNCTION calculate_aggregate_metrics(events)
    /**
     * Calculate comprehensive metrics across all events.
     *
     * Time Complexity: O(n) where n is number of events
     */

    IF events.is_empty() THEN
        RETURN empty_metrics_object()
    END IF

    metrics = {}

    // Basic counts
    metrics["total_events"] = events.length

    // Significance statistics
    significance_scores = [e.significance_score FOR e IN events]
    metrics["avg_significance"] = mean(significance_scores)
    metrics["median_significance"] = median(significance_scores)
    metrics["std_significance"] = standard_deviation(significance_scores)
    metrics["min_significance"] = min(significance_scores)
    metrics["max_significance"] = max(significance_scores)

    // Event type breakdown
    event_type_counts = new HashMap<string, int>()
    FOR EACH event IN events DO
        event_type = event.event_type
        event_type_counts[event_type] = event_type_counts.get(event_type, 0) + 1
    END FOR
    metrics["event_types"] = event_type_counts

    // Sentiment breakdown
    sentiment_counts = new HashMap<string, int>()
    FOR EACH event IN events DO
        sentiment = event.sentiment
        sentiment_counts[sentiment] = sentiment_counts.get(sentiment, 0) + 1
    END FOR
    metrics["sentiment_breakdown"] = sentiment_counts

    // Confidence breakdown
    confidence_counts = new HashMap<string, int>()
    FOR EACH event IN events DO
        confidence = event.confidence
        confidence_counts[confidence] = confidence_counts.get(confidence, 0) + 1
    END FOR
    metrics["confidence_breakdown"] = confidence_counts

    // Funding analysis
    funding_events = [e FOR e IN events IF e.event_type == "funding"]
    total_funding = 0
    FOR EACH event IN funding_events DO
        IF event.metadata.get("funding_amount_cad") THEN
            total_funding += event.metadata.funding_amount_cad
        END IF
    END FOR
    metrics["total_funding_cad"] = total_funding
    metrics["funding_events_count"] = funding_events.length
    metrics["avg_funding_per_round"] = total_funding / max(1, funding_events.length)

    // Industry breakdown (if available)
    industry_counts = new HashMap<string, int>()
    FOR EACH event IN events DO
        IF event.get("company_industry") THEN
            industry = event.company_industry
            industry_counts[industry] = industry_counts.get(industry, 0) + 1
        END IF
    END FOR
    metrics["industry_distribution"] = industry_counts

    RETURN metrics
END FUNCTION
```

---

### 4.2 Time-Series Data Grouping

```pseudocode
FUNCTION group_events_by_time_series(events, start_date, end_date, granularity="month")
    /**
     * Group events into time buckets for trend analysis.
     *
     * @param events: list - Events to group
     * @param start_date: datetime - Start of period
     * @param end_date: datetime - End of period
     * @param granularity: string - "day", "week", "month", "quarter"
     * @return: dict - Time-series grouped data
     *
     * Time Complexity: O(n) where n is number of events
     * Space Complexity: O(b) where b is number of buckets
     */

    // Determine bucket configuration
    bucket_config = get_bucket_config(granularity)

    // Calculate number of buckets
    total_days = (end_date - start_date).days
    num_buckets = ceil(total_days / bucket_config.days_per_bucket)

    // Initialize buckets
    buckets = []
    FOR i FROM 0 TO num_buckets - 1 DO
        bucket_start = start_date + (i * bucket_config.days_per_bucket) days
        bucket_end = min(
            bucket_start + bucket_config.days_per_bucket days,
            end_date
        )

        buckets.append({
            "index": i,
            "start_date": bucket_start,
            "end_date": bucket_end,
            "label": format_bucket_label(bucket_start, granularity),
            "events": [],
            "event_count": 0,
            "avg_significance": 0,
            "event_types": {},
            "sentiment_breakdown": {}
        })
    END FOR

    // Assign events to buckets
    FOR EACH event IN events DO
        bucket_index = calculate_bucket_index(
            event.event_date,
            start_date,
            bucket_config.days_per_bucket
        )

        IF 0 <= bucket_index < num_buckets THEN
            bucket = buckets[bucket_index]
            bucket.events.append(event)
            bucket.event_count += 1

            // Update bucket metrics incrementally
            event_type = event.event_type
            bucket.event_types[event_type] = bucket.event_types.get(event_type, 0) + 1

            sentiment = event.sentiment
            bucket.sentiment_breakdown[sentiment] =
                bucket.sentiment_breakdown.get(sentiment, 0) + 1
        END IF
    END FOR

    // Calculate final bucket metrics
    FOR EACH bucket IN buckets DO
        IF bucket.event_count > 0 THEN
            bucket.avg_significance = mean([e.significance_score FOR e IN bucket.events])
        END IF
    END FOR

    RETURN {
        "granularity": granularity,
        "num_buckets": num_buckets,
        "buckets": buckets,
        "total_events": events.length
    }
END FUNCTION


FUNCTION get_bucket_config(granularity)
    /**
     * Get bucket configuration for time grouping.
     */

    SWITCH granularity
        CASE "day":
            RETURN {"days_per_bucket": 1, "format": "%Y-%m-%d"}
        CASE "week":
            RETURN {"days_per_bucket": 7, "format": "Week of %Y-%m-%d"}
        CASE "month":
            RETURN {"days_per_bucket": 30, "format": "%Y-%m"}
        CASE "quarter":
            RETURN {"days_per_bucket": 90, "format": "Q%q %Y"}
        DEFAULT:
            RETURN {"days_per_bucket": 30, "format": "%Y-%m"}
    END SWITCH
END FUNCTION


FUNCTION format_bucket_label(date, granularity)
    /**
     * Format bucket label based on granularity.
     */

    config = get_bucket_config(granularity)

    IF granularity == "quarter" THEN
        quarter = ceil(date.month / 3)
        RETURN "Q" + quarter + " " + date.year
    ELSE
        RETURN date.strftime(config.format)
    END IF
END FUNCTION
```

**Example Output:**
```json
{
  "granularity": "month",
  "num_buckets": 6,
  "buckets": [
    {
      "index": 0,
      "start_date": "2024-05-01",
      "end_date": "2024-05-31",
      "label": "2024-05",
      "event_count": 12,
      "avg_significance": 68.5,
      "event_types": {"funding": 3, "partnership": 5, "product": 4},
      "sentiment_breakdown": {"positive": 9, "neutral": 2, "negative": 1}
    },
    ...
  ]
}
```

---

### 4.3 Statistical Calculations (Averages, Trends)

```pseudocode
FUNCTION calculate_statistical_trends(time_series_data)
    /**
     * Calculate statistical trends from time-series data.
     *
     * @param time_series_data: dict - Output from group_events_by_time_series()
     * @return: dict - Trend analysis
     *
     * Time Complexity: O(n) where n is number of buckets
     * Space Complexity: O(1)
     */

    buckets = time_series_data.buckets

    // Extract time-series values
    event_counts = [b.event_count FOR b IN buckets]
    avg_significances = [b.avg_significance FOR b IN buckets]

    trends = {}

    // Overall statistics
    trends["event_count_stats"] = {
        "mean": mean(event_counts),
        "median": median(event_counts),
        "std_dev": standard_deviation(event_counts),
        "min": min(event_counts),
        "max": max(event_counts),
        "total": sum(event_counts)
    }

    trends["significance_stats"] = {
        "mean": mean(avg_significances),
        "median": median(avg_significances),
        "std_dev": standard_deviation(avg_significances),
        "min": min(avg_significances),
        "max": max(avg_significances)
    }

    // Linear regression for trend line
    trends["event_count_trend"] = calculate_linear_regression(event_counts)
    trends["significance_trend"] = calculate_linear_regression(avg_significances)

    // Moving averages
    trends["event_count_ma"] = calculate_moving_average(event_counts, window=3)
    trends["significance_ma"] = calculate_moving_average(avg_significances, window=3)

    // Growth rate
    trends["growth_rate"] = calculate_growth_rate(event_counts)

    // Momentum indicators
    trends["momentum"] = calculate_momentum(event_counts, avg_significances)

    // Volatility
    trends["volatility"] = {
        "event_count_volatility": standard_deviation(event_counts) / mean(event_counts),
        "significance_volatility": standard_deviation(avg_significances) / mean(avg_significances)
    }

    RETURN trends
END FUNCTION


FUNCTION calculate_linear_regression(values)
    /**
     * Calculate linear regression (y = mx + b).
     *
     * Time Complexity: O(n)
     */

    n = values.length
    IF n < 2 THEN
        RETURN {"slope": 0, "intercept": 0, "r_squared": 0}
    END IF

    // Create x values (indices)
    x_values = [i FOR i FROM 0 TO n-1]
    y_values = values

    // Calculate means
    x_mean = mean(x_values)
    y_mean = mean(y_values)

    // Calculate slope (m)
    numerator = 0
    denominator = 0
    FOR i FROM 0 TO n-1 DO
        x_diff = x_values[i] - x_mean
        y_diff = y_values[i] - y_mean
        numerator += x_diff * y_diff
        denominator += x_diff * x_diff
    END FOR

    slope = IF denominator != 0 THEN numerator / denominator ELSE 0

    // Calculate intercept (b)
    intercept = y_mean - (slope * x_mean)

    // Calculate R-squared
    ss_total = sum([(y - y_mean)^2 FOR y IN y_values])
    ss_residual = sum([
        (y_values[i] - (slope * x_values[i] + intercept))^2
        FOR i FROM 0 TO n-1
    ])
    r_squared = IF ss_total != 0 THEN 1 - (ss_residual / ss_total) ELSE 0

    // Interpret slope
    trend_direction = IF slope > 0.1 THEN "increasing"
                     ELSE IF slope < -0.1 THEN "decreasing"
                     ELSE "stable"

    RETURN {
        "slope": slope,
        "intercept": intercept,
        "r_squared": r_squared,
        "trend_direction": trend_direction,
        "equation": "y = " + round(slope, 2) + "x + " + round(intercept, 2)
    }
END FUNCTION


FUNCTION calculate_moving_average(values, window=3)
    /**
     * Calculate simple moving average.
     *
     * Time Complexity: O(n*w) where n=values, w=window size
     */

    IF values.length < window THEN
        RETURN []
    END IF

    ma_values = []

    FOR i FROM window-1 TO values.length-1 DO
        window_values = values[i-window+1 : i+1]
        ma_values.append(mean(window_values))
    END FOR

    RETURN ma_values
END FUNCTION


FUNCTION calculate_growth_rate(values)
    /**
     * Calculate period-over-period growth rate.
     *
     * Time Complexity: O(n)
     */

    IF values.length < 2 THEN
        RETURN 0
    END IF

    first_value = values[0]
    last_value = values[values.length - 1]

    IF first_value == 0 THEN
        RETURN IF last_value > 0 THEN 100.0 ELSE 0.0
    END IF

    growth_rate = ((last_value - first_value) / first_value) * 100

    RETURN growth_rate
END FUNCTION


FUNCTION calculate_momentum(event_counts, avg_significances)
    /**
     * Calculate momentum score based on recent trends.
     * Higher score = stronger positive momentum.
     *
     * Score components:
     * - Recent event volume vs historical average (40%)
     * - Recent significance vs historical average (40%)
     * - Trend direction (20%)
     */

    n = event_counts.length
    IF n < 3 THEN
        RETURN 0
    END IF

    // Split into historical (first 60%) and recent (last 40%)
    split_point = floor(n * 0.6)

    historical_counts = event_counts[0 : split_point]
    recent_counts = event_counts[split_point : n]

    historical_significances = avg_significances[0 : split_point]
    recent_significances = avg_significances[split_point : n]

    // Calculate component scores

    // 1. Event volume momentum
    volume_historical_avg = mean(historical_counts)
    volume_recent_avg = mean(recent_counts)
    volume_momentum = IF volume_historical_avg > 0
                     THEN (volume_recent_avg / volume_historical_avg - 1) * 100
                     ELSE 0
    volume_score = normalize_score(volume_momentum, -50, 50) * 0.4

    // 2. Significance momentum
    sig_historical_avg = mean(historical_significances)
    sig_recent_avg = mean(recent_significances)
    sig_momentum = IF sig_historical_avg > 0
                  THEN (sig_recent_avg / sig_historical_avg - 1) * 100
                  ELSE 0
    sig_score = normalize_score(sig_momentum, -50, 50) * 0.4

    // 3. Trend direction
    recent_trend = calculate_linear_regression(recent_counts)
    trend_score = IF recent_trend.slope > 0 THEN 1.0
                 ELSE IF recent_trend.slope < 0 THEN -1.0
                 ELSE 0.0
    trend_score = trend_score * 0.2

    // Combined momentum score (-1.0 to 1.0)
    total_momentum = volume_score + sig_score + trend_score

    RETURN {
        "score": total_momentum,
        "components": {
            "volume_momentum": volume_momentum,
            "significance_momentum": sig_momentum,
            "trend_direction": recent_trend.trend_direction
        },
        "interpretation": interpret_momentum(total_momentum)
    }
END FUNCTION


FUNCTION interpret_momentum(score)
    /**
     * Interpret momentum score.
     */

    IF score > 0.5 THEN
        RETURN "Strong positive momentum"
    ELSE IF score > 0.2 THEN
        RETURN "Moderate positive momentum"
    ELSE IF score > -0.2 THEN
        RETURN "Stable momentum"
    ELSE IF score > -0.5 THEN
        RETURN "Moderate negative momentum"
    ELSE
        RETURN "Strong negative momentum"
    END IF
END FUNCTION


FUNCTION normalize_score(value, min_value, max_value)
    /**
     * Normalize value to 0-1 range.
     */

    clamped = clamp(value, min_value, max_value)
    normalized = (clamped - min_value) / (max_value - min_value)
    RETURN normalized
END FUNCTION
```

---

### 4.4 Category-Based Segmentation

```pseudocode
FUNCTION segment_events_by_categories(events, segmentation_type)
    /**
     * Segment events into categories for analysis.
     *
     * @param events: list - Events to segment
     * @param segmentation_type: string - "industry", "event_type", "significance", etc.
     * @return: dict - Segmented data with metrics per segment
     *
     * Time Complexity: O(n) where n is number of events
     * Space Complexity: O(s) where s is number of segments
     */

    segments = new HashMap<string, Segment>()

    FOR EACH event IN events DO
        // Determine segment key
        segment_key = get_segment_key(event, segmentation_type)

        // Create segment if doesn't exist
        IF NOT segments.contains(segment_key) THEN
            segments[segment_key] = new Segment(segment_key)
        END IF

        // Add event to segment
        segment = segments[segment_key]
        segment.add_event(event)
    END FOR

    // Calculate metrics for each segment
    segment_results = []
    FOR EACH key, segment IN segments DO
        segment_results.append({
            "segment_key": key,
            "segment_name": segment.get_display_name(),
            "event_count": segment.event_count,
            "avg_significance": segment.calculate_avg_significance(),
            "total_funding": segment.calculate_total_funding(),
            "sentiment_breakdown": segment.get_sentiment_breakdown(),
            "top_events": segment.get_top_events(5),
            "percentage_of_total": (segment.event_count / events.length) * 100
        })
    END FOR

    // Sort segments by event count
    segment_results.sort(key=lambda s: s.event_count, reverse=TRUE)

    RETURN {
        "segmentation_type": segmentation_type,
        "total_segments": segment_results.length,
        "segments": segment_results
    }
END FUNCTION


FUNCTION get_segment_key(event, segmentation_type)
    /**
     * Determine which segment an event belongs to.
     */

    SWITCH segmentation_type
        CASE "industry":
            RETURN event.get("company_industry", "Unknown")

        CASE "event_type":
            RETURN event.event_type

        CASE "significance":
            score = event.significance_score
            IF score >= 80 THEN
                RETURN "High (80-100)"
            ELSE IF score >= 60 THEN
                RETURN "Medium-High (60-79)"
            ELSE IF score >= 40 THEN
                RETURN "Medium (40-59)"
            ELSE
                RETURN "Low (0-39)"
            END IF

        CASE "sentiment":
            RETURN event.sentiment

        CASE "timeframe":
            // Quarter-based segmentation
            quarter = ceil(event.event_date.month / 3)
            RETURN "Q" + quarter + " " + event.event_date.year

        CASE "funding_stage":
            IF event.event_type != "funding" THEN
                RETURN "Non-Funding"
            END IF

            // Extract funding stage from metadata
            IF event.metadata.get("round") THEN
                RETURN event.metadata.round
            ELSE
                RETURN "Unknown Stage"
            END IF

        DEFAULT:
            RETURN "Other"
    END SWITCH
END FUNCTION


CLASS Segment
    /**
     * Represents a segment of events.
     */

    PRIVATE key: string
    PRIVATE events: list
    PRIVATE event_count: int

    CONSTRUCTOR(key)
        this.key = key
        this.events = []
        this.event_count = 0
    END CONSTRUCTOR


    METHOD add_event(event)
        this.events.append(event)
        this.event_count += 1
    END METHOD


    METHOD calculate_avg_significance()
        IF this.event_count == 0 THEN
            RETURN 0
        END IF

        total = sum([e.significance_score FOR e IN this.events])
        RETURN total / this.event_count
    END METHOD


    METHOD calculate_total_funding()
        total = 0
        FOR EACH event IN this.events DO
            IF event.metadata.get("funding_amount_cad") THEN
                total += event.metadata.funding_amount_cad
            END IF
        END FOR
        RETURN total
    END METHOD


    METHOD get_sentiment_breakdown()
        breakdown = new HashMap<string, int>()
        FOR EACH event IN this.events DO
            sentiment = event.sentiment
            breakdown[sentiment] = breakdown.get(sentiment, 0) + 1
        END FOR
        RETURN breakdown
    END METHOD


    METHOD get_top_events(n)
        sorted_events = this.events.sort(
            key=lambda e: e.significance_score,
            reverse=TRUE
        )
        RETURN sorted_events[:n]
    END METHOD


    METHOD get_display_name()
        RETURN this.key
    END METHOD
END CLASS
```

**Example Output:**
```json
{
  "segmentation_type": "industry",
  "total_segments": 5,
  "segments": [
    {
      "segment_key": "AI/ML",
      "segment_name": "AI/ML",
      "event_count": 45,
      "avg_significance": 72.3,
      "total_funding": 125000000,
      "sentiment_breakdown": {"positive": 35, "neutral": 8, "negative": 2},
      "percentage_of_total": 45.0
    },
    {
      "segment_key": "FinTech",
      "event_count": 30,
      "avg_significance": 68.5,
      ...
    }
  ]
}
```

---

## 5. Integration Orchestration

### 5.1 Multi-Step Pipeline Coordination

```pseudocode
CLASS ReportGenerationOrchestrator
    /**
     * Orchestrates end-to-end report generation pipeline.
     * Coordinates multiple services and handles failures.
     */

    PRIVATE research_service: ResearchService
    PRIVATE url_resolver: URLResolver
    PRIVATE report_generator: ReportGenerator
    PRIVATE cache: ReportCache
    PRIVATE logger: Logger


    FUNCTION orchestrate_report_generation(request)
        /**
         * Main orchestration method.
         *
         * Pipeline stages:
         * 1. Validate request
         * 2. Check cache
         * 3. Ensure data exists (trigger research if needed)
         * 4. Resolve URLs
         * 5. Generate report
         * 6. Post-process
         * 7. Save and cache
         *
         * Time Complexity: O(n*m) where n=events, m=URLs to resolve
         * Includes error recovery and rollback
         */

        pipeline_state = new PipelineState(request)

        TRY
            // Stage 1: Validation
            pipeline_state.transition_to("validating")
            validate_request(request)
            pipeline_state.mark_stage_complete("validation")

            // Stage 2: Cache check
            pipeline_state.transition_to("checking_cache")
            cached_report = cache.get(request.cache_key)
            IF cached_report IS NOT NULL AND NOT request.force_refresh THEN
                LOG_INFO("Cache hit for report")
                pipeline_state.mark_complete("cache_hit")
                RETURN cached_report
            END IF
            pipeline_state.mark_stage_complete("cache_check")

            // Stage 3: Data availability
            pipeline_state.transition_to("ensuring_data")
            events = ensure_data_available(request.company_id, request.timeframe)
            pipeline_state.set_data("events", events)
            pipeline_state.mark_stage_complete("data_collection")

            // Stage 4: URL resolution
            pipeline_state.transition_to("resolving_urls")
            resolved_events = resolve_event_urls(events)
            pipeline_state.set_data("resolved_events", resolved_events)
            pipeline_state.mark_stage_complete("url_resolution")

            // Stage 5: Report generation
            pipeline_state.transition_to("generating_report")
            report = report_generator.generate(
                company_id=request.company_id,
                events=resolved_events,
                options=request.options
            )
            pipeline_state.set_data("report", report)
            pipeline_state.mark_stage_complete("report_generation")

            // Stage 6: Post-processing
            pipeline_state.transition_to("post_processing")
            processed_report = post_process_report(report)
            pipeline_state.set_data("processed_report", processed_report)
            pipeline_state.mark_stage_complete("post_processing")

            // Stage 7: Save and cache
            pipeline_state.transition_to("saving")
            saved_report = save_report(processed_report)
            cache.set(request.cache_key, saved_report)
            pipeline_state.mark_stage_complete("saving")

            // Pipeline complete
            pipeline_state.mark_complete("success")
            log_pipeline_success(pipeline_state)

            RETURN saved_report

        CATCH ValidationError AS e
            RETURN handle_validation_error(e, pipeline_state)

        CATCH InsufficientDataError AS e
            RETURN handle_insufficient_data(e, pipeline_state, request)

        CATCH URLResolutionError AS e
            RETURN handle_url_resolution_error(e, pipeline_state)

        CATCH ReportGenerationError AS e
            RETURN handle_report_generation_error(e, pipeline_state)

        CATCH Exception AS e
            RETURN handle_unexpected_error(e, pipeline_state)
        END TRY
    END FUNCTION


    FUNCTION ensure_data_available(company_id, timeframe)
        /**
         * Ensure events exist for the company.
         * Triggers research if needed.
         */

        events = get_events_in_timeframe(company_id, timeframe)

        IF events.is_empty() THEN
            LOG_INFO("No events found, checking for in-progress research")

            // Check if research is already running
            IF is_research_in_progress(company_id) THEN
                // Wait for research to complete (with timeout)
                events = wait_for_research_completion(
                    company_id,
                    timeout_seconds=120,
                    poll_interval_seconds=5
                )
            ELSE
                // Trigger new research
                LOG_INFO("Triggering research for company " + company_id)
                research_result = research_service.research_company(
                    company_id,
                    days_back=90
                )
                events = research_result.events
            END IF

            IF events.is_empty() THEN
                RAISE InsufficientDataError(
                    "No events found after research. " +
                    "Company may not have recent news coverage."
                )
            END IF
        END IF

        RETURN events
    END FUNCTION


    FUNCTION resolve_event_urls(events)
        /**
         * Resolve redirect URLs in events.
         */

        // Collect URLs that need resolution
        urls_to_resolve = []
        url_to_events_map = new HashMap<string, list>()

        FOR EACH event IN events DO
            url = event.get("source_url")
            IF url AND needs_url_resolution(url) THEN
                urls_to_resolve.append(url)
                IF NOT url_to_events_map.contains(url) THEN
                    url_to_events_map[url] = []
                END IF
                url_to_events_map[url].append(event)
            END IF
        END FOR

        IF urls_to_resolve.is_empty() THEN
            LOG_INFO("No URLs need resolution")
            RETURN events
        END IF

        // Resolve URLs in batch
        LOG_INFO("Resolving " + urls_to_resolve.length + " URLs")
        url_mapping = url_resolver.resolve_urls_batch(
            urls_to_resolve,
            max_concurrency=10,
            timeout=15
        )

        // Update events with resolved URLs
        FOR EACH original_url, resolved_url IN url_mapping DO
            affected_events = url_to_events_map[original_url]
            FOR EACH event IN affected_events DO
                event["source_url"] = resolved_url
                event["original_url"] = original_url  // Keep original for reference
            END FOR
        END FOR

        RETURN events
    END FUNCTION


    FUNCTION wait_for_research_completion(company_id, timeout_seconds, poll_interval_seconds)
        /**
         * Wait for in-progress research to complete.
         */

        elapsed = 0

        WHILE elapsed < timeout_seconds DO
            IF NOT is_research_in_progress(company_id) THEN
                // Research completed, get events
                events = get_events_in_timeframe(company_id, timeframe)
                RETURN events
            END IF

            // Wait before next check
            sleep(poll_interval_seconds)
            elapsed += poll_interval_seconds
        END WHILE

        // Timeout
        RAISE TimeoutError("Research did not complete within " + timeout_seconds + "s")
    END FUNCTION

END CLASS


CLASS PipelineState
    /**
     * Tracks pipeline execution state for monitoring and recovery.
     */

    PRIVATE request: dict
    PRIVATE current_stage: string
    PRIVATE completed_stages: list<string>
    PRIVATE stage_timings: dict<string, float>
    PRIVATE stage_data: dict<string, any>
    PRIVATE errors: list<dict>
    PRIVATE started_at: timestamp
    PRIVATE completed_at: timestamp
    PRIVATE status: string  // "in_progress", "completed", "failed"


    CONSTRUCTOR(request)
        this.request = request
        this.current_stage = "initialized"
        this.completed_stages = []
        this.stage_timings = {}
        this.stage_data = {}
        this.errors = []
        this.started_at = current_timestamp()
        this.status = "in_progress"
    END CONSTRUCTOR


    METHOD transition_to(stage_name)
        LOG_INFO("Pipeline transition: " + this.current_stage + " -> " + stage_name)
        this.current_stage = stage_name
        this.stage_timings[stage_name] = current_timestamp()
    END METHOD


    METHOD mark_stage_complete(stage_name)
        this.completed_stages.append(stage_name)

        // Calculate duration
        IF this.stage_timings.contains(stage_name) THEN
            duration = current_timestamp() - this.stage_timings[stage_name]
            this.stage_timings[stage_name + "_duration"] = duration
            LOG_INFO("Stage '" + stage_name + "' completed in " + duration + "s")
        END IF
    END METHOD


    METHOD set_data(key, value)
        this.stage_data[key] = value
    END METHOD


    METHOD get_data(key)
        RETURN this.stage_data.get(key)
    END METHOD


    METHOD record_error(error_type, message, stage)
        this.errors.append({
            "type": error_type,
            "message": message,
            "stage": stage,
            "timestamp": current_timestamp()
        })
    END METHOD


    METHOD mark_complete(final_status)
        this.status = final_status
        this.completed_at = current_timestamp()
    END METHOD


    METHOD get_summary()
        total_duration = this.completed_at - this.started_at

        RETURN {
            "status": this.status,
            "current_stage": this.current_stage,
            "completed_stages": this.completed_stages,
            "total_duration_seconds": total_duration,
            "stage_timings": this.stage_timings,
            "errors": this.errors,
            "request": this.request
        }
    END METHOD
END CLASS
```

---

### 5.2 Error Recovery and Rollback

```pseudocode
FUNCTION handle_insufficient_data(error, pipeline_state, request)
    /**
     * Recovery strategy for insufficient data error.
     *
     * Recovery options:
     * 1. Expand timeframe
     * 2. Lower filtering threshold
     * 3. Trigger research with longer lookback
     */

    pipeline_state.record_error("InsufficientDataError", error.message, pipeline_state.current_stage)

    LOG_WARNING("Insufficient data, attempting recovery")

    // Recovery Strategy 1: Expand timeframe
    IF NOT request.get("recovery_attempted_timeframe_expansion") THEN
        LOG_INFO("Recovery attempt: Expanding timeframe")

        expanded_request = request.copy()
        expanded_request.timeframe.start_date =
            request.timeframe.start_date - timedelta(days=30)
        expanded_request.recovery_attempted_timeframe_expansion = TRUE

        // Retry with expanded timeframe
        RETURN orchestrate_report_generation(expanded_request)
    END IF

    // Recovery Strategy 2: Lower significance threshold
    IF NOT request.get("recovery_attempted_lower_threshold") THEN
        LOG_INFO("Recovery attempt: Lowering significance threshold")

        adjusted_request = request.copy()
        adjusted_request.options.min_significance_score =
            max(0, request.options.get("min_significance_score", 40) - 20)
        adjusted_request.recovery_attempted_lower_threshold = TRUE

        // Retry with lower threshold
        RETURN orchestrate_report_generation(adjusted_request)
    END IF

    // Recovery Strategy 3: Trigger deeper research
    IF NOT request.get("recovery_attempted_deep_research") THEN
        LOG_INFO("Recovery attempt: Triggering deep research")

        research_result = research_service.research_company(
            request.company_id,
            days_back=180  // Extended lookback
        )

        IF research_result.events_found > 0 THEN
            deep_request = request.copy()
            deep_request.recovery_attempted_deep_research = TRUE
            RETURN orchestrate_report_generation(deep_request)
        END IF
    END IF

    // All recovery attempts failed
    LOG_ERROR("All recovery attempts exhausted")
    pipeline_state.mark_complete("failed")

    RAISE InsufficientDataError(
        "Unable to generate report: No sufficient data available after recovery attempts. " +
        "The company may not have recent news coverage or events."
    )
END FUNCTION


FUNCTION handle_url_resolution_error(error, pipeline_state)
    /**
     * Recovery strategy for URL resolution failures.
     *
     * Strategy: Continue with unresolved URLs (degrade gracefully)
     */

    pipeline_state.record_error("URLResolutionError", error.message, "url_resolution")

    LOG_WARNING("URL resolution failed, continuing with unresolved URLs")

    // Get events without URL resolution
    events = pipeline_state.get_data("events")

    // Mark URLs that failed resolution
    FOR EACH event IN events DO
        IF event.source_url AND needs_url_resolution(event.source_url) THEN
            event.url_resolution_failed = TRUE
            event.url_resolution_error = error.message
        END IF
    END FOR

    pipeline_state.set_data("resolved_events", events)
    pipeline_state.mark_stage_complete("url_resolution_partial")

    // Continue pipeline with degraded data
    RETURN "continue"
END FUNCTION


FUNCTION handle_report_generation_error(error, pipeline_state)
    /**
     * Recovery strategy for report generation failures.
     *
     * Strategy: Retry with alternative model or template
     */

    pipeline_state.record_error("ReportGenerationError", error.message, "report_generation")

    LOG_ERROR("Report generation failed: " + error.message)

    // Check if we've already attempted recovery
    IF pipeline_state.get_data("report_generation_retry_attempted") THEN
        LOG_ERROR("Report generation retry already attempted, failing")
        pipeline_state.mark_complete("failed")
        RAISE error
    END IF

    // Attempt retry with fallback configuration
    LOG_INFO("Attempting report generation with fallback configuration")

    TRY
        events = pipeline_state.get_data("resolved_events")

        // Use simpler template or alternative model
        fallback_report = report_generator.generate_fallback(
            company_id=pipeline_state.request.company_id,
            events=events,
            use_simple_template=TRUE
        )

        pipeline_state.set_data("report", fallback_report)
        pipeline_state.set_data("report_generation_retry_attempted", TRUE)
        pipeline_state.set_data("report_generated_with_fallback", TRUE)

        LOG_INFO("Report generated successfully with fallback")
        RETURN "continue"

    CATCH Exception AS e
        LOG_ERROR("Fallback report generation also failed: " + e.message)
        pipeline_state.mark_complete("failed")
        RAISE ReportGenerationError(
            "Report generation failed with both primary and fallback methods: " + e.message
        )
    END TRY
END FUNCTION


FUNCTION rollback_pipeline(pipeline_state)
    /**
     * Rollback changes made during pipeline execution.
     */

    LOG_WARNING("Rolling back pipeline changes")

    // Determine which stages to rollback based on completed stages
    FOR EACH stage IN reverse(pipeline_state.completed_stages) DO
        SWITCH stage
            CASE "saving":
                // Remove saved report
                report = pipeline_state.get_data("processed_report")
                IF report AND report.get("_id") THEN
                    LOG_INFO("Deleting saved report: " + report._id)
                    delete_report(report._id)
                END IF

            CASE "url_resolution":
                // Clear URL resolution cache entries
                events = pipeline_state.get_data("events")
                clear_url_cache_for_events(events)

            CASE "data_collection":
                // If research was triggered, mark as failed
                research_run_id = pipeline_state.get_data("research_run_id")
                IF research_run_id THEN
                    mark_research_run_failed(research_run_id)
                END IF
        END SWITCH
    END FOR

    LOG_INFO("Rollback complete")
END FUNCTION
```

---

### 5.3 Progress Tracking and Notifications

```pseudocode
CLASS ProgressTracker
    /**
     * Tracks and broadcasts pipeline progress.
     */

    PRIVATE listeners: list<ProgressListener>
    PRIVATE current_progress: float
    PRIVATE total_steps: int
    PRIVATE completed_steps: int
    PRIVATE current_step: string


    CONSTRUCTOR(total_steps)
        this.listeners = []
        this.total_steps = total_steps
        this.completed_steps = 0
        this.current_progress = 0.0
        this.current_step = "Initializing"
    END CONSTRUCTOR


    METHOD register_listener(listener)
        this.listeners.append(listener)
    END METHOD


    METHOD update_step(step_name, step_number)
        this.current_step = step_name
        this.completed_steps = step_number
        this.current_progress = (step_number / this.total_steps) * 100

        // Notify all listeners
        notification = {
            "step": step_name,
            "step_number": step_number,
            "total_steps": this.total_steps,
            "progress_percentage": this.current_progress,
            "timestamp": current_timestamp()
        }

        FOR EACH listener IN this.listeners DO
            listener.on_progress(notification)
        END FOR
    END METHOD


    METHOD complete()
        this.current_progress = 100.0
        this.current_step = "Completed"

        notification = {
            "status": "completed",
            "progress_percentage": 100.0,
            "timestamp": current_timestamp()
        }

        FOR EACH listener IN this.listeners DO
            listener.on_complete(notification)
        END FOR
    END METHOD


    METHOD fail(error_message)
        notification = {
            "status": "failed",
            "error": error_message,
            "progress_percentage": this.current_progress,
            "failed_at_step": this.current_step,
            "timestamp": current_timestamp()
        }

        FOR EACH listener IN this.listeners DO
            listener.on_error(notification)
        END FOR
    END METHOD
END CLASS


INTERFACE ProgressListener
    /**
     * Interface for progress notification listeners.
     */

    METHOD on_progress(notification)
    METHOD on_complete(notification)
    METHOD on_error(notification)
END INTERFACE


CLASS WebSocketProgressListener IMPLEMENTS ProgressListener
    /**
     * Sends progress updates via WebSocket.
     */

    PRIVATE websocket_connection: WebSocket
    PRIVATE user_id: string

    CONSTRUCTOR(websocket_connection, user_id)
        this.websocket_connection = websocket_connection
        this.user_id = user_id
    END CONSTRUCTOR


    OVERRIDE METHOD on_progress(notification)
        message = {
            "type": "progress",
            "user_id": this.user_id,
            "data": notification
        }
        this.websocket_connection.send(json.stringify(message))
    END METHOD


    OVERRIDE METHOD on_complete(notification)
        message = {
            "type": "complete",
            "user_id": this.user_id,
            "data": notification
        }
        this.websocket_connection.send(json.stringify(message))
    END METHOD


    OVERRIDE METHOD on_error(notification)
        message = {
            "type": "error",
            "user_id": this.user_id,
            "data": notification
        }
        this.websocket_connection.send(json.stringify(message))
    END METHOD
END CLASS


CLASS LoggingProgressListener IMPLEMENTS ProgressListener
    /**
     * Logs progress updates.
     */

    PRIVATE logger: Logger

    CONSTRUCTOR(logger)
        this.logger = logger
    END CONSTRUCTOR


    OVERRIDE METHOD on_progress(notification)
        this.logger.info(
            "Progress: " + notification.step +
            " (" + notification.step_number + "/" + notification.total_steps + ") - " +
            notification.progress_percentage + "%"
        )
    END METHOD


    OVERRIDE METHOD on_complete(notification)
        this.logger.info("Pipeline completed successfully at " + notification.timestamp)
    END METHOD


    OVERRIDE METHOD on_error(notification)
        this.logger.error(
            "Pipeline failed at step '" + notification.failed_at_step + "': " +
            notification.error
        )
    END METHOD
END CLASS


// Usage in orchestrator
FUNCTION orchestrate_report_generation_with_progress(request, websocket=NULL)
    /**
     * Orchestrate with progress tracking.
     */

    // Initialize progress tracker
    total_steps = 7  // Number of pipeline stages
    progress_tracker = new ProgressTracker(total_steps)

    // Register listeners
    progress_tracker.register_listener(new LoggingProgressListener(logger))

    IF websocket IS NOT NULL THEN
        progress_tracker.register_listener(
            new WebSocketProgressListener(websocket, request.user_id)
        )
    END IF

    TRY
        // Stage 1: Validation
        progress_tracker.update_step("Validating request", 1)
        validate_request(request)

        // Stage 2: Cache check
        progress_tracker.update_step("Checking cache", 2)
        cached_report = cache.get(request.cache_key)
        IF cached_report THEN
            progress_tracker.complete()
            RETURN cached_report
        END IF

        // Stage 3: Data collection
        progress_tracker.update_step("Collecting data", 3)
        events = ensure_data_available(request.company_id, request.timeframe)

        // Stage 4: URL resolution
        progress_tracker.update_step("Resolving URLs", 4)
        resolved_events = resolve_event_urls(events)

        // Stage 5: Report generation
        progress_tracker.update_step("Generating report", 5)
        report = report_generator.generate(request.company_id, resolved_events)

        // Stage 6: Post-processing
        progress_tracker.update_step("Post-processing", 6)
        processed_report = post_process_report(report)

        // Stage 7: Saving
        progress_tracker.update_step("Saving report", 7)
        saved_report = save_report(processed_report)

        progress_tracker.complete()
        RETURN saved_report

    CATCH Exception AS e
        progress_tracker.fail(e.message)
        RAISE e
    END TRY
END FUNCTION
```

---

## Summary: Complexity Analysis

### Overall Complexity by Component

| Component | Time Complexity | Space Complexity | Notes |
|-----------|----------------|------------------|-------|
| **URL Resolution** | O(n) amortized | O(c) cache size | With caching and batch processing |
| **Link Rendering** | O(n) | O(n) | Where n = number of AST nodes |
| **Report Standardization** | O(n) | O(n) | Where n = number of events |
| **Global Metrics** | O(n*m) | O(n*m) | n=companies, m=events per company |
| **Orchestration** | O(n*m) | O(n) | Pipeline coordination overhead |

### Performance Optimization Opportunities

1. **Caching**: Reduce repeated URL resolution from O(n) to O(1) for cache hits
2. **Batch Processing**: Parallelize URL resolution to achieve ~10x speedup
3. **Lazy Evaluation**: Only resolve URLs when actually needed in reports
4. **Incremental Processing**: Cache intermediate pipeline results
5. **Database Indexing**: Optimize event queries with compound indexes

---

## End of Document

This pseudocode specification provides implementation-ready algorithms for all 5 improvement areas in GoldenEye v2, with detailed complexity analysis and performance considerations.
