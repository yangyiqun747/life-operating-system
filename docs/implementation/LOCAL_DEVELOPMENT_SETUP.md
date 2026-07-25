# Local Development Setup

**Version:** 1.0  
**Last Updated:** 2026-07-25  
**Scope:** Project Hope local development environment setup guide

---

## Prerequisites

Before starting, ensure the following tools are installed:

| Tool | Version | Required |
|------|---------|----------|
| Python | 3.11+ | ✅ |
| Node.js | 20+ | ✅ |
| npm | bundled with Node.js | ✅ |
| Git | 2.40+ | ✅ |

### Installation Guides

**Python 3.11+**
- Windows: https://www.python.org/downloads/windows/
- macOS: `brew install python@3.11`
- Linux: `sudo apt install python3.11 python3.11-venv python3.11-dev`

**Node.js 20+**
- Windows/macOS: https://nodejs.org/en/download/
- macOS (Homebrew): `brew install node@20`
- Linux: https://github.com/nvm-sh/nvm

---

## Quick Start

### Step 1: Clone the Repository

```bash
git clone <repository-url>
cd "Life Operating System"
```

### Step 2: Backend Setup

```bash
cd backend

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows PowerShell:
venv\Scripts\Activate.ps1
# macOS/Linux:
# source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Copy environment configuration
cp .env.example .env

# Start the backend server
python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

**Backend Verification:**
- Open: http://localhost:8000
- Health check: http://localhost:8000/api/v1/health
- Swagger docs: http://localhost:8000/docs

### Step 3: Frontend Setup

Open a **new terminal window** and run:

```bash
cd frontend

# Install dependencies
npm install

# Copy environment configuration
cp .env.local.example .env.local

# Start the frontend development server
npm run dev
```

**Frontend Verification:**
- Open: http://localhost:3000
- Check that the "System Status" widget shows backend connectivity

---

## Environment Configuration

### Backend (.env)

Copy from [.env.example](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/.env.example):

```bash
# Application
APP_NAME=Project Hope
APP_VERSION=0.1.0
DEBUG=true

# Server
HOST=0.0.0.0
PORT=8000

# Frontend URL (for CORS)
FRONTEND_URL=http://localhost:3000

# Database (SQLite for development)
DATABASE_URL=sqlite+aiosqlite:///./hope_dev.db

# LLM Provider Configuration
# Options: mock (default, keyword-based, no network), deepseek (real LLM)
LLM_PROVIDER=mock
LLM_MODEL=deepseek-chat
LLM_API_KEY=your-api-key-here
LLM_BASE_URL=https://api.deepseek.com/v1

# DeepSeek tuning (only used when LLM_PROVIDER=deepseek)
LLM_TEMPERATURE=0.7
LLM_TIMEOUT_CONNECT=5.0
LLM_TIMEOUT_READ=30.0
LLM_MAX_RETRIES=2

# Runtime prompts directory
# PROMPTS_DIR=/absolute/path/to/prompts

# Limits
MAX_CONVERSATION_HISTORY=20
MAX_RESPONSE_TOKENS=1024
```

### Frontend (.env.local)

Copy from [.env.local.example](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/frontend/.env.local.example):

```bash
# Backend API URL
NEXT_PUBLIC_API_URL=http://localhost:8000
```

---

## Development Workflow

### Running Tests

**Backend Tests:**
```bash
cd backend
pytest
```

**Frontend Tests:**
```bash
cd frontend
npm test
```

### Building

**Frontend Production Build:**
```bash
cd frontend
npm run build
```

### Code Quality

**Backend Linting:**
```bash
cd backend
flake8 .
```

**Frontend Linting:**
```bash
cd frontend
npm run lint
```

---

## Troubleshooting

### Common Issues

#### 1. Port Already in Use

**Backend:**
```bash
# Find and kill process on port 8000
# Windows:
netstat -ano | findstr :8000
taskkill /PID <process-id> /F

# macOS/Linux:
lsof -ti:8000 | xargs kill -9
```

**Frontend:**
```bash
# Find and kill process on port 3000
# Windows:
netstat -ano | findstr :3000
taskkill /PID <process-id> /F

# macOS/Linux:
lsof -ti:3000 | xargs kill -9
```

#### 2. Virtual Environment Not Activated

```bash
# Windows PowerShell:
cd backend
venv\Scripts\Activate.ps1

# macOS/Linux:
cd backend
source venv/bin/activate
```

#### 3. Missing .env File

```bash
# Backend:
cd backend
cp .env.example .env

# Frontend:
cd frontend
cp .env.local.example .env.local
```

#### 4. ModuleNotFoundError

```bash
# Ensure virtual environment is activated, then:
pip install -r requirements.txt
```

#### 5. npm install Fails

```bash
# Clear npm cache and retry
npm cache clean --force
rm -rf node_modules package-lock.json
npm install
```

---

## Directory Structure

```
Life Operating System/
├── backend/                    # FastAPI backend
│   ├── api/                    # Route handlers
│   ├── engine/                 # Hope Engine (AI orchestration)
│   ├── models/                 # Data models
│   ├── db/                     # Database layer
│   ├── services/               # Business logic
│   ├── config/                 # Configuration
│   ├── evaluation/             # CQE validation
│   ├── tests/                  # Backend tests
│   ├── requirements.txt        # Python dependencies
│   ├── .env.example            # Environment template
│   └── main.py                 # Entry point
├── frontend/                   # Next.js frontend
│   ├── src/                    # Source code
│   ├── public/                 # Static assets
│   ├── package.json            # npm dependencies
│   └── .env.local.example      # Environment template
├── prompts/                    # AI prompt files
├── docs/                       # Documentation
│   ├── architecture/           # Technical architecture
│   ├── implementation/         # Implementation guides
│   ├── reviews/                # Review documents
│   └── sprints/                # Sprint reports
└── README.md                   # Project overview
```

---

## Useful Commands

| Command | Description |
|---------|-------------|
| `cd backend && python -m uvicorn main:app --reload` | Start backend with hot reload |
| `cd frontend && npm run dev` | Start frontend with hot reload |
| `cd backend && pytest` | Run all backend tests |
| `cd frontend && npm test` | Run all frontend tests |
| `cd frontend && npm run build` | Build frontend for production |
| `curl http://localhost:8000/api/v1/health` | Check backend health |

---

## IDE Recommendations

### Visual Studio Code

Recommended extensions:
- Python (Microsoft)
- TypeScript and JavaScript Language Features
- ESLint
- Prettier
- Tailwind CSS IntelliSense

### JetBrains PyCharm/WebStorm

- Python support built-in
- TypeScript support built-in
- Tailwind CSS plugin

---

## FAQ

### Q: Can I use Docker?

A: Docker support is not yet implemented. Follow the manual setup guide above.

### Q: How do I connect to a real LLM?

A: Set `LLM_PROVIDER=deepseek` in `backend/.env` and provide a valid `LLM_API_KEY`.

### Q: Where are the database files stored?

A: SQLite database is stored at `backend/hope_dev.db`.

### Q: How do I reset the database?

A: Delete `backend/hope_dev.db` and restart the backend server. The database will be recreated with default tables.