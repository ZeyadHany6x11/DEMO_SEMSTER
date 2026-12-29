import { createFileRoute, redirect } from "@tanstack/react-router";
import { isStudyView } from "@/lib/study-agent/navigation";
import type { StudyView } from "@/lib/study-agent/types";

type StudyAgentSearch = { view?: StudyView };

export const Route = createFileRoute("/study-agent")({
  validateSearch: (search: Record<string, unknown>): StudyAgentSearch => {
    const raw = search["view"];
    return isStudyView(raw) ? { view: raw } : {};
  },
  beforeLoad: ({ search }) => {
    throw redirect({
      to: "/study-assistant",
      search: search.view ? { view: search.view } : {},
      replace: true,
    });
  },
});
