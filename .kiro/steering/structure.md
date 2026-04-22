# Project Organization & Folder Structure

## Repository Overview

This is a multi-project repository containing several related AI-powered applications and frameworks:

```
/
├── Claude_Flow/                    # Claude-Flow v2.7 - Enterprise AI orchestration
├── newdev/                         # GoldenEye v2 - Main venture intelligence platform
├── sparc/                          # SPARC2 - Intelligent coding agent framework
├── Stopdevelopment - company-news-monitor/  # Legacy v1 system (archived)
├── docs/                           # Cross-project documentation
└── tests/                          # Integration tests
```

## Main Application Structure

### GoldenEye v2 Backend (`newdev/backend/`)

```
backend/
├── app/
│   ├── main.py                     # FastAPI application entry point
│   ├── core/
│   │   ├── config.py               # Settings management (Pydantic Settings)
│   │   └── database.py             # MongoDB async connection
│   ├── models/
│   │   ├── company.py              # Company Pydantic models
│   │   ├── event.py                # Event models with validation
│   │   └── report.py               # Report generation models
│   ├── routes/                     # API endpoint definitions
│   │   ├── companies.py            # Company CRUD operations
│   │   ├── events.py               # Event management endpoints
│   │   ├── reports.py              # Report generation endpoints
│   │   └── research.py             # Research trigger endpoints
│   ├── services/                   # Business logic layer
│   │   ├── database_service.py     # Database operations abstraction
│   │   ├── gemini_service.py       # Gemini AI integration
│   │   ├── research_service.py     # Research orchestration
│   │   └── report_service.py       # Report generation logic
│   └── utils/
│       └── url_resolver.py         # URL resolution utilities
├── tests/                          # Backend tests
├── requirements.txt                # Python dependencies
├── .env.example                    # Environment template
└── README.md                       # Backend documentation
```

### GoldenEye v2 Frontend (`newdev/gemini-company-reporter (1)/`)

```
frontend/
├── components/                     # React components
│   ├── ReportDisplay.tsx           # Report rendering component
│   └── DualReportDisplay.tsx       # Dual-model report comparison
├── services/                       # API client services
├── types.ts                        # TypeScript type definitions
├── App.tsx                         # Main React application
├── index.tsx                       # React entry point
├── package.json                    # Node.js dependencies
├── tsconfig.json                   # TypeScript configuration
└── vite.config.ts                  # Vite build configuration
```

### Claude-Flow (`Claude_Flow/claude-flow/`)

```
claude-flow/
├── src/                            # Source code
│   ├── cli/                        # Command-line interface
│   ├── core/                       # Core orchestration logic
│   ├── agents/                     # AI agent implementations
│   ├── memory/                     # ReasoningBank memory system
│   ├── swarm/                      # Swarm coordination
│   └── mcp/                        # Model Context Protocol tools
├── bin/                            # Executable binaries
├── docs/                           # Documentation
├── examples/                       # Usage examples
├── package.json                    # Node.js dependencies
└── README.md                       # Main documentation
```

### SPARC2 (`sparc/`)

```
sparc/
├── config/
│   ├── sparc2-config.toml          # Main SPARC2 configuration
│   └── agent-config.toml           # Agent-specific settings
├── .env.example                    # Environment template
├── claude-code-mcp-config.json     # MCP integration config
└── README.md                       # SPARC2 documentation
```

## Configuration Patterns

### Environment Files
- **`.env`** - Local development environment variables
- **`.env.example`** - Template showing required variables
- **Never commit `.env` files** - use `.gitignore`

### Configuration Files
- **`config.py`** - Pydantic Settings for Python applications
- **`tsconfig.json`** - TypeScript compiler configuration
- **`package.json`** - Node.js project metadata and scripts
- **`.toml` files** - SPARC2 agent configurations

## Data Storage Patterns

### MongoDB Collections (GoldenEye v2)
```
goldeneye_v2/
├── companies                       # Company profiles and metadata
├── events                          # Startup events and news
├── reports                         # Generated reports
└── research_runs                   # Research execution tracking
```

### SQLite Databases
```
.swarm/memory.db                    # ReasoningBank persistent memory
.hive-mind/memory.db               # Hive-mind coordination data
```

## Documentation Structure

### Cross-Project Docs (`docs/`)
- **SPARC_SPECIFICATION.md** - Technical specifications
- **SPARC_ARCHITECTURE.md** - System architecture
- **CURRENT_STATUS.md** - Project status tracking

### Project-Specific Docs
- Each major component has its own `README.md`
- API documentation auto-generated by FastAPI
- Component documentation in respective folders

## Testing Structure

```
tests/
├── frontend/                       # Frontend component tests
├── integration/                    # Cross-system integration tests
└── unit/                          # Unit tests (organized by component)
```

## Naming Conventions

### Files & Directories
- **Snake_case** for Python files (`database_service.py`)
- **PascalCase** for React components (`ReportDisplay.tsx`)
- **kebab-case** for configuration files (`sparc2-config.toml`)
- **lowercase** for directories (`newdev/backend/app/`)

### Code Conventions
- **Python**: PEP 8 style guide, async/await patterns
- **TypeScript**: Functional components, hooks pattern
- **API Endpoints**: RESTful naming (`/api/companies/{id}`)

## Import Patterns

### Python Imports
```python
# Standard library first
from datetime import datetime
from typing import Optional, List

# Third-party packages
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

# Local imports
from app.core.config import settings
from app.services.database_service import DatabaseService
```

### TypeScript Imports
```typescript
// React imports first
import React from 'react';
import { useState, useEffect } from 'react';

// Third-party libraries
import ReactMarkdown from 'react-markdown';

// Local imports
import { CompanyData } from './types';
import { apiService } from './services/api';
```

## Development Workflow

### Local Development
1. **Backend**: Start with `uvicorn app.main:app --reload`
2. **Frontend**: Start with `npm run dev`
3. **Database**: Ensure MongoDB is running locally
4. **Environment**: Copy `.env.example` to `.env` and configure

### Code Organization Principles
- **Separation of concerns**: Models, services, routes in separate modules
- **Dependency injection**: Database connections injected into services
- **Type safety**: Pydantic models for Python, TypeScript interfaces for frontend
- **Async patterns**: All I/O operations use async/await