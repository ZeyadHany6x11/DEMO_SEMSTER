import { useState } from "react";
import {
  Check,
  FolderOpen,
  Layers,
  Loader2,
  MoreVertical,
  Pencil,
  Plus,
  RefreshCw,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { toast } from "sonner";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  retryFileProcessing,
  toggleFileSelection,
  useStudyWorkspace,
} from "@/lib/study-agent/store";
import { formatBytes, statusLabel } from "@/lib/study-agent/sample";
import type { StudyFile } from "@/lib/study-agent/types";
import { cn } from "@/lib/utils";
import { FileTypeBadge, StudyBadge } from "./shared";
import { StudyFileEditDialog } from "./StudyFileEditDialog";
import { STUDY_ACCEPT, useStudyUpload } from "./useStudyUpload";

function fileMetaLine(file: StudyFile): string {
  const unit = file.type.toLowerCase() === "pptx" ? "slides" : "pages";
  const sizeOrPages = file.page_count ? `${file.page_count} ${unit}` : formatBytes(file.size_bytes);
  return `${sizeOrPages} · ${statusLabel(file.status)}`;
}

function statusTone(status: StudyFile["status"]) {
  if (status === "READY") return "text-muted-foreground";
  if (status === "FAILED") return "text-destructive";
  if (status === "PARTIALLY_PROCESSED") return "text-warning";
  return "text-primary";
}

