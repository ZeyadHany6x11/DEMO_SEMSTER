# Study Assistant architecture

The Study Assistant is split into a browser-agnostic Python backend and a TanStack Start
frontend that renders inside the main SEMSTER `AppShell`. Every capability is isolated
in its own module so a new capability can be added without touching the others, and every
prompt is a Markdown file so instructions can be reviewed and edited outside the Python
code. The browser never contains agent intelligence; it only talks to `/api/study/*`.

## Backend (`backend/study_agent/`)

```
backend/study_agent/
├── config.py          Environment, paths, supported formats, secret redaction
├── llm.py             Qwen chat model via LangChain or same-endpoint stdlib fallback
├── prompts.py         Markdown prompt loader + renderer
├── prompts/
│   ├── system.md      Shared safety / grounding / style rules for every agent
│   ├── tutor.md
│   ├── summarizer.md
│   ├── summarizer_map.md
│   ├── summarizer_reduce.md
│   ├── quiz.md
│   ├── exam.md
│   ├── course_search.md
│   └── video.md
├── schemas.py         Pydantic request/response models (mirror of frontend types)
├── store.py           Per-student SQLite persistence (owner-scoped queries, attempts)
├── ingestion.py       Text extraction + structure-aware chunking
├── embeddings.py      Optional local BGE-M3 embeddings (offline, lazy)
├── retrieval.py       Hybrid semantic + keyword search with owner filter
├── grading.py         Deterministic quiz/objective grading + model-evaluated open answers
├── video_render.py    Slide frames, edge-tts narration, imageio-ffmpeg MP4 + validation
├── worker.py          Durable SQLite-backed StudyWorker (ingestion + video jobs)
├── orchestrator.py    LangGraph workflow + intent routing
├── api.py             FastAPI router mounted at /api/study
├── agents/
│   ├── base.py        Shared AgentContext, model call, JSON parsing, grounding guard
│   ├── routing.py     Rule-based intent classification, duration and count parsing
│   ├── tutor.py       Structured explanation (steps, equation, takeaway)
│   ├── summarizer.py  Single-pass or hierarchical map-reduce summary artifact
│   ├── quiz.py        Interactive quiz artifact
│   ├── exam.py        Structured exam paper artifact
│   ├── course_search.py  Formatted results from real web search
│   ├── web_search.py  Tavily/Exa adapters + keyless DuckDuckGo/Wikipedia/OpenAlex
│   └── video.py       Scripted lesson plan artifact; queues real MP4 rendering
└── tests/test_study_agent.py
```

### Request flow

1. `api.py` authenticates the student (session cookie or guest header for read-only
   access), validates the request and loads the conversation.
2. `orchestrator.resolve_intent` chooses the agent from the optional `agent_hint` or the
   deterministic keyword rules in `agents/routing.py`.
3. The LangGraph state graph (`_compiled_graph`) runs a retrieve → generate →
   persist sequence (or the same steps sequentially if LangGraph is unavailable).
4. The chosen agent builds its prompt from its Markdown file(s) plus the shared
   `system.md`, retrieved owner-scoped context, file metadata and recent history, then
   calls the single configured Qwen model through `llm.py`.
5. The output is persisted (message, artifact, progress, citations). For video plans the
   artifact is created first, a `video_render` job is persisted, and only then does the
   durable `StudyWorker` enqueue/recover the background render.

### Shared rules

- **Ownership:** every SQL query filters by the authenticated student's owner key.
  Files, retrieval, artifacts, attempts, media and conversations can never cross students.
- **No fallback model:** `QWEN_MODEL` (default `free/qwen4-35B-A3B` at
  `https://api.apinex.bond/v1`) is the only model and provider. If the key is missing or
  the provider fails (including HTTP 429 rate limits), the agent returns an explicit
  error instead of silently switching models or fabricating a reply.
- **No fabricated processing:** `agents/base.py#ensure_grounded_or_refuse` stops an
  agent that has no relevant context; every unavailable path returns an explicit message.
- **Verified web search:** `agents/web_search.py` uses Tavily or Exa when
  `TAVILY_API_KEY` / `EXA_API_KEY` is configured; otherwise it queries keyless
  DuckDuckGo Lite, Wikipedia and OpenAlex, keeps real URLs and attributes each provider.
  When all providers fail it raises a real error. Nothing is invented.
- **Full-document summaries:** `agents/summarizer.py` maps over batches of ~12k
  characters covering every ordered chunk and recursively reduces notes until the final
  summary fits. Metadata records mode, chunks, batches, chars and model calls.
- **Grading:** `grading.py` grades quiz questions and objective exam questions
  deterministically; open exam answers are evaluated by the configured Qwen model in JSON
  mode against the model answer and rubric. Attempts are saved in `study_attempts`
  (owner-scoped). If the model cannot evaluate open answers, objective marks are saved
  with status `partial` and the pending question IDs.
- **Video rendering:** `video.py` stores a `video_plan` artifact with
  `render_state: "queued"`. `video_render.py` draws slides with Pillow, synthesizes
  narration with `edge-tts` (ar-EG/en-US voices; falls back to silent audio and records
  `audio_mode` honestly if TTS fails), encodes H.264/AAC MP4 via bundled imageio-ffmpeg
  and validates the result before marking the job and artifact completed. Failures are
  persisted with the actual error.
