import type {
  StudyAgentId,
  StudyArtifact,
  StudyAttempt,
  StudyChatResponse,
  StudyCollection,
  StudyConversation,
  StudyFile,
  StudyHealth,
  StudyMessage,
  StudyProgress,
} from "./types";

/**
 * Browser client for the Python Study Agent backend (`/api/study/*`).
 *
 * The browser never talks to the model provider directly. Requests rely on the
 * student session cookie, or the guest header for guest-scoped endpoints.
 */

export class StudyApiError extends Error {
  readonly status: number;
  readonly unreachable: boolean;

  constructor(message: string, options: { status?: number; unreachable?: boolean } = {}) {
    super(message);
    this.name = "StudyApiError";
    this.status = options.status ?? 0;
    this.unreachable = options.unreachable ?? false;
  }
}

type ApiSession = {
  guest?: boolean;
  guestId?: string;
} | null;

export type StudyApiOptions = {
  getSession: () => ApiSession;
  baseUrl?: string;
};

let options: StudyApiOptions = { getSession: () => null };

/** The workspace store wires in the browser session getter once on the client. */
export function configureStudyApi(next: StudyApiOptions) {
  options = next;
}

function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const headers = new Headers(extra);
  const session = options.getSession();
  if (session?.guest && session.guestId) {
    headers.set("X-Guest-ID", session.guestId);
  }
  return Object.fromEntries(headers.entries());
}

function base(): string {
  return (options.baseUrl ?? "/api/study").replace(/\/$/, "");
}

async function parseError(response: Response): Promise<StudyApiError> {
  let detail = "";
  try {
    const text = await response.text();
    if (text) {
      try {
        const data = JSON.parse(text) as { detail?: unknown };
        detail = typeof data.detail === "string" ? data.detail : text;
      } catch {
        detail = text;
      }
    }
  } catch {
    /* ignore unreadable error body */
  }
  const fallback =
    response.status === 401
      ? "Your student session is required for this action."
      : response.status === 403
        ? "You do not have access to this Study Agent resource."
        : response.status === 404
          ? "The Study Agent endpoint was not found on the backend."
          : `The Study Agent backend returned HTTP ${response.status}.`;
  return new StudyApiError(detail.trim() || fallback, { status: response.status });
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = authHeaders(
    init.body !== undefined && !(init.body instanceof Blob)
      ? {
          "Content-Type": "application/json",
          ...(init.headers as Record<string, string> | undefined),
        }
      : (init.headers as Record<string, string> | undefined),
  );
  let response: Response;
  try {
    response = await fetch(`${base()}${path}`, {
      credentials: "include",
      ...init,
      headers,
    });
  } catch (error) {
    // User pressed Stop: propagate the abort silently, never as an error.
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new StudyApiError("The Study Agent backend could not be reached.", { unreachable: true });
  }
  if (!response.ok) throw await parseError(response);
  if (response.status === 204) return undefined as T;
  try {
    return (await response.json()) as T;
  } catch {
    throw new StudyApiError("The Study Agent backend returned an unreadable response.", {
      status: response.status,
    });
  }
}

function jsonBody(value: unknown): string {
  return JSON.stringify(value);
}

// ---------------------------------------------------------------------------
// Health
// ---------------------------------------------------------------------------

export async function checkHealth(): Promise<StudyHealth | null> {
  try {
    const response = await fetch(`${base()}/health`, {
      credentials: "include",
      headers: authHeaders({ Accept: "application/json" }),
    });
    if (!response.ok) return null;
    return (await response.json()) as StudyHealth;
  } catch {
    return null;
  }
}

// ---------------------------------------------------------------------------
// Files and collections
// ---------------------------------------------------------------------------

export function listFiles(): Promise<StudyFile[]> {
  return request<StudyFile[]>("/files");
}

export function getFileStatus(fileId: string): Promise<StudyFile> {
  return request<StudyFile>(`/files/${encodeURIComponent(fileId)}/status`);
}