export function StudyContextPanel({ onOpenLibrary }: { onOpenLibrary: () => void }) {
  const { files, collections, selectedFileIds, mode, uploading } = useStudyWorkspace();
  const { inputRef, openPicker, onInputChange } = useStudyUpload();
  const [editing, setEditing] = useState<StudyFile | null>(null);
  const [retryingId, setRetryingId] = useState<string | null>(null);

  const retry = async (file: StudyFile) => {
    if (retryingId) return;
    setRetryingId(file.id);
    try {
      await retryFileProcessing(file.id);
      toast.success(`Retrying text extraction for ${file.name}.`);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "The file could not be retried.");
    } finally {
      setRetryingId(null);
    }
  };

  const ready = (file: StudyFile) =>
    file.status === "READY" || file.status === "PARTIALLY_PROCESSED";
  const groups = collections
    .map((collection) => ({
      collection,
      members: files.filter((file) => file.collection_id === collection.id),
    }))
    .filter((group) => group.members.length);
  const ungrouped = files.filter(
    (file) => !file.collection_id || !collections.some((c) => c.id === file.collection_id),
  );

  const toggleGroup = (members: StudyFile[]) => {
    const usable = members.filter(ready);
    const allSelected = usable.length > 0 && usable.every((f) => selectedFileIds.includes(f.id));
    for (const file of usable) {
      if (selectedFileIds.includes(file.id) === allSelected) toggleFileSelection(file.id);
    }
    toast.success(
      allSelected
        ? "Group removed from Study context."
        : `${usable.length} lecture${usable.length === 1 ? "" : "s"} added to Study context.`,
    );
  };

  const renderFile = (file: StudyFile) => {
    const selected = selectedFileIds.includes(file.id);
    const pending =
      file.status === "UPLOADING" || file.status === "QUEUED" || file.status === "PROCESSING";
    return (
      <div
        key={file.id}
        className={cn(
          "flex items-center gap-2 rounded-2xl border p-2 transition",
          selected ? "border-primary/25 bg-accent/50" : "border-transparent hover:bg-muted/50",
        )}
      >
        <button
          type="button"
          aria-pressed={selected}
          onClick={() => toggleFileSelection(file.id)}
          title={selected ? "Remove from Study context" : "Use this file in Study context"}
          className="flex min-w-0 flex-1 items-center gap-2.5 text-start"
        >
          <FileTypeBadge type={file.type} className="h-9 w-9 rounded-xl text-[9px]" />
          <span className="min-w-0 flex-1">
            <span className="block truncate text-[13px] font-semibold leading-5">{file.name}</span>
            <span
              className={cn(
                "mt-0.5 flex items-center gap-1 truncate text-[11px] leading-4",
                statusTone(file.status),
              )}
            >
              {pending ? <Loader2 className="h-3 w-3 shrink-0 animate-spin" /> : null}
              {file.status === "FAILED" ? (
                <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-destructive" />
              ) : null}
              {fileMetaLine(file)}
            </span>
          </span>
        </button>
        {selected ? (
          <span
            className="grid h-7 w-7 shrink-0 place-items-center rounded-full text-primary"
            title="Included in your Study context"
          >
            <Check className="h-4 w-4" />
          </span>
        ) : (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <button
                type="button"
                aria-label={`Actions for ${file.name}`}
                className="grid h-7 w-7 shrink-0 place-items-center rounded-lg text-muted-foreground transition hover:bg-muted hover:text-foreground"
              >
                <MoreVertical className="h-4 w-4" />
              </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-52">
              <DropdownMenuLabel className="truncate text-xs">{file.name}</DropdownMenuLabel>
              <DropdownMenuItem onSelect={() => setEditing(file)}>
                <Pencil className="h-4 w-4" /> Rename or move to group
              </DropdownMenuItem>
              {file.status === "FAILED" && mode === "live" ? (
                <DropdownMenuItem onSelect={() => void retry(file)}>
                  <RefreshCw className="h-4 w-4" /> Retry processing
                </DropdownMenuItem>
              ) : null}
              <DropdownMenuSeparator />
              <DropdownMenuItem
                onSelect={() => setEditing(file)}
                className="text-destructive focus:bg-destructive/10 focus:text-destructive"
              >
                <Trash2 className="h-4 w-4" /> Delete file
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        )}
        {selected && file.status === "FAILED" && mode === "live" ? (
          <button
            type="button"
            onClick={() => void retry(file)}
            disabled={retryingId === file.id}
            className="inline-flex h-8 shrink-0 items-center gap-1 rounded-lg border border-destructive/30 px-2 text-[11px] font-semibold text-destructive transition hover:bg-destructive/5 disabled:opacity-60"
          >
            {retryingId === file.id ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <RefreshCw className="h-3.5 w-3.5" />
            )}
            Retry
          </button>
        ) : null}
      </div>
    );
  };

  return (
    <>
      <section
        aria-label="Study context"
        className="rounded-2xl border border-border/70 bg-card p-4 shadow-soft"
      >
        <div className="flex items-start gap-3">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-accent text-accent-foreground">
            <Layers className="h-5 w-5" />
          </span>
          <div className="min-w-0">
            <h2 className="font-display text-[17px] font-bold leading-tight">Study context</h2>
            <p className="mt-0.5 text-xs leading-5 text-muted-foreground">
              Manage your current study materials.
            </p>
          </div>
        </div>

        <div className="mt-4 flex items-center justify-between gap-2">
          <span className="rounded-full bg-primary/10 px-2.5 py-0.5 text-[11px] font-semibold text-primary">
            Selected
          </span>
          <span className="text-[11px] text-muted-foreground">
            {selectedFileIds.length} of {files.length} in context
          </span>
        </div>

        <div className="mt-2.5 space-y-1.5">
          {files.length ? (
            <div className="max-h-[340px] space-y-3 overflow-y-auto pe-0.5">
              {groups.map(({ collection, members }) => {
                const usable = members.filter(ready);
                const selectedCount = usable.filter((f) =>
                  selectedFileIds.includes(f.id),
                ).length;
                const allSelected = usable.length > 0 && selectedCount === usable.length;
                return (
                  <div key={collection.id}>
                    <div className="flex items-center gap-2 px-1 pb-1">
                      <FolderOpen className="h-3.5 w-3.5 shrink-0 text-primary" />
                      <span className="min-w-0 flex-1 truncate text-xs font-bold">
                        {collection.name}
                      </span>
                      <span className="shrink-0 text-[10px] text-muted-foreground">
                        {selectedCount}/{members.length} in context
                      </span>
                      <button
                        type="button"
                        disabled={!usable.length}
                        onClick={() => toggleGroup(members)}
                        className="shrink-0 rounded-full border border-primary/30 px-2 py-0.5 text-[10px] font-semibold text-primary transition hover:bg-primary/5 disabled:opacity-45"
                      >
                        {allSelected ? "Remove group" : "Select group"}
                      </button>
                    </div>
                    <div className="space-y-1.5 border-s-2 border-primary/15 ps-2">
                      {members.map(renderFile)}
                    </div>
                  </div>
                );
              })}
              {ungrouped.length ? (
                <div>
                  {groups.length ? (
                    <p className="px-1 pb-1 text-xs font-bold text-muted-foreground">
                      Not in a group
                    </p>
                  ) : null}
                  <div className="space-y-1.5">{ungrouped.map(renderFile)}</div>
                </div>
              ) : null}
            </div>
          ) : (
            <div className="rounded-2xl border border-dashed bg-muted/30 px-4 py-6 text-center">
              <span className="mx-auto grid h-10 w-10 place-items-center rounded-xl bg-accent text-accent-foreground">
                <UploadCloud className="h-5 w-5" />
              </span>
              <p className="mt-2 text-sm font-semibold">No study files yet</p>
              <p className="mt-1 text-xs leading-5 text-muted-foreground">
                {mode === "live"
                  ? "Upload a PDF, DOCX, PPTX, XLSX or text file to start studying from your own materials."
                  : "The sample preview includes example files once you connect the backend."}
              </p>
            </div>
          )}
        </div>

        <input
          ref={inputRef}
          type="file"
          multiple
          accept={STUDY_ACCEPT}
          className="hidden"
          onChange={(event) => void onInputChange(event)}
        />
        <button
          type="button"
          onClick={openPicker}
          disabled={uploading}
          className="mt-3 flex h-10 w-full items-center justify-center gap-2 rounded-xl border border-primary/30 bg-card text-sm font-semibold text-primary transition hover:bg-primary/5 disabled:opacity-60"
        >
          {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
          {uploading ? "Uploading…" : "Add more files"}
        </button>

        {files.length ? (
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
            <span>
              {mode === "live"
                ? "Ready files are searchable in chat. Up to 25 MB per file."
                : "Sample preview — these example files are not tied to your account."}
            </span>
            <button
              type="button"
              onClick={onOpenLibrary}
              className="font-semibold text-primary underline-offset-2 hover:underline"
            >
              My Library
            </button>
          </div>
        ) : null}

        {mode === "live" && files.some((file) => file.status === "PARTIALLY_PROCESSED") ? (
          <StudyBadge tone="warning" className="mt-2">
            Some files are searchable by keywords only
          </StudyBadge>
        ) : null}
      </section>

      <StudyFileEditDialog
        file={editing}
        collections={collections}
        onClose={() => setEditing(null)}
      />
    </>
  );
}
