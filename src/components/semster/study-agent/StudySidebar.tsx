import { useState, type ReactNode } from "react";
import { Link } from "@tanstack/react-router";
import {
  BarChart3,
  CalendarDays,
  Check,
  ChevronDown,
  Folder,
  FolderOpen,
  GraduationCap,
  Home,
  LibraryBig,
  ListChecks,
  MessageSquare,
  MessageSquarePlus,
  Pencil,
  Settings,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import type { StudyCollection, StudyView } from "@/lib/study-agent/types";
import {
  deleteConversationById,
  newChat,
  selectConversation,
  useStudyWorkspace,
  type StudyPreviewReason,
  type StudyWorkspaceMode,
} from "@/lib/study-agent/store";
import { patchConversation } from "@/lib/study-agent/api";
import { toast } from "sonner";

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

/** ChatGPT-style chat list: new chat, switch, rename, delete. */
export function StudyChatList({ onOpenChat }: { onOpenChat: () => void }) {
  const { conversations, activeConversationId, files, mode } = useStudyWorkspace();
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [titleOverrides, setTitleOverrides] = useState<Record<string, string>>({});
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const titleOf = (id: string, title: string) => titleOverrides[id] ?? title;

  const saveRename = async (id: string, current: string) => {
    const clean = draft.trim();
    setRenamingId(null);
    if (!clean || clean === current) return;
    setTitleOverrides((prev) => ({ ...prev, [id]: clean }));
    if (mode === "live") {
      try {
        await patchConversation(id, { title: clean });
      } catch (error) {
        setTitleOverrides((prev) => ({ ...prev, [id]: current }));
        toast.error(error instanceof Error ? error.message : "Rename failed.");
      }
    }
  };

  return (
    <div className="pt-4">
      <button
        type="button"
        onClick={() => {
          newChat();
          onOpenChat();
        }}
        className="flex w-full items-center gap-2.5 rounded-xl bg-gradient-to-r from-primary to-[#7c5cff] px-3.5 py-2.5 text-sm font-semibold text-white shadow-glow transition hover:brightness-110"
      >
        <MessageSquarePlus className="h-[18px] w-[18px]" />
        New chat
      </button>
      <p className="px-3.5 pb-1 pt-3 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">
        Your chats
      </p>
      <div className="space-y-0.5">
        {conversations.length ? (
          conversations.map((conversation) => {
            const active = conversation.id === activeConversationId;
            const contextCount = conversation.file_ids.filter((id) =>
              files.some((file) => file.id === id),
            ).length;
            if (renamingId === conversation.id) {
              return (
                <div key={conversation.id} className="flex items-center gap-1 px-1.5 py-1">
                  <input
                    autoFocus
                    value={draft}
                    maxLength={200}
                    onChange={(event) => setDraft(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter")
                        void saveRename(conversation.id, titleOf(conversation.id, conversation.title));
                      if (event.key === "Escape") setRenamingId(null);
                    }}
                    className="h-8 min-w-0 flex-1 rounded-lg border bg-background px-2 text-[13px] outline-none focus:border-primary"
                    aria-label="Chat title"
                  />
                  <button
                    type="button"
                    aria-label="Save chat title"
                    onClick={() =>
                      void saveRename(conversation.id, titleOf(conversation.id, conversation.title))
                    }
                    className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-primary text-primary-foreground"
                  >
                    <Check className="h-4 w-4" />
                  </button>
                </div>
              );
            }
            return (
              <div
                key={conversation.id}
                className={cn(
                  "group flex items-center gap-1 rounded-xl pe-1 transition",
                  active
                    ? "bg-gradient-to-r from-primary/[0.14] to-primary/[0.06] text-primary"
                    : "text-foreground/75 hover:bg-muted hover:text-foreground",
                )}
              >
                <button
                  type="button"
                  aria-current={active ? "true" : undefined}
                  onClick={() => {
                    void selectConversation(conversation.id);
                    onOpenChat();
                  }}
                  className="flex min-w-0 flex-1 items-center gap-2.5 rounded-s-xl px-3 py-2 text-start"
                >
                  <MessageSquare className="h-4 w-4 shrink-0 opacity-60" />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[13px] font-medium">
                      {titleOf(conversation.id, conversation.title) || "New chat"}
                    </span>
                    {contextCount ? (
                      <span className="block text-[10px] text-muted-foreground">
                        {contextCount} file{contextCount === 1 ? "" : "s"} in context
                      </span>
                    ) : null}
                  </span>
                </button>
                <button
                  type="button"
                  aria-label={`Rename chat ${titleOf(conversation.id, conversation.title)}`}
                  onClick={() => {
                    setRenamingId(conversation.id);
                    setDraft(titleOf(conversation.id, conversation.title));
                  }}
                  className="grid h-7 w-7 shrink-0 place-items-center rounded-lg text-muted-foreground opacity-0 transition hover:bg-background hover:text-foreground focus:opacity-100 group-hover:opacity-100"
                >
                  <Pencil className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  aria-label={
                    confirmDeleteId === conversation.id
                      ? "Confirm delete chat"
                      : `Delete chat ${titleOf(conversation.id, conversation.title)}`
                  }
                  title={confirmDeleteId === conversation.id ? "Click again to delete" : "Delete chat"}
                  onClick={() => {
                    if (confirmDeleteId !== conversation.id) {
                      setConfirmDeleteId(conversation.id);
                      return;
                    }
                    setConfirmDeleteId(null);
                    void deleteConversationById(conversation.id)
                      .then(() => toast.success("Chat deleted."))
                      .catch((error: unknown) =>
                        toast.error(error instanceof Error ? error.message : "Delete failed."),
                      );
                  }}
                  className={cn(
                    "grid h-7 w-7 shrink-0 place-items-center rounded-lg transition focus:opacity-100 group-hover:opacity-100",
                    confirmDeleteId === conversation.id
                      ? "bg-destructive text-white opacity-100"
                      : "text-muted-foreground opacity-0 hover:bg-destructive/10 hover:text-destructive",
                  )}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          })
        ) : (
          <p className="px-3.5 py-1.5 text-[12px] leading-5 text-muted-foreground">
            No chats yet. Start one for each topic or course.
          </p>
        )}
      </div>
    </div>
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
        <StudyChatList onOpenChat={() => go("agent")} />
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
              <span className="min-w-0 flex-1 truncate">Course groups</span>
            </button>
            <button
              type="button"
              aria-expanded={collectionsOpen}
              aria-label={collectionsOpen ? "Collapse course groups" : "Expand course groups"}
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
                  {mode === "live" ? "No course groups yet." : "No course groups."}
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
