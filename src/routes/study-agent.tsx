import { createFileRoute } from "@tanstack/react-router";
import { StudyAgentWorkspace } from "@/components/semster/study-agent/StudyAgentWorkspace";
import { pageMeta } from "@/lib/page-meta";
import { STUDY_VIEWS, type StudyView } from "@/lib/study-agent/types";

type StudyAgentSearch = { view?: StudyView };

export const Route = createFileRoute("/study-agent")({
  validateSearch: (search: Record<string, unknown>): StudyAgentSearch => {
    const raw = search["view"];
    if (typeof raw === "string" && (STUDY_VIEWS as string[]).includes(raw)) {
      return { view: raw as StudyView };
    }
    return {};
  },
  head: () =>
    pageMeta(
      "Study Agent",
      "Chat with your study materials and create summaries, quizzes, exams, lesson plans and verified course searches in SEMSTER.",
    ),
  component: StudyAgentRoute,
});

function StudyAgentRoute() {
  const search = Route.useSearch();
  return <StudyAgentWorkspace view={search.view ?? "agent"} />;
}
