# SEMSTER Academic Assistant

SEMSTER AI is the university assistant at `/chat`. It answers from the signed-in student's academic record and Menoufia National University course and study-plan data, with source cards for retrieved records.

## Setup from a fresh clone

Prerequisites: Bun, Python 3.12, and a provider API key. The BGE-M3 weights are not committed. On first use the backend loads `backend/rag_assets/bge-m3` when present (offline) or downloads `BAAI/bge-m3` (about 2.3 GB) from Hugging Face. Set `SEMSTER_EMBEDDING_MODEL` to a different Hub model id or a local model directory.

1. Install the JavaScript dependencies:
   ```powershell
   bun install
   ```
2. Create the Python environment and install the API and RAG dependencies:
   ```powershell
   py -3.12 -m venv backend\.venv
   .\backend\.venv\Scripts\python.exe -m pip install --upgrade pip
   .\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
   .\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-rag.txt
   ```
   `requirements-rag.txt` includes PyTorch, Transformers, sentence-transformers, scikit-learn, numpy, sqlitesearch, LangChain/LangGraph, and the other packages used by the notebook and embedding loader. The first RAG request downloads the model; Hugging Face caches it.
3. Create `.env` from `.env.example` (project root or `backend\`) and set `APINEX_API_KEY` or `OPENAI_API_KEY`. For local HTTP use `SEMSTER_SECURE_COOKIES=0`; keep the default `1` behind HTTPS. Never commit `.env`.
4. Start the API in one terminal:
   ```powershell
   .\backend\.venv\Scripts\python.exe -m uvicorn backend.university_assistant_api:app --host 127.0.0.1 --port 8000
   ```
5. Start the website in another terminal:
   ```powershell
   bun run dev -- --host 127.0.0.1 --port 8080
   ```

Open `http://127.0.0.1:8080/` to sign in. Vite forwards `/api` requests to the API on port 8000; health is `http://127.0.0.1:8000/api/health`.

## Rebuilding the RAG assets

`university_embeddings.npz` and `university_keyword_index.db` are build artifacts. To rebuild them from the 373 chunks in `backend/rag_assets/source_data`:

```powershell
.\backend\.venv\Scripts\python.exe scripts\build_rag_assets.py
```

The script embeds every `page_content` with BGE-M3 (the local `bge-m3` folder when present, otherwise the configured Hugging Face model) and rebuilds the SQLite FTS index. Use `--help` for `--limit` (small test) and other options. A full rebuild needs the model download/access and takes as long as the embedding pass.

## What it includes

- English and Arabic answers with readable headings, lists, and tables
- Right-to-left layout for Arabic answers
- Source cards linked to retrieved university records
- Student-private conversation history, with the option to delete any conversation
- Structured SQLite lookup for factual questions, hybrid keyword and semantic retrieval for descriptions, and multi-step agent coordination when needed
- Muse Spark 1.3 (`free/muse-spark-1.3`) for answer generation
- The notebook, instructions, 373 source chunks, embedding vectors, and search database stored with this project (BGE-M3 weights are downloaded on first use)
- The bilingual SEMSTER brand asset in `public/semster-logo.png`
- `SOUL.md`, a project-root assistant profile loaded into the chat prompts for questions about SEMSTER's identity and current capabilities

## University assistant files

The runtime files are in `backend/rag_assets/`:

| File | Purpose |
| --- | --- |
| `university_agentic_rag.ipynb` | University question-answering agent and retrieval tools |
| `university_assistant_instructions.py` | Agent instructions and duplicate filtering helpers |
| `university_keyword_index.db` | Read-only SQLite search index |
| `university_embeddings.npz` | Semantic-search vectors and document metadata |
| `source_data/` | Four program and study-plan JSON datasets (373 chunks) |

`bge-m3/` is optional and not committed. When present, the backend uses it offline; otherwise it downloads `BAAI/bge-m3` (or the model in `SEMSTER_EMBEDDING_MODEL`) from Hugging Face on first use. RAG Python packages are installed from `backend/requirements-rag.txt`; they are not vendored in this share. The project reads `APINEX_API_KEY` or `OPENAI_API_KEY` from its root `.env` (or `backend/.env`). Secret values are not copied into source files or the database.

## Academic records database

The project also includes a Python `sqlite3` builder and a separate academic records database in `database/`. It contains the official course and study-plan source data plus 20 clearly labeled synthetic student fixtures. The backend exposes read-only academic-record endpoints; the academic database is separate from chat history and the retrieval index.

Build or rebuild it from the project directory with:

```powershell
py -3.12 database\build_university_database.py
```

See [database/README.md](database/README.md) for the schema, source notes, example SQL queries, and API details.

## Study Assistant

SEMSTER includes a Study Assistant workspace at `/study-assistant`, opened from the expandable **Study Assistant** submenu in the main sidebar (Study Chat, My Library, Summaries, Quizzes, Exams, Study Materials, Generated Content, Video Lessons) and rendered inside the normal SEMSTER app shell. The legacy `/study-agent` address redirects to it and keeps the `?view=` parameter. Signed-in students upload their own PDF, DOCX, PPTX, XLSX, TXT, Markdown, CSV, JSON or HTML study files and choose them in **Study context**, then work with six capabilities, each with its own module and Markdown instructions under `backend/study_agent/`:

- **Tutor** - grounded step-by-step explanations with citations to the selected files and follow-up context
- **Summarizer** - full-document revision summaries (hierarchical map-reduce for long documents) saved as artifacts
- **Quiz** - interactive practice quizzes; answers are graded deterministically on the backend and attempts are saved
- **Exam** - structured exam papers with sections, marks, model answers and rubrics; objective questions are graded deterministically and open answers are evaluated by the configured Qwen model
- **Course finder** - YouTube-first course search (playlists/full courses first, then trusted learning platforms), or only the platform the student names (e.g. Coursera, Udemy, edX, in English or Arabic); results are over-fetched, filtered, deduplicated and ranked in Python so junk sites do not reach the student, using keyed Tavily/Exa when configured (`TAVILY_API_KEY` / `EXA_API_KEY`) with automatic fallback to keyless DuckDuckGo, and an explicit error when every source fails
- **Video lessons** - audio-first animated lessons: narration is synthesized first and drives the timeline (speech is never trimmed to fit a slide), bullets/steps/diagrams reveal in sync with the voice at 30 FPS with captions, progress, checkpoint questions with countdown and answer reveal, chapter markers and embedded subtitles; a durable background job renders the MP4 and marks it completed only after the stored file is decoded and validated

The Python backend reuses the existing `APINEX_API_KEY` / `OPENAI_API_KEY` for Qwen `free/qwen4-35B-A3B` at `https://api.apinex.bond/v1` with no fallback model, stores per-student data in `backend/.data/study_agent.sqlite3` (override with `SEMSTER_STUDY_DB`), uploads in `backend/.data/study_files` (override with `SEMSTER_STUDY_FILES`) and rendered media in `backend/.data/study_artifacts` (override with `SEMSTER_STUDY_ARTIFACTS`), and serves `/api/study/*`. Background ingestion and video jobs survive backend restarts. When a guest is browsing or the backend is unreachable, the workspace switches to a clearly labelled **Sample preview** with fixed browser-side sample data; it never pretends to process files or generate answers.

See [docs/study-agent/README.md](docs/study-agent/README.md) for configuration, endpoints, honest limits, tests, and the architecture and instruction docs.

## Requirements

- Windows, Bun, and Python 3.12
- Bun dependencies installed with `bun install`
- Python packages installed from `backend/requirements.txt` and `backend/requirements-rag.txt`
- Optional local `backend/rag_assets/bge-m3`; otherwise the BGE-M3 weights (about 2.3 GB) download from Hugging Face on first use
- `APINEX_API_KEY` or `OPENAI_API_KEY` in the project `.env`

## Start the application

For a new clone, follow "Setup from a fresh clone" first. Once `backend\.venv` and the JavaScript dependencies exist, start the API in one terminal:

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn backend.university_assistant_api:app --host 127.0.0.1 --port 8000
```

Start the website in another terminal:

```powershell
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

Python API and RAG dependencies are declared in `backend/requirements.txt` and `backend/requirements-rag.txt`. The backend uses the local BGE-M3 snapshot offline when present; otherwise it loads the configured Hugging Face model. The keyword index is opened read-only.
