# Company News Monitor

This project uses the OpenAI Agents SDK to coordinate a set of agents that gather and analyze monthly company news. It stores data in a local MongoDB instance and exposes a CLI entry point for running the workflow.

## Project Structure

```
company-news-monitor/
├── 2_research/          # Research and data collection scripts
├── 3_reports/           # Report generation scripts
├── agents/              # AI agent implementations
├── database/            # Database schema and operations
├── scripts/             # Utility and maintenance scripts
├── tests/               # Test suite
├── seed_data/           # Seed data for initialization
├── reports/             # Generated reports output
├── server.py            # Flask API server
└── requirements.txt     # Python dependencies
```

## AI Model Configuration

The pipeline is designed to use specialized OpenAI models optimized for different tasks:
- **o3** (high reasoning) for research & event extraction - *with gpt-4o fallback*
- **o3-mini** (low reasoning) for deterministic event scoring - *with gpt-4o fallback*
- **gpt-4o** for report generation (will migrate to gpt-5 when available)

**Current Status:** The code includes automatic fallback to gpt-4o when the Responses API is not available in the current SDK version (1.23.4). Once the SDK is upgraded to v1.50.0+, the system will automatically use o3/o3-mini models.

For detailed information, see:
- [MODEL_CONFIGURATION.md](MODEL_CONFIGURATION.md) - Model strategy and configuration
- [MIGRATION_SUMMARY.md](MIGRATION_SUMMARY.md) - Responses API migration details and upgrade instructions
- [ROADMAP.md](ROADMAP.md) - Next-stage evolution (GoldenEye v2)

## Getting Started

1. Create and activate a Python 3.9+ virtual environment.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Copy `.env` and add your OpenAI credentials.
   - Or start from `.env.example` and set optional model overrides to try GPT‑5 for reporting.
4. Ensure MongoDB is running locally on `mongodb://localhost:27017`.

## Core Workflow

The system follows a simple 3-step workflow:

1. **Research** → Gather company news from the web using OpenAI
2. **Rank** → Calculate significance scores for all events
3. **Report** → Generate executive summaries from top events

### Quick Start Workflow

```bash
# 1. Research companies (incremental - only new events since last research)
python 2_research/update_company_news.py --all

# 2. Recalculate scores
python 2_research/calculate_scores.py --all

# 3. Generate report
python 3_reports/generate_onepager.py --days 90
```

### Testing

Run the end-to-end test to verify everything works:
```bash
python tests/test_end_to_end.py
```

## Available Commands

### Research & Data Collection

Update company news using Tavily-backed web search + OpenAI extraction:

```bash
# INITIAL SETUP: Research all companies from 2020 to present (full historical)
python 2_research/update_company_news.py --all --days 1825

# INCREMENTAL UPDATES: Research only new events since last research
python 2_research/update_company_news.py --all

# Research specific company
python 2_research/update_company_news.py --company "Cohere"
```

**How it works:**
- **Tavily search first:** Collects real, verifiable URLs (requires `TAVILY_API_KEY`)
- **First time (no previous research):** Searches from 2020 to present (5 years)
- **Subsequent runs:** Only searches from last research date (incremental)
- **Reports:** Always include ALL events in database (old + new)

See [RESEARCH_WORKFLOW.md](RESEARCH_WORKFLOW.md) for detailed documentation.

### Reports & Analysis

#### Generate Executive One-Pager
Generate a concise one-pager summarizing key events using AI analysis:
```bash
# Last 90 days
python 3_reports/generate_onepager.py --days 90

# Specific date range
python 3_reports/generate_onepager.py --start-date 2025-01-01 --end-date 2025-03-31

# Print to console
python 3_reports/generate_onepager.py --days 90 --print

# Save to specific file
python 3_reports/generate_onepager.py --days 90 --output reports/my_report.md
```

#### Generate Company Trajectory Analysis
Generate detailed company trajectory analysis with AI insights:
```bash
# Analyze a company (last 12 months)
python 3_reports/generate_trajectory.py --company "Cohere"

# Custom time period (18 months)
python 3_reports/generate_trajectory.py --company "Cohere" --months 18

# List all companies
python 3_reports/generate_trajectory.py --list

# Print to console
python 3_reports/generate_trajectory.py --company "Cohere" --print
```

#### Portfolio Analysis CLI
Interactive analysis and queries:
```bash
# View mid-market movers
python 3_reports/analyze_portfolio.py movers --timeframe 90 --min-momentum 70

# Analyze company trajectory
python 3_reports/analyze_portfolio.py trajectory --company "Cohere"

# Compare companies
python 3_reports/analyze_portfolio.py compare --companies "Cohere,OpenAI,Anthropic"

# Sector trends
python 3_reports/analyze_portfolio.py sector --industry "AI/ML" --months 6
```

## Utility Scripts

Utility scripts are located in `scripts/`:

- `scripts/check_article_content.py` - Verify article content in database
- `scripts/check_collections.py` - List all MongoDB collections
- `scripts/check_latest_research.py` - Check most recent research dates
- `scripts/check_onepager_data.py` - Validate one-pager data
- `scripts/cleanup_test_data.py` - Clean up test data from database
- `scripts/import_seed_data.py` - Import initial seed data
- `scripts/verify_all_full_content.py` - Verify all article content
- `scripts/verify_new_data.py` - Verify newly added data

Old/deprecated scripts are in `scripts/old/`.

## Tests

Test suite is provided under `tests/`:

- `tests/test_end_to_end.py` - Complete workflow test (recommended)
- `tests/test_database.py` - Database connection tests
- `tests/test_server.py` - Flask API server tests
- `tests/test_agents.py` - Agent system tests
- `tests/test_workflow.py` - Workflow tests

Run all tests:
```bash
python -m pytest tests/ -v
```
