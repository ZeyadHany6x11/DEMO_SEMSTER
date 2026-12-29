# SEMSTER Study Assistant

The Study Assistant is part of the main SEMSTER app shell at `/study-assistant`. The
main sidebar's **Study Assistant** entry expands a nested submenu (Study Chat, My
Library, Summaries, Quizzes, Exams, Study Materials, Generated Content, Video Lessons)
that switches views inside the same shell without a new tab or a second app. The legacy
`/study-agent` address redirects to `/study-assistant` and keeps its `?view=` parameter.

A signed-in student uploads their own study materials and works with six capabilities:

| Capability | What it does | Prompt file |
| --- | --- | --- |
| Tutor | Grounded explanations from the selected files, with citations and follow-up context | `backend/study_agent/prompts/tutor.md` |
| Summarizer | Full-document revision summary artifact; long documents use map-reduce over every chunk | `backend/study_agent/prompts/summarizer.md`, `summarizer_map.md`, `summarizer_reduce.md` |
| Quiz | Interactive quiz artifact; objective and short answers are graded deterministically on the backend and attempts are saved | `backend/study_agent/prompts/quiz.md` |
| Exam | Structured exam paper; objective answers are graded deterministically and open answers are evaluated by the configured Qwen model against the model answer and rubric | `backend/study_agent/prompts/exam.md` |
| Course finder | YouTube-first course search, or only the platform the student names (EN/AR); Python planning, filtering, dedupe and ranking over Tavily/Exa when configured, keyless DuckDuckGo fallback | `backend/study_agent/prompts/course_search.md` |
| Video lessons | Audio-first animated MP4 (30 FPS): synced bullet/diagram reveals, captions, checkpoints, chapters; durable background render job | `backend/study_agent/prompts/video.md` |

Each capability lives in its own Python module in `backend/study_agent/agents/`; shared
retrieval, LLM, storage, grading, worker and safety logic lives in `backend/study_agent/`.

## Running

Start both services exactly as described in the root `README.md`:

```powershell
# API
.\backend\.venv\Scripts\python.exe -m uvicorn backend.university_assistant_api:app --host 127.0.0.1 --port 8000

# Website
bun run dev -- --host 127.0.0.1 --port 8080
```

Sign in at `http://127.0.0.1:8080/` and open **Study Assistant** in the main sidebar (or
go to `http://127.0.0.1:8080/study-assistant`).

The backend Python dependencies are listed in `backend/requirements.txt` and installed in
`backend/.venv`. A missing optional RAG asset no longer blocks startup: `/api/health`
reports `rag_runtime_ready` / `rag_error`, and the Study Assistant health endpoint reports
its own model, search and video-rendering readiness.

### Configuration

No new secret names are introduced. The Study Assistant reads the same environment as
the rest of SEMSTER:

| Variable | Purpose | Default |
| --- | --- | --- |
| `APINEX_API_KEY` or `OPENAI_API_KEY` | Qwen provider key (never sent to the browser or logged) | - |
| `QWEN_API_BASE_URL` | OpenAI-compatible provider base URL | `https://api.apinex.bond/v1` |
| `QWEN_MODEL` | Model name only; there is no fallback model | `free/qwen4-35B-A3B` |
| `TAVILY_API_KEY` or `EXA_API_KEY` | Optional keyed web search for the course finder | - (keyless search used) |
| `SEMSTER_STUDY_DB` | SQLite database for files, conversations, artifacts, jobs, attempts and progress | `backend/.data/study_agent.sqlite3` |
| `SEMSTER_STUDY_FILES` | Directory for uploaded files | `backend/.data/study_files` |
| `SEMSTER_STUDY_ARTIFACTS` | Directory for rendered video artifacts | `backend/.data/study_artifacts` |
| `SEMSTER_STUDY_MAX_UPLOAD_BYTES` | Maximum upload size per file | `26214400` (25 MB) |

Optional offline helpers reuse the existing BGE-M3 snapshot in
`backend/rag_assets/bge-m3` and the vendored packages in `backend/rag_vendor`. If the
model cannot be loaded, retrieval falls back to keyword search and reports
`embeddings_available: false` in the health endpoint.

### Honest limits

- Model answers are generated only through the configured Qwen endpoint/model. If the
  provider fails, is rate-limited or returns malformed output, the API reports the
  failure instead of pretending the feature worked; there is no fallback model.
- Chat and artifacts are grounded in text extracted from the student's selected ready
  files. When there is not enough relevant text, the agent says so instead of inventing
  content.
