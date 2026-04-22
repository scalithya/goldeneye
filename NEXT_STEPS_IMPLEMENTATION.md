# GoldenEye v2: Next Steps Implementation Plan

## Current State Analysis

### ✅ What You Have Built
- **Frontend (React + TypeScript)**: Beautiful UI with company management
- **Gemini Integration**: Working grounded search with `gemini-2.5-pro`
- **Report Generation**: Structured JSON reports with events + insights
- **Company CRUD**: Add/delete companies (localStorage only)
- **Event Scoring**: Already has `significance_score` (0-100) in types
- **Grounding Sources**: Extracting citations from Gemini responses

### ❌ What's Missing
1. **Backend API** - No FastAPI/Express server yet
2. **MongoDB Integration** - Currently using localStorage
3. **Timeframe Filtering** - Reports show all events, no date range selection
4. **Event Storage** - Events not saved to database
5. **Scale AI Program Tracking** - No program impact analysis
6. **Historical Reports** - Can't view past reports

---

## Implementation Roadmap

### Phase 1: Backend Foundation (Priority: HIGH)

#### 1.1 Create FastAPI Backend Structure

**File Structure:**
```
backend/
├── app/
│   ├── main.py              # FastAPI app
│   ├── config.py            # Settings (MongoDB URI, Gemini API key)
│   ├── database.py          # MongoDB connection
│   ├── models/
│   │   ├── company.py       # Pydantic models
│   │   ├── event.py
│   │   └── report.py
│   ├── routes/
│   │   ├── companies.py     # Company CRUD endpoints
│   │   ├── events.py        # Event endpoints
│   │   ├── reports.py       # Report generation
│   │   └── research.py      # Research triggers
│   └── services/
│       ├── gemini_service.py    # Gemini API wrapper
│       ├── research_service.py  # Research orchestration
│       └── report_service.py    # Report generation logic
├── requirements.txt
└── .env
```

**Action Items:**

1. **Create `backend/requirements.txt`:**
```txt
fastapi==0.104.1
uvicorn==0.24.0
pymongo==4.6.0
pydantic==2.5.0
pydantic-settings==2.1.0
python-dotenv==1.0.0
google-generativeai==0.3.2
```

2. **Create `backend/.env`:**
```env
GEMINI_API_KEY=your_gemini_api_key
MONGODB_URI=mongodb://localhost:27017/goldeneye
```

3. **Create `backend/app/main.py`:**
```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routes import companies, events, reports, research
from app.database import connect_db, close_db

app = FastAPI(title="GoldenEye API", version="2.0")

# CORS for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup():
    await connect_db()

@app.on_event("shutdown")
async def shutdown():
    await close_db()

# Register routes
app.include_router(companies.router, prefix="/api/companies", tags=["companies"])
app.include_router(events.router, prefix="/api/events", tags=["events"])
app.include_router(reports.router, prefix="/api/reports", tags=["reports"])
app.include_router(research.router, prefix="/api/research", tags=["research"])

@app.get("/")
def root():
    return {"message": "GoldenEye API v2.0"}
```

4. **Create `backend/app/database.py`:**
```python
from motor.motor_asyncio import AsyncIOMotorClient
from app.config import settings

client: AsyncIOMotorClient | None = None
db = None

async def connect_db():
    global client, db
    client = AsyncIOMotorClient(settings.MONGODB_URI)
    db = client.goldeneye
    print("Connected to MongoDB")

async def close_db():
    global client
    if client:
        client.close()
        print("Closed MongoDB connection")

def get_database():
    return db
```

5. **Create `backend/app/config.py`:**
```python
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    GEMINI_API_KEY: str
    MONGODB_URI: str = "mongodb://localhost:27017/goldeneye"

    class Config:
        env_file = ".env"

settings = Settings()
```

---

### Phase 2: Database Integration (Priority: HIGH)

#### 2.1 Adapt Existing MongoDB Operations

**Reuse from `company-news-monitor/database/operations.py`:**

1. **Copy relevant functions to `backend/app/services/database_service.py`:**
   - `get_companies()` - List all companies
   - `add_company()` - Insert new company
   - `get_company_by_id()` - Fetch single company
   - `save_news_event()` - Save event with deduplication
   - `get_company_events()` - Fetch events for a company (with date filters)
   - `save_report()` - Store generated reports

