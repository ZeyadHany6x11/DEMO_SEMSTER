# SEMSTER Academic Assistant

SEMSTER is an English and Arabic academic assistant for Menoufia National University’s Faculty of Computers and Artificial Intelligence. It answers from the university course and study-plan records and, after student sign-in, that student’s own synthetic academic record.

## Features

- Student dashboard, first-login password change, and private conversation history with conversation deletion
- Structured SQLite lookup for factual questions, Hybrid retrieval for descriptive questions, and Agentic RAG for questions requiring multiple coordinated lookups
- One evidence-grounded answer-generation path for retrieved records; Fast, Balanced, and Deep change answer detail without changing retrieval
- Arabic and English chat with cited source cards
- Synthetic student database with 20 fictional test records

## GitHub share contents

This folder keeps the application source, lockfiles, project documentation, evaluation reports, source datasets, compact semantic vectors and keyword index, and the SQLite academic database. The student data is synthetic test data.

Large or local-only files are intentionally excluded:

- `node_modules/`, Python virtual environments, and the copied `backend/rag_vendor/` package bundle
- The local `backend/rag_assets/bge-m3/` model snapshot (about 2.27 GB)
- `.env` credentials, chat history, request logs, SQLite WAL/SHM sidecars, caches, scratch files, and build output

This is a source-and-data package, not an offline-ready bundle. Hybrid semantic retrieval and the full Agentic RAG runtime require compatible RAG dependencies and a local BGE-M3 snapshot at `backend/rag_assets/bge-m3`. The app does not fetch model files automatically.

## Requirements

- Windows, Bun, and Python 3.12
- An APINEX API key for Muse Spark 1.3
- The BGE-M3 model snapshot placed in `backend/rag_assets/bge-m3` for Hybrid semantic search and full RAG readiness

## Setup on Windows

From the project folder, install the frontend and Python packages:

```powershell
bun install
py -3.12 -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r backend\requirements-rag.txt
Copy-Item .env.example .env
```

Edit `.env` and replace the `APINEX_API_KEY` placeholder with your own key. Never upload `.env`.

Obtain the BAAI/bge-m3 model snapshot separately and put its files in `backend/rag_assets/bge-m3`. The model is excluded from this share folder and is not downloaded at startup.

Start the backend in one PowerShell terminal:

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn backend.university_assistant_api:app --host 127.0.0.1 --port 8000
```

Start the frontend in another terminal:

```powershell
bun run dev -- --host 127.0.0.1 --port 8080
```

Open `http://127.0.0.1:8080/`. The backend health endpoint is `http://127.0.0.1:8000/api/health`.

## Student test accounts

The included database contains fictional students only. For first sign-in, use a student ID as both the username and initial password; the portal then requires a password change. See [database/README.md](database/README.md) for sample accounts, schema, and source-data notes.

The academic database can be rebuilt from the included source files with:

```powershell
py -3.12 database\build_university_database.py
```

## Evaluation

Routing and retrieval evaluation reports are in `reports/`. To run the evaluation scripts, use `bun run evaluate:routing` or `bun run evaluate:rag`. Provider-backed evaluation uses APINEX requests and remains subject to the provider account’s rate limit.
