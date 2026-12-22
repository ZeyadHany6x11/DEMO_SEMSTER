# Study Agent architecture

The Study Agent is split into a browser-agnostic Python backend and a TanStack Start
frontend. Every capability is isolated in its own module so a new agent can be added
without touching the others, and every prompt is a Markdown file so instructions can be
reviewed and edited outside the Python code.

## Backend (`backend/study_agent/`)

```
backend/study_agent/
├── config.py          Environment, paths, supported formats, secret redaction
├── llm.py             Qwen chat model via LangChain (no fallback model)
├── prompts.py         Markdown prompt loader + renderer
├── prompts/
│   ├── system.md      Shared safety / grounding / style rules for every agent
│   ├── tutor.md
│   ├── summarizer.md
│   ├── quiz.md
│   ├── exam.md
│   ├── course_search.md
│   └── video.md
├── schemas.py         Pydantic request/response models (mirror of frontend types)
├── store.py           Per-student SQLite persistence (owner-scoped queries)
├── ingestion.py       Text extraction + structure-aware chunking
├── embeddings.py      Optional local BGE-M3 embeddings (offline, lazy)
├── retrieval.py       Hybrid semantic + keyword search with owner filter
├── orchestrator.py    LangGraph workflow + intent routing
├── api.py             FastAPI router mounted at /api/study
├── agents/
│   ├── base.py        Shared AgentContext, model call, JSON parsing, grounding guard
│   ├── routing.py     Rule-based intent classification, duration and count parsing
│   ├── tutor.py       Structured explanation (steps, equation, takeaway)
│   ├── summarizer.py  Summary artifact
│   ├── quiz.py        Interactive quiz artifact
│   ├── exam.py        Structured exam paper artifact
│   ├── course_search.py  Verified web search only
│   ├── web_search.py  Tavily / Exa adapters (only when a key is configured)
│   └── video.py       Scripted lesson plan artifact (not rendered)
└── tests/test_study_agent.py
```

### Request flow

1. `api.py` authenticates the student, validates the request and loads the conversation.
2. `orchestrator.resolve_intent` chooses the agent from the optional `agent_hint` or the
   deterministic keyword rules in `agents/routing.py`.
3. The LangGraph state graph (`_compiled_graph`) runs a retrieve → generate →
   persist sequence (or the same steps sequentially if LangGraph is unavailable).
4. The chosen agent module builds its prompt from its Markdown file plus the shared
   `system.md`, the retrieved owner-scoped context, the selected file metadata and recent
   history, then calls the single configured Qwen model through `llm.py`.
5. The output is persisted (message, artifact, progress, citations) and returned with the
   artifact attached to the assistant message.

### Shared rules

- **Ownership:** every SQL query filters by the authenticated student's owner key
  (`_owner_id`). Retrieval, artifacts, progress and collections can never cross students.
- **No fallback model:** `QWEN_MODEL` (default `free/qwen4-35B-A3B`) is the only model.
  If the key is missing or the provider fails, the agent returns `AgentUnavailable` with a
  clear message instead of silently switching models.
- **No fabricated processing:** `agents/base.py#ensure_grounded_or_refuse` stops an
  agent that has no relevant context, and every "unavailable" path returns an explicit
  explanation.
- **Verified web search:** `agents/web_search.py` only calls Tavily or Exa when
  `TAVILY_API_KEY` / `EXA_API_KEY` is configured. Results keep their real URLs; nothing
  is invented when no provider is configured.
- **Video rendering:** `video.py` stores a `video_plan` artifact with
  `render_state: "not_rendered"`; no audio or video file is produced.
- **Secrets:** keys are read from the environment, redacted from error summaries with
  `config.redact`, and never returned by `/api/study/health`.

### Storage

- SQLite database at `backend/.data/study_agent.sqlite3` (override with
  `SEMSTER_STUDY_DB`) with tables for files, chunks, collections, conversations,
  messages, artifacts, progress and jobs.
- Uploaded files at `backend/.data/study_files` (override with `SEMSTER_STUDY_FILES`).
- Embeddings reuse the local BGE-M3 snapshot when loadable; otherwise chunks are stored
  without vectors and retrieval uses keyword scoring.

## Frontend

```
src/lib/study-agent/
├── types.ts        Shared frontend types (mirror of schemas.py)
├── sample.ts       Labelled sample files, progress, messages, artifacts and quick actions
├── api.ts          Typed fetch client for /api/study/* with unreachable detection
├── demo-agent.ts   Sample-preview responder (used only when live is unavailable)
├── grading.ts      Deterministic quiz/exam grading helpers
└── store.ts        useStudyWorkspace external store + session/mode management

src/components/semster/study-agent/
├── StudyAgentWorkspace.tsx   Shell: sidebar, header, agent view, context/progress panels
├── StudySidebar.tsx          Light sidebar (no Pro/upgrade card)
├── StudyAgentHeader.tsx      Title, mode badge, agent capability menu, New Chat
├── StudyChat.tsx             Context strip, messages, welcome state, typing indicator
├── StudyMessageItem.tsx      User bubble / assistant card, steps, equation, takeaway
├── BackpropDiagram.tsx       Neural-network diagram (only for backpropagation answers)
├── StudyMarkdown.tsx         Dependency-free safe Markdown renderer
├── StudyArtifactCard.tsx     Dispatcher for summary / quiz / exam / video / courses
├── StudyQuizCard.tsx         Interactive quiz (sample or live)
├── StudyExamCard.tsx         Exam paper with sections, marks and self-check
├── StudyVideoPlanCard.tsx    Script + scenes, render state badge
├── StudyCourseResultsCard.tsx Verified results / "not configured" state
├── StudySummaryCard.tsx      Summary artifact card
├── StudyContextPanel.tsx     Selected files, library rows, add/rename/move/delete
├── StudyProgressPanel.tsx    Progress ring + topic list
├── StudyFileEditDialog.tsx   Shared rename/move/delete confirmation modal
├── StudyQuickActions.tsx     Quick-action chips
├── StudyComposer.tsx         Composer with attachment upload
├── useStudyUpload.ts         Shared upload hook and accepted file types
├── shared.tsx                FileTypeBadge, ProgressRing, StudyBadge
└── views/                    Home, Library, Work, Collections, Progress, Calendar, Settings

src/routes/study-agent.tsx    /study-agent route with validated ?view= search
```

### Mode resolution

`store.ts` calls `GET /api/study/health` after the session is known:

- **Guest session** → `preview` mode (`previewReason: "guest"`): sample data only,
  mutations are disabled or local with an explanation.
- **Signed-in + backend reachable** → `live` mode. If `llm_configured` is false a warning
  strip explains that the model key is missing; if `llm_available` is false another strip
  reports the provider could not be reached.
- **Signed-in + backend unreachable** → `preview` mode (`previewReason: "unreachable"`)
  with a "Retry backend connection" action in the sidebar footer.

Sample preview state is persisted per session key in localStorage so browser-only demo
edits survive reloads; live state comes from the backend.

### Uploads

Uploads send the raw request body to `POST /api/study/files?filename=…` with the file's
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
5. Add the agent id/label/placeholder to `STUDY_AGENTS` in `src/lib/study-agent/types.ts`
   and a preview intent pattern in `demo-agent.ts` if sample preview should cover it.