- **Durable jobs:** `worker.py` is a single daemon SQLite-backed worker with startup
  recovery and periodic scanning. Queued jobs persist before enqueue, and unfinished
  ingestion/video jobs are recovered after a restart.
- **Secrets:** keys are read from the environment, redacted from error summaries with
  `config.redact`, and never returned by `/api/study/health`.

### Storage

- SQLite database at `backend/.data/study_agent.sqlite3` (override with
  `SEMSTER_STUDY_DB`) with tables for files, chunks, collections, conversations,
  messages, artifacts, attempts, progress and jobs.
- Uploaded files at `backend/.data/study_files` (override with `SEMSTER_STUDY_FILES`).
- Rendered videos at `backend/.data/study_artifacts` (override with
  `SEMSTER_STUDY_ARTIFACTS`), referenced only by an owner-scoped artifact storage key and
  served through the authenticated `/api/study/artifacts/{id}/media` route.
- Embeddings reuse the local BGE-M3 snapshot when loadable; otherwise chunks are stored
  without vectors and retrieval uses keyword scoring.

## Frontend

```
src/lib/study-agent/
├── types.ts        Shared frontend types (mirror of schemas.py)
├── sample.ts       Labelled sample files, progress, messages, artifacts and quick actions
├── api.ts          Typed fetch client for /api/study/* with unreachable detection
├── demo-agent.ts   Sample-preview responder (used only when live is unavailable)
├── grading.ts      Deterministic preview grading helpers + shared answer checks
├── navigation.ts   Study Assistant submenu definitions and view validation
└── store.ts        useStudyWorkspace external store + session/mode management

src/components/semster/study-agent/
├── StudyAgentWorkspace.tsx   Workspace rendered inside AppShell with nested views
├── StudyAgentHeader.tsx      Title, mode badge, capability menu, New Chat
├── StudyChat.tsx             Context strip, messages, welcome state, typing indicator
├── StudyMessageItem.tsx      User bubble / assistant card, steps, equation, takeaway
├── BackpropDiagram.tsx       Neural-network diagram (only for backpropagation answers)
├── StudyMarkdown.tsx         Dependency-free safe Markdown renderer
├── StudyArtifactCard.tsx     Dispatcher for summary / quiz / exam / video / courses
├── StudyQuizCard.tsx         Interactive quiz; backend grading in live mode
├── StudyExamCard.tsx         Exam paper; backend evaluation + feedback in live mode
├── StudyVideoPlanCard.tsx    Render status, MP4 player/download, script and scenes
├── StudyCourseResultsCard.tsx Verified results with provider attribution
├── StudySummaryCard.tsx      Summary artifact card
├── StudyContextPanel.tsx     Selected files, library rows, add/rename/move/delete
├── StudyProgressPanel.tsx    Progress ring + topic list
├── StudyFileEditDialog.tsx   Shared rename/move/delete confirmation modal
├── StudyQuickActions.tsx     Quick-action chips
├── StudyComposer.tsx         Composer with attachment upload
├── useStudyUpload.ts         Shared upload hook and accepted file types
├── shared.tsx                FileTypeBadge, ProgressRing, StudyBadge
└── views/                    Home, Library, Work, Collections, Progress, Calendar, Settings

src/routes/study-assistant.tsx  /study-assistant route inside AppShell
src/routes/study-agent.tsx      Legacy alias redirecting to /study-assistant?view=...
src/components/semster/AppShell.tsx  Main sidebar with expandable Study Assistant submenu
```

The old standalone Study Agent shell and its separate sidebar/header were removed. All
Study Assistant views render inside `AppShell` through internal routing with the main
SEMSTER sidebar and header intact.

### Mode resolution

`store.ts` calls `GET /api/study/health` after the session is known:

- **Guest session** → `preview` mode (`previewReason: "guest"`): sample data only,
  mutations are disabled or local with an explanation.
- **Signed-in + backend reachable** → `live` mode. If `llm_configured` is false a warning
  strip explains that the model key is missing; if `llm_available` is false another strip
  reports the provider could not be reached.
- **Signed-in + backend unreachable** → `preview` mode (`previewReason: "unreachable"`)
  with a "Retry backend connection" action.

Sample preview state is persisted per session key in localStorage so browser-only demo
edits survive reloads; live state comes from the backend. While ingestion jobs or video
renders are pending, the store polls files and artifacts and reconciles artifact data
embedded in existing messages so render progress and results update in place.

### Uploads

Uploads send the raw request body to `POST /api/study/files?filename=.` with the file's
MIME type. This avoids a multipart dependency. After upload the store polls
`GET /api/study/files/{id}/status` until the file is `READY`,
`PARTIALLY_PROCESSED` or `FAILED`, and supports renaming, moving, retrying and deleting
through the shared edit dialog.

## Adding a new agent

1. Add `backend/study_agent/prompts/<name>.md` with the task instructions.
2. Add `backend/study_agent/agents/<name>.py` exposing `run(ctx: AgentContext) -> AgentOutput`.
3. Register it in `agents/__init__.py`, `agents/routing.py` and `orchestrator.py`.
4. Add a Pydantic output shape if it produces an artifact, and a renderer component in
   `src/components/semster/study-agent/` wired into `StudyArtifactCard.tsx`.
5. Add the agent id/label/placeholder to `STUDY_AGENTS` in `src/lib/study-agent/types.ts`.
