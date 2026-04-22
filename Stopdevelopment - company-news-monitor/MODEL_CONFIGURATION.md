# Model Configuration Strategy

This document captures the **current** OpenAI model usage for the Company News Monitor after migrating to the Responses API for o3/o3-mini models.

## Current Implementation (October 2025 - Responses API Ready with Fallback)

| Pipeline Stage            | Primary API | Primary Model | Fallback API | Fallback Model | Source |
|--------------------------|-------------|---------------|--------------|----------------|--------|
| Research & Extraction    | `responses.create` | `o3` (high reasoning) | `chat.completions.create` | `gpt-4o` (temp: 0.2) | `2_research/update_company_news.py:960` |
| Event Scoring & Tagging  | `responses.create` | `o3-mini` (low reasoning) | `chat.completions.create` | `gpt-4o` (temp: 0.0) | `2_research/update_company_news.py:1100` |
| One-Pager Generation     | `chat.completions.create` | `gpt-4o` (temp: 0.3) | N/A | N/A | `2_research/update_company_news.py:1325` |
| Trajectory Report        | `chat.completions.create` | `gpt-4o` (temp: 0.3) | N/A | N/A | `2_research/update_company_news.py:1409` |

**Current Status (SDK v1.23.4):**
- ⚠️ **Responses API not available** in current SDK version - automatically using fallback
- ✅ **Version detection** - Code checks for `client.responses` attribute availability
- ✅ **Seamless fallback** - Falls back to gpt-4o with Chat Completions when Responses API unavailable
- ✅ **Future-ready** - Will automatically use o3/o3-mini when SDK is upgraded to v1.50.0+
- ✅ **Rate limiting** - Increased to 5s base delay, 15s extended breaks

### Issues Resolved in Migration

✅ **Rate limit spikes (HTTP 429)** – Increased `RATE_LIMIT_DELAY` from 3s to 5s and `EXTENDED_BREAK_DURATION` from 10s to 15s to stay under the 30k TPM ceiling.

✅ **JSON response enforcement (HTTP 400)** – Added explicit "Return your response as a valid JSON object" instructions to both `RESEARCHER_SYSTEM_PROMPT` and `ANALYZER_SYSTEM_PROMPT`.

✅ **Unsupported reasoning parameters** – Migrated research and scoring functions to use `client.responses.create` which properly supports the `reasoning={"effort": "high"|"low"}` parameter.

✅ **Temperature restrictions on o-series** – Responses API for o3/o3-mini models uses default temperature; removed temperature parameter from reasoning model calls.

✅ **Structured Outputs** – Now using `response_format={"type": "json_schema"}` with strict schemas for o3/o3-mini calls to ensure valid, type-safe responses.

## Implementation Details

### 1. Research & Event Extraction — ✅ IMPLEMENTED: `o3`

- **API Method:** `client.responses.create`
- **Reasoning Effort:** `"high"` for deep, multi-step reasoning
- **Max Output Tokens:** `8000` (sufficient for comprehensive event lists)
- **Response Format:** Structured JSON schema with strict validation
- **Rationale:** o3 offers deeper multi-step reasoning, better schema compliance, and improved factual grounding for multi-source research.
- **Location:** `update_company_news.py:960`

### 2. Event Scoring & Tagging — ✅ IMPLEMENTED: `o3-mini`

- **API Method:** `client.responses.create`
- **Reasoning Effort:** `"low"` for fast, deterministic scoring
- **Max Output Tokens:** `2000` (compact scoring outputs)
- **Response Format:** Structured JSON schema with required fields
- **Rationale:** Deterministic numeric reasoning with lower cost than full o3 while maintaining schema fidelity.
- **Location:** `update_company_news.py:1078`

### 3. Report Generation — ⏳ PENDING: `gpt-5`

- **API Method:** `client.chat.completions.create` (standard Chat Completions)
- **Current Model:** `gpt-4o` (fallback until gpt-5 is available)
- **Temperature:** `0.3` for balanced creativity in report writing
- **Rationale:** gpt-5 will balance speed and structured output quality for one-pager and trajectory reports.
- **Action Required:** Simple model swap from `gpt-4o` to `gpt-5` when available (no API migration needed).
- **Locations:** `update_company_news.py:1325`, `update_company_news.py:1409`

