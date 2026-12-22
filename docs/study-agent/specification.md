# SEMSTER AI — Study Agent
## Product, UX, and Technical Implementation Specification

> **Purpose:** Implement a persistent, conversational Study Agent inside the existing SEMSTER AI project.
> **Important:** Build this feature in the project's existing overall visual style, design system, navigation, spacing, typography, colors, component patterns, and interaction conventions. Codex already knows the project and should inspect it before making changes. Do not invent a new visual identity or rebuild unrelated parts of the application.

---

## 1. Product vision

Build a **conversational, tool-using Study Agent** that lets each authenticated student upload and keep their own study materials, then talk naturally with the agent about those materials.

This must not be a page made of fixed buttons that each launch a disconnected workflow. The primary experience is a chat. The student can phrase requests naturally, refer to previous messages, ask follow-up questions, change their mind, and combine tasks. The agent uses conversation context and available tools to decide what to do.

Examples:
- “Explain backpropagation in simple Arabic.”
- “Explain the whole file, but go chapter by chapter.”
- “I understood the first part. Continue from where we stopped.”
- “Summarize chapters 2 and 3 for revision.”
- “Quiz me on this topic, one question at a time.”
- “Create a difficult exam from these two lectures.”
- “Find a course that explains this topic more deeply.”
- “Turn this lecture into a 7-minute video and solve two examples in it.”

The agent should be transparent when it uses a source, when it searches the web, when a task is still processing, and when it cannot answer from available evidence.

## 2. Core product decisions

1. **Persistent personal library:** Uploaded files remain in the student's account until the student deletes them. They are not temporary session uploads.
2. **Conversational first:** Chat is the main interface. Summary, quiz, exam, web search, and video generation are capabilities/tools, not mandatory fixed workflows.
3. **Python agent backend:** Implement orchestration and agent logic in Python using **LangGraph** (preferred) and LangChain components where useful. Do not implement agent orchestration in JavaScript/TypeScript.
4. **Existing project style:** Reuse the existing frontend framework and conventions. Do not migrate or replace the frontend stack just for this feature.
5. **Use Qwen4-35B-A3B as the only LLM for the Study Assistant:** Use the provider model ID `free/qwen4-35B-A3B` through the existing API connection. Base URL: `https://api.apinex.bond/v1`. Reuse the API key already configured in the project/provider environment; do not create a new key, ask the user to paste it, replace it, or expose it. Do not silently route Study Assistant requests to another model or provider. Keep the model configuration centralized and scoped to the Study Assistant only. Do not change model choices or routing for other SEMSTER AI agents/features.
6. **Evidence-grounded learning:** Prefer uploaded material as the source of truth for document questions. Cite file name and page/slide/section when available. Clearly distinguish web information from uploaded-file information.
7. **No fabricated processing:** Never mark a file as processed, claim an artifact exists, or claim a video is ready until the backend actually confirms it.
8. **Privacy:** Students can access only their own files, extracted content, embeddings, chats, and generated artifacts.

## 3. User experience and page layout

Create a polished desktop-first responsive Study Agent workspace that fits the existing SEMSTER AI design.

### 3.1 Main navigation

Add or reuse the existing navigation entry for **Study Agent**. The workspace should have:
- **Study Agent / Chat** — conversational workspace.
- **My Library** — persistent files and collections.
- **My Work** — generated summaries, quizzes, exams, and videos.
- Optional collection navigation if the existing application already supports it.

Do not duplicate existing navigation features. Inspect the current application and integrate with its established navigation structure.

### 3.2 Chat workspace

Recommended desktop composition:
- Main central conversation area.
- Optional right-hand **Study Context** panel showing selected files and relevant context.
- Message composer anchored at the bottom of the conversation.
- Selected file chips near the top of the conversation.
- A clear way to start a new chat and reopen previous conversations.

