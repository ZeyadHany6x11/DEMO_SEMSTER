import { useEffect, useState, type FormEvent } from "react";
import { Loader2, Trash2, X } from "lucide-react";
import { toast } from "sonner";
import { deleteFileById, renameOrMoveFile } from "@/lib/study-agent/store";
import type { StudyCollection, StudyFile } from "@/lib/study-agent/types";
import { cn } from "@/lib/utils";
import { FileTypeBadge } from "./shared";

/**
 * Rename / move / delete dialog shared by Study context and My Library.
 * In the labelled sample preview these actions only change local sample state.
 */
export function StudyFileEditDialog({
  file,
  collections,
  onClose,
}: {
  file: StudyFile | null;
  collections: StudyCollection[];
  onClose: () => void;
}) {
  const [name, setName] = useState("");
  const [collectionId, setCollectionId] = useState<string>("");
  const [busy, setBusy] = useState<"save" | "delete" | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => {
    if (!file) return;
    setName(file.name);
    setCollectionId(file.collection_id ?? "");
    setConfirmDelete(false);
    setBusy(null);
  }, [file]);

  useEffect(() => {
    if (!file) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !busy) onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [file, busy, onClose]);

  if (!file) return null;

  const save = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const clean = name.trim();
    if (!clean) {
      toast.error("Enter a file name.");
      return;
    }
    setBusy("save");
    try {
      await renameOrMoveFile(file.id, clean, collectionId || null);
      toast.success("File details saved.");
      onClose();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "The file could not be updated.");
    } finally {
      setBusy(null);
    }
  };

  const remove = async () => {
    if (!confirmDelete) {
      setConfirmDelete(true);
      return;
    }
    setBusy("delete");
    try {
      await deleteFileById(file.id);
      toast.success("File deleted.");
      onClose();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "The file could not be deleted.");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div
      className="fixed inset-0 z-[80] grid place-items-center bg-navy/45 p-4 backdrop-blur-sm"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !busy) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="study-file-dialog-title"
        className="w-full max-w-md rounded-2xl border border-border/70 bg-card p-5 shadow-soft"
      >
        <div className="flex items-start gap-3">
          <FileTypeBadge type={file.type} />
          <div className="min-w-0 flex-1">
            <h2 id="study-file-dialog-title" className="font-display text-base font-bold">
              Rename or move file
            </h2>
            <p className="mt-0.5 truncate text-xs text-muted-foreground">{file.name}</p>
          </div>
          <button
            type="button"
            aria-label="Close dialog"
            onClick={onClose}
            disabled={busy !== null}
            className="grid h-8 w-8 shrink-0 place-items-center rounded-lg text-muted-foreground transition hover:bg-muted hover:text-foreground"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={save} className="mt-4 space-y-4">
          <label className="block space-y-1.5">
            <span className="text-xs font-semibold text-foreground/80">File name</span>
            <input
              value={name}
              onChange={(event) => setName(event.target.value)}
              maxLength={240}
              autoFocus
              className="h-10 w-full rounded-xl border bg-background px-3 text-sm outline-none focus:border-primary focus:ring-4 focus:ring-primary/15"
            />
          </label>
          <label className="block space-y-1.5">
            <span className="text-xs font-semibold text-foreground/80">Collection</span>
            <select
              value={collectionId}
              onChange={(event) => setCollectionId(event.target.value)}
              className="h-10 w-full rounded-xl border bg-background px-3 text-sm outline-none focus:border-primary focus:ring-4 focus:ring-primary/15"
            >
              <option value="">No collection</option>
              {collections.map((collection) => (
                <option key={collection.id} value={collection.id}>
                  {collection.name}
                </option>
              ))}
            </select>
          </label>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <button
              type="button"
              onClick={remove}
              disabled={busy !== null}
              className={cn(
                "inline-flex h-10 items-center gap-2 rounded-xl border px-3.5 text-sm font-semibold transition disabled:opacity-50",
                confirmDelete
                  ? "border-destructive bg-destructive text-white hover:bg-destructive/90"
                  : "border-destructive/30 text-destructive hover:bg-destructive/5",
              )}
            >
              {busy === "delete" ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Trash2 className="h-4 w-4" />
              )}
              {confirmDelete ? "Confirm delete" : "Delete file"}
            </button>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onClose}
                disabled={busy !== null}
                className="inline-flex h-10 items-center rounded-xl px-3.5 text-sm font-semibold text-muted-foreground transition hover:bg-muted hover:text-foreground disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={busy !== null}
                className="inline-flex h-10 items-center gap-2 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground transition hover:bg-primary/90 disabled:opacity-60"
              >
                {busy === "save" ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Save changes
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
