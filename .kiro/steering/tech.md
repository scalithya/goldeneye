# Technology Stack & Build System

## Backend Technologies

### Core Framework
- **FastAPI** - Modern async Python web framework with automatic OpenAPI docs
- **Python 3.10+** - Primary backend language
- **Motor** - Async MongoDB driver for Python
- **Pydantic v2** - Data validation and settings management

### AI/ML Stack
- **Gemini API** (`google-generativeai`) - Primary AI provider with grounding capabilities
- **OpenAI API** - Secondary AI provider for specific use cases
- **LangChain/LangGraph** - Agentic framework for research orchestration
- **Claude-Flow v2.7** - Enterprise AI orchestration with MCP tools

### Database & Storage
- **MongoDB** - Primary database for companies, events, and reports
- **SQLite** - Used by ReasoningBank for persistent memory (`.swarm/memory.db`)

## Frontend Technologies

### Core Framework
- **React 19.2** with **TypeScript 5.8**
- **Vite** - Build tool and dev server
- **React DOM** - React rendering

### UI & Styling
- **Tailwind CSS** - Utility-first CSS framework
- **Shadcn/ui** - Component library (mentioned in specs)
- **React Markdown** - Markdown rendering with `remark-gfm`
- **Recharts** - Data visualization library

### Content Processing
- **DOMPurify** - HTML sanitization for security
- **rehype-raw/rehype-sanitize** - HTML processing in markdown
- **date-fns** - Date manipulation utilities

## Development Tools

### Node.js Ecosystem
- **Node.js 18+** (LTS recommended)
- **npm 9+** or pnpm for package management
- **TypeScript** for type safety

### Python Ecosystem
- **uvicorn** - ASGI server for FastAPI
- **pytest** - Testing framework with async support
- **python-dotenv** - Environment variable management

### Code Quality
- **ESLint** - JavaScript/TypeScript linting
- **Prettier** - Code formatting
- **Jest** - JavaScript testing framework

## Common Commands

### Backend Development
```bash
# Setup
cd newdev/backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Development
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
python -m app.main

# Testing
pytest
pytest --cov
```

### Frontend Development
```bash
# Setup
cd newdev/gemini-company-reporter\ \(1\)
npm install

# Development
npm run dev      # Start Vite dev server
npm run build    # Production build
npm run preview  # Preview production build
```

### Claude-Flow Operations
```bash
# Installation
npm install -g claude-flow@alpha
npx claude-flow@alpha init --force

# Memory operations
npx claude-flow@alpha memory store <key> <content> --namespace <ns> --reasoningbank
npx claude-flow@alpha memory query <query> --namespace <ns> --reasoningbank

# Swarm operations
npx claude-flow@alpha swarm "task description" --claude
npx claude-flow@alpha hive-mind spawn "project description" --claude
```

### Database Operations
```bash
# MongoDB
mongod --dbpath /path/to/data
mongosh goldeneye_v2

# View collections
show collections
db.companies.find().pretty()
db.events.find().limit(5).pretty()
```

## Architecture Patterns

### Async/Await
- All database operations use async/await pattern
- FastAPI endpoints are async by default
- Motor (async MongoDB driver) throughout backend

### API-First Design
- OpenAPI/Swagger documentation auto-generated
- RESTful endpoints with proper HTTP methods
- Pydantic models for request/response validation

### Component Architecture
- React functional components with hooks
- TypeScript interfaces for type safety
- Modular service layer in backend

### Environment Configuration
- `.env` files for local development
- Environment-specific settings via Pydantic Settings
- Docker Compose for containerized development

## Security Considerations

### Input Sanitization
- DOMPurify for HTML content sanitization
- Pydantic validation for API inputs
- rehype-sanitize for markdown processing

### API Security
- CORS configuration in FastAPI
- Input validation on all endpoints
- Secure environment variable handling

### URL Resolution
- SSRF prevention in URL resolver
- Validation of external URLs
- Timeout limits for HTTP requests