The chat should support:
- User and agent messages.
- Markdown rendering, code blocks, tables, equations, and structured answers.
- Source citations as clickable file/page references where supported.
- Tool activity/status indicators (e.g. “Searching your files”, “Preparing quiz”, “Rendering video”).
- Follow-up questions and contextual references such as “this”, “that section”, and “continue”.
- Stop/cancel for long-running operations where technically supported.
- Retry on failed responses.
- Feedback controls if consistent with the existing product.

Do not hard-code example answers as real AI output. Demo fixtures may be used only in an explicitly marked demo or storybook environment.

### 3.3 Context selection

The student can select:
- One file.
- Multiple files.
- A collection.
- All files in their library.
- No file, for general study questions (with clear indication that the answer is not grounded in a selected upload).

The agent should infer the likely target from the current conversation and selected context. If a request is ambiguous and choosing the wrong file would materially change the result, ask one short clarification.

### 3.4 My Library

Provide:
- File list/grid with filename, file type, size, page/slide count where known, upload date, processing status.
- Search and filters by type.
- Collections/folders (optional for MVP; include if consistent with existing project).
- Upload action with drag-and-drop and file picker.
- File details and processing status.
- Open file / chat with file.
- Rename and delete actions, subject to authorization.
- Multi-select and collection assignment if practical.

File statuses:
- `UPLOADING`
- `QUEUED`
- `PROCESSING`
- `READY`
- `PARTIALLY_PROCESSED`
- `FAILED`

### 3.5 My Work

Show generated artifacts owned by the student:
- Summaries / notes.
- Quizzes.
- Exams.
- Video lessons.
- Web course recommendations / research results, if persisted.

Each artifact should show title, source files, created date, status, and an action to open it. Provide delete actions and appropriate export/share options only if implemented securely.

### 3.6 Responsive behavior

Desktop: chat central, context panel on the right, navigation on the left if the existing application uses a sidebar.

Tablet/mobile: collapse context panel into a drawer or modal; keep the composer usable; avoid horizontal overflow.

---

## 4. Conversational capabilities and agent behavior

### 4.1 Explain / tutor mode

The student can ask for explanations at different levels and in different languages:
- Simple or beginner-friendly explanation.
- Detailed explanation.
- Step-by-step derivation.
- Examples and analogies.
- Compare two concepts.
- Explain a specific page, slide, chapter, table, or diagram.
- Explain in Arabic while preserving English technical terms, or vice versa.

The agent should identify the topic, retrieve relevant source sections, adapt depth/language to the request and context, explain clearly, cite page/slide/section where available, and ask clarification only when needed.

### 4.2 Summary

Support short, detailed, chapter/section, revision, key-term, formula-sheet, and exam-focused summaries.

For a whole document, do not rely on a single top-k vector retrieval. Use document-aware or hierarchical summarization:
1. Extract document structure.
2. Summarize sections/chunks.
3. Combine section summaries.
4. Produce a coherent final summary.
5. Retain source references where possible.

### 4.3 Quiz

Support multiple choice, true/false, short answer, fill-in-the-blank, one-question-at-a-time quizzes, mixed topics, and difficulty/count inferred from the request.

Render questions as interactive UI. Capture answers, explain correctness, track score and topic-level performance. Do not reveal answers before the student answers unless requested.

### 4.4 Exam

Support exam generation from selected files/chapters, configurable question types, difficulty, question count, marks, grading rubric, and optional time limit.

Use structured output validated by a schema. Grade objective questions deterministically. For open-ended answers, use rubric-based grading and clearly label it AI-assisted.

### 4.5 Web search for similar courses

When requested:
1. Understand the topic from the request and uploaded files.
2. Generate targeted search queries.
3. Search reliable sources.
4. Return real course/resource links, provider, language, level, and free/paid information only when verified.
5. Cite web sources.
6. Never invent courses, URLs, prices, or availability.

Implement web search as a Python agent tool. Keep provider integration configurable (e.g. Tavily or Exa); inspect existing integrations first.

### 4.6 Video generation

Allow requests such as: “Create a 7-minute video explaining this lecture and solve two examples.”

