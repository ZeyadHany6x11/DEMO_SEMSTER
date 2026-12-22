# SEMSTER Academic Assistant

SEMSTER AI is the university assistant at `/chat`. It answers from the signed-in student's academic record and Menoufia National University course and study-plan data, with source cards for retrieved records.

## What it includes

- English and Arabic answers with readable headings, lists, and tables
- Right-to-left layout for Arabic answers
- Source cards linked to retrieved university records
- Student-private conversation history, with the option to delete any conversation
- Structured SQLite lookup for factual questions, hybrid keyword and semantic retrieval for descriptions, and multi-step agent coordination when needed
- Muse Spark 1.3 (`free/muse-spark-1.3`) for answer generation
- The notebook, instructions, datasets, embedding vectors, and search database stored with this project
- The bilingual SEMSTER brand asset in `public/semster-logo.png`
- `SOUL.md`, a project-root assistant profile loaded into the chat prompts for questions about SEMSTER's identity and current capabilities

## Operations research companion

SEMSTER also includes a standalone Python planning interface that applies OR-Tools CP-SAT to unfinished study-plan courses. It schedules courses across future semesters, respects prerequisite order and a credit-hour limit, and provides an English project report with a separate mathematical model. See [the Operations Research Lab](or_optimization/README.md) for setup and run instructions.

## University assistant files

The runtime files are in `backend/rag_assets/`:

| File | Purpose |
| --- | --- |
| `university_agentic_rag.ipynb` | University question-answering agent and retrieval tools |
| `university_assistant_instructions.py` | Agent instructions and duplicate filtering helpers |
| `university_keyword_index.db` | Read-only SQLite search index |
| `university_embeddings.npz` | Semantic-search vectors and document metadata |
| `bge-m3/` | Local BAAI/bge-m3 model files used in offline mode |
| `source_data/` | Four program and study-plan JSON datasets |

The RAG Python dependencies are bundled locally in `backend/rag_vendor`, copied from the already-installed environment without downloading packages. The existing BGE-M3 snapshot is copied into `backend/rag_assets/bge-m3`. The runtime loads that project-local model with offline mode enabled and does not download model weights. The project reads `APINEX_API_KEY` or `OPENAI_API_KEY` from its root `.env` (or `backend/.env`). Secret values are not copied into source files or the database.

## Academic records database

The project also includes a Python `sqlite3` builder and a separate academic records database in `database/`. It contains the official course and study-plan source data plus 20 clearly labeled synthetic student fixtures. The backend exposes read-only academic-record endpoints; the academic database is separate from chat history and the retrieval index.

Build or rebuild it from the project directory with:

```powershell
py -3.12 database\build_university_database.py
```

See [database/README.md](database/README.md) for the schema, source notes, example SQL queries, and API details.

## Study Agent

SEMSTER also includes a Study Agent workspace at `/study-agent` (available from the sidebar). Signed-in students upload their own PDF, DOCX, PPTX, XLSX, TXT, Markdown, CSV, JSON or HTML study files and choose them in **Study context**, then work with six separate agents, each with its own module and Markdown instructions under `backend/study_agent/`:

- **Tutor** — structured, step-by-step explanations with optional equations, a key takeaway and source citations
- **Summarizer** — revision summaries saved as artifacts
- **Quiz** — interactive practice quizzes graded in the browser
- **Exam** — structured exam papers with sections, marks, model answers and rubrics
- **Course finder** — verified external course recommendations only through a configured web search provider
- **Video planner** — lesson scripts and scene plans (video rendering is not configured)

The Python backend reuses the existing `APINEX_API_KEY` / `OPENAI_API_KEY` for Qwen `free/qwen4-35B-A3B` at `https://api.apinex.bond/v1` with no fallback model, stores per-student data in `backend/.data/study_agent.sqlite3` (override with `SEMSTER_STUDY_DB`) and uploads in `backend/.data/study_files` (override with `SEMSTER_STUDY_FILES`), and serves `/api/study/*`. Web search requires `TAVILY_API_KEY` or `EXA_API_KEY`. When a guest is browsing or the backend is unreachable, the workspace switches to a clearly labelled **Sample preview** with fixed browser-side sample data; it never pretends to process files or generate answers.

See [docs/study-agent/README.md](docs/study-agent/README.md) for configuration, endpoints, honest limits, tests, and the architecture and instruction docs.