2. **Convert to async/await for FastAPI:**
```python
# OLD (sync)
def get_companies():
    return list(companies_collection.find())

# NEW (async)
async def get_companies():
    companies = []
    async for company in companies_collection.find():
        companies.append(company)
    return companies
```

#### 2.2 MongoDB Collections Schema

**Use existing schema from `database/schema.py` with enhancements:**

```python
# companies collection
{
  "_id": ObjectId,
  "name": str,                    # "Cohere"
  "website": str,                 # "https://cohere.com"
  "description": str,             # Company description
  "sector": str,                  # "AI/ML" (NEW)
  "program_join_date": datetime,  # Scale AI program date (NEW)
  "is_active": bool,              # true/false
  "created_at": datetime,
  "updated_at": datetime
}

# events collection
{
  "_id": ObjectId,
  "company_id": ObjectId,
  "title": str,                   # "Series B Funding - $50M"
  "summary": str,
  "event_type": str,              # "funding", "partnership", etc.
  "event_date": datetime,         # IMPORTANT: For timeframe filtering
  "significance_score": int,      # 0-100 (already in your types)
  "sentiment": str,               # "positive", "negative", "neutral"
  "confidence": str,              # "high", "medium", "low"
  "sources": [{                   # Grounding citations
    "url": str,
    "title": str
  }],
  "discovered_at": datetime,
  "metadata": dict                # Flexible field (EventDetails)
}

# reports collection
{
  "_id": ObjectId,
  "company_id": ObjectId,         # null for portfolio reports
  "report_type": str,             # "onepager" | "trajectory" | "program_impact"
  "title": str,
  "events": [ObjectId],           # References to events
  "insights": dict,               # CompanyInsights object
  "timeframe_start": datetime,    # NEW: Filter start date
  "timeframe_end": datetime,      # NEW: Filter end date
  "generated_at": datetime,
  "parameters": dict              # For regeneration
}
```

**Action Items:**

1. **Initialize MongoDB collections:**
```bash
cd backend
python -c "from app.database import connect_db; import asyncio; asyncio.run(connect_db())"
```

2. **Create indexes:**
```python
# In backend/app/database.py
async def create_indexes():
    db = get_database()

    # Companies
    await db.companies.create_index("name", unique=True)

    # Events
    await db.events.create_index([("company_id", 1), ("event_date", -1)])
    await db.events.create_index("event_date")

    # Reports
    await db.reports.create_index([("company_id", 1), ("generated_at", -1)])
```

---

### Phase 3: API Endpoints (Priority: HIGH)

#### 3.1 Companies Endpoints

**File: `backend/app/routes/companies.py`**

```python
from fastapi import APIRouter, HTTPException
from app.models.company import Company, CompanyCreate
from app.services.database_service import (
    get_companies,
    add_company,
    get_company_by_id,
    delete_company
)

router = APIRouter()

@router.get("/", response_model=list[Company])
async def list_companies():
    """List all companies in the database"""
    return await get_companies()

@router.post("/", response_model=Company)
async def create_company(company: CompanyCreate):
    """Add a new company to the database"""
    return await add_company(company.dict())

@router.get("/{company_id}", response_model=Company)
async def get_company(company_id: str):
    """Get a specific company by ID"""
    company = await get_company_by_id(company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company

@router.delete("/{company_id}")
async def remove_company(company_id: str):
    """Delete a company"""
    result = await delete_company(company_id)
    if not result:
        raise HTTPException(status_code=404, detail="Company not found")
    return {"message": "Company deleted successfully"}

@router.get("/{company_id}/events")
async def get_company_events_route(
    company_id: str,
    start_date: str = None,  # "2024-01-01"
    end_date: str = None     # "2024-12-31"
):
    """Get all events for a company with optional date filtering"""
    from datetime import datetime

    filters = {"company_id": company_id}
    if start_date or end_date:
        filters["event_date"] = {}
        if start_date:
            filters["event_date"]["$gte"] = datetime.fromisoformat(start_date)
        if end_date:
            filters["event_date"]["$lte"] = datetime.fromisoformat(end_date)

    events = await get_events(filters)
    return events
```

