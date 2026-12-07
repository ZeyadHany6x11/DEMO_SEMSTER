import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "@/components/semster/AppShell";
import { SkillsProjectsPage } from "@/components/semster/AssistantAreas";

export const Route = createFileRoute("/skills-projects")({ component: () => <AppShell><SkillsProjectsPage /></AppShell> });
