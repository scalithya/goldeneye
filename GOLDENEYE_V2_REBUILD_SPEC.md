# GoldenEye v2: Gemini-Powered Venture Intelligence Platform

## Redesign Specification for AI Rebuild

---

## Core Vision

A **modern, user-friendly venture intelligence app** that leverages **Gemini API with grounding** to:
1. Track Canadian startup signals automatically
2. Generate executive-ready reports
3. Allow users to manage their portfolio companies
4. Provide real-time, grounded search results

**Key Differentiator:** Gemini's grounding eliminates hallucination and provides citation-backed insights.

---

## Architecture Overview

### Technology Stack

**Backend:**
- **Python 3.10+** with FastAPI (modern, async alternative to Flask)
- **Gemini API** (google-generativeai SDK)
  - Grounding for real-time web search
  - 2.0 Flash for fast operations
  - 2.0 Pro for deep analysis
- **MongoDB** for data persistence
- **Pydantic v2** for schema validation

**Frontend:**
- **React + TypeScript** (modern SPA)
- **Tailwind CSS** for styling
- **Shadcn/ui** component library
- **React Query** for data fetching
- **Recharts** for visualizations

**Infrastructure:**
- **Docker Compose** for local development
- **Environment-based configuration**
- **Structured logging** (structlog)

---

## Data Model

### MongoDB Collections

#### 1. **companies**
```python
{
  "_id": ObjectId,
  "name": str,              # "Shopify"
  "slug": str,              # "shopify"
  "sector": str,            # "E-commerce"
  "description": str,       # Brief company overview
  "headquarters": str,      # "Ottawa, ON"
  "website": str,           # URL
  "founded_year": int,
  "tags": [str],            # ["SaaS", "B2B", "FinTech"]
  "created_at": datetime,
  "updated_at": datetime,
  "is_active": bool
}
```

#### 2. **events**
```python
{
  "_id": ObjectId,
  "company_id": ObjectId,
  "title": str,             # "Series B Funding - $50M"
  "summary": str,           # Event description
  "event_type": str,        # "funding" | "partnership" | "product" | "exit"
  "significance_score": int, # 0-100
  "event_date": datetime,
  "sources": [{             # Grounding citations
    "url": str,
    "title": str,
    "snippet": str
  }],
  "discovered_at": datetime,
  "metadata": dict          # Flexible field for event-specific data
}
```

#### 3. **reports**
```python
{
  "_id": ObjectId,
  "company_id": ObjectId,   # null for portfolio reports
  "report_type": str,       # "onepager" | "trajectory" | "portfolio"
  "title": str,
  "content": str,           # Markdown content
  "generated_at": datetime,
  "parameters": dict        # Input params for regeneration
}
```

#### 4. **research_runs**
```python
{
  "_id": ObjectId,
  "run_type": str,          # "manual" | "scheduled"
  "companies": [ObjectId],
  "events_found": int,
  "started_at": datetime,
  "completed_at": datetime,
  "status": str,            # "running" | "completed" | "failed"
  "errors": [str]
}
```

---

## Backend Architecture (FastAPI)

### Directory Structure
```
backend/
├── app/
│   ├── api/
│   │   ├── routes/
│   │   │   ├── companies.py      # Company CRUD
│   │   │   ├── events.py         # Event management
│   │   │   ├── reports.py        # Report generation
│   │   │   └── research.py       # Research triggers
│   │   └── dependencies.py       # Auth, DB injection
│   ├── core/
│   │   ├── config.py             # Settings management
│   │   ├── database.py           # MongoDB connection
│   │   └── gemini.py             # Gemini client wrapper
│   ├── models/
│   │   ├── company.py            # Pydantic models
│   │   ├── event.py
│   │   └── report.py
│   ├── services/
│   │   ├── research_service.py   # Core research logic
│   │   ├── scoring_service.py    # Event scoring
│   │   └── report_service.py     # Report generation
│   └── main.py                   # FastAPI app entry
├── tests/
├── requirements.txt
└── Dockerfile
```

### Key API Endpoints

#### Companies
```
POST   /api/companies                # Add new company
GET    /api/companies                # List all companies
GET    /api/companies/{id}           # Get company details
PATCH  /api/companies/{id}           # Update company
DELETE /api/companies/{id}           # Archive company
GET    /api/companies/{id}/events    # Get company events
```

#### Research
```
POST   /api/research/run             # Trigger research
POST   /api/research/company/{id}    # Research single company
GET    /api/research/status/{run_id} # Check run status
```

#### Reports
```
POST   /api/reports/onepager/{company_id}  # Generate one-pager
POST   /api/reports/trajectory/{company_id}# Generate trajectory
POST   /api/reports/portfolio              # Portfolio analysis
GET    /api/reports/{id}                   # Get report
GET    /api/reports                        # List reports
```