#### 3.2 Research Endpoints

**File: `backend/app/routes/research.py`**

```python
from fastapi import APIRouter, BackgroundTasks
from app.services.research_service import research_company
from app.models.research import ResearchRequest

router = APIRouter()

@router.post("/company/{company_id}")
async def trigger_research(company_id: str, background_tasks: BackgroundTasks):
    """
    Trigger research for a single company.
    This will:
    1. Fetch company from DB
    2. Call Gemini with grounded search
    3. Parse events and save to DB
    4. Return the saved events
    """
    # Run research in background
    background_tasks.add_task(research_company, company_id)
    return {"message": "Research started", "company_id": company_id}

@router.post("/run")
async def trigger_batch_research(request: ResearchRequest):
    """Trigger research for multiple companies"""
    results = []
    for company_id in request.company_ids:
        result = await research_company(company_id)
        results.append(result)
    return {"companies_researched": len(results), "results": results}
```

#### 3.3 Reports Endpoints

**File: `backend/app/routes/reports.py`**

```python
from fastapi import APIRouter
from datetime import datetime
from app.services.report_service import generate_onepager_report, generate_program_impact_report

router = APIRouter()

@router.post("/onepager/{company_id}")
async def generate_onepager(
    company_id: str,
    start_date: str = None,
    end_date: str = None
):
    """
    Generate a one-pager report for a company.
    Optionally filter events by date range.
    """
    timeframe = None
    if start_date and end_date:
        timeframe = {
            "start": datetime.fromisoformat(start_date),
            "end": datetime.fromisoformat(end_date)
        }

    report = await generate_onepager_report(company_id, timeframe)
    return report

@router.post("/program-impact/{company_id}")
async def generate_program_impact(company_id: str):
    """
    Generate Scale AI program impact analysis.
    Compares events before vs after program_join_date.
    """
    report = await generate_program_impact_report(company_id)
    return report

@router.get("/{report_id}")
async def get_report(report_id: str):
    """Retrieve a previously generated report"""
    from app.services.database_service import get_report_by_id
    return await get_report_by_id(report_id)

@router.get("/")
async def list_reports(company_id: str = None):
    """List all reports, optionally filtered by company"""
    from app.services.database_service import get_reports
    filters = {}
    if company_id:
        filters["company_id"] = company_id
    return await get_reports(filters)
```

---

### Phase 4: Research Service with Gemini (Priority: HIGH)

#### 4.1 Port Your Gemini Service to Backend

**File: `backend/app/services/gemini_service.py`**

```python
import google.generativeai as genai
from app.config import settings

genai.configure(api_key=settings.GEMINI_API_KEY)

class GeminiService:
    def __init__(self):
        self.model = genai.GenerativeModel('gemini-2.5-pro')

    async def research_with_grounding(self, company_name: str, website: str, description: str):
        """
        Use Gemini grounded search to find company events.
        Returns parsed events + grounding sources.
        """
        prompt = f"""
        Analyze the company "{company_name}" (website: {website}, description: {description})
        and generate a venture-style report. Use Google Search for the latest information.

        The output MUST be a single JSON object that conforms to this structure:
        {{
          "events": [
            {{
              "event_type": "...",
              "title": "...",
              "event_date": "YYYY-MM-DD",
              "summary": "...",
              "sentiment": "positive" | "negative" | "neutral" | "mixed",
              "confidence": "high" | "medium" | "low",
              "significance_score": 0-100,
              "source_url": "..."
            }}
          ],
          "company_insights": {{
            "momentum_indicators": ["..."],
            "risk_indicators": ["..."],
            "competitive_position": "...",
            "next_likely_milestone": "...",
            "data_gaps": ["..."]
          }}
        }}

        Populate the fields with accurate, up-to-date information found online.
        Focus on events and insights relevant for venture capital analysis.
        Do not include any text, explanations, or markdown formatting outside of the main JSON object.
        """

        response = await self.model.generate_content_async(
            prompt,
            tools=[{'google_search_retrieval': {}}],
        )

        # Parse JSON
        text = response.text.strip()
        import json
        json_string = text.replace('```json', '').replace('```', '').strip()
        report = json.loads(json_string)

        # Extract grounding sources
        sources = []
        if response.candidates and response.candidates[0].grounding_metadata:
            for chunk in response.candidates[0].grounding_metadata.grounding_chunks:
                if hasattr(chunk, 'web'):
                    sources.append({
                        "url": chunk.web.uri,
                        "title": chunk.web.title
                    })

        return report, sources
```

