import { useMemo, useState } from "react";
import {
  LibraryBig,
  Loader2,
  MessageSquare,
  Pencil,
  RefreshCw,
  Search,
  UploadCloud,
} from "lucide-react";
import { toast } from "sonner";
import {
  retryFileProcessing,
  toggleFileSelection,
  useStudyWorkspace,
} from "@/lib/study-agent/store";
import { formatBytes, formatDate, statusLabel } from "@/lib/study-agent/sample";
import type { StudyFile, StudyView } from "@/lib/study-agent/types";
import { cn } from "@/lib/utils";
import { FileTypeBadge, StudyBadge } from "../shared";
import { StudyFileEditDialog } from "../StudyFileEditDialog";
import { STUDY_ACCEPT, useStudyUpload } from "../useStudyUpload";

function statusTone(
  status: StudyFile["status"],
): "success" | "warning" | "danger" | "primary" | "muted" {
  if (status === "READY") return "success";
  if (status === "FAILED") return "danger";
  if (status === "PARTIALLY_PROCESSED") return "warning";
  if (status === "UPLOADING" || status === "QUEUED" || status === "PROCESSING") return "primary";
  return "muted";
}

export function StudyLibraryView({ onNavigate }: { onNavigate: (view: StudyView) => void }) {
  const { files, collections, selectedFileIds, mode, uploading } = useStudyWorkspace();
  const { inputRef, openPicker, onInputChange } = useStudyUpload();
  const [query, setQuery] = useState("");
  const [collectionFilter, setCollectionFilter] = useState("all");
  const [editing, setEditing] = useState<StudyFile | null>(null);
  const [retryingId, setRetryingId] = useState<string | null>(null);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return files.filter((file) => {
      const matchesQuery = !needle || file.name.toLowerCase().includes(needle);
      const matchesCollection =
        collectionFilter === "all"
          ? true
          : collectionFilter === "none"
            ? !file.collection_id
            : file.collection_id === collectionFilter;
      return matchesQuery && matchesCollection;
    });
  }, [files, query, collectionFilter]);

  const collectionName = (id?: string | null) =>
    id
      ? (collections.find((collection) => collection.id === id)?.name ?? "Collection")
      : "No collection";

  const putInChat = (file: StudyFile) => {
    if (!selectedFileIds.includes(file.id)) toggleFileSelection(file.id);
    onNavigate("agent");
  };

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

  return (
    <div className="space-y-5">
      <section className="rounded-2xl border border-border/70 bg-card p-4 shadow-soft sm:p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex min-w-0 items-start gap-3">
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-accent text-accent-foreground">
              <LibraryBig className="h-5 w-5" />
            </span>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="font-display text-lg font-bold">Your study files</h2>
                {mode === "preview" ? <StudyBadge tone="warning">Sample preview</StudyBadge> : null}
              </div>
              <p className="mt-1 max-w-xl text-xs leading-5 text-muted-foreground">
                {mode === "live"
                  ? "Uploaded files are extracted, chunked and indexed for your account only. Select files to include them in Study context."
                  : "These sample files are stored in this browser only. Sign in with your Student ID and connect the backend to upload your own materials."}
              </p>
            </div>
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
            className="inline-flex h-10 items-center gap-2 rounded-xl bg-brand px-4 text-sm font-semibold text-navy shadow-soft transition hover:brightness-110 disabled:opacity-60"
          >
            {uploading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <UploadCloud className="h-4 w-4" />
            )}
            {uploading ? "Uploading…" : "Upload files"}
          </button>
        </div>
        <p className="mt-3 text-[11px] leading-5 text-muted-foreground">
          Supported: PDF, DOCX, PPTX, XLSX, TXT, Markdown, CSV, JSON, HTML and images (OCR not
          configured, so images need extracted text). Maximum 25 MB per file on the default backend
          configuration.
        </p>
      </section>

      <div className="flex flex-wrap items-center gap-2.5">
        <label className="flex h-10 min-w-[220px] flex-1 items-center gap-2 rounded-xl border border-border/70 bg-card px-3 shadow-soft focus-within:border-primary/50 focus-within:ring-4 focus-within:ring-primary/10">
          <Search className="h-4 w-4 shrink-0 text-muted-foreground" />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            aria-label="Search files"
            placeholder="Search your files…"
            className="h-full min-w-0 flex-1 bg-transparent text-sm outline-none"
          />
        </label>
        <select
          value={collectionFilter}
          onChange={(event) => setCollectionFilter(event.target.value)}
          aria-label="Filter by collection"
          className="h-10 rounded-xl border border-border/70 bg-card px-3 text-sm shadow-soft outline-none focus:border-primary/50"
        >
          <option value="all">All collections</option>
          <option value="none">No collection</option>
          {collections.map((collection) => (
            <option key={collection.id} value={collection.id}>
              {collection.name}
            </option>
          ))}
        </select>
        <span className="text-xs text-muted-foreground">
          {filtered.length} {filtered.length === 1 ? "file" : "files"}
        </span>
      </div>

      {filtered.length ? (
        <ul className="space-y-2.5">
          {filtered.map((file) => {
            const selected = selectedFileIds.includes(file.id);
            const pending =
              file.status === "UPLOADING" ||
              file.status === "QUEUED" ||
              file.status === "PROCESSING";
            return (
              <li
                key={file.id}
                className="rounded-2xl border border-border/70 bg-card p-3.5 shadow-soft sm:p-4"
              >
                <div className="flex flex-wrap items-start gap-3">
                  <FileTypeBadge type={file.type} />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="truncate text-sm font-semibold">{file.name}</p>
                      <StudyBadge tone={statusTone(file.status)}>
                        {pending ? <Loader2 className="h-3 w-3 animate-spin" /> : null}
                        {statusLabel(file.status)}
                      </StudyBadge>
                      {selected ? <StudyBadge tone="primary">In Study context</StudyBadge> : null}
                    </div>
                    <p className="mt-1 text-xs leading-5 text-muted-foreground">
                      {file.page_count
                        ? `${file.page_count} ${file.type.toLowerCase() === "pptx" ? "slides" : "pages"}`
                        : formatBytes(file.size_bytes)}{" "}
                      · {collectionName(file.collection_id)} · Added {formatDate(file.created_at)}
                    </p>
                    {file.error ? (
                      <p className="mt-1.5 rounded-lg border border-destructive/20 bg-destructive/5 px-2.5 py-1.5 text-xs leading-5 text-destructive">
                        {file.error}
                      </p>
                    ) : null}
                    {file.status === "PARTIALLY_PROCESSED" ? (
                      <p className="mt-1.5 text-xs leading-5 text-warning">
                        Text extraction only partly succeeded, so this file is searchable by
                        keywords only.
                      </p>
                    ) : null}
                  </div>
                  <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto sm:justify-end">
                    <button
                      type="button"
                      onClick={() => putInChat(file)}
                      className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-primary/30 bg-card px-3 text-xs font-semibold text-primary transition hover:bg-primary/5"
                    >
                      <MessageSquare className="h-3.5 w-3.5" />
                      {selected ? "Open in chat" : "Use in chat"}
                    </button>
                    {mode === "live" && file.status === "FAILED" ? (
                      <button
                        type="button"
                        onClick={() => void retry(file)}
                        disabled={retryingId === file.id}
                        className="inline-flex h-9 items-center gap-1.5 rounded-xl border px-3 text-xs font-semibold transition hover:bg-muted disabled:opacity-60"
                      >
                        {retryingId === file.id ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <RefreshCw className="h-3.5 w-3.5" />
                        )}
                        Retry processing
                      </button>
                    ) : null}
                    <button
                      type="button"
                      onClick={() => setEditing(file)}
                      aria-label={`Edit ${file.name}`}
                      className={cn(
                        "inline-flex h-9 items-center gap-1.5 rounded-xl border px-3 text-xs font-semibold transition hover:bg-muted",
                      )}
                    >
                      <Pencil className="h-3.5 w-3.5" /> Edit
                    </button>
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      ) : (
        <div className="rounded-2xl border border-dashed bg-card/60 px-6 py-14 text-center">
          <span className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-accent text-accent-foreground">
            <UploadCloud className="h-5 w-5" />
          </span>
          <h3 className="mt-3 font-display text-lg font-bold">
            {files.length ? "No files match these filters" : "Your library is empty"}
          </h3>
          <p className="mx-auto mt-1 max-w-md text-sm leading-6 text-muted-foreground">
            {files.length
              ? "Try a different search term or collection filter."
              : mode === "live"
                ? "Upload your first study file to start asking the Study Assistant about your own materials."
                : "The sample preview normally includes example files. You can reopen the sample workspace from Settings, or connect the backend to add your own."}
          </p>
          {files.length ? (
            <button
              type="button"
              onClick={() => {
                setQuery("");
                setCollectionFilter("all");
              }}
              className="mt-4 inline-flex h-9 items-center rounded-xl border px-3.5 text-xs font-semibold transition hover:bg-muted"
            >
              Clear filters
            </button>
          ) : null}
        </div>
      )}

      <StudyFileEditDialog
        file={editing}
        collections={collections}
        onClose={() => setEditing(null)}
      />
    </div>
  );
}