#### Events
```
GET    /api/events                   # List all events (with filters)
GET    /api/events/{id}              # Get event details
PATCH  /api/events/{id}/score        # Update significance score
```

---

## Gemini Integration Strategy

### Core Gemini Service (`core/gemini.py`)

```python
from google import generativeai as genai
from typing import Optional

class GeminiService:
    def __init__(self, api_key: str):
        genai.configure(api_key=api_key)
        self.flash_model = genai.GenerativeModel('gemini-2.0-flash')
        self.pro_model = genai.GenerativeModel('gemini-2.0-pro')

    async def research_with_grounding(
        self,
        company_name: str,
        query: str,
        days_back: int = 30
    ):
        """Use Gemini grounding for real-time research"""
        prompt = f"""
        Research recent news about {company_name} in Canada.
        Focus on: funding, partnerships, product launches, acquisitions.
        Timeframe: Last {days_back} days.

        Query: {query}

        Return structured JSON with:
        - events: [{{ title, summary, date, type, significance }}]
        - sources: [{{ url, title }}]
        """

        response = await self.flash_model.generate_content(
            prompt,
            tools='google_search_retrieval'  # Enable grounding
        )

        return response

    async def score_event(self, event_data: dict) -> dict:
        """Score event significance using Gemini"""
        # Similar to ANALYZER_SYSTEM_PROMPT but adapted for Gemini
        pass

    async def generate_report(
        self,
        company_data: dict,
        events: list,
        report_type: str
    ) -> str:
        """Generate markdown reports using Pro model"""
        # Use gemini-2.0-pro for complex reasoning
        pass
```

### Grounding Configuration

**Enable Google Search Grounding:**
```python
tools = [{'google_search_retrieval': {
    'dynamic_retrieval_config': {
        'mode': 'MODE_DYNAMIC',  # Automatic grounding threshold
        'dynamic_threshold': 0.3
    }
}}]

response = model.generate_content(
    prompt,
    tools=tools,
    generation_config={'temperature': 0.2}
)

# Extract grounding sources
if response.grounding_metadata:
    sources = response.grounding_metadata.grounding_chunks
```

---

## Research Service (`services/research_service.py`)

### Core Research Flow

```python
class ResearchService:
    def __init__(self, gemini: GeminiService, db):
        self.gemini = gemini
        self.db = db

    async def research_company(
        self,
        company_id: str,
        days_back: int = 30
    ) -> dict:
        """
        Main research pipeline:
        1. Fetch company from DB
        2. Generate search query
        3. Call Gemini with grounding
        4. Parse and validate events
        5. Score each event
        6. Save to DB with deduplication
        """

        # 1. Get company
        company = await self.db.companies.find_one({"_id": company_id})

        # 2. Build query
        query = self._build_research_query(company, days_back)

        # 3. Gemini grounded search
        response = await self.gemini.research_with_grounding(
            company["name"],
            query,
            days_back
        )

        # 4. Parse events
        events = self._parse_events(response)

        # 5. Score and save
        saved_events = []
        for event_data in events:
            score = await self.gemini.score_event(event_data)
            event = await self._save_event(
                company_id,
                event_data,
                score,
                response.grounding_metadata
            )
            saved_events.append(event)

        return {
            "company_id": company_id,
            "events_found": len(saved_events),
            "events": saved_events
        }

    async def _save_event(
        self,
        company_id: str,
        event_data: dict,
        score: dict,
        grounding_metadata
    ):
        """Save event with deduplication"""

        # Extract grounding sources
        sources = []
        if grounding_metadata:
            for chunk in grounding_metadata.grounding_chunks:
                sources.append({
                    "url": chunk.web.uri,
                    "title": chunk.web.title
                })

        event = {
            "company_id": company_id,
            "title": event_data["title"],
            "summary": event_data["summary"],
            "event_type": event_data["type"],
            "event_date": event_data["date"],
            "significance_score": score["score"],
            "sources": sources,
            "discovered_at": datetime.utcnow(),
            "metadata": event_data.get("metadata", {})
        }

        # Dedupe check
        existing = await self.db.events.find_one({
            "company_id": company_id,
            "title": event["title"],
            "event_date": event["event_date"]
        })

        if existing:
            return existing

        result = await self.db.events.insert_one(event)
        event["_id"] = result.inserted_id
        return event
```

---

## Report Generation Service

### Report Types