#### 4.2 Research Orchestration Service

**File: `backend/app/services/research_service.py`**

```python
from app.services.gemini_service import GeminiService
from app.services.database_service import (
    get_company_by_id,
    save_event,
    get_events
)
from datetime import datetime

gemini_service = GeminiService()

async def research_company(company_id: str):
    """
    Main research pipeline:
    1. Fetch company from DB
    2. Call Gemini with grounding
    3. Parse events
    4. Save to DB with deduplication
    5. Return saved events
    """

    # 1. Get company
    company = await get_company_by_id(company_id)
    if not company:
        raise ValueError(f"Company {company_id} not found")

    # 2. Gemini grounded search
    report, sources = await gemini_service.research_with_grounding(
        company["name"],
        company["website"],
        company["description"]
    )

    # 3. Parse and save events
    saved_events = []
    for event_data in report["events"]:
        # Check for duplicates
        existing = await get_events({
            "company_id": company_id,
            "title": event_data["title"],
            "event_date": datetime.fromisoformat(event_data["event_date"])
        })

        if existing:
            continue  # Skip duplicate

        # Save new event
        event = {
            "company_id": company_id,
            "title": event_data["title"],
            "summary": event_data["summary"],
            "event_type": event_data["event_type"],
            "event_date": datetime.fromisoformat(event_data["event_date"]),
            "significance_score": event_data["significance_score"],
            "sentiment": event_data["sentiment"],
            "confidence": event_data["confidence"],
            "sources": sources,
            "discovered_at": datetime.utcnow()
        }

        saved_event = await save_event(event)
        saved_events.append(saved_event)

    return {
        "company_id": company_id,
        "events_found": len(saved_events),
        "events": saved_events,
        "insights": report["company_insights"]
    }
```

---

### Phase 5: Frontend Integration (Priority: MEDIUM)

#### 5.1 Replace localStorage with API Calls

**Create `services/api.ts`:**

```typescript
const API_BASE = 'http://localhost:8000/api';

export const api = {
  // Companies
  async getCompanies() {
    const res = await fetch(`${API_BASE}/companies`);
    return res.json();
  },

  async createCompany(company: { name: string; website: string; description: string }) {
    const res = await fetch(`${API_BASE}/companies`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(company)
    });
    return res.json();
  },

  async deleteCompany(companyId: string) {
    const res = await fetch(`${API_BASE}/companies/${companyId}`, {
      method: 'DELETE'
    });
    return res.json();
  },

  // Research
  async triggerResearch(companyId: string) {
    const res = await fetch(`${API_BASE}/research/company/${companyId}`, {
      method: 'POST'
    });
    return res.json();
  },

  // Reports
  async generateOnepager(companyId: string, startDate?: string, endDate?: string) {
    const params = new URLSearchParams();
    if (startDate) params.append('start_date', startDate);
    if (endDate) params.append('end_date', endDate);

    const res = await fetch(`${API_BASE}/reports/onepager/${companyId}?${params}`, {
      method: 'POST'
    });
    return res.json();
  },

  async generateProgramImpact(companyId: string) {
    const res = await fetch(`${API_BASE}/reports/program-impact/${companyId}`, {
      method: 'POST'
    });
    return res.json();
  }
};
```

#### 5.2 Update App.tsx to Use Backend

