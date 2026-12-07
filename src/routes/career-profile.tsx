import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "@/components/semster/AppShell";
import { CareerProfilePage } from "@/components/semster/AssistantAreas";

export const Route = createFileRoute("/career-profile")({ component: () => <AppShell><CareerProfilePage /></AppShell> });