#### 1. **One-Pager Report**
```python
async def generate_onepager(
    self,
    company_id: str,
    months_back: int = 6
) -> dict:
    """
    Executive summary report:
    - Company overview
    - Key metrics (# events, avg significance)
    - Top 5 recent events
    - Trajectory assessment
    - Risk factors
    """

    company = await self.db.companies.find_one({"_id": company_id})
    events = await self.db.events.find({
        "company_id": company_id,
        "event_date": {"$gte": datetime.utcnow() - timedelta(days=months_back*30)}
    }).sort("significance_score", -1).to_list(100)

    prompt = f"""
    Generate an executive one-pager for {company['name']}.

    Company: {company}
    Recent Events: {events}

    Format as markdown with sections:
    # {company['name']} - Executive Summary

    ## Overview
    ## Key Metrics
    ## Recent Highlights (Top 5)
    ## Trajectory Assessment
    ## Risk Factors
    ## Sources
    """

    content = await self.gemini.pro_model.generate_content(prompt)

    report = {
        "company_id": company_id,
        "report_type": "onepager",
        "title": f"{company['name']} - One-Pager",
        "content": content.text,
        "generated_at": datetime.utcnow(),
        "parameters": {"months_back": months_back}
    }

    result = await self.db.reports.insert_one(report)
    report["_id"] = result.inserted_id
    return report
```

#### 2. **Trajectory Report**
```python
async def generate_trajectory(self, company_id: str):
    """
    Growth narrative over time:
    - Founding → current state
    - Key inflection points
    - Strategic pivots
    - Market positioning evolution
    """
    # Similar pattern with historical event analysis
```

#### 3. **Portfolio Report**
```python
async def generate_portfolio_report(self):
    """
    Cross-company analysis:
    - Sector distribution
    - Activity heatmap
    - Top movers (by significance)
    - Emerging themes
    """
    # Aggregate all companies and events
```

---

## Frontend Architecture (React)

### Directory Structure
```
frontend/
├── src/
│   ├── components/
│   │   ├── companies/
│   │   │   ├── CompanyList.tsx
│   │   │   ├── CompanyCard.tsx
│   │   │   ├── CompanyForm.tsx      # Add/edit company
│   │   │   └── CompanyDetail.tsx
│   │   ├── events/
│   │   │   ├── EventTimeline.tsx
│   │   │   ├── EventCard.tsx
│   │   │   └── EventFilters.tsx
│   │   ├── reports/
│   │   │   ├── ReportViewer.tsx     # Markdown renderer
│   │   │   ├── ReportList.tsx
│   │   │   └── GenerateReportModal.tsx
│   │   ├── research/
│   │   │   ├── ResearchTrigger.tsx
│   │   │   └── ResearchProgress.tsx
│   │   └── ui/                      # Shadcn components
│   ├── lib/
│   │   ├── api.ts                   # Axios client
│   │   └── queries.ts               # React Query hooks
│   ├── pages/
│   │   ├── Dashboard.tsx            # Main overview
│   │   ├── Companies.tsx            # Company management
│   │   ├── CompanyDetail.tsx        # Single company view
│   │   ├── Reports.tsx              # Report library
│   │   └── Settings.tsx
│   ├── App.tsx
│   └── main.tsx
├── package.json
└── vite.config.ts
```

### Key UI Components

#### Dashboard
```tsx
function Dashboard() {
  const { data: companies } = useCompanies();
  const { data: recentEvents } = useRecentEvents({ limit: 10 });

  return (
    <div className="grid grid-cols-3 gap-6">
      <MetricCard
        title="Total Companies"
        value={companies?.length}
      />
      <MetricCard
        title="Events This Month"
        value={recentEvents?.count}
      />
      <MetricCard
        title="Avg Significance"
        value={recentEvents?.avgScore}
      />

      <div className="col-span-2">
        <EventTimeline events={recentEvents?.items} />
      </div>

      <div>
        <TopCompanies companies={companies} />
      </div>
    </div>
  );
}
```

#### Company Form (Add/Edit)
```tsx
function CompanyForm({ onSuccess }: { onSuccess: () => void }) {
  const createCompany = useCreateCompany();

  const handleSubmit = (data: CompanyFormData) => {
    createCompany.mutate(data, {
      onSuccess: () => {
        toast.success("Company added!");
        onSuccess();
      }
    });
  };

  return (
    <Form onSubmit={handleSubmit}>
      <Input name="name" label="Company Name" required />
      <Input name="website" label="Website" type="url" />
      <Select name="sector" label="Sector" options={SECTORS} />
      <Textarea name="description" label="Description" />
      <TagInput name="tags" label="Tags" />
      <Button type="submit">Add Company</Button>
    </Form>
  );
}
```

#### Research Trigger
```tsx
function ResearchTrigger() {
  const [selectedCompanies, setSelectedCompanies] = useState<string[]>([]);
  const runResearch = useRunResearch();

  const handleRun = () => {
    runResearch.mutate({
      company_ids: selectedCompanies,
      days_back: 30
    });
  };

  return (
    <Dialog>
      <CompanyMultiSelect
        value={selectedCompanies}
        onChange={setSelectedCompanies}
      />
      <Button onClick={handleRun} disabled={runResearch.isLoading}>
        {runResearch.isLoading ? "Researching..." : "Start Research"}
      </Button>
    </Dialog>
  );
}
```