```typescript
// Replace localStorage logic with API calls

useEffect(() => {
  // Load companies from backend
  api.getCompanies().then(setCompanies).catch(console.error);
}, []);

const handleAddCompany = async (newCompanyData: Omit<Company, '_id' | 'created_at'>) => {
  try {
    const newCompany = await api.createCompany(newCompanyData);
    setCompanies(prev => [...prev, newCompany]);

    // Auto-trigger research after adding company
    await api.triggerResearch(newCompany._id);
  } catch (error) {
    console.error('Failed to add company:', error);
  }
};

const handleDeleteCompany = async (companyId: string) => {
  try {
    await api.deleteCompany(companyId);
    setCompanies(prev => prev.filter(c => c._id !== companyId));
  } catch (error) {
    console.error('Failed to delete company:', error);
  }
};
```

#### 5.3 Add Timeframe Selector Component

**Create `components/TimeframeSelector.tsx`:**

```typescript
import React from 'react';

interface TimeframeSelectorProps {
  startDate: string;
  endDate: string;
  onStartDateChange: (date: string) => void;
  onEndDateChange: (date: string) => void;
}

export const TimeframeSelector: React.FC<TimeframeSelectorProps> = ({
  startDate,
  endDate,
  onStartDateChange,
  onEndDateChange
}) => {
  const presets = [
    { label: 'Last 30 days', days: 30 },
    { label: 'Last 6 months', days: 180 },
    { label: 'Last year', days: 365 },
  ];

  const handlePreset = (days: number) => {
    const end = new Date();
    const start = new Date();
    start.setDate(end.getDate() - days);

    onStartDateChange(start.toISOString().split('T')[0]);
    onEndDateChange(end.toISOString().split('T')[0]);
  };

  return (
    <div className="bg-white dark:bg-gray-800 p-4 rounded-lg shadow-md border">
      <h3 className="font-semibold mb-3">Report Timeframe</h3>

      {/* Preset buttons */}
      <div className="flex gap-2 mb-4">
        {presets.map(preset => (
          <button
            key={preset.days}
            onClick={() => handlePreset(preset.days)}
            className="px-3 py-1 bg-blue-100 hover:bg-blue-200 rounded text-sm"
          >
            {preset.label}
          </button>
        ))}
      </div>

      {/* Custom date inputs */}
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="block text-sm font-medium mb-1">Start Date</label>
          <input
            type="date"
            value={startDate}
            onChange={(e) => onStartDateChange(e.target.value)}
            className="w-full p-2 border rounded dark:bg-gray-700"
          />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">End Date</label>
          <input
            type="date"
            value={endDate}
            onChange={(e) => onEndDateChange(e.target.value)}
            className="w-full p-2 border rounded dark:bg-gray-700"
          />
        </div>
      </div>
    </div>
  );
};
```

#### 5.4 Update SearchBar to Include Timeframe

```typescript
// In SearchBar.tsx
import { TimeframeSelector } from './TimeframeSelector';

export const SearchBar: React.FC<SearchBarProps> = ({
  selectedCompany,
  onGenerateReport,
  isLoading
}) => {
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');

  const handleGenerate = () => {
    onGenerateReport(startDate, endDate);
  };

  return (
    <div className="space-y-4">
      <TimeframeSelector
        startDate={startDate}
        endDate={endDate}
        onStartDateChange={setStartDate}
        onEndDateChange={setEndDate}
      />

      <button
        onClick={handleGenerate}
        disabled={!selectedCompany || isLoading}
        className="w-full bg-blue-500 text-white p-3 rounded-lg hover:bg-blue-600 disabled:opacity-50"
      >
        {isLoading ? 'Generating...' : 'Generate Report'}
      </button>
    </div>
  );
};
```

---

### Phase 6: Scale AI Program Impact Analysis (Priority: LOW)

#### 6.1 Add Program Join Date to Company Form

```typescript
// In CompanyManagement.tsx
const [programJoinDate, setProgramJoinDate] = useState('');

<input
  type="date"
  placeholder="Program Join Date (optional)"
  value={programJoinDate}
  onChange={(e) => setProgramJoinDate(e.target.value)}
  className="w-full p-2 border rounded dark:bg-gray-700"
/>
```

#### 6.2 Program Impact Report Service

**File: `backend/app/services/report_service.py`**

