import { useState, type FormEvent } from "react";
import {
  Check,
  FolderOpen,
  FolderPlus,
  Loader2,
  MessageSquare,
  MessageSquarePlus,
  Pencil,
  Plus,
  Trash2,
  X,
} from "lucide-react";
import { toast } from "sonner";
import {
  createNewCollection,
  deleteCollectionById,
  newChat,
  renameOrMoveFile,
  toggleFileSelection,
  useStudyWorkspace,
} from "@/lib/study-agent/store";
import { renameCollection } from "@/lib/study-agent/api";
import type { StudyCollection, StudyView } from "@/lib/study-agent/types";
import { cn } from "@/lib/utils";
import { FileTypeBadge, StudyBadge } from "../shared";

export function StudyCollectionsView({ onNavigate }: { onNavigate: (view: StudyView) => void }) {
  const { collections, files, selectedFileIds, mode } = useStudyWorkspace();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState("");
  const [nameOverrides, setNameOverrides] = useState<Record<string, string>>({});
  const [addingToId, setAddingToId] = useState<string | null>(null);
  const [pickedIds, setPickedIds] = useState<string[]>([]);
  const [movingBusy, setMovingBusy] = useState(false);

  const displayName = (collection: StudyCollection) =>
    nameOverrides[collection.id] ?? collection.name;

  const saveRename = async (collection: StudyCollection) => {
    const clean = renameDraft.trim();
    setRenamingId(null);
    if (!clean || clean === displayName(collection)) return;
    setNameOverrides((prev) => ({ ...prev, [collection.id]: clean }));
    if (mode === "live") {
      try {
        await renameCollection(collection.id, clean);
        toast.success(`Group renamed to “${clean}”.`);
      } catch (error) {
        setNameOverrides((prev) => ({ ...prev, [collection.id]: collection.name }));
        toast.error(error instanceof Error ? error.message : "Rename failed.");
      }
    }
  };

  const moveFiles = async (collection: StudyCollection, fileIds: string[], target: string | null) => {
    if (!fileIds.length || movingBusy) return;
    setMovingBusy(true);
    try {
      for (const fileId of fileIds) {
        const file = files.find((item) => item.id === fileId);
        if (file) await renameOrMoveFile(file.id, file.name, target);
      }
      setPickedIds([]);
      setAddingToId(null);
      toast.success(
        target
          ? `${fileIds.length} file${fileIds.length === 1 ? "" : "s"} added to ${displayName(collection)}.`
          : "File removed from the group (it stays in your library).",
      );
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Files could not be moved.");
    } finally {
      setMovingBusy(false);
    }
  };

  const create = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const clean = name.trim();
    if (!clean || busy) return;
    setBusy(true);
    try {
      await createNewCollection(clean);
      setName("");
      toast.success(
        mode === "preview"
          ? `Sample collection “${clean}” added in this browser.`
          : `Collection “${clean}” created.`,
      );
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "The collection could not be created.");
    } finally {
      setBusy(false);
    }
  };

  const remove = async (collection: StudyCollection) => {
    if (confirmId !== collection.id) {
      setConfirmId(collection.id);
      return;
    }
    setDeletingId(collection.id);
    try {
      await deleteCollectionById(collection.id);
      setConfirmId(null);
      toast.success(`Collection “${collection.name}” deleted. Files stay in your library.`);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "The collection could not be deleted.");
    } finally {
      setDeletingId(null);
    }
  };

  const studyGroup = (collection: StudyCollection, freshChat: boolean) => {
    const usable = files.filter(
      (file) =>
        file.collection_id === collection.id &&
        (file.status === "READY" || file.status === "PARTIALLY_PROCESSED"),
    );
    if (!usable.length) {
      toast.info("No ready files in this group yet.");
      return;
    }
    if (freshChat) newChat();
    // Study context becomes exactly this course group — nothing else.
    const wanted = new Set(usable.map((file) => file.id));
    for (const file of files) {
      const selected = selectedFileIds.includes(file.id);
      if (wanted.has(file.id) !== selected) toggleFileSelection(file.id);
    }
    toast.success(
      `Studying ${displayName(collection)} — ${usable.length} lecture${usable.length === 1 ? "" : "s"} in context.`,
    );
    onNavigate("agent");
  };

  return (
    <div className="space-y-5">
      <section className="rounded-2xl border border-border/70 bg-card p-4 shadow-soft sm:p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-accent text-accent-foreground">
              <FolderPlus className="h-5 w-5" />
            </span>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="font-display text-lg font-bold">Course groups</h2>
                {mode === "preview" ? <StudyBadge tone="warning">Sample preview</StudyBadge> : null}
              </div>
              <p className="mt-1 max-w-xl text-xs leading-5 text-muted-foreground">
                Put every lecture of one course in one group, then study the whole group in
                chat — summaries, quizzes and exams use all its files together. Deleting a
                group never deletes the files themselves.
              </p>
            </div>
          </div>
        </div>
        <form onSubmit={create} className="mt-4 flex flex-wrap items-center gap-2">
          <label className="min-w-[220px] flex-1">
            <span className="sr-only">New collection name</span>
            <input
              value={name}
              onChange={(event) => setName(event.target.value)}
              maxLength={120}
              placeholder="Course name, e.g. Data Structures"
              className="h-10 w-full rounded-xl border bg-background px-3 text-sm outline-none focus:border-primary focus:ring-4 focus:ring-primary/15"
            />
          </label>
          <button
            type="submit"
            disabled={!name.trim() || busy}
            className="inline-flex h-10 items-center gap-2 rounded-xl bg-brand px-4 text-sm font-semibold text-navy shadow-soft transition hover:brightness-110 disabled:opacity-50"
          >
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
            Create group
          </button>
        </form>
        {mode === "preview" ? (
          <p className="mt-2 text-[11px] text-muted-foreground">
            In sample preview, collections you create are local to this browser only.
          </p>
        ) : null}
      </section>

      {collections.length ? (
        <div className="grid gap-4 md:grid-cols-2">
          {collections.map((collection) => {
            const members = files.filter((file) => file.collection_id === collection.id);
            const readyMembers = members.filter(
              (file) => file.status === "READY" || file.status === "PARTIALLY_PROCESSED",
            );
            const confirming = confirmId === collection.id;
            return (
              <section
                key={collection.id}
                className="flex flex-col rounded-2xl border border-border/70 bg-card p-4 shadow-soft"
              >
                <div className="flex items-start gap-3">
                  <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-accent text-accent-foreground">
                    <FolderOpen className="h-5 w-5" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      {renamingId === collection.id ? (
                        <span className="flex items-center gap-1.5">
                          <input
                            autoFocus
                            value={renameDraft}
                            maxLength={120}
                            onChange={(event) => setRenameDraft(event.target.value)}
                            onKeyDown={(event) => {
                              if (event.key === "Enter") void saveRename(collection);
                              if (event.key === "Escape") setRenamingId(null);
                            }}
                            className="h-8 w-44 rounded-lg border bg-background px-2 text-sm font-semibold outline-none focus:border-primary"
                            aria-label="Group name"
                          />
                          <button
                            type="button"
                            aria-label="Save group name"
                            onClick={() => void saveRename(collection)}
                            className="grid h-8 w-8 place-items-center rounded-lg bg-primary text-primary-foreground"
                          >
                            <Check className="h-4 w-4" />
                          </button>
                          <button
                            type="button"
                            aria-label="Cancel rename"
                            onClick={() => setRenamingId(null)}
                            className="grid h-8 w-8 place-items-center rounded-lg bg-muted text-muted-foreground"
                          >
                            <X className="h-4 w-4" />
                          </button>
                        </span>
                      ) : (
                        <>
                          <h3 className="truncate font-display text-base font-bold">
                            {displayName(collection)}
                          </h3>
                          <button
                            type="button"
                            aria-label={`Rename ${displayName(collection)}`}
                            onClick={() => {
                              setRenamingId(collection.id);
                              setRenameDraft(displayName(collection));
                            }}
                            className="grid h-7 w-7 place-items-center rounded-lg text-muted-foreground transition hover:bg-muted hover:text-foreground"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                          </button>
                        </>
                      )}
                      {collection.sample ? <StudyBadge tone="warning">Sample</StudyBadge> : null}
                    </div>
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      {mode === "preview"
                        ? `${collection.file_count} files in the sample catalog · ${members.length} example ${
                            members.length === 1 ? "file" : "files"
                          } shown`
                        : `${collection.file_count} ${collection.file_count === 1 ? "file" : "files"}`}
                    </p>
                  </div>
                </div>

                {members.length ? (
                  <ul className="mt-3 space-y-1.5">
                    {members.map((file) => (
                      <li
                        key={file.id}
                        className="flex items-center gap-2.5 rounded-xl border border-border/70 bg-background/60 p-2"
                      >
                        <FileTypeBadge type={file.type} className="h-8 w-8 rounded-lg text-[9px]" />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-xs font-semibold">{file.name}</span>
                          <span className="text-[11px] text-muted-foreground">
                            {file.status === "READY"
                              ? "Ready"
                              : file.status === "PARTIALLY_PROCESSED"
                                ? "Keyword search only"
                                : file.status === "FAILED"
                                  ? "Failed"
                                  : "Processing"}
                          </span>
                        </span>
                        <button
                          type="button"
                          aria-label={`Remove ${file.name} from group`}
                          title="Remove from group"
                          disabled={movingBusy}
                          onClick={() => void moveFiles(collection, [file.id], null)}
                          className="grid h-7 w-7 shrink-0 place-items-center rounded-lg text-muted-foreground transition hover:bg-destructive/10 hover:text-destructive disabled:opacity-50"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-3 rounded-xl border border-dashed px-3 py-4 text-xs leading-5 text-muted-foreground">
                    {mode === "live"
                      ? "No lectures in this group yet. Add files below."
                      : "No example files are attached to this sample collection."}
                  </p>
                )}

                {addingToId === collection.id ? (
                  <div className="mt-3 rounded-xl border border-border/70 bg-background/60 p-2.5">
                    <p className="px-1 pb-1.5 text-[11px] font-semibold text-muted-foreground">
                      Pick lecture files to add to {displayName(collection)}
                    </p>
                    <div className="max-h-44 space-y-1 overflow-y-auto">
                      {files
                        .filter((file) => file.collection_id !== collection.id)
                        .map((file) => {
                          const picked = pickedIds.includes(file.id);
                          return (
                            <button
                              key={file.id}
                              type="button"
                              aria-pressed={picked}
                              onClick={() =>
                                setPickedIds((prev) =>
                                  picked ? prev.filter((id) => id !== file.id) : [...prev, file.id],
                                )
                              }
                              className={cn(
                                "flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-start text-xs transition",
                                picked ? "bg-accent font-semibold" : "hover:bg-muted/60",
                              )}
                            >
                              <span
                                className={cn(
                                  "grid h-[18px] w-[18px] shrink-0 place-items-center rounded border",
                                  picked
                                    ? "border-primary bg-primary text-primary-foreground"
                                    : "border-border",
                                )}
                              >
                                {picked ? <Check className="h-3 w-3" /> : null}
                              </span>
                              <span className="min-w-0 flex-1 truncate">{file.name}</span>
                              {file.collection_id ? (
                                <span className="shrink-0 text-[10px] text-muted-foreground">
                                  in another group
                                </span>
                              ) : null}
                            </button>
                          );
                        })}
                      {!files.some((file) => file.collection_id !== collection.id) ? (
                        <p className="px-1 py-2 text-xs text-muted-foreground">
                          All your files are already in this group. Upload more from Study context.
                        </p>
                      ) : null}
                    </div>
                    <div className="flex gap-2 pt-2">
                      <button
                        type="button"
                        disabled={!pickedIds.length || movingBusy}
                        onClick={() => void moveFiles(collection, pickedIds, collection.id)}
                        className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-primary px-3 text-xs font-semibold text-primary-foreground disabled:opacity-50"
                      >
                        {movingBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
                        Add {pickedIds.length || ""} to group
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setAddingToId(null);
                          setPickedIds([]);
                        }}
                        className="inline-flex h-8 items-center rounded-lg bg-muted px-3 text-xs font-semibold"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : null}

                <div className="mt-4 flex flex-wrap items-center gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => studyGroup(collection, true)}
                    disabled={!readyMembers.length}
                    className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-primary px-3 text-xs font-semibold text-primary-foreground shadow-soft transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-45"
                  >
                    <MessageSquarePlus className="h-3.5 w-3.5" /> New chat with this group
                  </button>
                  <button
                    type="button"
                    onClick={() => studyGroup(collection, false)}
                    disabled={!readyMembers.length}
                    className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-primary/30 bg-card px-3 text-xs font-semibold text-primary transition hover:bg-primary/5 disabled:cursor-not-allowed disabled:opacity-45"
                  >
                    <MessageSquare className="h-3.5 w-3.5" /> Use in current chat
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setAddingToId(addingToId === collection.id ? null : collection.id);
                      setPickedIds([]);
                    }}
                    className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-border/70 bg-card px-3 text-xs font-semibold transition hover:bg-muted/60"
                  >
                    <Plus className="h-3.5 w-3.5" /> Add files
                  </button>
                  <button
                    type="button"
                    onClick={() => void remove(collection)}
                    disabled={deletingId === collection.id}
                    className={cn(
                      "ms-auto inline-flex h-9 items-center gap-1.5 rounded-xl border px-3 text-xs font-semibold transition disabled:opacity-60",
                      confirming
                        ? "border-destructive bg-destructive text-white hover:bg-destructive/90"
                        : "border-destructive/25 text-destructive hover:bg-destructive/5",
                    )}
                  >
                    {deletingId === collection.id ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Trash2 className="h-3.5 w-3.5" />
                    )}
                    {confirming ? "Confirm delete" : "Delete group"}
                  </button>
                </div>
              </section>
            );
          })}
        </div>
      ) : (
        <div className="rounded-2xl border border-dashed bg-card/60 px-6 py-14 text-center">
          <span className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-accent text-accent-foreground">
            <FolderOpen className="h-5 w-5" />
          </span>
          <h3 className="mt-3 font-display text-lg font-bold">No course groups yet</h3>
          <p className="mx-auto mt-1 max-w-md text-sm leading-6 text-muted-foreground">
            Create a group for a course above, add its lecture files, then hit
            “Study this group” to chat with the whole course at once.
          </p>
        </div>
      )}
    </div>
  );
}
