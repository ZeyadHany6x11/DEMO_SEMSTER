import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "@/components/semster/AppShell";
import { AcademicChatView } from "@/components/semster/AcademicChatView";

export const Route = createFileRoute("/chat/")({
  validateSearch: (
    s: Record<string, unknown>,
  ): { q?: string; prompt?: string; course?: string; new?: string } => ({
    ...(typeof s["q"] === "string" ? { q: s["q"] as string } : {}),
    ...(typeof s["prompt"] === "string" ? { prompt: s["prompt"] as string } : {}),
    ...(typeof s["course"] === "string" ? { course: s["course"] as string } : {}),
    ...(typeof s["new"] === "string" ? { new: s["new"] as string } : {}),
  }),
  head: () => ({
    meta: [
      { title: "SEMSTER AI Assistant" },
      {
        name: "description",
        content:
          "Ask SEMSTER about your courses, study plan, progress and university regulations — with sources.",
      },
      { property: "og:title", content: "SEMSTER AI Assistant" },
      { property: "og:description", content: "Your personal academic advisor, available 24/7." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: Page,
});

function Page() {
  const { q, prompt, course, new: newConversationKey } = Route.useSearch();
  const initialQ = prompt ?? q;
  return (
    <AppShell>
      <AcademicChatView
        {...(initialQ ? { initialQ } : {})}
        {...(course ? { courseCode: course } : {})}
        {...(newConversationKey ? { newConversationKey } : {})}
      />
    </AppShell>
  );
}