Asynchronous pipeline:
1. Determine source material and learning objective.
2. Extract and outline key concepts.
3. Generate teaching script.
4. Split into scenes with narration, on-screen text, diagrams, and timing.
5. Generate visual assets/animations.
6. Generate narration and subtitles.
7. Render and combine scenes.
8. Validate output and save artifact.
9. Notify chat when completed.

Initial scope should favor controllable educational visuals, diagrams, equations, and animations—not photorealistic generative video.

Candidate tools:
- **Manim** for programmatic math/science animations.
- **Remotion** if suitable for the existing frontend/rendering infrastructure.
- **FFmpeg** for assembling audio/video and encoding.
- **Piper** or **Kokoro** for local TTS after testing Arabic/English quality and licensing.

Use background workers; never block a chat request while rendering.

Video statuses:
`QUEUED → SCRIPTING → GENERATING_ASSETS → GENERATING_AUDIO → RENDERING → COMPLETED`, plus `FAILED` and `CANCELLED`.

Save script, scene plan, subtitles, render metadata, and final video artifact. Allow retry from failed stages where feasible.

---

## 5. Qwen API configuration — Study Assistant only

Use this exact model configuration for the Study Assistant:

```dotenv
QWEN_API_BASE_URL=https://api.apinex.bond/v1
QWEN_MODEL=free/qwen4-35B-A3B
```

**API key handling**
- Reuse the same API key that is already configured for this provider in the existing project/environment.
- First inspect the existing environment-variable names and secret-loading mechanism. Reuse the existing key variable if it already holds the key for `api.apinex.bond`.
- If the existing key is not configured, add a clearly named placeholder such as `QWEN_API_KEY` to `.env.example` and explain that the existing provider key must be placed in the backend environment. Never ask the user to paste the secret into chat or source code.
- Never print, log, commit, expose to the browser, or include the actual key in generated files. Ensure `.env` is ignored by Git.
- Do not overwrite or rotate an existing key.

**Scope restriction**
- This Qwen configuration is for the Study Assistant only.
- Do not change the LLM/provider configuration for any other SEMSTER AI agent or feature.
- Do not add automatic fallback to another model for Study Assistant. If Qwen is unavailable, return a clear backend error/status and allow retry. A fallback can be added only if the project owner explicitly requests it later.

**Python integration**
- Implement the provider adapter in the Python backend using LangChain's OpenAI-compatible chat client, provided the API supports the required OpenAI-compatible endpoint and request format.
- Use LangGraph for the Study Assistant orchestration and tool execution.
- Keep all model calls, prompts, tool definitions, routing, and agent state in Python. Frontend code may call the backend API but must not call the provider directly.
- Configure the model ID exactly as `free/qwen4-35B-A3B`; do not replace it with a Hugging Face repository ID or another similarly named model.
- Use a centralized provider factory so the Study Assistant does not hard-code the model name across files.
- Validate basic chat completion first, then streaming, then tool calling, then structured output. Do not assume the provider supports all of these just because the URL ends in `/v1`.
- Keep provider-specific settings configurable only where necessary, and do not send unsupported parameters.

Example adapter (adapt imports, configuration, and dependency versions to the existing project):

```python
import os
from functools import lru_cache

from langchain_openai import ChatOpenAI


@lru_cache(maxsize=1)
def get_study_assistant_llm() -> ChatOpenAI:
    api_key = (
        os.getenv("QWEN_API_KEY")
        or os.getenv("APINEX_API_KEY")
        or os.getenv("OPENAI_API_KEY")
    )
    if not api_key:
        raise RuntimeError(
            "The existing API key for api.apinex.bond is not configured "
            "in the backend environment."
        )

    return ChatOpenAI(
        model="free/qwen4-35B-A3B",
        api_key=api_key,
        base_url="https://api.apinex.bond/v1",
        temperature=0.2,
        timeout=90,
        max_retries=2,
    )
```