- The course finder plans the search in Python (topic, platform, language, free/level),
  prioritizes YouTube playlists/full courses by default, restricts to the named platform
  when the student asks for one (e.g. "on Coursera", "على كورسيرا"), and filters/ranks/
  deduplicates over-fetched results before listing only URLs real providers returned.
  Tavily/Exa are used when `TAVILY_API_KEY` / `EXA_API_KEY` are set, with automatic
  fallback to keyless DuckDuckGo on error or empty results; if every source fails it
  returns an explicit error. Raw study-file content is never sent to search providers.
- Long summaries use hierarchical map-reduce (map batches of ~12k characters, reduce
  recursively) so the whole document is covered; the artifact metadata records the mode,
  chunk/batch counts and model call count.
- Video lessons are audio-first: narration (`edge-tts`, one consistent voice per lesson,
  cleaned spoken text, sentence pauses, loudness normalization) is synthesized first and
  its real duration drives each scene, so speech is never cut off or padded with dead
  silence. Visual states (bullets, steps, flow, equation, code, table, summary,
  checkpoint countdown/answer reveal) reveal in sync with the narration at 30 FPS with
  crossfades, burned-in captions, embedded subtitles and chapter markers; checkpoint and
  caption data are also stored in artifact metadata for the player. The artifact is marked
  completed only after ffmpeg decodes the stored MP4 successfully; if speech synthesis
  fails the render records `audio_mode` honestly instead of pretending. Rendering
  failures are persisted and shown with the actual error.
- Background ingestion and video jobs are persisted in SQLite (with a private artifact
  storage path) and recovered safely when the backend restarts.
- Quiz and exam attempts are owner-scoped and saved in `study_attempts`. Objective
  questions are graded deterministically on the backend; open exam answers are evaluated
  by the configured Qwen model. If the model cannot evaluate them, objective marks are
  saved with status `partial` and the pending questions are listed.
- Image OCR is not configured; images can be stored but only text-based formats yield
  extracted text (`Image OCR is not configured`).
- Voice input in the composer, answer streaming and teacher-style tool calling are not
  relied on; the workspace uses reliable non-streaming requests answered by the backend.

### Sample preview mode

The workspace never fabricates processing. When a guest session is active (preview only)
or the Python backend is unreachable, the UI switches to a clearly labelled
**Sample preview** with fixed browser-side sample files, chat, progress and artifacts.
Every sample message, artifact and count is marked "Sample preview" / "Sample". Sample
quiz and exam self-checks stay browser-only and are labelled as preview-only; nothing is
sent to the model. When the backend is reachable, the health endpoint decides whether the
model key is configured and the UI shows the matching notice.

## API overview

All routes are mounted under `/api/study`. Identity comes from the backend session
cookie (or the guest header for read-only guest endpoints, which cannot upload or create
data). Mutations require a signed-in student; every query is owner-scoped.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/study/health` | Model, embeddings, web-search provider and video-render readiness |
| `GET` | `/api/study/files` | List the student's files |
| `POST` | `/api/study/files?filename=.` | Upload raw bytes (max 25 MB) and queue durable processing |
| `GET` | `/api/study/files/{id}` / `/status` | Fetch status for polling |
| `PATCH` | `/api/study/files/{id}` | Rename a file or move it between collections |
| `DELETE` | `/api/study/files/{id}` | Delete a file, its stored upload and extracted text |
| `POST` | `/api/study/files/{id}/retry-processing` | Retry failed extraction |
| `GET` | `/api/study/files/{id}/content` | Download the original upload |
| `GET` / `POST` / `DELETE` | `/api/study/collections[/{id}]` | Organise files (deleting a collection keeps files) |
| `GET` / `POST` | `/api/study/conversations` | Create and manage conversations |
| `POST` | `/api/study/conversations/{id}/messages` | Send a message and receive the answer, citations, tool info, steps and artifact |
| `GET` / `DELETE` | `/api/study/artifacts[/{id}]` | List, inspect or delete saved artifacts |
| `POST` | `/api/study/artifacts/{id}/quiz/grade` | Grade a quiz deterministically and save an attempt |
| `POST` | `/api/study/artifacts/{id}/exam/evaluate` | Grade objective answers and evaluate open answers with the configured model; saves an attempt |
| `GET` | `/api/study/artifacts/{id}/attempts/latest?kind=quiz\|exam` | Latest saved attempt for an artifact |
| `GET` | `/api/study/artifacts/{id}/media` | Owner-scoped download of a completed rendered MP4 |
| `GET` | `/api/study/progress?file_id=.` | Topic coverage for a material |
| `GET` | `/api/study/jobs/{id}` / `POST ./cancel` | Inspect or cancel queued jobs (e.g. video rendering) |

## Tests

```powershell
# Frontend (sample preview, grading helpers, routing, Study Assistant routes)
bun run test

# Backend Study Assistant unit tests
.\backend\.venv\Scripts\python.exe -m unittest backend.study_agent.tests.test_study_agent
```
