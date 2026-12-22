# SEMSTER Study Agent

The Study Agent is a full-screen study workspace at `/study-agent` where a signed-in
student uploads their own study materials and works with six focused agents:

| Agent | Capability | Prompt file |
| --- | --- | --- |
| Tutor | Explains a concept from the selected files in structured steps | `backend/study_agent/prompts/tutor.md` |
| Summarizer | Creates a grounded revision summary artifact | `backend/study_agent/prompts/summarizer.md` |
| Quiz | Builds an interactive multiple-choice, true/false or short-answer quiz | `backend/study_agent/prompts/quiz.md` |
| Exam | Builds a structured mock exam with sections, marks, model answers and rubrics | `backend/study_agent/prompts/exam.md` |
| Course finder | Finds related courses through a configured web search provider only | `backend/study_agent/prompts/course_search.md` |
| Video planner | Produces a lesson script and scene plan (never renders a video) | `backend/study_agent/prompts/video.md` |

Each agent lives in its own Python module in `backend/study_agent/agents/`; shared
retrieval, LLM, storage and safety logic lives in `backend/study_agent/`. All model
instructions are Markdown files under `backend/study_agent/prompts/` plus the shared
`system.md`.

See:

- [`ARCHITECTURE.md`](ARCHITECTURE.md) – backend, frontend and data flow.
- [`AGENT_INSTRUCTIONS.md`](AGENT_INSTRUCTIONS.md) – every prompt file, how it is loaded and the grounding rules.
- [`UI_REFERENCE.md`](UI_REFERENCE.md) – how the workspace maps to `reference/study-agent-dashboard.png`.
- [`specification.md`](specification.md) – the product and technical specification.

## Running the Study Agent

The Study Agent runs inside the existing SEMSTER backend. Start both services exactly as
described in the root `README.md`:

```powershell
# API
.\backend\.venv\Scripts\python.exe -m uvicorn backend.university_assistant_api:app --host 127.0.0.1 --port 8000

# Website
bun run dev -- --host 127.0.0.1 --port 8080
```

Sign in at `http://127.0.0.1:8080/` and open **Study Agent** in the sidebar (or go to
`http://127.0.0.1:8080/study-agent`).

### Configuration

No new secret names are introduced. The Study Agent reads the same environment as the
rest of SEMSTER:

| Variable | Purpose | Default |
| --- | --- | --- |
| `APINEX_API_KEY` or `OPENAI_API_KEY` | Qwen provider key (never sent to the browser or logged) | — |
| `QWEN_API_BASE_URL` | OpenAI-compatible provider base URL | `https://api.apinex.bond/v1` |
| `QWEN_MODEL` | Model name only; there is no fallback model | `free/qwen4-35B-A3B` |
| `TAVILY_API_KEY` or `EXA_API_KEY` | Enables verified web search for the course finder | — |
| `SEMSTER_STUDY_DB` | SQLite database for files, conversations, artifacts and progress | `backend/.data/study_agent.sqlite3` |
| `SEMSTER_STUDY_FILES` | Directory for uploaded files | `backend/.data/study_files` |
| `SEMSTER_STUDY_MAX_UPLOAD_BYTES` | Maximum upload size per file | `26214400` (25 MB) |

Optional offline helpers reuse the existing BGE-M3 snapshot in
`backend/rag_assets/bge-m3` and the vendored packages in `backend/rag_vendor`. If the
model cannot be loaded, retrieval falls back to keyword search and reports
`embeddings_available: false` in the health endpoint.

### Honest limits

- Chat and artifacts are generated only from text extracted from the student's selected
  ready files. When there is not enough relevant text, the agent says so instead of
  inventing content.
- The course finder requires `TAVILY_API_KEY` or `EXA_API_KEY`. Without a key it states
  that web search is not configured and returns no links.
- Video generation on-demand is **not configured**. The video planner returns a script,
  scene breakdown and on-screen text only, marked `render_state: "not_rendered"`.
- Image OCR is not configured; images are stored but only text-based formats yield
  extracted text.
- Open exam questions are not auto-graded; the paper shows a model answer and rubric for
  self-assessment.

### Sample preview mode

The workspace never fabricates processing. When a guest session is active (preview only)
or the Python backend is unreachable, the UI switches to a clearly labelled
**Sample preview** with fixed browser-side sample files, chat, progress and artifacts.
Every sample message, artifact and count is marked "Sample preview" / "Sample". When the
backend is reachable, the health endpoint decides whether the model key is configured
and the UI shows the matching notice.

## API overview

All routes are mounted under `/api/study` and require a signed-in student (`_require_student`).
Guests are identified for read-only demonstration only; mutations require sign-in.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/study/health` | Model, embeddings and web-search readiness |
| `GET` | `/api/study/files` | List the student's files |
| `POST` | `/api/study/files?filename=…` | Upload raw bytes (max 25 MB) and queue processing |
| `GET` | `/api/study/files/{id}` / `/status` | Fetch status for polling |
| `PATCH` | `/api/study/files/{id}` | Rename a file or move it between collections |
| `DELETE` | `/api/study/files/{id}` | Delete a file, its stored upload and extracted text |
| `POST` | `/api/study/files/{id}/retry-processing` | Retry failed extraction |
| `GET` | `/api/study/files/{id}/content` | Download the original upload |
| `GET` / `POST` / `DELETE` | `/api/study/collections[/{id}]` | Organise files (deleting a collection keeps files) |
| `GET` / `POST` | `/api/study/conversations` | Create and manage conversations |
| `POST` | `/api/study/conversations/{id}/messages` | Send a message and receive the answer, tool info, steps and artifact |
| `GET` / `DELETE` | `/api/study/artifacts[/{id}]` | List or delete saved artifacts |
| `GET` | `/api/study/progress?file_id=…` | Topic coverage for a material |
| `GET` | `/api/study/jobs/{id}` / `POST …/cancel` | Inspect or cancel queued jobs (e.g. video plans) |

## Tests

```powershell
# Frontend (sample preview, grading helpers, routing)
bun run test

# Backend Study Agent unit tests
.\backend\.venv\Scripts\python.exe -m unittest backend.study_agent.tests.test_study_agent
```