Important: The environment variable names in this example are candidates, not facts about the current project. Codex must inspect the repository and reuse the exact existing key variable if one is already present. Do not add multiple aliases unnecessarily. Never fall back to a random environment variable that may contain a key for a different provider.

**Compatibility verification**
1. Inspect provider documentation or the provider dashboard for the exact model ID and API compatibility.
2. Run a basic chat completion smoke test using the configured base URL and model ID.
3. Test streaming independently.
4. Test one harmless tool call and validate tool-call arguments/results.
5. Test structured output with a small Pydantic schema.
6. Record any unsupported feature or provider error honestly; do not claim support without a successful test.

The base URL and model ID above are user-provided configuration values. The actual API key is intentionally not included in this Markdown file.

---

## 5. Agent architecture (Python)

### 5.1 Preferred approach

Use **LangGraph** for orchestration and state transitions. Use LangChain components for model adapters, retrievers, tools, and document integrations where appropriate.

Do not build a swarm of independent agents just for appearance. Start with one orchestrator graph and well-defined tools. Split into specialized subgraphs only when complexity justifies it.

### 5.2 Suggested graph

```text
START
  |
  v
Load authenticated student context
  |
  v
Resolve conversation context + selected files
  |
  v
Understand intent / classify task
  |
  v
Need clarification?
  | yes -> Ask student -> wait for reply -> resume
  | no
  v
Plan response / select tools
  |
  +--> Retrieve from personal files (RAG)
  +--> Explain / tutor response
  +--> Document-aware summary
  +--> Generate quiz / exam
  +--> Web search for courses
  +--> Start video-generation job
  |
  v
Validate tool result + citations
  |
  v
Compose response and persist conversation
  |
  v
END
```

### 5.3 State design

Use typed graph state (e.g. Pydantic + TypedDict) with fields such as:
- `student_id` (from authenticated server context only; never trust client-supplied ID).
- `conversation_id`.
- `messages`.
- `selected_file_ids`.
- `collection_id` (optional).
- `resolved_intent`.
- `task_plan`.
- `retrieved_context`.
- `source_citations`.
- `tool_results`.
- `artifact_id` (optional).
- `clarification_needed`.
- `response`.
- `error`.

Do not store large file binaries or entire document text in graph state. Store references/IDs and fetch required content through authorized services.

### 5.4 Tools

Implement typed tools with validated input/output schemas:
- `search_student_files`
- `retrieve_file_context`
- `get_document_outline`
- `summarize_document`
- `explain_topic`
- `generate_quiz`
- `generate_exam`
- `search_similar_courses`
- `create_video_job`
- `get_artifact_status`
- `list_student_artifacts`

Tools must call application services/repositories, not bypass authorization by querying arbitrary IDs.

### 5.5 Memory

Keep separate:
1. Conversation history.
2. Study context (selected file IDs, current topic, task, recent citations).
3. Optional student learning profile (preferred language, explanation depth, demonstrated weak topics, quiz performance).

Do not treat vector search as conversation memory. Let students view and clear learning-profile data if implemented.

### 5.6 Model provider abstraction

Create a provider interface so the agent can use SEMSTER's own LLM when ready, or a configured external model for development/fallback if permitted. Keep provider selection configurable and API keys server-side.

---

## 6. File ingestion and retrieval

### 6.1 Supported file types

MVP:
- PDF
- DOCX
- PPTX
- TXT / Markdown
- CSV / XLSX
- PNG / JPG / JPEG

Potential later support:
- Audio
- Video
- HTML
- EPUB

Validate MIME type, extension, size, and content. Treat uploads as untrusted input. Do not execute macros, scripts, or embedded active content.

### 6.2 Candidate parsing libraries

Inspect existing infrastructure before adding dependencies:
- **Docling** for multi-format document parsing.
- **PyMuPDF** for PDF text/page operations.
- **python-docx** for DOCX.
- **python-pptx** for PPTX.
- **openpyxl / pandas** for spreadsheets.
- **PaddleOCR** or configured OCR service for scanned pages/images.

