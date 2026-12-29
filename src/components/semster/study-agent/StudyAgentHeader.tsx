import {
  Bot,
  CalendarDays,
  ChevronDown,
  CircleHelp,
  ClipboardList,
  FileText,
  FolderOpen,
  Home,
  LibraryBig,
  ListChecks,
  MoreHorizontal,
  Plus,
  Settings,
  Sparkles,
  Target,
  Video,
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
import { newChat, setActiveAgent, useStudyWorkspace } from "@/lib/study-agent/store";
import { STUDY_AGENTS, type StudyAgentChoice, type StudyView } from "@/lib/study-agent/types";
import { cn } from "@/lib/utils";
import { StudyBadge } from "./shared";

const VIEW_HEADERS: Record<StudyView, { title: string; subtitle: string; icon: LucideIcon }> = {
  agent: {
    title: "Study Chat",
    subtitle: "Ask your materials for explanations, summaries, quizzes, exams and video lessons.",
    icon: Sparkles,
  },
  home: {
    title: "Study Assistant Home",
    subtitle: "Your study workspace at a glance.",
    icon: Home,
  },
  library: {
    title: "My Library",
    subtitle: "Upload your private study materials and manage how they are processed.",
    icon: LibraryBig,
  },
  summaries: {
    title: "Summaries",
    subtitle: "Document summaries generated from your selected study materials.",
    icon: FileText,
  },
  quizzes: {
    title: "Quizzes",
    subtitle: "Practice quizzes generated from your study materials.",
    icon: CircleHelp,
  },
  exams: {
    title: "Exams",
    subtitle: "Mock exam papers and mark schemes generated from your materials.",
    icon: ClipboardList,
  },
  materials: {
    title: "Study Materials",
    subtitle: "Group your study files by course or topic.",
    icon: FolderOpen,
  },
  collections: {
    title: "Study Materials",
    subtitle: "Group your study files by course or topic.",
    icon: FolderOpen,
  },
  generated: {
    title: "Generated Content",
    subtitle: "Every summary, quiz, exam, video lesson and course search you have created.",
    icon: ListChecks,
  },
  videos: {
    title: "Video Lessons",
    subtitle: "Narrated video lessons rendered from your study materials.",
    icon: Video,
  },
  work: {
    title: "Generated Content",
    subtitle: "Conversations and generated content saved in your workspace.",
    icon: ListChecks,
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
    title: "Study Assistant Settings",
    subtitle: "Backend status, workspace mode and preview controls.",
    icon: Settings,
  },
};

const MORE_ITEMS: Array<{ view: StudyView; label: string; icon: LucideIcon }> = [
  { view: "home", label: "Study Assistant Home", icon: Home },
  { view: "progress", label: "Learning Progress", icon: Target },
  { view: "calendar", label: "Study Calendar", icon: CalendarDays },
  { view: "settings", label: "Settings & Health", icon: Settings },
];

export function StudyAgentHeader({
  view,
  onNavigate,
}: {
  view: StudyView;
  onNavigate: (view: StudyView) => void;
}) {
  const meta = VIEW_HEADERS[view];
  const Icon = meta.icon;
  const { activeAgent, mode, health } = useStudyWorkspace();
  const selectedAgent = STUDY_AGENTS.find((agent) => agent.id === activeAgent);

  const pickAgent = (value: StudyAgentChoice) => {
    setActiveAgent(value);
    if (value !== "auto") {
      const agent = STUDY_AGENTS.find((item) => item.id === value);
      if (agent) toast.info(`${agent.label} selected - ${agent.description}`);
    } else {
      toast.info("Auto routing is on - the Study Assistant picks the right capability.");
    }
  };

  return (
    <div className="flex shrink-0 flex-wrap items-start justify-between gap-3 border-b border-border/70 bg-card/70 px-4 py-4 backdrop-blur sm:px-6">
      <div className="flex min-w-0 items-center gap-3">
        <span className="hidden h-11 w-11 shrink-0 place-items-center rounded-xl bg-navy text-brand sm:grid">
          <Icon className="h-5 w-5" />
        </span>
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="truncate font-display text-xl font-bold leading-tight sm:text-2xl">
              {meta.title}
            </h1>
            {mode === "live" ? (
              <StudyBadge tone={health?.llm_configured === false ? "warning" : "success"}>
                {health?.llm_configured === false ? "Live - key missing" : "Live"}
              </StudyBadge>
            ) : mode === "preview" ? (
              <StudyBadge tone="warning">Sample preview</StudyBadge>
            ) : null}
          </div>
          <p className="mt-1 text-xs leading-5 text-muted-foreground sm:text-sm">{meta.subtitle}</p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {view === "agent" ? (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <button
                type="button"
                aria-label="Choose Study Assistant capability"
                className="inline-flex h-10 items-center gap-2 rounded-xl border border-border/70 bg-card px-3 text-sm font-semibold text-foreground shadow-soft transition hover:border-primary/40"
              >
                <Bot className="h-4 w-4 text-primary" />
                <span className="hidden max-w-32 truncate sm:inline">
                  {selectedAgent ? selectedAgent.label : "Study Assistant"}
                </span>
                <ChevronDown className="h-4 w-4 text-muted-foreground" />
              </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-64">
              <DropdownMenuLabel>Study Assistant capability</DropdownMenuLabel>
              <DropdownMenuItem
                onSelect={() => pickAgent("auto")}
                className="flex-col items-start gap-0.5"
              >
                <span className="flex w-full items-center justify-between gap-2 font-semibold">
                  Auto (Study Assistant)
                  {activeAgent === "auto" ? (
                    <span className="text-[11px] text-primary">Active</span>
                  ) : null}
                </span>
                <span className="text-xs leading-5 text-muted-foreground">
                  Picks the right capability from your question.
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
                  <span className="text-xs leading-5 text-muted-foreground">
                    {agent.description}
                  </span>
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
        ) : null}

        <button
          type="button"
          onClick={() => {
            newChat();
            onNavigate("agent");
          }}
          className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-brand px-3.5 text-sm font-semibold text-navy shadow-soft transition hover:brightness-110"
        >
          <Plus className="h-4 w-4" />
          <span className="hidden sm:inline">New Chat</span>
        </button>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              aria-label="More Study Assistant sections"
              className={cn(
                "inline-flex h-10 items-center gap-2 rounded-xl border border-border/70 bg-card px-3 text-sm font-semibold text-foreground shadow-soft transition hover:border-primary/40",
              )}
            >
              <MoreHorizontal className="h-4 w-4 text-muted-foreground" />
              <span className="hidden sm:inline">More</span>
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56">
            <DropdownMenuLabel>Study workspace</DropdownMenuLabel>
            {MORE_ITEMS.map(({ view: target, label, icon: ItemIcon }) => (
              <DropdownMenuItem
                key={target}
                onSelect={() => onNavigate(target)}
                className="flex items-center gap-2"
              >
                <ItemIcon className="h-4 w-4 text-muted-foreground" />
                {label}
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>
  );
}