```python
async def generate_program_impact_report(company_id: str):
    """
    Generate Scale AI acceleration program impact analysis.
    Compares metrics before vs after program_join_date.
    """
    company = await get_company_by_id(company_id)
    if not company.get("program_join_date"):
        raise ValueError("Company has no program join date")

    join_date = company["program_join_date"]

    # Get events before program
    before_events = await get_events({
        "company_id": company_id,
        "event_date": {"$lt": join_date}
    })

    # Get events after program
    after_events = await get_events({
        "company_id": company_id,
        "event_date": {"$gte": join_date}
    })

    # Calculate metrics
    before_metrics = calculate_metrics(before_events)
    after_metrics = calculate_metrics(after_events)

    # Generate analysis with Gemini
    prompt = f"""
    Analyze the impact of the Scale AI acceleration program on {company['name']}.

    Before Program (events: {len(before_events)}):
    - Average significance score: {before_metrics['avg_score']}
    - Total funding: ${before_metrics['total_funding']}
    - Event types: {before_metrics['event_types']}

    After Program (events: {len(after_events)}):
    - Average significance score: {after_metrics['avg_score']}
    - Total funding: ${after_metrics['total_funding']}
    - Event types: {after_metrics['event_types']}

    Generate a markdown report analyzing:
    1. Growth trajectory changes
    2. Program impact on funding, partnerships, products
    3. Success metrics and milestones achieved
    4. Recommendations for continued growth
    """

    gemini = GeminiService()
    response = await gemini.model.generate_content_async(prompt)

    report = {
        "company_id": company_id,
        "report_type": "program_impact",
        "title": f"{company['name']} - Program Impact Analysis",
        "content": response.text,
        "before_metrics": before_metrics,
        "after_metrics": after_metrics,
        "generated_at": datetime.utcnow()
    }

    await save_report(report)
    return report
```

---

## Quick Start Guide

### Step 1: Set Up Backend

```bash
# Create backend directory structure
mkdir -p backend/app/{routes,services,models}
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install fastapi uvicorn pymongo motor google-generativeai pydantic pydantic-settings python-dotenv

# Create .env file
cat > .env << EOF
GEMINI_API_KEY=your_gemini_api_key
MONGODB_URI=mongodb://localhost:27017/goldeneye
EOF

# Start MongoDB
mongod --dbpath /path/to/data

# Run FastAPI server
uvicorn app.main:app --reload
```

### Step 2: Update Frontend

```bash
cd ../newdev/gemini-company-reporter\ \(1\)

# Install dependencies (if not already)
npm install

# Update .env.local
echo "VITE_API_URL=http://localhost:8000" > .env.local

# Run frontend
npm run dev
```

### Step 3: Test End-to-End

1. Open browser: `http://localhost:5173`
2. Add a new company (e.g., "Cohere")
3. Backend automatically triggers research via Gemini
4. Select timeframe (e.g., "Last 6 months")
5. Generate report
6. View events + sources

---

## Priority Order

**Week 1:**
1. ✅ Backend structure (FastAPI + MongoDB)
2. ✅ Company CRUD endpoints
3. ✅ Research service with Gemini
4. ✅ Event storage with deduplication

**Week 2:**
5. ✅ Frontend API integration (replace localStorage)
6. ✅ Timeframe selector UI
7. ✅ Report generation with date filtering
8. ✅ Event list view with filters

**Week 3:**
9. ✅ Program impact analysis
10. ✅ Report history view
11. ✅ Polish UI/UX
12. ✅ Deploy to production

---

## Success Criteria

- [ ] Companies stored in MongoDB (not localStorage)
- [ ] Add company → auto-triggers research → saves events to DB
- [ ] Reports filterable by timeframe (last 30 days, 6 months, custom)
- [ ] Events scored 0-100 and stored with citations
- [ ] Program impact report compares before/after joining Scale AI
- [ ] UI shows: company list, event timeline, report viewer
- [ ] Backend API documented with FastAPI auto-docs (`/docs`)

---

## Next Immediate Action

**Start with Phase 1.1**: Create the backend directory structure and `main.py`.

Would you like me to:
1. Generate all the backend files for you?
2. Help you set up MongoDB locally?
3. Create the API integration in your frontend?

Let me know where you'd like to start, and I'll build it step by step with you!