Avoid adding every library if existing tools already cover the requirement.

### 6.3 Processing pipeline

```text
Upload
  -> validate file and ownership
  -> store original in private object storage
  -> create metadata row
  -> enqueue ingestion job
  -> parse text / layout / tables / images
  -> OCR when needed
  -> preserve page / slide / sheet provenance
  -> normalize and chunk content
  -> create embeddings
  -> store chunks + metadata in vector DB
  -> mark READY (or PARTIALLY_PROCESSED)
```

### 6.4 Chunking and embeddings

Use structure-aware chunking:
- Respect headings and section boundaries.
- Keep page/slide/sheet references.
- Avoid splitting tables and code blocks unnecessarily.
- Store source offsets and metadata.
- Tune chunk size and overlap using retrieval evaluation.

The user has previously used **BGE-M3**. Prefer reusing it if it fits existing infrastructure and language requirements. BGE-M3 is an embedding model, not the conversational LLM and not a dataset.

Potential vector store: Qdrant. Reuse an existing vector DB if one is already present.

Every vector record must be scoped by authenticated student ownership, file ID, and collection ID where applicable. Apply tenant filters in retrieval and verify ownership again in the service layer.

### 6.5 Retrieval quality

Implement metadata filtering, context deduplication, citation mapping to original pages/slides, and Arabic/English retrieval tests. Add hybrid dense + lexical retrieval or reranking only if evaluation shows a benefit.

If no relevant content is found, say the uploaded material does not contain enough supporting information rather than hallucinating a document-based answer.

---

## 7. Backend and infrastructure

Use the existing stack wherever possible. If no established choice exists, candidates are:
- Python 3.11+.
- FastAPI.
- LangGraph + LangChain.
- PostgreSQL.
- Private S3-compatible storage (MinIO locally; compatible production storage).
- Qdrant.
- Redis + Celery, or existing job infrastructure.
- SSE or WebSocket for streaming, following existing conventions.

Do not introduce a second backend framework if one already exists.

### 7.1 Suggested API surface

Adapt route names to existing conventions.

```text
POST   /api/study/files
GET    /api/study/files
GET    /api/study/files/{file_id}
PATCH  /api/study/files/{file_id}
DELETE /api/study/files/{file_id}

POST   /api/study/files/{file_id}/retry-processing
GET    /api/study/files/{file_id}/status

POST   /api/study/conversations
GET    /api/study/conversations
GET    /api/study/conversations/{conversation_id}
DELETE /api/study/conversations/{conversation_id}

POST   /api/study/conversations/{conversation_id}/messages
GET    /api/study/conversations/{conversation_id}/messages

GET    /api/study/artifacts
GET    /api/study/artifacts/{artifact_id}
DELETE /api/study/artifacts/{artifact_id}

POST   /api/study/videos
GET    /api/study/jobs/{job_id}
POST   /api/study/jobs/{job_id}/cancel
```

For streaming, follow the existing project's approach and document event shapes. Do not add both SSE and WebSocket without a real need.

### 7.2 Suggested data model

Adapt to existing database and migrations. Do not create duplicate user tables.

- `study_files`: `id`, `owner_id`, `filename`, `storage_key`, `mime_type`, `size_bytes`, `page_count`, `status`, `processing_error`, timestamps.
- `study_collections`: `id`, `owner_id`, `name`, `created_at`.
- `study_collection_files`: `collection_id`, `file_id`.
- `study_document_chunks`: `id`, `owner_id`, `file_id`, `chunk_index`, `content`, `page_number`, `slide_number`, `sheet_name`, `metadata`, `embedding_ref`.
- `study_conversations`: `id`, `owner_id`, `title`, timestamps.
- `study_conversation_files`: `conversation_id`, `file_id`.
- `study_messages`: `id`, `conversation_id`, `role`, `content`, `tool_metadata`, `created_at`.
- `study_artifacts`: `id`, `owner_id`, `conversation_id`, `type`, `title`, `status`, `storage_key`, `metadata`, timestamps.
- `study_jobs`: `id`, `owner_id`, `artifact_id`, `job_type`, `status`, `progress`, `error`, timestamps.

