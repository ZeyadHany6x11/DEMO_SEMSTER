import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "@/components/semster/AppShell";
import { StudyAgentWorkspace } from "@/components/semster/study-agent/StudyAgentWorkspace";
import { isStudyView } from "@/lib/study-agent/navigation";
import type { StudyView } from "@/lib/study-agent/types";
import { pageMeta } from "@/lib/page-meta";

type StudyAssistantSearch = { view?: StudyView };

export const Route = createFileRoute("/study-assistant")({
  validateSearch: (search: Record<string, unknown>): StudyAssistantSearch => {
    const raw = search["view"];
    return isStudyView(raw) ? { view: raw } : {};
  },
  head: () =>
    pageMeta(
      "Study Assistant",
      "Chat with your study materials and create summaries, quizzes, exams, video lessons and verified course searches inside SEMSTER AI.",
    ),
  component: StudyAssistantRoute,
});

function StudyAssistantRoute() {
  const search = Route.useSearch();
  return (
    <AppShell flush>
      <StudyAgentWorkspace view={search.view ?? "agent"} />
    </AppShell>
  );
}
