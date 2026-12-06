# Urban Company — AI-Powered Customer Discovery Engine

Product discovery & customer intelligence platform designed around Urban Company's North Star objective:

> **Increase the percentage of customers who book another service within 90 days of completing a previous booking.**

## Architecture

- **Backend (`backend/`)**: FastAPI, SQLAlchemy (SQLite default / PostgreSQL compatible), APScheduler, scikit-learn (TF-IDF + KMeans + Cosine Similarity), OpenAI API (`gpt-4o-mini` + `text-embedding-3-small`) with an evidence-grounded Local NLP & RAG fallback when no OpenAI key is configured.
- **Frontend (`frontend/`)**: React 18, TypeScript, Vite, Tailwind CSS, Recharts, Lucide Icons.

## Running Locally

### 1. Backend
```bash
cd backend
cp .env.example .env   # Optional: set OPENAI_API_KEY
.venv/bin/uvicorn app.main:app --reload --port 8000
```

### 2. Frontend
```bash
cd frontend
npm run dev
```

Open `http://localhost:5173`.

## Data Integrity & Mode Separation

- **Real Mode (`mode=real`)**: Only contains records fetched from live public sources (`Sync`) or uploaded via CSV/Excel/JSON (`Data Sources`). Restricted sources (e.g. login-gated Facebook/LinkedIn) are honestly marked `restricted` and never fabricated.
- **Demo Mode (`mode=synthetic`)**: Clearly labeled synthetic sample records isolated via `is_synthetic=True` so PMs can explore the complete workflow immediately without mixing synthetic records into real customer data.
