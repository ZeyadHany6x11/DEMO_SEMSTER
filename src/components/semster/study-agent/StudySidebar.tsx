import { useState, type ReactNode } from "react";
import { Link } from "@tanstack/react-router";
import {
  BarChart3,
  CalendarDays,
  ChevronDown,
  Folder,
  FolderOpen,
  GraduationCap,
  Home,
  LibraryBig,
  ListChecks,
  Settings,
  Sparkles,
  X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import type { StudyCollection, StudyView } from "@/lib/study-agent/types";
import type { StudyPreviewReason, StudyWorkspaceMode } from "@/lib/study-agent/store";

type SidebarProps = {
  view: StudyView;
  collections: StudyCollection[];
  mode: StudyWorkspaceMode;
  previewReason: StudyPreviewReason | null;
  llmConfigured: boolean;
  onNavigate: (view: StudyView) => void;
  onReconnect: () => void;
  onClose?: () => void;
};

function NavButton({
  active,
  icon: Icon,
  label,
  onClick,
  trailing,
}: {
  active: boolean;
  icon: LucideIcon;
  label: string;
  onClick: () => void;
  trailing?: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-start text-sm font-medium transition",
        active
          ? "bg-gradient-to-r from-primary/[0.14] to-primary/[0.06] text-primary shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--primary)_18%,transparent)]"
          : "text-foreground/75 hover:bg-muted hover:text-foreground",
      )}
    >
      <Icon
        className={cn("h-[18px] w-[18px] shrink-0", active ? "text-primary" : "text-foreground/55")}
      />
      <span className="min-w-0 flex-1 truncate">{label}</span>
      {trailing}
    </button>
  );
}

