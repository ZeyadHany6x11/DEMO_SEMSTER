# Study Agent UI reference mapping

The workspace at `/study-agent` follows the layout of
`docs/study-agent/reference/study-agent-dashboard.png` with two deliberate changes:

1. **No SEMSTER Pro / Upgrade card.** The sidebar footer shows only an honest workspace
   status strip (preview vs live, backend health, sign-in link for guests or "Retry
   backend connection" when unreachable).
2. **Every sample is labelled.** The reference is a static mock; in the product, preview
   data is always badged "Sample preview" and live data comes from `/api/study/*`.

## Layout

```
┌──────────────┬─────────────────────────────────────────┬───────────────────────┐
│ Sidebar      │ Header: view title + mode badge +       │ Study context         │
│ (light)      │ agent capability menu + New Chat        │  - selected pill      │
│  brand       ├─────────────────────────────────────────┤  - Your files (choose)│
│  Home        │ Context strip (selected file chips)     │  - Add more files     │
│  Study Agent │                                         │  - My Library link    │
│  My Library  │ Messages                                │ Learning progress     │
│  My Work     │  - user bubble (right, avatar, time ✓✓) │  - ring + N of M      │
│  Collections │  - assistant card (sparkle avatar)      │  - topic checklist    │
│   ↳ courses  │     Markdown answer                     ├───────────────────────┤
│  Progress    │     How it Works (Step by Step)         │ (aside scrolls)       │
│  Calendar    │     equation | neural-net diagram       │                       │
│  Settings    │     Key Takeaway                        │                       │
│              │     Source: file · Page N               │                       │
│              │     feedback thumbs / copy / more       │                       │
│  status box  ├─────────────────────────────────────────┤                       │
│              │ Quick action chips                      │                       │
│              │ Composer with attachment                │                       │
└──────────────┴─────────────────────────────────────────┴───────────────────────┘
```

- Sidebar: `StudySidebar.tsx` (hidden below `lg`, opened from the header menu button as a
  drawer with Escape/overlay close).
- Header: `StudyAgentHeader.tsx` — view title/subtitle, compact mode badge
  ("Sample preview" / "Live" / "Live · key missing"), agent capability dropdown
  (`tutor`, `summarizer`, `quiz`, `exam`, `course_search`, `video`), New Chat button,
  notifications (honest "not connected" toast) and initials/guest avatar.
- Right column: `StudyContextPanel.tsx` and `StudyProgressPanel.tsx`, shown as a fixed
  `372px` aside on `xl+` and as a collapsible `<details>` panel on smaller screens.
- Center column: `StudyChat.tsx` + `StudyComposer.tsx` on the agent view.

## Reference details and where they live

| Reference element | Implementation |
| --- | --- |
| Light sidebar, brand "SEMSTER AI" | `StudySidebar.tsx` |
| Collection counts and collapsible collection list | `StudySidebar.tsx` |
| Header with "Study Assistant" title and subtitle | `StudyAgentHeader.tsx` (`pageMeta` + view map) |
| Backpropagation sample answer with steps, equation, neural-net diagram, key takeaway and source line | `sample.ts` (`SAMPLE_MESSAGES`) + `StudyMessageItem.tsx` + `BackpropDiagram.tsx` |
| Context strip chips for selected files | `StudyChat.tsx` |
| Study context panel with selected file, other files and add-more upload | `StudyContextPanel.tsx` + `useStudyUpload.ts` |
| Learning progress panel with 68% ring and topic checklist | `StudyProgressPanel.tsx` + `shared.tsx#ProgressRing` |
| Quick action chips (Summarize, Quiz, Exam, Video, Courses) | `StudyQuickActions.tsx` |
| Composer with attachment, voice placeholder and send | `StudyComposer.tsx` |
| Feedback thumbs, copy, overflow menu | `StudyMessageItem.tsx#MessageActions` |
| Sample embedded artifact previews | `StudyArtifactCard.tsx` and the quiz/exam/video/course/summary cards |
| File rows with rename/move/retry/delete | `StudyContextPanel.tsx` + `StudyFileEditDialog.tsx` |

## Other views

Navigation items switch the same shell to dedicated views under
`src/components/semster/study-agent/views/`:

- **Home** — workspace stats, agents overview, how the pieces fit together.
- **My Library** — search/filter, upload, status badges, retry, edit, "Use in chat".
- **My Work** — conversations (open/delete) and artifacts (preview/delete).
- **Collections** — create collection, member files, "Use in chat", delete with the note
  that files stay in the library.
- **Progress** — detailed progress ring, topic coverage, next step and "Ask the tutor".
- **Calendar** — suggested 7-day revision blocks generated in the browser; clearly
  labelled as not synced to any external calendar.
- **Settings** — workspace mode, backend health (model, base URL, key configured, model
  available, embeddings, web search, upload formats, video rendering), storage notes,
  honest capability limits, reconnect and reset sample workspace.

## Mode presentation

| Situation | Badge | Behaviour |
| --- | --- | --- |
| Guest session | `Sample preview` (warning) | Fixed sample files/chat/artifacts; sign-in link in sidebar footer |
| Backend unreachable | `Sample preview` (warning) | Sample preview with "Retry backend connection" in sidebar |
| Backend reachable, key missing | `Live · key missing` (warning) | Live shell + warning strip; requests will explain the missing key |
| Backend reachable, model unavailable | `Live` + warning strip | Live shell with notice that the provider could not be reached |
| Backend reachable and configured | `Live` (success) | Real uploads, retrieval, answers and artifacts |

## Visual tokens

- Uses the existing SEMSTER theme tokens (`primary`, `info-soft`, `warning`, `success`,
  `muted`, `border`, `bg-card`, `shadow-soft`, `shadow-glow`).
- `font-display` (Sora) for headings and numerals; Manrope for body text.
- Avoids `dangerouslySetInnerHTML`: `StudyMarkdown.tsx` renders a safe subset of Markdown
  as React nodes.
- Honors `prefers-reduced-motion` when auto-scrolling new messages into view.

## Responsive behaviour

- `lg+`: persistent sidebar.
- `xl+`: persistent right column with Study context and Learning progress.
- Below `xl`: right column becomes a collapsible panel above the chat.
- Composer and quick actions stay fixed under the chat; the message list scrolls
  independently.
