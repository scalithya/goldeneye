# GoldenEye v2 Roadmap — Portfolio Intelligence Layer

## Vision
Build a reliable, near–real-time portfolio intelligence layer that surfaces material changes, triages risk/opportunity, and gives executives a defensible, evidence-linked view of company trajectories.

## Outcomes (What v2 Delivers)
- Near real-time alerts with severity and confidence
- Cohort health and momentum dashboards (company, sector, stage)
- Early-warning indicators (runway, churn risk, leadership changes)
- Evidence-linked narratives and auto-generated memos for IC prep
- Integration with existing tools (Slack, email, Sheets/Notion, CRM)

## New Capabilities
- Source expansion and data fusion
  - First-party: company sites, press/IR pages, blogs, hiring pages
  - Third-party: PR wires, gov procurement, regulatory filings, app stores
  - Social/Dev signals: LinkedIn leadership/hiring, GitHub activity, package registries
  - Structured: Crunchbase/PitchBook exports (if licensed), patents, grants
- Evidence graph and entity resolution
  - Stable entity IDs (company, people, product, investor)
  - Event de-duplication and cross-source corroboration
  - Relationship edges (partnerships, customer logos, co-sellers)
- Quality controls
  - Multi-source verification policy with confidence scoring
  - Hard filters to eliminate noise (SEO spam, duplicates, non-material updates)
  - Human-in-the-loop exception queue for ambiguous items
- Alerting and workflows
  - Slack/email alerts with severity thresholds and snooze/subscribe
  - Triage dashboard: assign, resolve, escalate, annotate
  - Weekly digest rollups by cohort/sector
- Reports and dashboards
  - Executive dashboard (top movers, capital formation, exits)
  - Company scorecards (momentum, market signal, proof points)
  - Sector heatmaps and trendlines (3/6/12 months)

## Architecture Upgrades
- Ingestion
  - Incremental crawlers with durable cursors and per-source schedules
  - Content normalization and canonical URL mapping
- Storage
  - Document store (news), event store (normalized events), evidence graph
  - Idempotent writes and lineage metadata per event
- Processing
  - Batch + streaming hybrid: daily batch, on-demand re-score
  - Deterministic scoring pipeline with versioned rubrics
- LLM layer
  - Research: `o3` (Responses API) with JSON Schema outputs
  - Scoring: `o3-mini` (Responses API) deterministic scoring
  - Reporting: default `gpt-4o`, configurable to `gpt-5` when available
  - Eval harness: golden datasets, regression checks, cost/latency KPIs

## Data Governance & Reliability
- Source whitelisting and provenance tracking (signed evidence)
- PII-safe handling and retention policies
- Observability: latency, error rates, cost per company, token budgets
- Backfills with audit trails and reproducible runs

## Integrations (Phaseable)
- Slack (alerts, interactive triage)
- Email digests (daily/weekly executive summary)
- Google Sheets/Notion export (ops-friendly views)
- CRM/portfolio systems (e.g., Affinity or internal) for investor workflows
- Optional: Snowflake export for analytics

## KPIs
- Detection lag (median time from publish → ingest)
- Precision at top-N alerts (human acceptance rate)
- Coverage by cohort and source (recall proxy)
- Cost per tracked company (monthly)
- Report generation time and usage

## Phased Plan
- Phase 1 (2–3 weeks)
  - Env-driven model config (done)
  - Quality gates, stricter de-duplication, secondary source corroboration
  - Slack/email alerts for high-severity events
- Phase 2 (3–5 weeks)
  - Evidence graph, entity resolution, relationship edges
  - Executive dashboard + weekly digests
  - GPT‑5 trial for report generation (where available)
- Phase 3 (ongoing)
  - Source expansion, eval harness, regression tests
  - CRM/portfolio integrations and Snowflake export

## Next Actions
- Stand up alerting MVP (Slack + weekly digest)
- Add entity resolution and basic evidence graph tables
- Enable GPT‑5 via `REPORT_RESPONSES_MODEL=gpt-5` if available
- Define golden datasets and acceptance thresholds for scoring changes
