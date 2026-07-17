# Cloud-Native UEBA Security System

## Project Objective
A Cloud-Native security system that calculates a Dynamic Confidence Score for users based on behavioral logs from the CLUE-LDS dataset. The system detects anomalies (e.g., Account Hijacking, Impossible Travel) using Machine Learning and provides real-time risk mitigation in a Zero Trust Architecture.

## Architecture Structure
This repository is structured as a Monorepo containing the following components:
- `/agent`: Python-based Event Ingestor optimized for stream-processing large JSON datasets.
- `/api`: FastAPI Central Orchestrator managing Risk Scores, PostgreSQL, Redis state, and Security configurations.
- `/ml_core`: Machine Learning Logic for session reconstruction, feature engineering, and Isolation Forest training.
- `/frontend`: React + Tailwind dashboard for Risk Visualization and alert management (Fase 8).
- `/data`: Local storage ignored by git (contains `raw/` and `processed/` data).

## Setup Instructions

### 1. Infrastructure (Database & Cache)
Use Docker Compose to spin up the PostgreSQL database and Redis cache:
```bash
docker-compose up -d db redis
```

### 2. API (FastAPI Orchestrator)
Navigate to the `api` directory:
```bash
cd api
python -m venv .venv
# On Windows: .\.venv\Scripts\activate
# On Unix: source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload
```

### 3. Agent (Event Ingestor)
Navigate to the `agent` directory:
```bash
cd agent
python -m venv .venv
# Activate environment...
pip install -r requirements.txt
```

### 4. ML Core
Navigate to the `ml_core` directory:
```bash
cd ml_core
python -m venv .venv
# Activate environment...
pip install -r requirements.txt
```

### 5. Dashboard (Frontend)
The dashboard consumes the standalone Fase 7 scoring API (`app.scoring`, port
`8001`), not the main `api/app/main.py` app (port 8000, requires Supabase
credentials). Start the scoring API first:
```bash
cd api
uvicorn app.scoring.main:app --reload --port 8001
```
Then, in another terminal, set up and run the frontend:
```bash
cd frontend
cp .env.example .env   # set VITE_API_URL if the API isn't on localhost:8001
npm install
npm run dev
```

---

> [!CAUTION]
> ## Security Warning
> **NEVER commit `.bin`, `.key`, or `.env` files.**
> This repository uses hashed UIDs and HMAC-SHA256 signatures to protect identity and data integrity.
> The cryptographic keys and salts required for these operations are located inside `api/security/keys/` and are strictly ignored by `.gitignore`.
> If you are setting up this project for the first time, coordinate with your team to securely obtain these credentials via your secrets manager.
