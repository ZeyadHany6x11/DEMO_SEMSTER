import { createFileRoute } from "@tanstack/react-router";

import { AgentOSCommandCenter } from "@/components/semster/AgentOSCommandCenter";
import { AppShell } from "@/components/semster/AppShell";

export const Route = createFileRoute("/agents")({
  head: () => ({
    meta: [
      { title: "SEMSTER AI Agents" },
      {
        name: "description",
        content: "Explore SEMSTER's ten assistant areas, implementation status, connected workspaces, and data sources.",
      },
    ],
  }),
  component: AcademicAgentsPage,
});

function AcademicAgentsPage() {
  return (
    <AppShell>
      <AgentOSCommandCenter />
    </AppShell>
  );
}
