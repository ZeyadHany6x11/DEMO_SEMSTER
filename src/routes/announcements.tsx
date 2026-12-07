import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "@/components/semster/AppShell";
import { AnnouncementsPage } from "@/components/semster/AssistantAreas";

export const Route = createFileRoute("/announcements")({ component: () => <AppShell><AnnouncementsPage /></AppShell> });