export function uploadFile(file: File): Promise<StudyFile> {
  return request<StudyFile>(`/files?filename=${encodeURIComponent(file.name)}`, {
    method: "POST",
    headers: { "Content-Type": file.type || "application/octet-stream" },
    body: file,
  });
}

export function retryFile(fileId: string): Promise<StudyFile> {
  return request<StudyFile>(`/files/${encodeURIComponent(fileId)}/retry-processing`, {
    method: "POST",
  });
}

export function patchFile(
  fileId: string,
  patch: { name: string; collection_id?: string | null },
): Promise<StudyFile> {
  return request<StudyFile>(`/files/${encodeURIComponent(fileId)}`, {
    method: "PATCH",
    body: jsonBody(patch),
  });
}

export function deleteFile(fileId: string): Promise<{ deleted: boolean }> {
  return request<{ deleted: boolean }>(`/files/${encodeURIComponent(fileId)}`, {
    method: "DELETE",
  });
}

export function listCollections(): Promise<StudyCollection[]> {
  return request<StudyCollection[]>("/collections");
}

export function createCollection(name: string): Promise<StudyCollection> {
  return request<StudyCollection>("/collections", {
    method: "POST",
    body: jsonBody({ name }),
  });
}

export function renameCollection(
  collectionId: string,
  name: string,
): Promise<StudyCollection> {
  return request<StudyCollection>(`/collections/${encodeURIComponent(collectionId)}`, {
    method: "PATCH",
    body: jsonBody({ name }),
  });
}

export function addFilesToCollection(
  collectionId: string,
  fileIds: string[],
): Promise<StudyCollection> {
  return request<StudyCollection>(
    `/collections/${encodeURIComponent(collectionId)}/files`,
    { method: "POST", body: jsonBody({ file_ids: fileIds }) },
  );
}

export function removeFileFromCollection(
  collectionId: string,
  fileId: string,
): Promise<StudyCollection> {
  return request<StudyCollection>(
    `/collections/${encodeURIComponent(collectionId)}/files/${encodeURIComponent(fileId)}`,
    { method: "DELETE" },
  );
}

export function deleteCollection(collectionId: string): Promise<{ deleted: boolean }> {
  return request<{ deleted: boolean }>(`/collections/${encodeURIComponent(collectionId)}`, {
    method: "DELETE",
  });
}

// ---------------------------------------------------------------------------
// Conversations and messages
// ---------------------------------------------------------------------------

export function listConversations(): Promise<StudyConversation[]> {
  return request<StudyConversation[]>("/conversations");
}

export function createConversation(input: {
  title?: string;
  file_ids: string[];
}): Promise<StudyConversation> {
  return request<StudyConversation>("/conversations", {
    method: "POST",
    body: jsonBody({ ...(input.title ? { title: input.title } : {}), file_ids: input.file_ids }),
  });
}

export function getConversation(conversationId: string): Promise<StudyConversation> {
  return request<StudyConversation>(`/conversations/${encodeURIComponent(conversationId)}`);
}

export function patchConversation(
  conversationId: string,
  patch: { title?: string; file_ids?: string[] },
): Promise<StudyConversation> {
  return request<StudyConversation>(
    `/conversations/${encodeURIComponent(conversationId)}`,
    { method: "PATCH", body: jsonBody(patch) },
  );
}

export function deleteConversation(conversationId: string): Promise<{ deleted: boolean }> {
  return request<{ deleted: boolean }>(`/conversations/${encodeURIComponent(conversationId)}`, {
    method: "DELETE",
  });
}

export function sendMessage(
  conversationId: string,
  input: { message: string; file_ids: string[]; agent?: StudyAgentId | null },
  signal?: AbortSignal,
): Promise<StudyChatResponse> {
  return request<StudyChatResponse>(
    `/conversations/${encodeURIComponent(conversationId)}/messages`,
    {
      method: "POST",
      signal,
      body: jsonBody({
        message: input.message,
        file_ids: input.file_ids,
        ...(input.agent ? { agent: input.agent } : {}),
      }),
    },
  );
}

