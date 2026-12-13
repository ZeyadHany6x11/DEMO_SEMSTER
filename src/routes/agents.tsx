import { createFileRoute } from "@tanstack/react-router";

import { AcademicAgentsCommandCentre } from "@/components/semster/AcademicAgentsCommandCentre";
import { AppShell } from "@/components/semster/AppShell";

export const Route = createFileRoute("/agents")({
  head: () => ({
    meta: [
      { title: "Academic Agents — SEMSTER" },
      {
        name: "description",
        content: "Interactive command centre for SEMSTER's academic AI routing workflows.",
      },
    ],
  }),
  component: AcademicAgentsPage,
});

function AcademicAgentsPage() {
  return (
    <AppShell>
      <AcademicAgentsCommandCentre />
    </AppShell>
  );
}
