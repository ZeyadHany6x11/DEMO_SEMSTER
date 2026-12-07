import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "@/components/semster/AppShell";
import { TelegramPage } from "@/components/semster/AssistantAreas";

export const Route = createFileRoute("/telegram")({ component: () => <AppShell><TelegramPage /></AppShell> });
