import { useRef, type ChangeEvent } from "react";
import { toast } from "sonner";
import {
  uploadFiles,
  useStudyWorkspace,
  type StudyPreviewReason,
  type StudyWorkspaceMode,
} from "@/lib/study-agent/store";

/** File formats the Python backend extracts text from (see backend config). */
export const STUDY_ACCEPT =
  ".pdf,.docx,.pptx,.xlsx,.txt,.md,.markdown,.csv,.json,.html,.htm,.png,.jpg,.jpeg";

export function previewUploadMessage(
  mode: StudyWorkspaceMode,
  reason: StudyPreviewReason | null,
): string {
  if (reason === "guest" || mode === "preview") {
    if (reason === "guest") {
      return "Sign in with your Student ID to upload files and keep them in your personal library.";
    }
    return "The Study Assistant backend is not reachable right now, so uploads are disabled in sample preview.";
  }
  return "Uploads are available once the Study Assistant backend is connected.";
}

/**
 * Shared upload picker used by the composer and the Study context panel.
 * Preview mode explains why uploads are unavailable instead of pretending.
 */
export function useStudyUpload() {
  const inputRef = useRef<HTMLInputElement>(null);
  const { mode, previewReason, uploading } = useStudyWorkspace();

  const openPicker = () => {
    if (mode !== "live") {
      toast.error(
        previewReason === "guest"
          ? "Sign in with your Student ID to upload files and keep them in your personal library."
          : "The Study Assistant backend is not reachable right now, so uploads are disabled in sample preview.",
      );
      return;
    }
    if (uploading) return;
    inputRef.current?.click();
  };

  const onInputChange = async (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    if (!files.length) return;
    try {
      const result = await uploadFiles(files);
      if (result.errors.length) {
        toast.error(result.errors[0] ?? "One or more files could not be uploaded.");
      }
      if (result.uploaded > 0) {
        toast.success(
          `${result.uploaded} file${result.uploaded === 1 ? "" : "s"} uploaded. Text extraction has started.`,
        );
      }
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "The upload could not be started.");
    }
  };

  return { inputRef, openPicker, onInputChange, uploading };
}
