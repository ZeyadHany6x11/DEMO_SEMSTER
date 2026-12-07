import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "@/components/semster/AppShell";
import { ExamsDeadlinesPage } from "@/components/semster/AssistantAreas";

export const Route = createFileRoute("/exams-deadlines")({ component: () => <AppShell><ExamsDeadlinesPage /></AppShell> });