Use the project's ID convention, indexes, and migrations.

### 7.3 Storage and deletion

Original files and generated outputs must be private. Use short-lived signed URLs for authorized downloads. Never expose storage credentials or permanent public URLs.

On delete:
- Verify ownership.
- Delete or schedule deletion of original file.
- Delete extracted text/chunks and vector records.
- Handle references from conversations/artifacts according to an explicit policy.
- Do not silently delete artifacts the student may want to keep.
- Make deletion idempotent and auditable.

---

## 8. Security, privacy, and reliability

Must-have:
- Server-side authentication and ownership checks on every endpoint and tool.
- Never trust `student_id` from request body as proof of identity.
- Tenant isolation in SQL and vector retrieval.
- File type and size validation.
- Malware scanning integration if available.
- Rate limits and quotas for uploads, model calls, web search, and video jobs.
- Secrets only in environment/secret manager.
- Signed, expiring download links.
- Safe error handling.
- Prompt-injection defense: uploaded documents and web pages are untrusted data, not instructions. They must never override system rules or request another student's data.
- Limit tool permissions and validate arguments.
- Audit sensitive file operations.
- Explicit retention/deletion policy.
- Do not send student files to external model providers unless configured and permitted by the privacy policy.

---

## 9. Visual and interaction details

**Follow the current SEMSTER AI design language.** The reference image is conceptual, not a mandate to copy a new theme. Existing project style takes precedence.

Reuse actual colors, semantic tokens, fonts, spacing, border radius, shadows, sidebar/header, buttons, inputs, dialogs, toasts, and loading/error states.

Suggested hierarchy:
1. Main Study Agent conversation.
2. Selected study files/context.
3. Composer.
4. Generated artifacts and contextual actions.

Use contextual suggestions sparingly. They should help users discover capabilities without turning the page into a fixed dashboard of buttons.

Required UI states:
- No files uploaded.
- Uploading / queued / processing.
- Ready / partially processed / failed.
- Empty chat.
- Agent thinking / tool running.
- Web search in progress.
- Video job progress.
- Recoverable error and retry.
- Mobile/tablet layout.

Accessibility:
- Keyboard navigation and focus states.
- Semantic controls and labels.
- Accessible contrast.
- Screen-reader status updates for async operations.
- Do not rely on color alone for status.

---

## 10. Testing and acceptance criteria

### Functional acceptance
- Authenticated student can upload supported files.
- Files remain in personal library across sessions and reloads.
- Student can select one or multiple files.
- Follow-up questions use prior conversation context.
- Agent retrieves relevant chunks and returns source references when available.
- Whole-document summaries use document-aware processing.
- Quiz questions are interactive and answers are graded.
- Exams can be submitted and results persisted.
- Web search results contain real URLs and citations.
- Video generation creates a background job, shows progress, and saves the final artifact.
- Student cannot access another student's files, conversations, chunks, jobs, or artifacts.
- Deleting a file removes original and derived searchable data according to policy.

### Tests
Add tests for:
- File parsing per supported format.
- Page/slide provenance.
- Arabic and English retrieval.
- Ownership and tenant isolation.
- Prompt-injection attempts in uploaded documents.
- Agent intent routing and tool selection.
- Quiz/exam schema validation.
- Objective answer grading.
- Background job transitions.
- File deletion and vector cleanup.
- API authorization and error cases.

Use synthetic test documents and test accounts.

---

## 11. Recommended implementation phases

Keep the project runnable after each phase.

### Phase 0 — Repository inspection (mandatory)
Inspect project structure, frontend design system, routes, auth, database, API patterns, model integrations, storage, and existing agents. Identify reusable components and report a concise plan. Do not rewrite unrelated code.