export function StudyAgentSidebar({
  view,
  collections,
  mode,
  previewReason,
  llmConfigured,
  onNavigate,
  onReconnect,
  onClose,
}: SidebarProps) {
  const [collectionsOpen, setCollectionsOpen] = useState(true);

  const go = (next: StudyView) => {
    onNavigate(next);
    onClose?.();
  };

  return (
    <div className="flex h-full w-[268px] max-w-[86vw] flex-col border-e border-border/70 bg-card text-foreground">
      <div className="px-5 pb-4 pt-5">
        <div className="flex items-center gap-3">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl bg-gradient-to-br from-primary to-[#7c5cff] text-white shadow-glow">
            <GraduationCap className="h-5 w-5" />
          </span>
          <div className="min-w-0">
            <p className="font-display text-[17px] font-bold leading-tight tracking-[0.04em]">
              SEMSTER <span className="text-primary">AI</span>
            </p>
            <p className="mt-0.5 truncate text-[11px] text-muted-foreground">
              Your Academic AI Companion
            </p>
          </div>
        </div>
      </div>

      <nav
        aria-label="Study Agent navigation"
        className="min-h-0 flex-1 space-y-0.5 overflow-y-auto px-3 pb-3"
      >
        <NavButton active={view === "home"} icon={Home} label="Home" onClick={() => go("home")} />
        <NavButton
          active={view === "agent"}
          icon={Sparkles}
          label="Study Agent"
          onClick={() => go("agent")}
        />
        <NavButton
          active={view === "library"}
          icon={LibraryBig}
          label="My Library"
          onClick={() => go("library")}
        />
        <NavButton
          active={view === "work"}
          icon={ListChecks}
          label="My Work"
          onClick={() => go("work")}
        />

        <div>
          <div
            className={cn(
              "flex items-center rounded-xl transition",
              view === "collections"
                ? "bg-gradient-to-r from-primary/[0.14] to-primary/[0.06] text-primary"
                : "text-foreground/75 hover:bg-muted hover:text-foreground",
            )}
          >
            <button
              type="button"
              onClick={() => go("collections")}
              aria-current={view === "collections" ? "page" : undefined}
              className="flex min-w-0 flex-1 items-center gap-3 rounded-s-xl px-3.5 py-2.5 text-start text-sm font-medium"
            >
              {collectionsOpen ? (
                <FolderOpen
                  className={cn(
                    "h-[18px] w-[18px] shrink-0",
                    view === "collections" ? "text-primary" : "text-foreground/55",
                  )}
                />
              ) : (
                <Folder
                  className={cn(
                    "h-[18px] w-[18px] shrink-0",
                    view === "collections" ? "text-primary" : "text-foreground/55",
                  )}
                />
              )}
              <span className="min-w-0 flex-1 truncate">Collections</span>
            </button>
            <button
              type="button"
              aria-expanded={collectionsOpen}
              aria-label={collectionsOpen ? "Collapse collections" : "Expand collections"}
              onClick={() => setCollectionsOpen((open) => !open)}
              className="grid h-9 w-9 shrink-0 place-items-center rounded-xl"
            >
              <ChevronDown
                className={cn(
                  "h-4 w-4 text-muted-foreground transition-transform hover:text-foreground",
                  collectionsOpen ? "rotate-0" : "-rotate-90",
                )}
              />
            </button>
          </div>
          {collectionsOpen ? (
            <div className="ms-5 mt-1 space-y-0.5 border-s border-border/70 ps-2">
              {collections.length ? (
                collections.map((collection) => (
                  <button
                    key={collection.id}
                    type="button"
                    onClick={() => go("collections")}
                    className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-start text-[13px] text-foreground/70 transition hover:bg-muted hover:text-foreground"
                  >
                    <Folder className="h-4 w-4 shrink-0 text-foreground/45" />
                    <span className="min-w-0 flex-1 truncate">{collection.name}</span>
                    <span className="shrink-0 rounded-md bg-muted px-1.5 py-0.5 text-[11px] font-semibold text-muted-foreground">
                      {collection.file_count}
                    </span>
                  </button>
                ))
              ) : (
                <p className="px-2.5 py-2 text-[12px] text-muted-foreground">
                  {mode === "live" ? "No collections yet." : "No collections."}
                </p>
              )}
            </div>
          ) : null}
        </div>

        <div className="space-y-0.5 pt-5">
          <NavButton
            active={view === "progress"}
            icon={BarChart3}
            label="Learning Progress"
            onClick={() => go("progress")}
          />
          <NavButton
            active={view === "calendar"}
            icon={CalendarDays}
            label="Calendar"
            onClick={() => go("calendar")}
          />
          <NavButton
            active={view === "settings"}
            icon={Settings}
            label="Settings"
            onClick={() => go("settings")}
          />
        </div>
      </nav>

      {/* Honest workspace status in place of the marketing/upgrade card. */}
      <div className="p-3">
        <div
          className={cn(
            "rounded-2xl border p-3.5 text-xs leading-5",
            mode === "live"
              ? "border-success/25 bg-success-soft/50"
              : "border-warning/30 bg-warning/10",
          )}
          role="status"
        >
          {mode === "live" ? (
            <>
              <p className="flex items-center gap-2 font-semibold text-foreground">
                <span className="h-2 w-2 rounded-full bg-success" />
                Live backend connected
              </p>
              <p className="mt-1 text-muted-foreground">
                {llmConfigured
                  ? "Answers come from the Python Study Agent (Qwen)."
                  : "Qwen API key is not configured on the backend yet, so chat will fail until it is set."}
              </p>
            </>
          ) : (
            <>
              <p className="flex items-center gap-2 font-semibold text-foreground">
                <span className="h-2 w-2 rounded-full bg-warning" />
                {mode === "loading" ? "Checking workspace…" : "Sample preview mode"}
              </p>
              <p className="mt-1 text-muted-foreground">
                {previewReason === "guest"
                  ? "You are exploring labelled sample data. Sign in with your Student ID to upload your own materials."
                  : "The live backend is offline, so you are viewing labelled sample data. Nothing here was generated from your files."}
              </p>
              {previewReason === "guest" ? (
                <Link
                  to="/"
                  onClick={() => onClose?.()}
                  className="mt-2 inline-flex items-center gap-1 font-semibold text-primary underline-offset-2 hover:underline"
                >
                  Sign in with Student ID
                </Link>
              ) : (
                <button
                  type="button"
                  onClick={() => {
                    onReconnect();
                    onClose?.();
                  }}
                  className="mt-2 inline-flex items-center gap-1 font-semibold text-primary underline-offset-2 hover:underline"
                >
                  Retry backend connection
                </button>
              )}
            </>
          )}
        </div>
      </div>

      {onClose ? (
        <button
          type="button"
          onClick={onClose}
          aria-label="Close navigation"
          className="absolute end-3 top-4 grid h-9 w-9 place-items-center rounded-xl bg-muted text-muted-foreground transition hover:text-foreground"
        >
          <X className="h-4 w-4" />
        </button>
      ) : null}
    </div>
  );
}
