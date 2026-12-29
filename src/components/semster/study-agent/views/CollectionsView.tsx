import { useState, type FormEvent } from "react";
import { FolderOpen, FolderPlus, Loader2, MessageSquare, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import {
  createNewCollection,
  deleteCollectionById,
  toggleFileSelection,
  useStudyWorkspace,
} from "@/lib/study-agent/store";
import type { StudyCollection, StudyView } from "@/lib/study-agent/types";
import { cn } from "@/lib/utils";
import { FileTypeBadge, StudyBadge } from "../shared";

export function StudyCollectionsView({ onNavigate }: { onNavigate: (view: StudyView) => void }) {
  const { collections, files, selectedFileIds, mode } = useStudyWorkspace();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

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

  const addCollectionToChat = (collection: StudyCollection) => {
    const usable = files.filter(
      (file) =>
        file.collection_id === collection.id &&
        (file.status === "READY" || file.status === "PARTIALLY_PROCESSED"),
    );
    if (!usable.length) {
      toast.info("No ready files in this collection yet.");
      return;
    }
    for (const file of usable) {
      if (!selectedFileIds.includes(file.id)) toggleFileSelection(file.id);
    }
    toast.success(
      `${usable.length} file${usable.length === 1 ? "" : "s"} from ${collection.name} added to Study context.`,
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
                <h2 className="font-display text-lg font-bold">Organise your materials</h2>
                {mode === "preview" ? <StudyBadge tone="warning">Sample preview</StudyBadge> : null}
              </div>
              <p className="mt-1 max-w-xl text-xs leading-5 text-muted-foreground">
                Group files by course or topic. Collections only organise files — deleting a
                collection never deletes the files themselves.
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
              placeholder="New collection name, e.g. Linear Algebra"
              className="h-10 w-full rounded-xl border bg-background px-3 text-sm outline-none focus:border-primary focus:ring-4 focus:ring-primary/15"
            />
          </label>
          <button
            type="submit"
            disabled={!name.trim() || busy}
            className="inline-flex h-10 items-center gap-2 rounded-xl bg-brand px-4 text-sm font-semibold text-navy shadow-soft transition hover:brightness-110 disabled:opacity-50"
          >
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
            Create collection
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
                      <h3 className="truncate font-display text-base font-bold">
                        {collection.name}
                      </h3>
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
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-3 rounded-xl border border-dashed px-3 py-4 text-xs leading-5 text-muted-foreground">
                    {mode === "live"
                      ? "No files in this collection yet. Move files here from My Library."
                      : "No example files are attached to this sample collection."}
                  </p>
                )}

                <div className="mt-4 flex flex-wrap items-center gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => addCollectionToChat(collection)}
                    disabled={!readyMembers.length}
                    className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-primary/30 bg-card px-3 text-xs font-semibold text-primary transition hover:bg-primary/5 disabled:cursor-not-allowed disabled:opacity-45"
                  >
                    <MessageSquare className="h-3.5 w-3.5" /> Use in chat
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
                    {confirming ? "Confirm delete" : "Delete collection"}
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
          <h3 className="mt-3 font-display text-lg font-bold">No collections yet</h3>
          <p className="mx-auto mt-1 max-w-md text-sm leading-6 text-muted-foreground">
            Create a collection above, then move files into it from My Library to keep each course
            organised.
          </p>
        </div>
      )}
    </div>
  );
}