// ---------------------------------------------------------------------------
// Artifacts, progress, jobs
// ---------------------------------------------------------------------------

export function listArtifacts(): Promise<StudyArtifact[]> {
  return request<StudyArtifact[]>("/artifacts");
}

export function deleteArtifact(artifactId: string): Promise<{ deleted: boolean }> {
  return request<{ deleted: boolean }>(`/artifacts/${encodeURIComponent(artifactId)}`, {
    method: "DELETE",
  });
}

export function getProgress(fileId?: string | null): Promise<StudyProgress> {
  const query = fileId ? `?file_id=${encodeURIComponent(fileId)}` : "";
  return request<StudyProgress>(`/progress${query}`);
}

// ---------------------------------------------------------------------------
// Backend grading, evaluation and rendered media
// ---------------------------------------------------------------------------

export function gradeQuiz(
  artifactId: string,
  answers: Record<string, number | string | null>,
): Promise<StudyAttempt> {
  return request<StudyAttempt>(`/artifacts/${encodeURIComponent(artifactId)}/quiz/grade`, {
    method: "POST",
    body: jsonBody({ answers }),
  });
}

export function evaluateExam(
  artifactId: string,
  answers: Record<string, number | string | null>,
): Promise<StudyAttempt> {
  return request<StudyAttempt>(`/artifacts/${encodeURIComponent(artifactId)}/exam/evaluate`, {
    method: "POST",
    body: jsonBody({ answers }),
  });
}

export function getLatestAttempt(artifactId: string, kind: "quiz" | "exam"): Promise<StudyAttempt> {
  return request<StudyAttempt>(
    `/artifacts/${encodeURIComponent(artifactId)}/attempts/latest?kind=${kind}`,
  );
}

export async function fetchArtifactMedia(artifactId: string): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(`${base()}/artifacts/${encodeURIComponent(artifactId)}/media`, {
      credentials: "include",
      headers: authHeaders({ Accept: "video/mp4" }),
    });
  } catch {
    throw new StudyApiError("The Study Assistant backend could not be reached.", {
      unreachable: true,
    });
  }
  if (!response.ok) throw await parseError(response);
  return response.blob();
}

/** Download any generated artifact (summary/quiz/exam/courses/video plan). */
export async function downloadArtifact(
  artifactId: string,
  format: "pdf" | "md" | "docx" | "pptx",
  title: string,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(
      `${base()}/artifacts/${encodeURIComponent(artifactId)}/download?format=${format}`,
      { credentials: "include", headers: authHeaders({ Accept: "*/*" }) },
    );
  } catch {
    throw new StudyApiError("The Study Assistant backend could not be reached.", {
      unreachable: true,
    });
  }
  if (!response.ok) throw await parseError(response);
  const blob = await response.blob();
  const slug =
    title.replace(/[^\w\u0600-\u06FF-]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 70) ||
    "artifact";
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${slug}.${format}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

/** Download a video lesson's slides (PPTX / PDF / PNG zip). */
export async function downloadSlides(
  artifactId: string,
  format: "pptx" | "pdf" | "png",
  title: string,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(
      `${base()}/artifacts/${encodeURIComponent(artifactId)}/slides?format=${format}`,
      { credentials: "include", headers: authHeaders({ Accept: "*/*" }) },
    );
  } catch {
    throw new StudyApiError("The Study Assistant backend could not be reached.", {
      unreachable: true,
    });
  }
  if (!response.ok) throw await parseError(response);
  const blob = await response.blob();
  const slug =
    title.replace(/[^\w\u0600-\u06FF-]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 70) ||
    "lesson";
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${slug}-slides.${format === "png" ? "zip" : format}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export type StudyMessageView = StudyMessage;

/** Stop a video render quietly (no error state is shown to the student). */
export function cancelArtifactRender(artifactId: string): Promise<unknown> {
  return request(`/artifacts/${encodeURIComponent(artifactId)}/cancel-render`, {
    method: "POST",
  });
}
