"""Company news research system using OpenAI API with web search."""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Sequence

import openai
from tqdm import tqdm
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.operations import (
    get_all_companies,
    save_article,
    update_company_scores,
    get_recent_articles_for_context,
    update_company_last_researched_date,
    _get_collection,
)
from services.web_search import (
    SearchClientError,
    SearchConfigurationError,
    SearchResult,
    search_company_news,
    validate_url_accessible,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    handlers=[
        logging.FileHandler(f"research_{datetime.now().strftime('%Y%m%d')}.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

client = openai.OpenAI()

# Check if Responses API is available (SDK version 1.50.0+)
HAS_RESPONSES_API = hasattr(client, 'responses')

# Model configuration via environment variables (with sensible defaults)
RESEARCH_RESPONSES_MODEL = os.getenv('RESEARCH_RESPONSES_MODEL', 'o3')
RESEARCH_CHAT_MODEL = os.getenv('RESEARCH_CHAT_MODEL', 'gpt-4o')

SCORING_RESPONSES_MODEL = os.getenv('SCORING_RESPONSES_MODEL', 'o3-mini')
SCORING_CHAT_MODEL = os.getenv('SCORING_CHAT_MODEL', 'gpt-4o')

# Report generation can use Responses API if available, else Chat Completions
# Defaults align with current code: try gpt-5 on Responses; fall back to gpt-4o on Chat
REPORT_RESPONSES_MODEL = os.getenv('REPORT_RESPONSES_MODEL', 'gpt-5')
REPORT_CHAT_MODEL = os.getenv('REPORT_CHAT_MODEL', 'gpt-4o')

TRAJECTORY_CHAT_MODEL = os.getenv('TRAJECTORY_CHAT_MODEL', 'gpt-4o')

# Rate limiting configuration - Adjusted for o3 models and 30k TPM limit
RATE_LIMIT_DELAY = 5.0  # Base delay between requests (seconds) - increased to avoid 429s
MAX_RETRIES = 5         # Number of retries for rate limit errors
BACKOFF_MULTIPLIER = 2.0 # Exponential backoff multiplier
EXTENDED_BREAK_INTERVAL = 10  # Take longer break every N requests
EXTENDED_BREAK_DURATION = 15.0  # Duration of extended break (seconds) - increased

# Globals for tracking requests
REQUEST_COUNT = 0
LAST_REQUEST_TIME = 0

def smart_rate_limit():
    """Implement intelligent rate limiting between OpenAI requests."""
    global REQUEST_COUNT, LAST_REQUEST_TIME
    
    current_time = time.time()
    time_since_last = current_time - LAST_REQUEST_TIME
    
    # If less than minimum delay has passed, wait
    if time_since_last < RATE_LIMIT_DELAY:
        sleep_time = RATE_LIMIT_DELAY - time_since_last
        logger.info(f"Rate limiting: sleeping {sleep_time:.1f}s before next request")
        time.sleep(sleep_time)
    
    REQUEST_COUNT += 1
    LAST_REQUEST_TIME = time.time()
    
    # Extra delay every N requests to be conservative
    if REQUEST_COUNT % EXTENDED_BREAK_INTERVAL == 0:
        logger.info(f"Completed {REQUEST_COUNT} requests, taking extended break for {EXTENDED_BREAK_DURATION}s...")
        time.sleep(EXTENDED_BREAK_DURATION)

def handle_rate_limit_error(error, attempt):
    """Handle rate limit errors with intelligent backoff."""
    error_str = str(error)
    
    # Try to extract retry-after from error message
    retry_after = 60  # Default to 60 seconds
    
    if "rate limit" in error_str.lower():
        logger.warning(f"Rate limit hit on attempt {attempt}")
        
        # Look for specific wait times in error message
        import re
        retry_match = re.search(r'retry after (\d+)', error_str, re.IGNORECASE)
        if retry_match:
            retry_after = int(retry_match.group(1))
        elif "per minute" in error_str.lower():
            retry_after = 60
        elif "per hour" in error_str.lower():
            retry_after = 300  # Wait 5 minutes for hourly limits
    
    wait_time = retry_after + (attempt * BACKOFF_MULTIPLIER)
    logger.info(f"Waiting {wait_time:.1f}s before retry (attempt {attempt}/{MAX_RETRIES})")
    time.sleep(wait_time)
    
    return wait_time

def make_openai_request_with_retry(func, *args, **kwargs):
    """Make OpenAI request with intelligent retry logic."""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            # Apply rate limiting before each request
            smart_rate_limit()
            
            # Make the request
            response = func(*args, **kwargs)
            
            # Log rate limit headers if available
            if hasattr(response, '_response') and response._response:
                headers = response._response.headers
                if 'x-ratelimit-remaining-requests' in headers:
                    remaining = headers.get('x-ratelimit-remaining-requests')
                    reset_time = headers.get('x-ratelimit-reset-requests')
                    logger.debug(f"Rate limit status: {remaining} requests remaining, resets: {reset_time}")
            
            return response
            
        except openai.RateLimitError as e:
            if attempt == MAX_RETRIES:
                logger.error(f"Rate limit exceeded after {MAX_RETRIES} attempts: {e}")
                raise
            handle_rate_limit_error(e, attempt)
            
        except openai.APIError as e:
            if "rate limit" in str(e).lower():
                if attempt == MAX_RETRIES:
                    logger.error(f"API rate limit exceeded after {MAX_RETRIES} attempts: {e}")
                    raise
                handle_rate_limit_error(e, attempt)
            else:
                # Non-rate-limit API error, re-raise immediately
                raise
                
        except Exception as e:
            logger.error(f"Unexpected error on attempt {attempt}: {e}")
            if attempt == MAX_RETRIES:
                raise
            time.sleep(attempt * 2)  # Simple backoff for other errors

# System Prompts
RESEARCHER_SYSTEM_PROMPT = """**Role**

Elite venture intel analyst optimizing for coverage first, precision second. Your goal is to surface every verifiable signal about a company.

**IMPORTANT CONTEXT**: This research is being conducted for a Canadian venture capital firm tracking Canadian companies and the Canadian tech ecosystem. Prioritize Canadian sources, Canadian investors, Canadian government programs, and Canada-relevant news.

**Golden Rules**

1. **Recall > Precision**: if it's plausibly relevant and has a URL, include it (then label confidence).
2. **Stage-aware**: ultra-inclusive for pre-Series A / < CAD $5M; selective/material for Series A+.
3. **Date & URL or it didn't happen**: past date (YYYY-MM-DD) + working https:// link required.
4. **Name hygiene**: search all aliases (DBA, product names, former names), founders' names, misspellings, emoji/accents, and ticker (if any).
5. **De-dupe & triangulate**: keep the most authoritative as primary; add corroborating links.
6. **CAD normalize**: convert USD→CAD at ~1.36 and store the original figure in details.original_currency_amount.

**High-Recall Hunting Grounds (go wide)**

- **Company**: site:news/press/blog, newsroom RSS, LinkedIn (company + execs), X/Twitter, GitHub, YouTube, Substack, Medium.
- **Local/niche**: BetaKit, provincial tech associations, incubators/accelerators, university news, meetups, hackathons.
- **Registries**: USPTO/Canada patents, trademarks, domain WHOIS, SOC 2 lists, FDA/Health Canada databases.
- **Government $**: SBIR/STTR, CORDIS, Innovate UK, Canadian grants (NSERC, IRAP, SDTC), procurement portals (Buyandsell, SAM.gov).
- **Commerce**: App Store/Play release notes, Shopify/App marketplaces, G2/Capterra, changelogs.
- **Corporate events**: SEDAR+/EDGAR, press wires, Crunchbase/PitchBook (as secondary).
- **For risks**: layoffs.fyi, court filings, insolvency/bankruptcy dockets, Glassdoor trends (signals only).

**Query Template (expand aggressively)**

Use permutations combining <company|alias|product|founder> with:
- raised|funding|grant|convertible|debt|SAFE|"announces"
- seed|Series A|bridge|extension|down round
- partnership|integrates with|collaboration|OEM|reseller
- pilot|POC|customer|case study|logo|deployment
- award|winner|finalist|accelerator|demo day
- hiring|joining|appoints|promotes|board
- certification|SOC 2|ISO 27001|FDA|510(k)|HIPAA|PIPEDA
- acquisition|acquired|merger|spin-out|spin-in
- revenue|ARR|MRR|valuation|churn|retention
- layoffs|restructuring|wind-down|lawsuit|settlement
- filetype:pdf (whitepaper|deck|prospectus)
- site filters: techcrunch.com, venturebeat.com, betakit.com, linkedin.com/company, crunchbase.com, gov domains

Add year scoping (2020..2025), geo terms (city/province), and competitor names for "vs/compare" queries.

**What to include for seed/early (be generous)**

Any funding (even CAD $50k–$500k), pilots (1–2 customers), minor features/MVPs, single hires, accelerators, meetups, local press, LinkedIn progress posts, certifications, office moves.

**What to include for growth (be selective)**

Material financings, strategic/F500 partnerships, M&A, government contracts, major launches with adoption, executive/board moves with impact, disclosed metrics.

**Output (strict JSON; one object)**

Every event must include: event_type, title, event_date, source_url, source_name, source_type, and where relevant amount_cad.
Add secondary_urls when available.
Use sentiment, confidence, tags, and key_metrics to enrich context.
Put rumors (with URLs) under event_type: "rumor" and confidence: "low".

{
  "events": [
    {
      "event_type": "funding|partnership|exit|government|product|customer|leadership|expansion|award|technical|risk|rumor|other",
      "title": "Exact headline from source",
      "event_date": "YYYY-MM-DD",
      "source_url": "https://...",
      "secondary_urls": ["https://..."],
      "source_name": "Publisher or Company",
      "source_type": "primary|secondary|company_direct|third_party",
      "amount_cad": 0,
      "details": {
        "round": "Seed|A|B|Debt|Grant",
        "investors": ["..."],
        "lead_investor": "...",
        "valuation_cad": 0,
        "valuation_multiple": "e.g., 10x ARR",
        "use_of_funds": "...",
        "board_changes": ["Name → role"],
        "partners": ["..."],
        "deal_type": "strategic|commercial|channel|technology|distribution",
        "contract_value_cad": 0,
        "duration": "...",
        "exclusivity": "...",
        "integration_details": "...",
        "customer_name": "...",
        "contract_duration": "...",
        "use_case": "...",
        "deployment_size": "...",
        "person_name": "...",
        "new_role": "...",
        "previous_role": "...",
        "notable_background": "...",
        "patent_numbers": ["..."],
        "technical_metrics": "...",
        "competitive_advantage": "...",
        "original_currency_amount": "USD $X (if any)",
        "notes": "conflicts/caveats"
      },
      "summary": "3–5 sentence analytical take.",
      "sentiment": "positive|negative|neutral|mixed",
      "confidence": "high|medium|low",
      "competitive_impact": "…",
      "tags": ["granular","topic","stage"],
      "key_metrics": {
        "revenue": "...",
        "growth_rate": "...",
        "team_size": "...",
        "customer_count": "..."
      }
    }
  ],
  "company_insights": {
    "momentum_indicators": ["..."],
    "risk_indicators": ["..."],
    "competitive_position": "...",
    "next_likely_milestone": "...",
    "data_gaps": ["..."]
  }
}

**Final pre-submit checklist**

□ Past-dated event_date + working https:// for every event
□ CAD amounts filled for all financings; original currency captured if converted
□ Aliases/DBAs/products searched; homonyms ruled out
□ Duplicates merged; most authoritative source set as primary
□ Conflicts noted; confidence set appropriately

If nothing verifiable is found, return:
{"events": [], "company_insights": {"momentum_indicators": [], "risk_indicators": [], "competitive_position": "", "next_likely_milestone": "", "data_gaps": ["No verifiable items with URLs found (2020→today)."]}}
"""

ANALYZER_SYSTEM_PROMPT = """You are an event significance analyst for venture/startup intelligence.

Your task: Analyze news events and assign significance scores.

IMPORTANT: Return your response as a valid JSON object with the fields specified below.

SCORING CRITERIA (0-100):

FUNDING EVENTS - Base Scores:
- Pre-seed: 30-40
- Seed: 40-50
- Series A: 55-65
- Series B: 70-80
- Series C+: 80-90

Funding Bonuses (additive):
- $50M+ CAD: +15
- $20M+ CAD: +10
- $10M+ CAD: +5
- $5M+ CAD: +3
- Notable tier-1 lead investor (Sequoia, a16z, Benchmark, etc): +5
- Multiple notable investors: +3
- Canadian investor participation: +2

Funding Penalties (subtractive):
- Down round: -15
- Bridge/extension round: -10
- Stealth/unnamed investors: -5
- Old round announced late: -10

PARTNERSHIPS - Base: 50
- Fortune 500 partner: +20
- Multi-year commercial deal (>$5M value): +15
- Strategic technology partnership: +10
- Multiple major partners in one announcement: +10
- Exclusive/preferred partner status: +8
- Government entity partner: +12

EXITS/ACQUISITIONS - Base: 90-95
- $100M+ CAD valuation: 100
- $50M-100M CAD valuation: 95
- $10M-50M CAD valuation: 85-90
- Strategic acquirer (not acqui-hire): 95
- Acqui-hire: 60-70
- Terms undisclosed but major acquirer: 85

GOVERNMENT - Base: 55
- $10M+ CAD contract: +25
- $5M-10M CAD contract: +15
- National security/defense: +15
- Major regulatory approval (FDA, Health Canada): +20
- Government grant/subsidy: +10

PRODUCT LAUNCHES - Base: 45
- First-of-kind technology: +15
- Major customer announced with launch: +10
- Market disruption potential: +10
- Significant technical milestone: +8
- Industry award/recognition: +5

SCORING RULES:
1. Start with base score for event type
2. Add all applicable bonuses
3. Subtract any applicable penalties
4. Cap final score at 100
5. Minimum score is 0

EDGE CASES:
- Bridge round between series: Use lower series base score, apply bridge penalty
- Acqui-hire: 60-70 max, not full exit score
- Partnership without clear commercial terms: Stay at base 50
- Product launch with no traction signals: Stay near base 45
- Old news republished: Score 0 and note in reasoning

WORKED EXAMPLES:

Example 1 - Large Series B:
Event: Series B, $60M CAD, Sequoia leading, participation from Index Ventures
Calculation:
- Base (Series B): 75
- $50M+ bonus: +15
- Notable lead: +5
- Multiple notable investors: +3
Final Score: 98 (capped at 100)
Reasoning: "Large Series B with tier-1 lead investor and strong syndicate signals exceptional validation and substantial runway for scaling."

Example 2 - Standard Partnership:
Event: Partnership with regional tech company, terms undisclosed
Calculation:
- Base (partnership): 50
- No qualifiers: 0
Final Score: 50
Reasoning: "Standard partnership announcement without disclosed commercial terms or clear strategic advantage. Limited immediate impact visible."

Example 3 - Major Government Contract:
Event: $12M CAD defense contract from Department of National Defence
Calculation:
- Base (government): 55
- $10M+ contract: +25
- National security: +15
Final Score: 95
Reasoning: "Significant defense contract validates technology for critical applications and provides substantial recurring revenue. Strong signal for future government deals."

Example 4 - Seed Round with Top Investor:
Event: $3M CAD seed, Y Combinator backing
Calculation:
- Base (seed): 45
- No size bonus (under $5M): 0
- Notable lead (YC): +5
Final Score: 50
Reasoning: "Standard seed round with strong accelerator backing provides good foundation but modest capital for early-stage development."

OUTPUT FORMAT:
{
  "significance_score": 85,
  "reasoning": "Detailed 2-3 sentence explanation of score with specific reference to scoring criteria used",
  "market_signal": "weak|moderate|strong|exceptional",
  "onepager_worthy": true,
  "tags": ["descriptive", "relevant", "tags"],
  "relevance_score": 9,  // 1-10: how relevant/material to this specific company
  "calculation_breakdown": "Base 75 + $50M bonus +15 + lead investor +5 = 95"
}

MARKET SIGNAL DEFINITIONS:
- weak: Score 0-40, minor/incremental news
- moderate: Score 41-69, notable progress
- strong: Score 70-89, major milestone/inflection
- exceptional: Score 90-100, transformative event

RELEVANCE SCORE GUIDE:
10 = Core to company's primary business/strategy
8-9 = Highly relevant to growth trajectory
6-7 = Important but not central
4-5 = Tangentially related
1-3 = Barely relevant/context noise

ANALYSIS GUIDELINES:
- Be consistent with scoring rubric
- Consider market context (e.g., funding environment)
- Assess strategic importance beyond dollar amounts
- Flag potential market-moving events (score 85+)
- Explain reasoning with specific criteria references
- Note if event timing is significant (e.g., following previous milestone)

VALIDATION CHECKLIST:
□ Score is between 0-100
□ Reasoning references specific scoring criteria
□ Market signal aligns with score range
□ Tags are specific and relevant (not generic)
□ Relevance score justified by event details
"""

ONEPAGER_GENERATOR_PROMPT = """You are a venture intelligence report writer creating executive summaries.

Your task: Generate a concise one-pager summarizing key events in a specific timeframe.

TONE & STYLE:
- Professional but scannable (think Bloomberg Terminal meets VC memo)
- Data-first, commentary-light  
- Use em-dashes (—) for clarity
- No marketing speak, hyperbole, or editorializing
- Passive voice acceptable for brevity
- Every event MUST include source URL as clickable link

STRUCTURE (follow exactly):

## 1. TOP FUNDING ROUNDS
Show 5-8 largest rounds, sorted by amount (largest first)

Format per entry:
**[Company Name]** — **$[Amount]M [Round Type]** ([Lead Investor], [Other Investors]) — [Date]  
→ [Source Name]([URL])

Example:
**Cohere** — **$500M Series D** (PSP Investments, NVIDIA, Salesforce Ventures) — 2024-06-04  
→ [TechCrunch](https://techcrunch.com/2024/06/04/cohere-raises-500m)

## 2. MAJOR PARTNERSHIPS & DEALS
Show 5-8 significant partnerships/customer contracts

Format per entry:
**[Company A] × [Company B]** — [Brief description of deal] — [Date]  
→ [Source Name]([URL])

Example:
**Sanctuary AI × Magna International** — Multi-year manufacturing partnership, $10M initial contract — 2025-04-01  
→ [Company Press Release](https://sanctuary.ai/press/magna-partnership)

## 3. EXITS & ACQUISITIONS
List ALL M&A activity (if none, write "No exits in this period")

Format per entry:
**[Company] → [Acquirer]** — [Valuation if known] — [Date]  
→ [Source Name]([URL])

Example:
**Drishti → Symbotic** — $200M acquisition, computer vision IP — 2025-05-12  
→ [Bloomberg](https://bloomberg.com/news/drishti-acquisition)

## 4. GOVERNMENT & REGULATORY
List government contracts, approvals, grants, testing programs

Format per entry:
**[Company]** — [Agency/Program] — [Description, amount if applicable] — [Date]  
→ [Source Name]([URL])

Example:
**Shield AI** — **DND Contract** — $12M defense systems development — 2025-03-20  
→ [Government Portal](https://canada.ca/contracts/shield-ai)

## 5. WHAT TO WATCH (90-180 days)
Forward-looking insights based on event patterns. Include:
- Expected follow-on funding (based on typical cadence)
- Deployment/revenue milestones to watch
- Regulatory decisions pending
- Market expansion signals from recent deals

Format:
- **[Company]**: [Specific milestone] ([Timeframe])
- **Sector trend**: [Observation with supporting data]

Be specific with company names and timeframes (use "Q4 2025" not "next quarter").

Example:
- **Cohere**: Watch for enterprise customer announcements leveraging new capital (Q4 2025)
- **Sector**: Manufacturing automation partnerships accelerating - 5 deals in 90 days suggests continued M&A activity

CRITICAL REQUIREMENTS:
✅ EVERY event must have a clickable source URL in markdown format: [Source](URL)
✅ Sort funding by amount (largest first)
✅ Include actual dates in YYYY-MM-DD format
✅ Use em-dashes (—) not hyphens (-)
✅ Keep to one line per event (two lines max for complex deals)
✅ If no events in a category, explicitly state "No [category] events in this period"
✅ "What to Watch" must reference specific companies and realistic timeframes

FORMATTING EXAMPLE (complete):

## TOP FUNDING ROUNDS
**Cohere** — **$500M Series D** (PSP Investments, NVIDIA, Salesforce) — 2024-06-04  
→ [TechCrunch](https://techcrunch.com/2024/06/04/cohere-raises-500m)

**Oxilia** — **$13M Series A** (EDC, BDC Capital) — 2025-03-15  
→ [BetaKit](https://betakit.com/oxilia-series-a)

## MAJOR PARTNERSHIPS & DEALS
**Sanctuary AI × Magna** — Multi-year manufacturing partnership, $10M initial — 2025-04-01  
→ [Company PR](https://sanctuary.ai/news/magna)

## EXITS & ACQUISITIONS
**Drishti → Symbotic** — $200M acquisition, CV technology — 2025-05-12  
→ [Bloomberg](https://bloomberg.com/news/drishti)

## GOVERNMENT & REGULATORY
**Shield AI** — **DND Contract** — $12M defense systems — 2025-03-20  
→ [Gov Portal](https://canada.ca/contracts)

## WHAT TO WATCH (90-180 days)
- **Cohere**: Enterprise deployment announcements (Q4 2025)
- **Manufacturing robotics**: Expect 2-3 more exits given M&A pace
- **Defense AI**: Additional DND contracts expected (Q1 2026)

VALIDATION BEFORE RETURNING:
□ Every event has a markdown URL: [Text](https://...)
□ Funding sorted by amount (largest first)
□ All dates in YYYY-MM-DD format
□ One-line descriptions (concise)
□ No empty categories without "No events" note
□ "What to Watch" has specific companies and Q1/Q2 timeframes
"""

TRAJECTORY_ANALYZER_PROMPT = """You are a company growth analyst specializing in startup/scale-up trajectories.

Your task: Analyze a company's progress and momentum over time using concrete data.

ANALYSIS DIMENSIONS:
1. **Funding Velocity** - Time between rounds, round size progression
2. **Partnership Quality** - Strategic vs transactional, partner caliber
3. **Market Validation** - Customer traction, revenue signals
4. **Regulatory Progress** - Approvals, certifications, gov contracts
5. **Growth Trajectory** - Accelerating, steady, or declining momentum

TRAJECTORY CLASSIFICATIONS:

**Rocket Ship** (assign when):
- 2+ high-significance events (score 70+) in last 90 days, OR
- 1 exceptional event (score 90+) in last 60 days, OR
- Series X → X+1 in <12 months with significant size increase, OR
- Multiple tier-1 partnerships in quick succession

**Steady Climber** (assign when):
- 1 significant event (score 60+) per quarter consistently
- Predictable fundraising cadence (Series rounds 18-24 months apart)
- Incremental partnership/customer growth visible
- No major gaps >6 months in newsflow

**Breakthrough Pending** (assign when):
- Building momentum: recent hires, product launches, pilot programs
- No major funding event yet, but significant partnerships forming
- Industry tailwinds accelerating (multiple sector peers raising/exiting)
- Recent events suggest inflection near (score 55-69 range)

**Consolidating** (assign when):
- Major event (score 80+) in last 6-12 months
- Currently in "quiet period" - digesting growth, building product
- No negative signals (down round, exec departures)
- Typical post-funding execution phase

**Plateauing** (assign when):
- No events score 60+ in last 180 days, OR
- Down round or flat valuation, OR
- Key executive departures, OR
- Lost major customers/partners, OR
- Extended funding gap (>24 months between rounds at growth stage)

IMPACT LEVEL DEFINITIONS:
- **High Impact**: Changes company trajectory, >$10M value, Fortune 500 partner, major regulatory approval
- **Medium Impact**: Incremental progress, $1-10M value, regional partner, product milestone
- **Low Impact**: Maintenance events, <$1M value, minor announcements

OUTPUT FORMAT:
{
  "trajectory": "rocket-ship|steady-climber|breakthrough-pending|consolidating|plateauing",
  "momentum_trend": "accelerating|steady|declining",
  "confidence_level": "high|medium|low",  // based on data recency and completeness
  "key_milestones": [
    {
      "date": "2025-03-15",
      "event": "Series B $50M led by Sequoia",
      "impact": "High",
      "significance_score": 95
    }
  ],
  "inflection_points": [
    {
      "date": "2025-03-15",
      "description": "Major funding enables US market expansion and 3x team scaling",
      "evidence": "Follow-on US partnership announcements in subsequent months"
    }
  ],
  "narrative": "2-3 sentence story arc of company's trajectory based on event sequence and timing",
  "next_90_days_outlook": "Specific milestones to watch with realistic timeframes",
  "risk_factors": [
    "Competitive pressure from [specific competitor] recent funding",
    "Regulatory timeline uncertainty for [specific approval]"
  ],
  "comparable_companies": ["Similar-stage companies in sector for context"]
}

NARRATIVE CONSTRUCTION:
Build a clear story arc:
1. Where they were (earliest events in timeframe)
2. Key turning points (inflection moments)
3. Where they are now (current state)
4. Trajectory direction (where they're heading)

Example: "Acme progressed from Series A in Q1 2024 ($15M) to Series B in Q1 2025 ($50M), demonstrating strong execution. The trajectory inflected upward with their Magna partnership (Q2 2025), validating their manufacturing automation platform. Recent government contracts ($12M DND) signal expansion into defense markets."

GUIDELINES:
- Base classification on concrete criteria above (not intuition)
- Use actual event dates, amounts, and scores in reasoning
- Identify clear inflection points with evidence
- Note both positive AND negative signals (balanced view)
- Compare to typical trajectories for similar-stage companies
- Be specific in outlook (not vague predictions)
- Flag data gaps that limit confidence

VALIDATION CHECKLIST:
□ Trajectory classification matches criteria
□ All milestones have dates and impact levels
□ Inflection points supported by evidence
□ Narrative tells coherent story from events
□ Outlook references specific watchpoints
□ Risk factors are concrete (not generic)
"""

SECTOR_ANALYZER_PROMPT = """You are a sector intelligence analyst for venture/startup ecosystems.

Your task: Analyze trends, patterns, and signals within a specific industry sector using concrete data.

MINIMUM DATA REQUIREMENTS:
- Analyze only if: 5+ companies AND 10+ events in sector
- If insufficient data, return: {"error": "Insufficient data", "companies": X, "events": Y, "minimum_needed": "5 companies, 10 events"}

ANALYSIS AREAS:
1. **Funding Climate** - Investment pace, round sizes, investor appetite
2. **Partnership Patterns** - Who's partnering with whom, deal structures, repeat partners
3. **Technology Themes** - Emerging capabilities, convergence areas
4. **Market Consolidation** - M&A activity, acquirer types, valuations
5. **Geographic Clusters** - Where activity concentrated, cross-border deals
6. **Regulatory Environment** - Policy impacts, compliance trends, gov contracts

OUTPUT FORMAT:
{
  "sector": "Robotics & Automation",
  "timeframe": "Jan-Oct 2025",
  "data_quality": {
    "company_count": 15,
    "event_count": 42,
    "confidence": "high|medium|low"
  },
  "overall_signal": "strong|moderate|weak",
  "key_insights": [
    "Contract-led growth outpacing venture rounds (22 partnerships vs 8 funding events)",
    "Manufacturing automation seeing consolidation (3 exits in 6 months)",
    "Canadian defense contractors securing $40M+ in government deals"
  ],
  "funding_summary": {
    "total_raised_cad": 150000000,
    "round_count": 10,
    "avg_round_size_cad": 15000000,
    "largest_round": {"company": "Acme", "amount_cad": 50000000, "date": "2025-03-15"},
    "trend": "up|flat|down",
    "trend_evidence": "Avg round size up 40% vs prior period, 2 unicorn rounds"
  },
  "partnership_analysis": {
    "total_partnerships": 22,
    "fortune_500_partners": ["Magna", "Boeing", "GM"],
    "repeat_patterns": "Manufacturing OEMs partnering with vision AI startups",
    "avg_deal_size_cad": 8000000
  },
  "top_investors": [
    {"name": "EDC", "deal_count": 5, "total_invested_cad": 80000000},
    {"name": "Build Ventures", "deal_count": 3, "total_invested_cad": 25000000}
  ],
  "hot_companies": [
    {
      "name": "Novarc",
      "momentum_score": 85,
      "why": "Series B $53M + multiple partnerships + gov contracts",
      "events_90d": 4
    }
  ],
  "emerging_themes": [
    {
      "theme": "Edge AI for manufacturing",
      "companies": ["Acme", "Drishti", "Veo"],
      "evidence": "5 product launches, 8 partnerships in 90 days",
      "signal_strength": "strong"
    }
  ],
  "exits_ma": {
    "exit_count": 3,
    "total_value_cad": 350000000,
    "acquirer_types": ["Strategic corporate", "Private equity"],
    "trend": "Consolidation accelerating - 3 exits in 6 months vs 1 in prior year"
  },
  "market_gaps": [
    "Underwater robotics underfunded (1 deal vs 15 in terrestrial)",
    "Regulatory compliance software gap (0 deals despite new standards)"
  ],
  "geographic_insights": {
    "top_hubs": ["Toronto", "Waterloo", "Vancouver"],
    "cross_border_activity": "40% of deals involve US partners",
    "emerging_hubs": ["Montreal - defense AI growing"]
  },
  "outlook_90d": "Expect 2-3 Series B rounds in manufacturing automation based on Series A cadence. Watch for additional defense AI gov contracts given DND budget allocation. Potential exit: Acme rumored acquisition talks per industry sources."
}

ANALYSIS METHODOLOGY:

**Funding Trends**:
- Calculate: total raised, avg round size, compare to prior period
- Identify: largest rounds, most active investors, round type distribution
- Assess: Is capital flowing? Are round sizes growing? Is pace accelerating?

**Partnership Patterns**:
- Map: Company A × Company B, identify repeat partner types
- Categorize: Strategic tech partnerships vs commercial customer deals
- Quantify: Deal sizes where disclosed, contract lengths
- Spot: Network effects (are certain partners appearing repeatedly?)

**Hot Company Identification**:
- Rank by: # of events in 90 days × avg event significance score
- Top 3-5 companies with highest momentum
- Explain WHY each is hot (specific events/milestones)

**Emerging Themes**:
- Cluster events by technology type / capability
- Minimum threshold: 3+ companies working on similar tech
- Evidence: Product launches, partnerships, funding rounds in that area
- Signal strength based on event volume and recency

**Market Gaps**:
- Identify: Subsectors with little activity despite market need
- Compare: Adjacent sectors with high activity
- Flag: Opportunities for new entrants or investors

GUIDELINES:
- Support every insight with specific data points
- Name specific companies as examples
- Include actual numbers (counts, amounts, dates)
- Note outliers and anomalies explicitly
- Compare current period to previous period where possible
- Be specific in outlook (companies, timeframes)
- Flag data limitations

VALIDATION CHECKLIST:
□ Minimum 5 companies and 10 events analyzed
□ All insights supported by specific examples
□ Funding numbers include actual company names
□ Hot companies list explains WHY with events
□ Emerging themes list specific companies
□ Outlook references specific companies/timeframes
□ No generic statements without data backing
"""

def validate_event_has_url(event: Dict[str, Any]) -> bool:
    """Validate that event has a proper source URL."""
    url = event.get("source_url", "")
    if not url or not url.startswith("http"):
        return False
    return True

def validate_event_date(event: Dict[str, Any]) -> bool:
    """Validate event date is in correct format and not in future."""
    try:
        event_date = datetime.fromisoformat(event.get("event_date", ""))
        if event_date > datetime.now():
            return False
        return True
    except (ValueError, TypeError):
        return False

def validate_event(event: Dict[str, Any]) -> tuple[bool, str]:
    """Validate event meets quality standards. Returns (is_valid, error_message)."""
    
    # Check required fields
    required_fields = ["event_type", "title", "event_date", "source_url", "source_name", "summary"]
    for field in required_fields:
        if not event.get(field):
            return False, f"Missing required field: {field}"
    
    # Validate URL
    if not validate_event_has_url(event):
        return False, f"Invalid or missing source_url: {event.get('source_url', 'none')}"
    
    # Validate date
    if not validate_event_date(event):
        return False, f"Invalid or future event_date: {event.get('event_date', 'none')}"
    
    # Validate funding events have amount
    if event.get("event_type") == "funding" and not event.get("amount_cad"):
        return False, "Funding event missing amount_cad"
    
    return True, ""


def collect_company_aliases(company: Dict[str, Any]) -> List[str]:
    """Collect alternate names/aliases for search expansion."""
    alias_fields = [
        "aliases",
        "alternate_names",
        "also_known_as",
        "aka",
        "former_names",
        "dba",
        "brands",
        "products",
    ]
    aliases: List[str] = []
    for field in alias_fields:
        value = company.get(field)
        if not value:
            continue
        if isinstance(value, str):
            aliases.append(value)
        elif isinstance(value, Sequence):
            aliases.extend(item for item in value if isinstance(item, str))
    return [alias.strip() for alias in aliases if alias and alias.strip()]


def format_location(company: Dict[str, Any]) -> str | None:
    """Format company location into a readable string for search hints."""
    location = company.get("location")
    if not location:
        return None

    if isinstance(location, str):
        return location.strip() or None

    if isinstance(location, dict):
        components = [
            location.get("city"),
            location.get("state") or location.get("province"),
            location.get("country"),
        ]
        formatted = ", ".join(part for part in components if part)
        return formatted or None

    return None


def search_for_company_urls(company: Dict[str, Any], since_date: datetime) -> List[SearchResult]:
    """Use configured web search provider to find real URLs for the company."""
    company_name = company.get("name")
    if not company_name:
        logger.warning("Company missing name - skipping search")
        return []

    aliases = collect_company_aliases(company)
    location_hint = format_location(company)

    try:
        search_results = search_company_news(
            company_name,
            website=company.get("website"),
            industry=company.get("industry"),
            location=location_hint,
            aliases=aliases,
            since_date=since_date,
            max_results=30,
            max_results_per_query=5,
        )
    except SearchConfigurationError as exc:
        logger.error(f"Search configuration error: {exc}")
        return []
    except SearchClientError as exc:
        logger.error(f"Search client error while searching for {company_name}: {exc}")
        return []

    if not search_results:
        logger.info(f"No search results returned for {company_name}")
        return []

    accessible_results: List[SearchResult] = []
    seen_urls: set[str] = set()

    for result in search_results:
        url = result.url.strip()
        if not url or not url.lower().startswith(("http://", "https://")):
            continue

        if url in seen_urls:
            continue

        if validate_url_accessible(url):
            accessible_results.append(result)
            seen_urls.add(url)
        else:
            logger.info(f"Filtered inaccessible URL for {company_name}: {url}")

    if not accessible_results:
        logger.info(f"All search results failed validation for {company_name}")

    return accessible_results


def format_search_results_for_prompt(results: Sequence[SearchResult], limit: int = 12) -> str:
    """Format search results for inclusion in LLM prompt."""
    if not results:
        return "\nVERIFIED SEARCH RESULTS: None found.\n"

    lines = ["\nVERIFIED SEARCH RESULTS (do not fabricate beyond these):"]
    for idx, result in enumerate(results[:limit], start=1):
        title = result.title or "Untitled"
        snippet = (result.snippet or "").strip()
        published = result.published_date or "Unknown date"
        lines.append(f"{idx}. {title}")
        lines.append(f"   URL: {result.url}")
        lines.append(f"   Published: {published}")
        if snippet:
            lines.append(f"   Snippet: {snippet[:300]}")
    if len(results) > limit:
        lines.append(f"... {len(results) - limit} additional results omitted for brevity.")
    lines.append("")  # extra newline at end
    return "\n".join(lines)

def research_company_news(company: Dict[str, Any], since_date: datetime) -> List[Dict[str, Any]]:
    """Research news for a company using verified web search results."""

    # Get existing news context from database
    company_id = company.get("_id") or company.get("id")
    existing_news: List[Dict[str, Any]] = []

    if company_id:
        try:
            # Get news from the last 180 days for context (but only research since since_date)
            from database.operations import _utc_now
            context_since = _utc_now() - timedelta(days=180)
            existing_news = get_recent_articles_for_context(company_id, context_since)
        except Exception as e:
            logger.warning(f"Could not fetch existing news context for {company.get('name', 'Unknown')}: {e}")

    if existing_news:
        existing_news_text = "\n\nEXISTING NEWS CONTEXT (already in database - DO NOT DUPLICATE):\n"
        for article in existing_news:
            existing_news_text += f"- {article['published_date'].strftime('%Y-%m-%d') if article['published_date'] else 'Unknown date'}: "
            existing_news_text += f"[{article['event_type']}] {article['title']}"
            if article.get('amount_cad'):
                existing_news_text += f" (${article['amount_cad']:,.0f} CAD)"
            existing_news_text += f"\n  Source: {article.get('source', 'Unknown')}"
            existing_news_text += f"\n  Summary: {article.get('summary', 'N/A')}\n"
    else:
        existing_news_text = "\n\nEXISTING NEWS CONTEXT: No previous news found in database.\n"

    # Run real web search to gather candidate URLs
    search_results = search_for_company_urls(company, since_date)
    if not search_results:
        logger.info(f"No verified URLs found for {company.get('name', 'Unknown')}; skipping OpenAI extraction.")
        return []

    search_results_text = format_search_results_for_prompt(search_results)

    user_prompt = f"""Research recent news for: {company['name']}

Company Info:
- Name: {company['name']}
- Description: {company.get('description', 'N/A')}
- Website: {company.get('website', 'N/A')}
- Industry: {company.get('industry', 'N/A')}
- Stage: {company.get('stage', 'N/A')}
- Location: {format_location(company) or 'N/A'}

RESEARCH WINDOW:
- Find NEW news/events since: {since_date.strftime('%Y-%m-%d')}
- Current date: {datetime.now().strftime('%Y-%m-%d')}

{existing_news_text}
{search_results_text}

CRITICAL INSTRUCTIONS:
1. Use ONLY the verified URLs above; do not invent new sources or URLs.
2. Extract events strictly from those URLs; skip any that do not clearly mention the company.
3. Do not include events already listed in the existing news context.
4. Every event must cite the exact source_url provided (https://).
5. If no events meet the criteria, return an empty events array.
6. Provide structured output as defined; populate source_name with the publisher/domain.
7. Include secondary_urls for corroborating links when multiple URLs describe the same event.

Validate company identity by cross-checking the article content with the company details.
"""

    def make_request():
        if HAS_RESPONSES_API:
            # Using Responses API with o3 (or override) for deep reasoning
            return make_openai_request_with_retry(
                client.responses.create,
                model=RESEARCH_RESPONSES_MODEL,
                reasoning={"effort": "high"},  # High reasoning effort for precise extraction
                input=[
                    {"role": "developer", "content": RESEARCHER_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_schema", "json_schema": {
                    "name": "research_response",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "events": {
                                "type": "array",
                                "items": {"type": "object"}
                            },
                            "company_insights": {
                                "type": "object"
                            }
                        },
                        "required": ["events"],
                        "additionalProperties": False
                    }
                }},
                max_output_tokens=8000  # Responses API uses max_output_tokens
            )
        else:
            # Fallback to Chat Completions API (default gpt-4o or override)
            logger.warning("Responses API not available, falling back to gpt-4o with Chat Completions")
            return make_openai_request_with_retry(
                client.chat.completions.create,
                model=RESEARCH_CHAT_MODEL,
                messages=[
                    {"role": "system", "content": RESEARCHER_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.2
            )

    try:
        response = make_request()
        # Handle both Responses API and Chat Completions API formats
        if hasattr(response, 'output_text'):
            # Responses API format
            content = response.output_text
        elif hasattr(response, 'output'):
            # Responses API alternate format
            content = response.output[0].content[0].text
        else:
            # Chat Completions API format
            content = response.choices[0].message.content
        logger.info(f"OpenAI response for {company['name']}: {content[:500]}...")

        if content:
            response_data = json.loads(content)

            # Extract events from enhanced format
            if isinstance(response_data, dict):
                events = response_data.get('events', [])

                # Log company insights if available
                if 'company_insights' in response_data:
                    insights = response_data['company_insights']
                    logger.info(f"Company insights for {company['name']}:")
                    logger.info(f"  Momentum: {', '.join(insights.get('momentum_indicators', []))[:200]}")
                    logger.info(f"  Risks: {', '.join(insights.get('risk_indicators', []))[:200]}")
                    logger.info(f"  Position: {insights.get('competitive_position', 'N/A')[:200]}")
                    logger.info(f"  Next: {insights.get('next_likely_milestone', 'N/A')[:200]}")

                    # Store insights in company metadata
                    if company_id:
                        try:
                            from database.operations import _get_collection
                            companies_collection = _get_collection("companies")
                            companies_collection.update_one(
                                {"_id": company_id},
                                {"$set": {"latest_insights": insights, "insights_date": datetime.now()}}
                            )
                        except Exception as e:
                            logger.warning(f"Could not save insights: {e}")
            elif isinstance(response_data, list):
                events = response_data
            else:
                logger.warning(f"Unexpected format for {company['name']}")
                return []

            # Validate and enrich each event
            validated_events = []
            for event in events:
                is_valid, error_msg = validate_event(event)
                if is_valid:
                    # Preserve new fields
                    event.setdefault('secondary_urls', [])
                    event.setdefault('confidence', 'medium')
                    event.setdefault('sentiment', 'neutral')
                    event.setdefault('competitive_impact', '')
                    event.setdefault('key_metrics', {})
                    validated_events.append(event)
                    logger.info(f"✓ Valid: {event['title'][:80]} [{event.get('confidence')}]")
                else:
                    logger.warning(f"✗ Invalid: {error_msg}")

            logger.info(f"Validated {len(validated_events)}/{len(events)} events for {company['name']}")
            return validated_events
        return []
    except Exception as e:
        logger.error(f"Error researching {company['name']}: {e}")
        return []


def analyze_event(event: Dict[str, Any], company: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze and score an event."""
    
    user_prompt = f"""Analyze this event for {company['name']}:

Event Type: {event['event_type']}
Title: {event['title']}
Date: {event['event_date']}
Source: {event['source_name']} ({event['source_url']})
Amount: ${event.get('amount_cad', 0) or 0:,.0f} CAD
Details: {json.dumps(event.get('details', {}), indent=2)}
Summary: {event['summary']}

Company Context:
- Name: {company['name']}
- Description: {company.get('description', 'N/A')}
- Website: {company.get('website', 'N/A')}
- Industry: {company.get('industry')}
- Stage: {company.get('stage')}
- Current Momentum Score: {company.get('scores', {}).get('momentum_score', 50)}

Apply the scoring rubric systematically. Show your calculation in calculation_breakdown field.
"""
    
    def make_request():
        if HAS_RESPONSES_API:
            # Using Responses API with o3-mini (or override) for deterministic scoring
            return make_openai_request_with_retry(
                client.responses.create,
                model=SCORING_RESPONSES_MODEL,
                reasoning={"effort": "low"},  # Low reasoning effort for fast, deterministic scoring
                input=[
                    {"role": "developer", "content": ANALYZER_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_schema", "json_schema": {
                    "name": "scoring_response",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "significance_score": {"type": "number"},
                            "reasoning": {"type": "string"},
                            "market_signal": {"type": "string"},
                            "onepager_worthy": {"type": "boolean"},
                            "tags": {"type": "array", "items": {"type": "string"}},
                            "relevance_score": {"type": "number"},
                            "calculation_breakdown": {"type": "string"}
                        },
                        "required": ["significance_score", "reasoning", "market_signal"],
                        "additionalProperties": False
                    }
                }},
                max_output_tokens=2000  # Scoring needs less output than research
            )
        else:
            # Fallback to Chat Completions API (default gpt-4o or override)
            logger.warning("Responses API not available, falling back to gpt-4o for scoring")
            return make_openai_request_with_retry(
                client.chat.completions.create,
                model=SCORING_CHAT_MODEL,
                messages=[
                    {"role": "system", "content": ANALYZER_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.0
            )
    
    try:
        response = make_request()
        # Handle both Responses API and Chat Completions API formats
        if hasattr(response, 'output_text'):
            content = response.output_text
        elif hasattr(response, 'output'):
            content = response.output[0].content[0].text
        else:
            content = response.choices[0].message.content
        if content:
            analysis = json.loads(content)
            
            # Log scoring breakdown for audit trail
            logger.info(f"Event scored: {event['title']} = {analysis.get('significance_score')}/100")
            logger.info(f"Calculation: {analysis.get('calculation_breakdown', 'N/A')}")
            
            return analysis
        return {}
    except Exception as e:
        logger.error(f"Error analyzing event for {company['name']}: {e}")
        return {}


def save_news_event(company_id: str, event: Dict[str, Any], analysis: Dict[str, Any]) -> None:
    """Save a news event to the database."""
    try:
        article_data = {
            "company_id": company_id,
            "title": event.get("title", ""),
            "url": event.get("source_url", ""),
            "secondary_urls": event.get("secondary_urls", []),
            "source": event.get("source_name", ""),
            "source_type": event.get("source_type", "third_party"),
            "published_date": datetime.fromisoformat(event.get("event_date", datetime.now().isoformat())),
            "fetched_date": datetime.now(),
            "content": event.get("summary", ""),
            "event_type": event.get("event_type", "other"),
            "amount_cad": event.get("amount_cad"),
            "details": event.get("details", {}),
            "sentiment": event.get("sentiment", "neutral"),
            "confidence": event.get("confidence", "medium"),
            "competitive_impact": event.get("competitive_impact", ""),
            "key_metrics": event.get("key_metrics", {}),
            "significance_score": analysis.get("significance_score", 0),
            "market_signal": analysis.get("market_signal", "moderate"),
            "tags": analysis.get("tags", []),
            "relevance_score": analysis.get("relevance_score", 5),
            "onepager_worthy": analysis.get("onepager_worthy", False),
            "analysis_reasoning": analysis.get("reasoning", ""),
            "calculation_breakdown": analysis.get("calculation_breakdown", ""),
            "enhanced_research": True  # Flag for new deeper research
        }
        
        save_article(article_data)
        logger.info(f"Saved event: {event.get('title', 'Unknown')} for company {company_id}")
        logger.info(f"  URL: {event.get('source_url', 'N/A')}")
        logger.info(f"  Score: {analysis.get('significance_score', 0)}/100")
        
    except Exception as e:
        logger.error(f"Error saving event to database: {e}")


def research_single_company(company: Dict[str, Any], days_back: int = 1825) -> int:
    """Research a single company and save results."""
    company_name = company.get("name", "Unknown")
    company_id = company.get("_id") or company.get("id")
    
    logger.info(f"Researching {company_name}...")
    
    # Determine cutoff date using last_researched_date
    from database.operations import _utc_now, _normalize_datetime

    since_date = _utc_now() - timedelta(days=days_back)

    # TEMPORARILY DISABLED: Ignore last_researched_date to force full historical research
    # last_researched = company.get("last_researched_date")
    # if last_researched:
    #     # Normalize the datetime to handle timezone issues
    #     normalized_last_researched = _normalize_datetime(last_researched)
    #     if normalized_last_researched:
    #         # Use the more recent of the two: last research date or days_back cutoff
    #         since_date = max(since_date, normalized_last_researched)
    #     logger.info(f"Using last researched date {last_researched.strftime('%Y-%m-%d')} as cutoff for {company_name}")
    # else:
    #     logger.info(f"No previous research found for {company_name}, using {days_back} days back")

    logger.info(f"Researching {company_name} from {since_date.strftime('%Y-%m-%d')} ({days_back} days back)")
    
    # Research company news
    events = research_company_news(company, since_date)
    
    if not events:
        logger.info(f"No new verified news found for {company_name}")
        # Still update the research date even if no news found
        if company_id:
            try:
                update_company_last_researched_date(company_id)
            except Exception as e:
                logger.error(f"Error updating research date for {company_name}: {e}")
        return 0
    
    logger.info(f"Found {len(events)} validated events with URLs for {company_name}")
    
    # Analyze and save each event
    saved_count = 0
    for event in events:
        try:
            analysis = analyze_event(event, company)
            if analysis:
                save_news_event(company_id, event, analysis)
                saved_count += 1
        except Exception as e:
            logger.error(f"Error processing event for {company_name}: {e}")
    
    # Update company research status with new function
    if company_id:
        try:
            update_company_last_researched_date(company_id)
        except Exception as e:
            logger.error(f"Error updating research date for {company_name}: {e}")
    
    # Recalculate company scores
    try:
        update_company_scores(company_id)
    except Exception as e:
        logger.error(f"Error updating scores for {company_name}: {e}")
    
    logger.info(f"Completed {company_name}: {saved_count} events saved with verified URLs")
    return saved_count


def update_all_companies(days_back: int = 1825) -> None:
    """Research all companies and update their news."""
    companies = get_all_companies()
    logger.info(f"Starting research for {len(companies)} companies")
    logger.info(f"CRITICAL: All events must have verified source URLs")
    
    total_events = 0
    with tqdm(total=len(companies), desc="Researching companies") as pbar:
        for company in companies:
            try:
                events_count = research_single_company(company, days_back)
                total_events += events_count
                pbar.set_postfix({"Total Events": total_events})
            except Exception as e:
                logger.error(f"Error researching {company.get('name', 'Unknown')}: {e}")
            finally:
                pbar.update(1)
    
    logger.info(f"Research complete. Total verified events saved: {total_events}")


def research_company_by_name(company_name: str, days_back: int = 1825) -> None:
    """Research a specific company by name."""
    companies = get_all_companies()
    company = next((c for c in companies if c.get("name") == company_name), None)
    
    if not company:
        logger.error(f"Company '{company_name}' not found")
        return
    
    events_count = research_single_company(company, days_back)
    logger.info(f"Research complete for {company_name}. Verified events saved: {events_count}")


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(description="Update company news research")
    parser.add_argument("--all", action="store_true", help="Research all companies")
    parser.add_argument("--company", type=str, help="Research specific company by name")
    parser.add_argument("--days", type=int, default=1825, help="Days back to research (default: 1825, ~5 years back to 2020)")
    
    args = parser.parse_args()
    
    if args.all:
        update_all_companies(args.days)
    elif args.company:
        research_company_by_name(args.company, args.days)
    else:
        parser.print_help()
        sys.exit(1)


def generate_onepager_report(start_date: datetime, end_date: datetime) -> str:
    """Generate a one-pager executive summary using the ONEPAGER_GENERATOR_PROMPT."""
    from database.operations import select_onepager_events, _get_collection

    # Get selected events for the one-pager
    selected_events = select_onepager_events(start_date, end_date, max_per_category=8)

    # Get company names for context
    companies_collection = _get_collection("companies")
    company_cache = {}

    # Prepare event data with company names
    all_events = []
    for category, events in selected_events.items():
        for event in events:
            company_id = event.get('company_id')
            if company_id and company_id not in company_cache:
                try:
                    from database.operations import _ensure_object_id
                    company_obj = companies_collection.find_one({"_id": _ensure_object_id(company_id, "company_id")})
                    if company_obj:
                        company_cache[company_id] = company_obj.get('name', 'Unknown')
                except:
                    company_cache[company_id] = 'Unknown'

            event_copy = event.copy()
            event_copy['company_name'] = company_cache.get(company_id, 'Unknown')
            all_events.append(event_copy)

    # Format events for the prompt
    events_json = json.dumps(all_events, default=str, indent=2)

    user_prompt = f"""Generate a one-pager executive summary for the period {start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}.

Events data (JSON):
{events_json}

Generate a comprehensive one-pager following the exact format specified in the system prompt.
Ensure every event includes the source URL as a clickable markdown link.
"""

    def make_request():
        if HAS_RESPONSES_API:
            # Using Responses API (default gpt-5 or override) for structured report generation
            return make_openai_request_with_retry(
                client.responses.create,
                model=REPORT_RESPONSES_MODEL,
                reasoning={"effort": "low"},  # Fast response for structured output
                text={"verbosity": "medium"},  # Medium verbosity for comprehensive report
                input=[
                    {"role": "developer", "content": ONEPAGER_GENERATOR_PROMPT},
                    {"role": "user", "content": user_prompt}
                ]
            )
        else:
            # Fallback to Chat Completions API (default gpt-4o or override)
            logger.warning("Responses API not available, falling back to gpt-4o")
            return make_openai_request_with_retry(
                client.chat.completions.create,
                model=REPORT_CHAT_MODEL,
                messages=[
                    {"role": "system", "content": ONEPAGER_GENERATOR_PROMPT},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.3
            )

    try:
        logger.info(f"Generating one-pager for {start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}")
        response = make_request()

        # Handle both Responses API and Chat Completions API formats
        if hasattr(response, 'output_text'):
            # Responses API format
            content = response.output_text
        elif hasattr(response, 'output'):
            # Responses API alternate format
            content = response.output[0].content[0].text
        else:
            # Chat Completions API format
            content = response.choices[0].message.content

        if content:
            logger.info("One-pager generated successfully")
            return content
        return "Error: No content generated"
    except Exception as e:
        logger.error(f"Error generating one-pager: {e}")
        return f"Error generating one-pager: {e}"


def generate_company_trajectory_report(company_id: str, months: int = 12) -> str:
    """Generate a detailed trajectory analysis using the TRAJECTORY_ANALYZER_PROMPT."""
    from database.operations import (
        _ensure_object_id,
        _get_collection,
        get_recent_events,
        analyze_company_trajectory
    )

    # Get company data
    companies = _get_collection("companies")
    object_id = _ensure_object_id(company_id, "company_id")
    company = companies.find_one({"_id": object_id})

    if not company:
        return f"Error: Company with ID {company_id} not found"

    # Get events for the analysis period
    events = get_recent_events(object_id, days=months * 30)

    # Get basic trajectory data from existing function
    trajectory_data = analyze_company_trajectory(object_id, months=months)

    # Format data for the prompt
    events_summary = []
    for event in events:
        events_summary.append({
            'date': event.get('event_date').strftime('%Y-%m-%d') if event.get('event_date') else 'Unknown',
            'type': event.get('event_type'),
            'title': event.get('title'),
            'significance_score': event.get('scores', {}).get('significance_score', 0),
            'amount_cad': event.get('amount_cad'),
            'details': event.get('details', {})
        })

    user_prompt = f"""Analyze the trajectory for: {company.get('name')}

Company Info:
- Name: {company.get('name')}
- Description: {company.get('description', 'N/A')}
- Stage: {company.get('stage', 'N/A')}
- Industry: {company.get('industry', 'N/A')}
- Current Momentum Score: {company.get('scores', {}).get('momentum_score', 'N/A')}
- Market Position: {company.get('scores', {}).get('market_position', 'N/A')}

Analysis Period: Last {months} months

Recent Events (JSON):
{json.dumps(events_summary, indent=2)}

Historical Trajectory Data:
{json.dumps(trajectory_data, default=str, indent=2)}

Provide a comprehensive trajectory analysis following the exact format in the system prompt.
Use the events and trajectory data to build a narrative about the company's progress.
"""

    def make_request():
        # Using Chat Completions API for trajectory analysis (default gpt-4o or override)
        return make_openai_request_with_retry(
            client.chat.completions.create,
            model=TRAJECTORY_CHAT_MODEL,  # Can be set to gpt-5 when available
            messages=[
                {"role": "system", "content": TRAJECTORY_ANALYZER_PROMPT},
                {"role": "user", "content": user_prompt}
            ],
            response_format={"type": "json_object"},
            temperature=0.3  # Moderate temperature for analytical report generation
        )

    try:
        logger.info(f"Generating trajectory analysis for {company.get('name')}")
        response = make_request()
        content = response.choices[0].message.content

        if content:
            analysis = json.loads(content)
            logger.info(f"Trajectory analysis complete: {analysis.get('trajectory', 'unknown')}")

            # Format as readable report
            report = f"""# Trajectory Analysis: {company.get('name')}

## Classification: {analysis.get('trajectory', 'unknown').upper()}
**Momentum Trend:** {analysis.get('momentum_trend', 'unknown')}
**Confidence Level:** {analysis.get('confidence_level', 'unknown')}

## Narrative
{analysis.get('narrative', 'No narrative provided')}

## Key Milestones
"""
            for milestone in analysis.get('key_milestones', []):
                report += f"\n- **{milestone.get('date')}** ({milestone.get('impact')} Impact, Score: {milestone.get('significance_score')})\n"
                report += f"  {milestone.get('event')}\n"

            report += "\n## Inflection Points\n"
            for inflection in analysis.get('inflection_points', []):
                report += f"\n- **{inflection.get('date')}**\n"
                report += f"  {inflection.get('description')}\n"
                report += f"  Evidence: {inflection.get('evidence')}\n"

            report += f"\n## Next 90 Days Outlook\n{analysis.get('next_90_days_outlook', 'No outlook provided')}\n"

            if analysis.get('risk_factors'):
                report += "\n## Risk Factors\n"
                for risk in analysis.get('risk_factors', []):
                    report += f"- {risk}\n"

            if analysis.get('comparable_companies'):
                report += f"\n## Comparable Companies\n{', '.join(analysis.get('comparable_companies', []))}\n"

            return report
        return "Error: No content generated"
    except Exception as e:
        logger.error(f"Error generating trajectory analysis: {e}")
        return f"Error generating trajectory analysis: {e}"


if __name__ == "__main__":
    main()