## Environment-Based Model Overrides

Models can now be configured via environment variables (see `.env.example`). Defaults are shown in parentheses.

- Research (Responses → Chat fallback)
  - `RESEARCH_RESPONSES_MODEL` (o3)
  - `RESEARCH_CHAT_MODEL` (gpt-4o)
- Scoring (Responses → Chat fallback)
  - `SCORING_RESPONSES_MODEL` (o3-mini)
  - `SCORING_CHAT_MODEL` (gpt-4o)
- One-Pager (Responses → Chat fallback)
  - `REPORT_RESPONSES_MODEL` (gpt-5)
  - `REPORT_CHAT_MODEL` (gpt-4o)
- Trajectory (Chat)
  - `TRAJECTORY_CHAT_MODEL` (gpt-4o)

To try GPT‑5 for report generation, set:

```
REPORT_RESPONSES_MODEL=gpt-5
```

If GPT‑5 is not available in your account or the SDK route isn’t supported, the code automatically falls back to the Chat Completions path (default `gpt-4o`).

## Web Search Configuration

Real URL discovery now uses the `services.web_search` integration (Tavily by default). Configure via environment variables:

- `WEB_SEARCH_PROVIDER` (`tavily` by default)
- `TAVILY_API_KEY` (required for Tavily access)
- `TAVILY_SEARCH_DEPTH` (optional, defaults to `advanced`)

If additional providers are added, set `WEB_SEARCH_PROVIDER` accordingly and supply the provider-specific keys.

## Migration Completed ✅

The following migration steps have been completed:

1. ✅ **Responses API Migration:** Research and scoring functions now use `client.responses.create` with proper o3/o3-mini support
2. ✅ **Prompt Updates:** Added explicit "Return your response as a valid JSON object" instructions to fix HTTP 400 errors
3. ✅ **Rate Limiting:** Increased `RATE_LIMIT_DELAY` to 5s and `EXTENDED_BREAK_DURATION` to 15s to prevent 429 errors
4. ✅ **Structured Outputs:** Implemented JSON Schema validation for type-safe responses
5. ✅ **Reasoning Effort:** Configured high effort for research, low effort for scoring

### Remaining Tasks:

⏳ **gpt-5 Migration:** When gpt-5 becomes available, update report generation functions (lines 1325, 1409) from `gpt-4o` to `gpt-5`
⏳ **Performance Testing:** Run full research cycle and compare accuracy/cost metrics against baseline
⏳ **Monitoring:** Track token usage, latency, and error rates post-migration

## Model Update History

| Date       | Change                                      | Reason |
|------------|---------------------------------------------|--------|
| 2025-10-10 | **Migrated to Responses API with o3/o3-mini** | Enable high-accuracy reasoning for research and deterministic scoring |
| 2025-10-10 | Added JSON instructions to system prompts | Fix HTTP 400 "messages must contain word 'json'" errors |
| 2025-10-10 | Increased rate limiting (5s delay, 15s breaks) | Prevent HTTP 429 rate limit errors at 30k TPM ceiling |
| 2025-10-10 | Implemented JSON Schema validation | Ensure type-safe, structured responses from reasoning models |
| 2025-10-10 | Configured reasoning effort (high/low) | Optimize performance vs. accuracy tradeoff per task |

## Quick Reference

**Current Production Setup:**
- **Research:** o3 via Responses API (high reasoning, 8k tokens)
- **Scoring:** o3-mini via Responses API (low reasoning, 2k tokens)
- **Reports:** gpt-4o via Chat Completions (temp 0.3) - will migrate to gpt-5
- **Rate Limiting:** 5s base delay, 15s extended breaks every 10 requests

**Key Improvements:**
- ✅ No more `reasoning` parameter errors - properly using Responses API
- ✅ No more temperature constraint issues - using model defaults for o3/o3-mini
- ✅ No more JSON enforcement errors - explicit instructions in prompts
- ✅ Reduced rate limit hits - increased delays for 30k TPM limit