## Requirements

- Windows, Bun, and Python 3.12
- The local RAG package bundle in `backend/rag_vendor`
- The local `backend/rag_assets/bge-m3` model directory
- `APINEX_API_KEY` or `OPENAI_API_KEY` in the project `.env`

No RAG packages or model weights are downloaded when the backend starts. The package files and model snapshot are already inside this project folder.

## Start the application

This SEMSTER checkout already has its backend environment and local RAG files. To run it, use the existing `backend/.venv` commands below; you do not need to reinstall or download the RAG packages or model.

For a fresh copy where `backend/.venv` does not exist, create the API environment and install its small web-service requirements once:

```powershell
py -3.12 -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

Start the API in one terminal:

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn backend.university_assistant_api:app --host 127.0.0.1 --port 8000
```

Start the website in another terminal:

```powershell
bun install
bun run dev -- --host 127.0.0.1 --port 8080
```

Open `http://127.0.0.1:8080/` to sign in. Vite forwards `/api` requests to the local API on port 8000. The health endpoint is `http://127.0.0.1:8000/api/health`.

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Check API and model readiness |
| `POST` | `/api/chat` | Ask a question and save the answer |
| `GET` | `/api/sessions` | List conversations |
| `GET` | `/api/sessions/{session_id}` | Load a conversation |
| `DELETE` | `/api/sessions/{session_id}` | Permanently delete a conversation and its messages |
| `GET` | `/api/academic/programs` | List programs and catalog counts |
| `POST` | `/api/academic/auth/login` | Sign in with student ID as the initial username and password |
| `POST` | `/api/academic/auth/logout` | Revoke the current session and clear its cookie |
| `POST` | `/api/academic/auth/change-password` | Set a new password after first sign-in |
| `GET` | `/api/academic/me` | Load the authenticated student's own dashboard record |
| `GET` | `/api/academic/students/{student_id}` | Read the authenticated student's own academic record |
| `GET` | `/api/admin/request-log/latency` | View successful chat latency by route (local or admin only) |
| `GET` | `/api/admin/request-log.csv` | Export privacy-minimal chat request logs (local or admin only) |

On first sign-in, enter the chosen student ID in both fields. The portal requires a new password before loading the dashboard. Example test account: `SYN-DS-004` / `SYN-DS-004`. See [database/README.md](database/README.md) for other sample accounts and scenarios.

Conversation history is stored locally in `backend/.data/chat_history.sqlite3`. Set `SEMSTER_CHAT_DB` to choose another path. Deletion removes that session from the browser history and the API database.

Student access uses an eight-hour HTTP-only `semster_session` cookie; the token is not stored in browser local storage. For local HTTP development, the project `.env` sets `SEMSTER_SECURE_COOKIES=0`. Keep it at the secure default (`1`) behind HTTPS. The API limits login attempts to 5 per IP-and-username per 10 minutes and chat to 30 messages per student per minute. These local limits do not change APInex's separate account quota (the free tier currently states 15 requests/minute shared across its API keys); Agentic RAG may use more than one provider request per question. See [SECURITY.md](SECURITY.md).

## Evaluation and operations

Add `meta_json` to an existing chat database, if needed, with the idempotent migration:

```powershell
.\backend\.venv\Scripts\python.exe -m backend.migrations.001_add_meta_json
```

Run the routing-aware evaluation (170 labeled cases, with APInex calls spaced by five seconds):

```powershell
bun run evaluate:routing
```

The results are written to `reports/academic-routing-evaluation.json`. The local request log records route and response latency without question text. On the same computer, inspect its route aggregates at `http://127.0.0.1:8000/api/admin/request-log/latency` or download `http://127.0.0.1:8000/api/admin/request-log.csv`.

The evaluator reports local routing, language, deterministic refusal, and privacy-route checks separately from APInex-backed retrieval and citation metrics. If APInex rejects the configured credentials or model access, the report marks those provider-dependent metrics as unavailable instead of recording invented scores. APInex controls its own account quota: the free tier states 15 requests per minute shared across the account's API keys. The five-second spacing only paces this evaluator's calls; it does not change or reserve the provider quota.

## Checks

```powershell
bun run test
bun run lint
bun run build
```

Python API and RAG dependencies are declared separately. The assistant loads its embedding model in offline mode and opens its copied search database read-only.
