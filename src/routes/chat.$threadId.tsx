import { createFileRoute, redirect } from "@tanstack/react-router";

export const Route = createFileRoute("/chat/$threadId")({
  ssr: false,
  beforeLoad: () => { throw redirect({ to: "/chat" }); },
});
