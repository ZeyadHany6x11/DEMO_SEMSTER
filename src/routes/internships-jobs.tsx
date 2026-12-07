import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "@/components/semster/AppShell";
import { InternshipsJobsPage } from "@/components/semster/AssistantAreas";

export const Route = createFileRoute("/internships-jobs")({ component: () => <AppShell><InternshipsJobsPage /></AppShell> });
