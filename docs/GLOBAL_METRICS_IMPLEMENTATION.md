# Global Metrics Dashboard Implementation Guide

## Overview

This document describes the complete implementation of the Global Metrics Dashboard for GoldenEye v2, providing portfolio-wide analytics and visualization capabilities.

**Implementation Date:** 2025-10-23
**Status:** Complete
**Priority:** P2 (Medium)

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Backend Implementation](#backend-implementation)
3. [Frontend Implementation](#frontend-implementation)
4. [Database Schema](#database-schema)
5. [API Endpoints](#api-endpoints)
6. [Installation & Setup](#installation--setup)
7. [Testing](#testing)
8. [Deployment](#deployment)
9. [Monitoring & Maintenance](#monitoring--maintenance)

---

## Architecture Overview

### System Components

```
┌─────────────────────────────────────────────────────────────┐
│                    Frontend (React + TypeScript)            │
│  ┌─────────────────────────────────────────────────────┐   │
│  │  GlobalMetricsDashboard.tsx                         │   │
│  │  - Overview Cards                                    │   │
│  │  - Time-series Charts (Recharts)                    │   │
│  │  - Event Distribution Pie Charts                    │   │
│  │  - Top Companies Table                              │   │
│  │  - Export to CSV                                    │   │
│  └─────────────────────────────────────────────────────┘   │
│                          ↓                                  │
│  ┌─────────────────────────────────────────────────────┐   │
│  │  metricsApi.ts                                      │   │
│  │  - API Client Service                               │   │
│  └─────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
                            ↓ HTTP/REST
┌─────────────────────────────────────────────────────────────┐
│                    Backend (FastAPI + Python)               │
│  ┌─────────────────────────────────────────────────────┐   │
│  │  routes/metrics.py                                  │   │
│  │  - GET /api/metrics/overview                        │   │
│  │  - GET /api/metrics/portfolio                       │   │
│  │  - GET /api/metrics/trends                          │   │
│  │  - GET /api/metrics/export/csv                      │   │
│  └─────────────────────────────────────────────────────┘   │
│                          ↓                                  │
│  ┌─────────────────────────────────────────────────────┐   │
│  │  services/metrics_service.py                        │   │
│  │  - MetricsService                                   │   │
│  │    - calculate_portfolio_metrics()                  │   │
│  │    - calculate_company_metrics()                    │   │
│  │    - get_time_series()                              │   │
│  │    - get_trending_companies()                       │   │
│  └─────────────────────────────────────────────────────┘   │
│                          ↓                                  │
│  ┌─────────────────────────────────────────────────────┐   │
│  │  jobs/metrics_calculator.py                         │   │
│  │  - Daily metrics pre-computation                    │   │
│  │  - Hourly refresh job                               │   │
│  │  - Batch company metrics                            │   │
│  └─────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                    MongoDB Collections                      │
│  - ecosystem_metrics (snapshot cache)                       │
│  - portfolio_metrics (portfolio-wide stats)                 │
│  - company_metrics (per-company stats)                      │
│  - events (source data)                                     │
│  - companies (source data)                                  │
└─────────────────────────────────────────────────────────────┘
```

### Key Design Decisions

1. **Caching Strategy**: Pre-compute metrics daily and store in MongoDB for fast dashboard loads
2. **Real-time Calculations**: For non-cached timeframes, calculate on-demand
3. **Progressive Enhancement**: Dashboard works with minimal data, scales to 1000+ companies
4. **Modular Architecture**: Metrics calculation separate from presentation

---

## Backend Implementation

### 1. Database Models (`app/models/metrics.py`)

**Created Models:**

- `CompanyMetrics`: Individual company metrics snapshot
- `PortfolioMetrics`: Portfolio-wide aggregations
- `MetricTrend`: Time-series trend data
- `EcosystemSnapshot`: Complete ecosystem overview
- `TimeSeriesMetrics`: Chart-ready time-series data
- `DashboardOverview`: Complete dashboard data structure

**Key Fields:**

```python
class PortfolioMetrics(BaseModel):
    total_companies: int
    active_companies: int
    total_events: int
    events_by_type: Dict[str, int]
    events_by_significance: Dict[str, int]
    funding_events_total: int
    total_funding_amount_cad: float
    mom_growth_pct: float  # Month-over-month
    yoy_growth_pct: float  # Year-over-year
    top_companies_by_activity: List[Dict]
    sector_momentum: Dict[str, float]
```

### 2. Metrics Service (`app/services/metrics_service.py`)

**Core Methods:**

```python
class MetricsService:
    # Primary calculation methods
    async def calculate_portfolio_metrics(timeframe, industry, sub_industries)
    async def calculate_company_metrics(company_id, timeframe)
    async def calculate_ecosystem_snapshot(timeframe)

    # Trend analysis
    async def get_trending_companies(period, limit)
    async def get_metric_trends(metric_name, period, entity_type, entity_id)
    async def get_time_series(period, granularity)

    # Dashboard data
    async def get_dashboard_overview(timeframe)
```

**Calculation Logic:**

- **Momentum Score**: Weighted by recency (recent events weighted higher)
- **Event Velocity**: Events per week normalized to timeframe
- **Trending Score**: Combination of recency (40%), volume (30%), significance (30%)
- **Growth Calculations**: Compare to previous period (MoM) and same period last year (YoY)

### 3. API Routes (`app/routes/metrics.py`)

**Endpoints:**

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/metrics/overview` | Complete dashboard overview |
| GET | `/api/metrics/portfolio` | Portfolio-wide metrics |
| GET | `/api/metrics/companies/{id}` | Company-specific metrics |
| GET | `/api/metrics/trends` | Time-series data for charts |
| GET | `/api/metrics/trends/{metric_name}` | Specific metric trend |
| GET | `/api/metrics/companies/trending` | Trending companies list |
| GET | `/api/metrics/export/csv` | Export metrics to CSV |
| POST | `/api/metrics/recalculate` | Trigger manual recalculation |
| GET | `/api/metrics/health` | Service health check |

**Query Parameters:**

- `timeframe`: `7d`, `30d`, `90d`, `1y` (default: `30d`)
- `granularity`: `daily`, `weekly`, `monthly` (for time-series)
- `industry`: Filter by industry
- `sub_industries`: Filter by sub-industries (multiple)
- `period`: Time period for trends
- `limit`: Maximum results (for top companies)

### 4. Background Jobs (`app/jobs/metrics_calculator.py`)

**Jobs:**

1. **Daily Calculation** (`run_daily_calculation`)
   - Pre-computes metrics for all timeframes (7d, 30d, 90d, 1y)
   - Stores in `ecosystem_metrics` collection
   - Runs at midnight via cron

2. **Hourly Refresh** (`run_hourly_refresh`)
   - Updates only 30d timeframe (most commonly used)
   - Lightweight, fast execution
   - Runs every hour

3. **Batch Company Metrics** (`calculate_company_metrics_batch`)
   - Calculates per-company metrics in parallel
   - Used for company-specific dashboards

4. **Cleanup** (`cleanup_old_metrics`)
   - Removes metrics older than 90 days
   - Prevents database bloat

**Scheduling:**

```python
# Add to scheduler_service.py or use cron
from app.jobs.metrics_calculator import run_daily_metrics_job

scheduler.add_job(
    run_daily_metrics_job,
    trigger='cron',
    hour=0,
    minute=0,
    id='daily_metrics_calculation'
)
```

---

## Frontend Implementation

### 1. Metrics API Client (`services/metricsApi.ts`)

**TypeScript Interface:**

```typescript
export const metricsApi = {
  fetchOverview(timeframe): Promise<DashboardOverview>
  fetchPortfolioMetrics(timeframe, industry, subIndustries): Promise<PortfolioMetrics>
  fetchCompanyMetrics(companyId, timeframe): Promise<CompanyMetrics>
  fetchTrends(period, granularity): Promise<TimeSeriesMetrics>
  fetchTrendingCompanies(period, limit): Promise<TrendingCompany[]>
  exportMetrics(timeframe): Promise<Blob>
  recalculateMetrics(timeframe): Promise<{message: string}>
}
```

### 2. Global Metrics Dashboard (`components/GlobalMetricsDashboard.tsx`)

**Features:**

- **Overview Cards**: 4 summary cards showing key metrics
  - Total Companies (with active count)
  - Events This Period (with MoM growth)
  - Avg Significance Score
  - Total Funding (with YoY growth)

- **Charts** (using Recharts):
  - Events Over Time (Line chart)
  - Event Type Distribution (Pie chart)
  - Funding Trend (Line chart)
  - Significance Distribution (Pie chart)

- **Tables**:
  - Top 10 Companies by activity
  - Trending Companies grid

- **Controls**:
  - Timeframe selector (7d, 30d, 90d, 1y)
  - Export to CSV button
  - Refresh button
  - Auto-refresh every 5 minutes

**Component Structure:**

```tsx
<GlobalMetricsDashboard>
  <Header>
    <Title />
    <Controls>
      <TimeframeSelector />
      <ExportButton />
      <RefreshButton />
    </Controls>
  </Header>

  <SummaryCards>
    <MetricCard title="Total Companies" ... />
    <MetricCard title="Events This Period" ... />
    <MetricCard title="Avg Significance" ... />
    <MetricCard title="Total Funding" ... />
  </SummaryCards>

  <ChartsGrid>
    <LineChart data={timeSeriesData} />
    <PieChart data={eventTypeData} />
    <LineChart data={fundingData} />
    <PieChart data={significanceData} />
  </ChartsGrid>

  <TopCompaniesTable />
  <TrendingCompaniesGrid />
</GlobalMetricsDashboard>
```

---

## Database Schema

### Collections

#### 1. `ecosystem_metrics`

```javascript
{
  _id: ObjectId,
  snapshot_date: ISODate,
  period_start: ISODate,
  period_end: ISODate,
  timeframe: "7d" | "30d" | "90d" | "1y",

  portfolio: {
    total_companies: Number,
    active_companies: Number,
    total_events: Number,
    events_by_type: { ... },
    events_by_significance: { ... },
    funding_events_total: Number,
    total_funding_amount_cad: Number,
    mom_growth_pct: Number,
    yoy_growth_pct: Number,
    top_companies_by_activity: [ ... ],
    sector_momentum: { ... }
  },

  top_companies: [ ... ],
  event_trend: { ... },
  funding_trend: { ... },
  industry_distribution: { ... },
  insights: [ ... ],

  stored_at: ISODate,
  version: "1.0"
}
```

**Indexes:**
```javascript
db.ecosystem_metrics.createIndex({ "timeframe": 1, "snapshot_date": -1 })
db.ecosystem_metrics.createIndex({ "stored_at": 1 })
```

#### 2. `portfolio_metrics`

```javascript
{
  _id: ObjectId,
  metric_date: ISODate,
  period: "daily" | "weekly" | "monthly",
  timeframe: "7d" | "30d" | "90d" | "1y",

  total_companies: Number,
  active_companies: Number,
  total_events: Number,
  events_by_type: { ... },
  events_by_sector: { ... },
  events_by_significance: { ... },

  top_companies_by_activity: [ ... ],
  sector_momentum: { ... },
  events_by_region: { ... },

  funding_events_total: Number,
  avg_funding_significance: Number,
  total_funding_amount_cad: Number,

  mom_growth_pct: Number,
  yoy_growth_pct: Number,

  calculated_at: ISODate,
  stored_at: ISODate,
  companies_included: Number
}
```

**Indexes:**
```javascript
db.portfolio_metrics.createIndex({ "timeframe": 1, "metric_date": -1 })
db.portfolio_metrics.createIndex({ "period": 1 })
```

#### 3. `company_metrics`

```javascript
{
  _id: ObjectId,
  company_id: String,
  company_name: String,
  metric_date: ISODate,
  period: "30d",

  total_events: Number,
  events_by_type: { ... },
  avg_significance_score: Number,
  high_significance_events: Number,

  momentum_score: Number,
  event_velocity: Number,
  trending_up: Boolean,

  sentiment_distribution: { ... },
  days_since_last_event: Number,
  active_event_types: Number,

  percentile_rank: Number,
  sector_rank: Number,

  calculated_at: ISODate,
  stored_at: ISODate,
  data_quality_score: Number
}
```

**Indexes:**
```javascript
db.company_metrics.createIndex({ "company_id": 1, "metric_date": -1 })
db.company_metrics.createIndex({ "period": 1 })
```

#### 4. `job_executions`

```javascript
{
  _id: ObjectId,
  job_type: "daily_calculation" | "hourly_refresh" | "batch_company_metrics",
  executed_at: ISODate,
  success: Boolean,
  duration_seconds: Number,
  error: String,
  metadata: { ... }
}
```

---

## Installation & Setup

### Backend Setup

1. **Install Dependencies** (already in requirements.txt):
   ```bash
   cd newdev/backend
   pip install -r requirements.txt
   ```

2. **MongoDB Indexes**:
   ```bash
   python -c "
   from app.core.database import get_database
   db = get_database()

   # Create indexes
   db.ecosystem_metrics.create_index([('timeframe', 1), ('snapshot_date', -1)])
   db.portfolio_metrics.create_index([('timeframe', 1), ('metric_date', -1)])
   db.company_metrics.create_index([('company_id', 1), ('metric_date', -1)])
   db.job_executions.create_index([('executed_at', -1)])

   print('Indexes created successfully')
   "
   ```

3. **Initial Metrics Calculation**:
   ```bash
   python -c "
   import asyncio
   from app.jobs.metrics_calculator import run_daily_metrics_job

   asyncio.run(run_daily_metrics_job())
   "
   ```

4. **Start Backend**:
   ```bash
   cd newdev/backend
   ./start.sh  # or: uvicorn app.main:app --reload
   ```

### Frontend Setup

1. **Install Dependencies**:
   ```bash
   cd "newdev/gemini-company-reporter (1)"
   npm install
   ```

   This will install:
   - `recharts`: Chart library
   - `date-fns`: Date formatting utilities

2. **Update App.tsx** to include dashboard route:
   ```tsx
   import { GlobalMetricsDashboard } from './components/GlobalMetricsDashboard';

   // Add route
   <Route path="/dashboard" element={<GlobalMetricsDashboard />} />
   ```

3. **Start Frontend**:
   ```bash
   npm run dev
   ```

4. **Access Dashboard**:
   - Open browser to `http://localhost:5173/dashboard`

---

## Testing

### Backend Tests

#### Unit Tests

```bash
cd newdev/backend
pytest tests/unit/test_metrics_service.py -v
```

**Coverage:**
- Event breakdown calculation
- Average score calculation
- Momentum score calculation
- Event velocity calculation
- Trending detection
- Data quality assessment
- Trend direction analysis
- Growth percentage calculations

#### Integration Tests

```bash
pytest tests/integration/test_metrics_api.py -v
```

**Coverage:**
- All API endpoints
- Error handling
- Data validation
- Consistency checks
- Performance benchmarks

### Frontend Tests

**Manual Testing Checklist:**

- [ ] Dashboard loads without errors
- [ ] Summary cards display correct values
- [ ] Charts render correctly
- [ ] Timeframe selector works
- [ ] Export to CSV downloads file
- [ ] Refresh button updates data
- [ ] Responsive on mobile devices
- [ ] Dark mode works correctly
- [ ] Loading states display properly
- [ ] Error states show user-friendly messages

---

## Deployment

### Production Checklist

**Backend:**

- [ ] Environment variables set (MONGODB_URI, API keys)
- [ ] Indexes created on production MongoDB
- [ ] Background jobs scheduled (cron or scheduler)
- [ ] Logging configured
- [ ] Error tracking enabled (Sentry, etc.)
- [ ] Rate limiting configured
- [ ] CORS origins properly set
- [ ] Health check endpoint accessible

**Frontend:**

- [ ] Production build created (`npm run build`)
- [ ] API_BASE URL updated for production
- [ ] CDN configured for assets
- [ ] Error boundaries in place
- [ ] Analytics tracking added
- [ ] SEO meta tags configured

### Cron Job Setup

**Using system cron:**

```bash
# Edit crontab
crontab -e

# Add jobs
0 0 * * * cd /path/to/backend && python -c "import asyncio; from app.jobs.metrics_calculator import run_daily_metrics_job; asyncio.run(run_daily_metrics_job())"
0 * * * * cd /path/to/backend && python -c "import asyncio; from app.jobs.metrics_calculator import run_hourly_metrics_job; asyncio.run(run_hourly_metrics_job())"
```

**Using APScheduler (recommended):**

Add to `app/services/scheduler_service.py`:

```python
from app.jobs.metrics_calculator import run_daily_metrics_job, run_hourly_metrics_job

def setup_metrics_jobs(scheduler):
    scheduler.add_job(
        run_daily_metrics_job,
        trigger='cron',
        hour=0,
        minute=0,
        id='daily_metrics',
        replace_existing=True
    )

    scheduler.add_job(
        run_hourly_metrics_job,
        trigger='cron',
        minute=0,
        id='hourly_metrics',
        replace_existing=True
    )
```

---

## Monitoring & Maintenance

### Key Metrics to Monitor

1. **Calculation Performance:**
   - Daily job duration (target: < 60 seconds)
   - Hourly job duration (target: < 10 seconds)
   - API response times (p95 < 500ms)

2. **Data Quality:**
   - Calculation success rate (target: > 99%)
   - Cache hit rate (target: > 70%)
   - Data completeness scores

3. **API Usage:**
   - Request rate
   - Error rate (target: < 1%)
   - Top endpoints by usage

### Logs to Monitor

```python
# Success logs
logger.info("Daily metrics calculated: 150 events, 25 companies")
logger.info("Portfolio metrics for 30d: 150 events across 25 companies")

# Warning logs
logger.warning("Failed to calculate metrics for company XYZ")
logger.warning("No events found for timeframe 7d")

# Error logs
logger.error("Daily metrics calculation failed: Connection timeout")
logger.error("Batch company metrics failed: 5 companies errored")
```

### Maintenance Tasks

**Weekly:**
- [ ] Review calculation logs for errors
- [ ] Check database storage growth
- [ ] Verify cache performance

**Monthly:**
- [ ] Analyze trending companies accuracy
- [ ] Review and optimize slow queries
- [ ] Update indexes if needed
- [ ] Clean up old job execution records

**Quarterly:**
- [ ] Performance optimization review
- [ ] Schema migration planning
- [ ] User feedback incorporation
- [ ] New metrics brainstorming

---

## Performance Optimization

### Current Performance Targets

- Dashboard load time: < 2 seconds
- Metrics API response: p95 < 500ms
- Daily calculation: < 60 seconds (for 100 companies, 1000 events)
- Hourly refresh: < 10 seconds

### Optimization Strategies

1. **Database Indexes**: Ensure all query patterns are indexed
2. **Aggregation Pipeline**: Use MongoDB aggregation for complex queries
3. **Caching**: Pre-compute common timeframes
4. **Pagination**: Limit top companies lists to 10-20
5. **Lazy Loading**: Load charts only when visible

---

## Future Enhancements

**Planned Features:**

1. **Real-time Updates**: WebSocket support for live dashboard updates
2. **Custom Alerts**: Email/Slack notifications for significant changes
3. **Comparative Analysis**: Compare multiple companies side-by-side
4. **Advanced Filters**: Industry, sub-industry, funding stage filters
5. **Export Options**: PDF reports, JSON exports
6. **AI Insights**: GPT-generated trend analysis
7. **Forecasting**: Predict future trends using ML

**Technical Improvements:**

1. **GraphQL API**: More flexible data fetching
2. **Redis Caching**: Distributed cache for horizontal scaling
3. **Background Processing**: Celery for heavy calculations
4. **Data Warehouse**: Snowflake/BigQuery for historical analysis
5. **A/B Testing**: Feature flags for gradual rollout

---

## Troubleshooting

### Common Issues

**Issue: Dashboard shows "No data available"**
- **Cause**: Metrics not calculated yet
- **Solution**: Run `python -c "import asyncio; from app.jobs.metrics_calculator import run_daily_metrics_job; asyncio.run(run_daily_metrics_job())"`

**Issue: Charts not rendering**
- **Cause**: Missing recharts dependency
- **Solution**: `npm install recharts date-fns`

**Issue: Slow API responses**
- **Cause**: Missing database indexes
- **Solution**: Create indexes as described in Installation section

**Issue: Growth percentages show as 0%**
- **Cause**: Insufficient historical data
- **Solution**: Wait for more data collection, or reduce timeframe

---

## Support & Documentation

**Additional Resources:**

- [SPARC Specification](./SPARC_SPECIFICATION.md) - Full requirements
- [SPARC Architecture](./SPARC_ARCHITECTURE.md) - System design
- [SPARC Pseudocode](./SPARC_PSEUDOCODE.md) - Algorithm details
- [Backend README](../newdev/backend/README.md) - Backend setup
- [API Documentation](http://localhost:8000/docs) - Interactive API docs

**Contact:**

For questions or issues, please contact the development team or file an issue in the repository.

---

**Document Version:** 1.0
**Last Updated:** 2025-10-23
**Author:** GoldenEye Development Team
