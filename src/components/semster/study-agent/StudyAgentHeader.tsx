import {
  Bell,
  Bot,
  CalendarDays,
  ChevronDown,
  FolderOpen,
  Home,
  LibraryBig,
  ListChecks,
  Menu,
  Plus,
  Settings,
  Sparkles,
  Target,
  UserRound,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { toast } from "sonner";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useSession } from "@/lib/semster-store";
import { newChat, setActiveAgent, useStudyWorkspace } from "@/lib/study-agent/store";
import { STUDY_AGENTS, type StudyAgentChoice, type StudyView } from "@/lib/study-agent/types";
import { cn } from "@/lib/utils";
import { StudyBadge } from "./shared";

const VIEW_HEADERS: Record<StudyView, { title: string; subtitle: string; icon: LucideIcon }> = {
  agent: {
    title: "Study Assistant",
    subtitle: "Chat with your materials, get explanations, summaries, quizzes, and more.",
    icon: Sparkles,
  },
  home: {
    title: "Study Agent Home",
    subtitle: "Your study workspace at a glance.",
    icon: Home,
  },
  library: {
    title: "My Library",
    subtitle: "Upload materials and manage how they are processed.",
    icon: LibraryBig,
  },
  work: {
    title: "My Work",
    subtitle: "Past chats, summaries, quizzes, exams and lesson plans.",
    icon: ListChecks,
  },
  collections: {
    title: "Collections",
    subtitle: "Group your study files by course or topic.",
    icon: FolderOpen,
  },
  progress: {
    title: "Learning Progress",
    subtitle: "Track topics covered across your study materials.",
    icon: Target,
  },
  calendar: {
    title: "Study Calendar",
    subtitle: "Suggested revision blocks based on your progress.",
    icon: CalendarDays,
  },
  settings: {
    title: "Study Agent Settings",
    subtitle: "Backend status, workspace mode and preview controls.",
    icon: Settings,
  },
};

function accountInitials(name: string): string {
  return name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

export function StudyAgentHeader({
  view,
  onMenu,
  onNavigate,
}: {
  view: StudyView;
  onMenu: () => void;
  onNavigate: (view: StudyView) => void;
}) {
  const meta = VIEW_HEADERS[view];
  const Icon = meta.icon;
  const session = useSession();
  const { activeAgent, mode, health } = useStudyWorkspace();
  const selectedAgent = STUDY_AGENTS.find((agent) => agent.id === activeAgent);

  const name = session?.guest ? "Guest" : session?.displayName || session?.id || "Student";

  const pickAgent = (value: StudyAgentChoice) => {
    setActiveAgent(value);
    if (value !== "auto") {
      const agent = STUDY_AGENTS.find((item) => item.id === value);
      if (agent) toast.info(`${agent.label} selected — ${agent.description}`);
    } else {
      toast.info("Auto routing is on — the Study Agent picks the right capability.");
    }
  };

  return (
    <header className="flex min-h-[68px] shrink-0 items-center gap-3 border-b border-border/70 bg-card/60 px-3 py-3 backdrop-blur sm:px-6">
      <button
        type="button"
        onClick={onMenu}
        aria-label="Open navigation"
        className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border bg-card text-foreground lg:hidden"
      >
        <Menu className="h-5 w-5" />
      </button>

      <div className="flex min-w-0 items-center gap-3">
        <span className="hidden h-11 w-11 shrink-0 place-items-center rounded-2xl bg-primary/10 text-primary sm:grid">
          <Icon className="h-5 w-5" />
        </span>
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h1 className="truncate font-display text-lg font-bold leading-tight sm:text-xl">
              {meta.title}
            </h1>
            {mode === "live" ? (
              <StudyBadge tone={health?.llm_configured === false ? "warning" : "success"}>
                {health?.llm_configured === false ? "Live · key missing" : "Live"}
              </StudyBadge>
            ) : mode === "preview" ? (
              <StudyBadge tone="warning">Sample preview</StudyBadge>
            ) : null}
          </div>
          <p className="hidden truncate text-xs text-muted-foreground sm:block">{meta.subtitle}</p>
        </div>
      </div>

      <div className="ms-auto flex shrink-0 items-center gap-1.5 sm:gap-2.5">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              aria-label="Choose Study Agent capability"
              className="inline-flex h-10 items-center gap-2 rounded-xl border bg-card px-2.5 text-sm font-semibold text-foreground shadow-soft transition hover:border-primary/40 sm:px-3.5"
            >
              <Bot className="h-4 w-4 text-primary" />
              <span className="hidden max-w-32 truncate sm:inline">
                {selectedAgent ? selectedAgent.label : "Study Agent"}
              </span>
              <ChevronDown className="h-4 w-4 text-muted-foreground" />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-64">
            <DropdownMenuLabel>Study Agent capability</DropdownMenuLabel>
            <DropdownMenuItem
              onSelect={() => pickAgent("auto")}
              className="flex-col items-start gap-0.5"
            >
              <span className="flex w-full items-center justify-between gap-2 font-semibold">
                Auto (Study Agent)
                {activeAgent === "auto" ? (
                  <span className="text-[11px] text-primary">Active</span>
                ) : null}
              </span>
              <span className="text-xs leading-5 text-muted-foreground">
                Picks the right agent from your question.
              </span>
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            {STUDY_AGENTS.map((agent) => (
              <DropdownMenuItem
                key={agent.id}
                onSelect={() => pickAgent(agent.id)}
                className="flex-col items-start gap-0.5"
              >
                <span className="flex w-full items-center justify-between gap-2 font-semibold">
                  {agent.label}
                  {activeAgent === agent.id ? (
                    <span className="text-[11px] text-primary">Active</span>
                  ) : null}
                </span>
                <span className="text-xs leading-5 text-muted-foreground">{agent.description}</span>
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>

        <button
          type="button"
          onClick={() => {
            newChat();
            onNavigate("agent");
          }}
          className="inline-flex h-10 items-center gap-1.5 rounded-xl border border-primary/40 bg-card px-3 text-sm font-semibold text-primary shadow-soft transition hover:bg-primary/5 sm:px-4"
        >
          <Plus className="h-4 w-4" />
          <span className="hidden sm:inline">New Chat</span>
        </button>

        <button
          type="button"
          aria-label="Notifications"
          title="Notifications are not connected to the Study Agent backend yet."
          onClick={() => toast.info("Study Agent notifications are not connected yet.")}
          className="relative hidden h-10 w-10 place-items-center rounded-full text-foreground/70 transition hover:bg-muted hover:text-foreground sm:grid"
        >
          <Bell className="h-[19px] w-[19px]" />
          <span className="absolute end-2 top-2 h-2 w-2 rounded-full border-2 border-card bg-destructive" />
        </button>

        <span
          title={name}
          aria-label={`Signed in as ${name}`}
          className={cn(
            "grid h-10 w-10 shrink-0 place-items-center overflow-hidden rounded-full border bg-primary/10 text-sm font-bold text-primary",
          )}
        >
          {session?.guest || !session ? (
            <UserRound className="h-[18px] w-[18px]" />
          ) : (
            accountInitials(name) || <UserRound className="h-[18px] w-[18px]" />
          )}
        </span>
      </div>
    </header>
  );
}