#### Report Viewer
```tsx
function ReportViewer({ reportId }: { reportId: string }) {
  const { data: report } = useReport(reportId);

  return (
    <div className="prose max-w-none">
      <div className="flex justify-between items-center">
        <h1>{report.title}</h1>
        <Button onClick={() => downloadMarkdown(report.content)}>
          Download
        </Button>
      </div>

      <div className="text-sm text-gray-500">
        Generated {formatDate(report.generated_at)}
      </div>

      <ReactMarkdown>{report.content}</ReactMarkdown>

      {report.sources && (
        <div className="mt-8 border-t pt-4">
          <h3>Sources</h3>
          {report.sources.map(source => (
            <a href={source.url} key={source.url} className="block">
              {source.title}
            </a>
          ))}
        </div>
      )}
    </div>
  );
}
```

---

## Deployment Architecture

### Docker Compose Setup

```yaml
version: '3.8'

services:
  mongodb:
    image: mongo:7.0
    ports:
      - "27017:27017"
    volumes:
      - mongo_data:/data/db
    environment:
      MONGO_INITDB_DATABASE: goldeneye

  backend:
    build: ./backend
    ports:
      - "8000:8000"
    environment:
      - GEMINI_API_KEY=${GEMINI_API_KEY}
      - MONGODB_URI=mongodb://mongodb:27017/goldeneye
    depends_on:
      - mongodb
    volumes:
      - ./backend:/app

  frontend:
    build: ./frontend
    ports:
      - "5173:5173"
    environment:
      - VITE_API_URL=http://localhost:8000
    volumes:
      - ./frontend:/app
      - /app/node_modules

volumes:
  mongo_data:
```

### Environment Configuration

**`.env`**
```
# Gemini API
GEMINI_API_KEY=your_gemini_api_key

# Database
MONGODB_URI=mongodb://localhost:27017/goldeneye

# App Config
ENVIRONMENT=development
LOG_LEVEL=INFO

# Research Settings
DEFAULT_RESEARCH_DAYS=30
MAX_EVENTS_PER_COMPANY=50
```

---

## Implementation Roadmap

### Phase 1: Core Backend (Week 1-2)
- [ ] FastAPI project setup
- [ ] MongoDB schemas and connection
- [ ] Gemini service wrapper
- [ ] Company CRUD endpoints
- [ ] Basic research service with grounding
- [ ] Event storage with deduplication

### Phase 2: Research Pipeline (Week 3)
- [ ] Scoring service
- [ ] Research orchestration (multi-company)
- [ ] Error handling and retry logic
- [ ] Research run tracking
- [ ] Background job queue (optional: Celery)

### Phase 3: Reporting (Week 4)
- [ ] One-pager generation
- [ ] Trajectory analysis
- [ ] Portfolio reports
- [ ] Report storage and retrieval
- [ ] Report API endpoints

### Phase 4: Frontend Foundation (Week 5-6)
- [ ] React project setup (Vite + TypeScript)
- [ ] Tailwind + Shadcn/ui integration
- [ ] React Query setup
- [ ] Dashboard page
- [ ] Company management UI

### Phase 5: Full UI (Week 7-8)
- [ ] Event timeline component
- [ ] Research trigger UI
- [ ] Report viewer with markdown rendering
- [ ] Company detail page
- [ ] Settings and configuration

### Phase 6: Polish & Deploy (Week 9-10)
- [ ] End-to-end testing
- [ ] Docker Compose setup
- [ ] Documentation
- [ ] Performance optimization
- [ ] Production deployment (Railway/Render/GCP)

---

## Key Advantages Over v1

### 1. **Gemini Grounding = Zero Hallucination**
- Built-in citations for every claim
- Real-time web search integrated natively
- No need for Tavily or external search APIs

### 2. **Modern Tech Stack**
- FastAPI > Flask (async, automatic docs, better DX)
- React + TypeScript > No frontend
- Proper separation of concerns

### 3. **User-Friendly**
- Web UI instead of CLI-only
- Visual reports instead of markdown files
- Easy company management

### 4. **Scalable Architecture**
- Docker Compose for easy deployment
- Background jobs for long research runs
- API-first design for future integrations

### 5. **Better Data Model**
- Cleaner schemas with Pydantic
- Proper event deduplication
- Report versioning

---

## Next Steps

Would you like me to:

1. **Start building** the backend (FastAPI + Gemini integration)?
2. **Create the MongoDB schemas** with proper indexes?
3. **Set up the project structure** with Docker Compose?
4. **Prototype the Gemini grounding integration** for research?
5. **Design the React frontend** components and layouts?

Let me know where you'd like to begin, and I'll help you build GoldenEye v2 step by step!
