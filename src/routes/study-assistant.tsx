import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "@/components/semster/AppShell";
import { StudyAssistantPage } from "@/components/semster/AssistantAreas";

export const Route = createFileRoute("/study-assistant")({ component: () => <AppShell><StudyAssistantPage /></AppShell> });
