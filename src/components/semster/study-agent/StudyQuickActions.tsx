import { BrainCircuit, ClipboardList, Globe, ListChecks, Video } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { STUDY_QUICK_ACTIONS } from "@/lib/study-agent/sample";
import type { StudyAgentChoice } from "@/lib/study-agent/types";

export type StudyQuickAction = {
  id: string;
  label: string;
  prompt: string;
  agent: StudyAgentChoice;
};

const ACTION_ICONS: Record<string, LucideIcon> = {
  summarize: ListChecks,
  quiz: BrainCircuit,
  exam: ClipboardList,
  video: Video,
  courses: Globe,
};

export function StudyQuickActions({
  onAction,
  disabled = false,
}: {
  onAction: (action: StudyQuickAction) => void;
  disabled?: boolean;
}) {
  return (
    <div aria-label="Quick actions" className="flex flex-wrap items-center justify-center gap-2">
      {STUDY_QUICK_ACTIONS.map((action) => {
        const Icon = ACTION_ICONS[action.id] ?? BrainCircuit;
        return (
          <button
            key={action.id}
            type="button"
            disabled={disabled}
            title={`Send: "${action.prompt}"`}
            onClick={() =>
              onAction({
                id: action.id,
                label: action.label,
                prompt: action.prompt,
                agent: action.agent,
              })
            }
            className="inline-flex h-9 items-center gap-2 rounded-full border border-border/70 bg-card px-3.5 text-xs font-semibold text-foreground/80 shadow-soft transition hover:border-primary/40 hover:bg-primary/5 hover:text-primary disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Icon className="h-3.5 w-3.5 text-primary" />
            {action.label}
          </button>
        );
      })}
    </div>
  );
}