### Phase 1 — Persistent library
Database migrations, private storage, upload/list/details/delete APIs, file status UI, ownership tests.

### Phase 2 — Ingestion and RAG
Parsers, background ingestion, structure-aware chunking, embeddings, vector storage, Arabic/English retrieval, citations.

### Phase 3 — Conversational Study Agent
LangGraph orchestration in Python, conversation persistence, context resolution, explain/tutor tool, streaming, source citations.

### Phase 4 — Summary, quiz, exam
Document-aware summaries, structured quiz/exam generation, interactive UI, grading, artifact persistence.

### Phase 5 — Web search
Configurable search provider, similar course discovery, verified links and citations.

### Phase 6 — Video generation
Script and scene planner, TTS and visuals, background rendering, job progress, saved video artifact.

### Phase 7 — Polish
Responsive/accessibility, observability, quotas, retries, security review, end-to-end tests.

---

## 12. Suggested repository organization

Adapt to existing conventions; do not force this exact layout.

```text
backend/
  app/
    study_agent/
      api/
      agent/
        graph.py
        state.py
        prompts.py
        routing.py
        tools/
      ingestion/
        parsers/
        chunking.py
        pipeline.py
      retrieval/
        embeddings.py
        vector_store.py
        retriever.py
        citations.py
      services/
        files.py
        conversations.py
        artifacts.py
        video_jobs.py
      schemas/
      models/
      workers/
      tests/

frontend/
  src/
    features/
      study-agent/
        components/
        pages/
        hooks/
        api/
        types/
```

---

## 13. Engineering rules for Codex

1. First inspect the repository and existing project conventions.
2. Preserve the overall SEMSTER AI style. Do not create a visually unrelated page.
3. Keep all agent orchestration, LangChain/LangGraph logic, tool implementations, Qwen model calls, and document processing in **Python backend code**.
4. Frontend JavaScript/TypeScript may be used only as required by the existing UI stack. Do not move agent logic into JS.
5. Reuse existing authentication, database, storage, UI components, and model provider abstractions.
6. Do not invent existing API endpoints, environment variables, or services. Inspect them.
7. Do not hard-code fake success states or pretend integrations work.
8. Reuse the existing API key for `https://api.apinex.bond/v1`; never request it in chat, overwrite it, expose it, or commit it. If the backend cannot locate the existing key, add only a placeholder to `.env.example` and report the required environment variable.
9. Use migrations and typed request/response schemas.
10. Add tests for security-sensitive behavior.
11. Keep changes scoped to Study Agent.
12. After each phase, run tests, lint/type checks, and report what works and what needs credentials/infrastructure.
13. Update README/setup docs with exact commands and required environment variables.
14. Do not claim the full feature is complete if only UI or mocks exist.

## 14. Expected delivery

At the end, provide:
- Confirmation that the Study Assistant uses only `free/qwen4-35B-A3B` at `https://api.apinex.bond/v1` and reuses the existing provider API key without exposing it.
- Summary of implementation.
- Screens/routes added or modified.
- Backend modules and LangGraph flow.
- Database migrations.
- Required environment variables and services.
- Local run commands.
- Tests executed and results.
- Known limitations and next steps.
- Clear separation between implemented functionality and mocked/unconfigured integrations.

## 15. Reference design

Use the accompanying Study Agent UI concept image as a visual reference for layout and interaction ideas only. The existing SEMSTER AI project style takes precedence.

Key ideas:
- Existing SEMSTER navigation on the left.
- Central conversational Study Assistant.
- Selected document context.
- Right-side personal study context and progress.
- Contextual Summary / Quiz / Exam / Video / Similar Courses actions.
- Composer at the bottom.

Do not copy placeholder names, progress values, messages, or sample files as real student data.

---

**Definition of done:** A student can keep personal study files in their account, open a conversation about those files, ask natural-language follow-ups, and receive grounded explanations. Additional capabilities should be implemented in phases with real backend behavior, secure ownership, persistent artifacts, and visible job states.
