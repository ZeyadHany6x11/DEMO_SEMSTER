import { useSyncExternalStore } from "react";
import { getSession, type LocalSession } from "@/lib/semster-store";
import * as api from "./api";
import { StudyApiError, configureStudyApi } from "./api";
import { buildPreviewReply } from "./demo-agent";
import {
  SAMPLE_ARTIFACTS,
  SAMPLE_COLLECTION_FILES,
  SAMPLE_COLLECTIONS,
  SAMPLE_CONVERSATION,
  SAMPLE_FILES,
  SAMPLE_PROGRESS,
  makeId,
} from "./sample";
import type {
  StudyAgentChoice,
  StudyAgentId,
  StudyArtifact,
  StudyCollection,
  StudyConversation,
  StudyFile,
  StudyHealth,
  StudyMessage,
  StudyProgress,
} from "./types";

/**
 * Study Agent workspace state.
 *
 * Live mode talks to the Python backend under `/api/study/*`. Preview mode
 * (guest browsing or backend unreachable) is an explicitly labelled browser
 * sample workspace so the UI remains usable without pretending to be live.
 */

configureStudyApi({ getSession });

export type StudyWorkspaceMode = "loading" | "live" | "preview";
export type StudyPreviewReason = "guest" | "backend-unreachable";

export type FailedStudyRequest = {
  message: string;
  fileIds: string[];
  agent: StudyAgentChoice;
};

export type StudyWorkspaceState = {
  sessionKey: string | null;
  mode: StudyWorkspaceMode;
  previewReason: StudyPreviewReason | null;
  backendReachable: boolean | null;
  health: StudyHealth | null;
  files: StudyFile[];
  collections: StudyCollection[];
  conversations: StudyConversation[];
  activeConversationId: string | null;
  messages: StudyMessage[];
  artifacts: StudyArtifact[];
  progress: StudyProgress | null;
  selectedFileIds: string[];
  activeAgent: StudyAgentChoice;
  loading: boolean;
  sending: boolean;
  uploading: boolean;
  error: string | null;
  sendError: string | null;
  failedRequest: FailedStudyRequest | null;
};

const INITIAL_STATE: StudyWorkspaceState = {
  sessionKey: null,
  mode: "loading",
  previewReason: null,
  backendReachable: null,
  health: null,
  files: [],
  collections: [],
  conversations: [],
  activeConversationId: null,
  messages: [],
  artifacts: [],
  progress: null,
  selectedFileIds: [],
  activeAgent: "auto",
  loading: true,
  sending: false,
  uploading: false,
  error: null,
  sendError: null,
  failedRequest: null,
};

const SAMPLE_FILE_ID = "neural-networks";

let state: StudyWorkspaceState = INITIAL_STATE;
let currentSession: LocalSession | null = null;
let lastSessionKey: string | null = null;
let initToken = 0;
let pollTimer: ReturnType<typeof setTimeout> | null = null;
let pollFailures = 0;

const listeners = new Set<() => void>();

function setState(patch: Partial<StudyWorkspaceState>) {
  state = { ...state, ...patch };
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

const getSnapshot = () => state;
const getServerSnapshot = () => INITIAL_STATE;

export function useStudyWorkspace(): StudyWorkspaceState {
  return useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
}

/** Tool label shown while a live request is in flight. */
export function pendingToolLabel(agent: StudyAgentChoice): string {
  switch (agent) {
    case "tutor":
      return "Explaining from your materials…";
    case "summarizer":
      return "Summarizing your document…";
    case "quiz":
      return "Preparing a quiz…";
    case "exam":
      return "Preparing an exam paper…";
    case "course_search":
      return "Searching the web for courses…";
    case "video":
      return "Planning a video lesson…";
    default:
      return "Reviewing your materials…";
  }
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

function deriveTitle(message: string): string {
  const cleaned = message
    .replace(/[#>*_`]/g, "")
    .replace(/\s+/g, " ")
    .trim();
  return cleaned.length > 60 ? `${cleaned.slice(0, 57)}…` : cleaned || "New chat";
}

function isPendingFile(file: StudyFile): boolean {
  return file.status === "UPLOADING" || file.status === "QUEUED" || file.status === "PROCESSING";
}

function isPendingArtifact(artifact: StudyArtifact): boolean {
  if (artifact.sample) return false;
  if (artifact.type !== "video_plan") return false;
  const renderState = artifact.metadata.render_state;
  if (renderState === "queued" || renderState === "rendering") return true;
  return !renderState && artifact.status !== "FAILED" && artifact.status !== "COMPLETED";
}

function reconcileMessages(messages: StudyMessage[], artifacts: StudyArtifact[]): StudyMessage[] {
  if (!messages.length || !artifacts.length) return messages;
  const latest = new Map(artifacts.map((artifact) => [artifact.id, artifact]));
  let changed = false;
  const next = messages.map((message) => {
    if (!message.artifact) return message;
    const fresh = latest.get(message.artifact.id);
    if (!fresh || fresh === message.artifact) return message;
    if (
      fresh.status === message.artifact.status &&
      fresh.updated_at === message.artifact.updated_at &&
      fresh.metadata === message.artifact.metadata
    ) {
      return message;
    }
    changed = true;
    return { ...message, artifact: fresh };
  });
  return changed ? next : messages;
}

function defaultSelection(files: StudyFile[]): string[] {
  const first =
    files.find((file) => file.status === "READY" || file.status === "PARTIALLY_PROCESSED") ??
    files[0];
  return first ? [first.id] : [];
}

// ---------------------------------------------------------------------------
// Preview persistence helpers
// ---------------------------------------------------------------------------

type PreviewData = {
  files: StudyFile[];
  collections: StudyCollection[];
  collectionFiles: Record<string, string[]>;
  conversations: StudyConversation[];
  artifacts: StudyArtifact[];
  progress: StudyProgress | null;
  selectedFileIds: string[];
  activeConversationId: string | null;
};

const previewKey = (sessionKey: string) => `semster.study-agent.preview.v1:${sessionKey}`;

function defaultPreview(): PreviewData {
  return {
    files: SAMPLE_FILES,
    collections: SAMPLE_COLLECTIONS,
    collectionFiles: SAMPLE_COLLECTION_FILES,
    conversations: [SAMPLE_CONVERSATION],
    artifacts: SAMPLE_ARTIFACTS,
    progress: SAMPLE_PROGRESS,
    selectedFileIds: [SAMPLE_FILE_ID],
    activeConversationId: SAMPLE_CONVERSATION.id,
  };
}

function loadPreviewData(sessionKey: string): PreviewData {
  const fallback = defaultPreview();
  if (typeof window === "undefined") return fallback;
  try {
    const raw = window.localStorage.getItem(previewKey(sessionKey));
    if (!raw) return fallback;
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    const files = parsed["files"];
    const conversations = parsed["conversations"];
    const artifacts = parsed["artifacts"];
    const collections = parsed["collections"];
    if (!Array.isArray(files) || !Array.isArray(conversations) || !Array.isArray(artifacts)) {
      return fallback;
    }
    const storedCollectionFiles = parsed["collectionFiles"];
    const activeConversationId = parsed["activeConversationId"];
    const selected = parsed["selectedFileIds"];
    const progress = parsed["progress"];
    return {
      files: files as StudyFile[],
      collections: Array.isArray(collections)
        ? (collections as StudyCollection[])
        : fallback.collections,
      collectionFiles:
        storedCollectionFiles &&
        typeof storedCollectionFiles === "object" &&
        !Array.isArray(storedCollectionFiles)
          ? (storedCollectionFiles as Record<string, string[]>)
          : fallback.collectionFiles,
      conversations: conversations as StudyConversation[],
      artifacts: artifacts as StudyArtifact[],
      progress:
        progress === null || typeof progress === "object"
          ? (progress as StudyProgress | null)
          : fallback.progress,
      selectedFileIds: Array.isArray(selected)
        ? selected.filter((item): item is string => typeof item === "string")
        : fallback.selectedFileIds,
      activeConversationId: typeof activeConversationId === "string" ? activeConversationId : null,
    };
  } catch {
    return fallback;
  }
}

function persistPreview() {
  if (typeof window === "undefined" || state.mode !== "preview" || !state.sessionKey) return;
  const data: PreviewData = {
    files: state.files,
    collections: state.collections,
    collectionFiles: SAMPLE_COLLECTION_FILES,
    conversations: state.conversations,
    artifacts: state.artifacts,
    progress: state.progress,
    selectedFileIds: state.selectedFileIds,
    activeConversationId: state.activeConversationId,
  };
  try {
    window.localStorage.setItem(previewKey(state.sessionKey), JSON.stringify(data));
  } catch {
    /* storage may be full or blocked; preview still works in memory */
  }
}

function commitPreview(patch: Partial<StudyWorkspaceState>) {
  setState(patch);
  persistPreview();
}

function previewMessages(
  conversations: StudyConversation[],
  activeId: string | null,
): StudyMessage[] {
  if (!activeId) return [];
  return conversations.find((conversation) => conversation.id === activeId)?.messages ?? [];
}

function sessionKeyFor(session: LocalSession | null): string {
  if (!session) return "signed-out";
  return session.guest ? `guest:${session.guestId ?? "guest"}` : `student:${session.id}`;
}

// ---------------------------------------------------------------------------
// Session synchronization
// ---------------------------------------------------------------------------

function clearPoll() {
  if (pollTimer !== null) {
    clearTimeout(pollTimer);
    pollTimer = null;
  }
  pollFailures = 0;
}

export async function syncSession(
  session: LocalSession | null,
  options: { force?: boolean } = {},
): Promise<void> {
  if (typeof window === "undefined") return;
  const key = sessionKeyFor(session);
  currentSession = session;
  if (!options.force && key === lastSessionKey && state.sessionKey === key) return;
  lastSessionKey = key;
  const token = ++initToken;
  clearPoll();
  setState({ ...INITIAL_STATE, sessionKey: key, mode: "loading", loading: true });

  if (!session) {
    setState({ loading: false });
    return;
  }

  if (session.guest) {
    initPreview(key, "guest", token, true);
    return;
  }

  const health = await api.checkHealth();
  if (token !== initToken) return;
  if (!health) {
    initPreview(key, "backend-unreachable", token, false);
    return;
  }
  setState({ health, backendReachable: true });
  await loadLiveData(token, health, true);
}

function initPreview(
  key: string,
  reason: StudyPreviewReason,
  token: number,
  checkBackend: boolean,
) {
  const data = loadPreviewData(key);
  const selected = data.selectedFileIds.filter((id) => data.files.some((file) => file.id === id));
  const activeId =
    data.activeConversationId && data.conversations.some((c) => c.id === data.activeConversationId)
      ? data.activeConversationId
      : null;
  setState({
    sessionKey: key,
    mode: "preview",
    previewReason: reason,
    backendReachable: reason === "guest" ? null : false,
    health: null,
    files: data.files,
    collections: data.collections,
    conversations: data.conversations,
    activeConversationId: activeId,
    messages: previewMessages(data.conversations, activeId),
    artifacts: data.artifacts,
    progress: data.progress,
    selectedFileIds: selected.length ? selected : data.files.length ? [data.files[0]!.id] : [],
    activeAgent: "auto",
    loading: false,
    sending: false,
    uploading: false,
    error: null,
    sendError: null,
    failedRequest: null,
  });
  if (checkBackend) {
    void api.checkHealth().then((health) => {
      if (token !== initToken) return;
      setState({ backendReachable: health !== null, health });
    });
  }
}

function previewDisabledUploadMessage(): string {
  return state.previewReason === "guest"
    ? "Sign in with your Student ID to upload files and keep them in your personal library."
    : "The Study Agent backend is not reachable, so uploads are disabled in this sample preview.";
}

export async function reconnect(): Promise<void> {
  if (typeof window === "undefined") return;
  await syncSession(currentSession, { force: true });
}

export function resetPreviewWorkspace(): void {
  if (typeof window === "undefined" || !state.sessionKey) return;
  try {
    window.localStorage.removeItem(previewKey(state.sessionKey));
  } catch {
    /* ignore */
  }
  initPreview(state.sessionKey, state.previewReason ?? "guest", initToken, false);
}

// ---------------------------------------------------------------------------
// Live data loading and polling
// ---------------------------------------------------------------------------

async function fetchProgress(fileIds: string[]): Promise<StudyProgress | null> {
  const target = fileIds[0];
  try {
    return await api.getProgress(target);
  } catch {
    return null;
  }
}

async function loadLiveData(token: number, health: StudyHealth, initial: boolean): Promise<void> {
  try {
    const [files, collections, conversations, artifacts] = await Promise.all([
      api.listFiles(),
      api.listCollections(),
      api.listConversations(),
      api.listArtifacts(),
    ]);
    if (token !== initToken) return;

    let activeId: string | null = state.activeConversationId;
    let messages: StudyMessage[] = state.messages;
    let selected = state.selectedFileIds.filter((id) => files.some((file) => file.id === id));

    if (initial) {
      const candidate = conversations.find((c) => c.id === activeId) ?? conversations[0];
      if (candidate) {
        const detail = await api.getConversation(candidate.id);
        if (token !== initToken) return;
        activeId = detail.id;
        messages = detail.messages;
        const conversationFiles = detail.file_ids.filter((id) =>
          files.some((file) => file.id === id),
        );
        if (conversationFiles.length) selected = conversationFiles;
      } else {
        activeId = null;
        messages = [];
      }
    }

    if (!selected.length && files.length) {
      selected = defaultSelection(files);
    }

    const progress = await fetchProgress(selected);
    if (token !== initToken) return;

    setState({
      mode: "live",
      loading: false,
      error: null,
      health,
      backendReachable: true,
      files,
      collections,
      conversations,
      artifacts,
      activeConversationId: activeId,
      messages,
      selectedFileIds: selected,
      progress,
    });
    if (files.some(isPendingFile) || artifacts.some(isPendingArtifact)) schedulePoll(token);
  } catch (error) {
    if (token !== initToken) return;
    if (error instanceof StudyApiError && error.unreachable) {
      initPreview(
        state.sessionKey ?? lastSessionKey ?? "signed-out",
        "backend-unreachable",
        token,
        false,
      );
      return;
    }
    setState({
      loading: false,
      error: errorMessage(error, "Could not load your Study Agent workspace."),
    });
  }
}

function schedulePoll(token: number) {
  if (pollTimer !== null) return;
  pollTimer = setTimeout(async () => {
    pollTimer = null;
    if (token !== initToken || state.mode !== "live") return;
    try {
      const [files, artifacts] = await Promise.all([
        api.listFiles(),
        api.listArtifacts().catch(() => state.artifacts),
      ]);
      if (token !== initToken) return;
      pollFailures = 0;
      let selected = state.selectedFileIds.filter((id) => files.some((file) => file.id === id));
      if (!selected.length && state.selectedFileIds.length && files.length) {
        selected = defaultSelection(files);
      }
      setState({
        files,
        artifacts,
        messages: reconcileMessages(state.messages, artifacts),
        selectedFileIds: selected,
      });
      if (selected.length) {
        const progress = await api.getProgress(selected[0]!).catch(() => null);
        if (token === initToken && progress) setState({ progress });
      }
      if (files.some(isPendingFile) || artifacts.some(isPendingArtifact)) schedulePoll(token);
    } catch {
      pollFailures += 1;
      if (pollFailures < 5) schedulePoll(token);
    }
  }, 2500);
}

// ---------------------------------------------------------------------------
// Chat actions
// ---------------------------------------------------------------------------

export async function sendMessage(
  raw: string,
  options: { agent?: StudyAgentChoice } = {},
): Promise<void> {
  const message = raw.trim();
  if (!message || state.sending) return;
  const agentChoice = options.agent ?? state.activeAgent;
  if (state.mode === "preview") {
    await sendPreviewMessage(message, agentChoice);
    return;
  }
  if (state.mode !== "live") return;
  await sendLiveMessage(message, agentChoice);
}

async function sendPreviewMessage(message: string, agentChoice: StudyAgentChoice): Promise<void> {
  const sessionKey = state.sessionKey;
  const selectedFileIds = state.selectedFileIds;
  const priorMessages = state.messages;
  const now = new Date().toISOString();
  const userMessage: StudyMessage = {
    id: makeId("sample-user"),
    role: "user",
    content: message,
    created_at: now,
    sample: true,
  };
  setState({
    sending: true,
    sendError: null,
    failedRequest: null,
    messages: [...priorMessages, userMessage],
  });

  // A short pause makes the pending state visible; this is still a static sample reply.
  await new Promise((resolve) => setTimeout(resolve, 400));
  if (state.sessionKey !== sessionKey) return;

  const reply = buildPreviewReply({
    message,
    files: state.files,
    selectedFileIds,
    agent: agentChoice,
  });

  const finalMessages = [...priorMessages, userMessage, reply.message];
  const conversations = state.conversations.map((conversation) => ({ ...conversation }));
  let activeId = state.activeConversationId;
  const stamp = reply.message.created_at ?? now;

  const existingIndex = conversations.findIndex((conversation) => conversation.id === activeId);
  if (existingIndex >= 0) {
    const [existing] = conversations.splice(existingIndex, 1);
    if (existing) {
      conversations.unshift({
        ...existing,
        file_ids: selectedFileIds,
        messages: finalMessages,
        updated_at: stamp,
      });
    }
  } else {
    activeId = makeId("sample-conversation");
    conversations.unshift({
      id: activeId,
      title: deriveTitle(message),
      file_ids: selectedFileIds,
      created_at: now,
      updated_at: stamp,
      messages: finalMessages,
    });
  }

  const artifacts = reply.artifact
    ? [reply.artifact, ...state.artifacts.filter((artifact) => artifact.id !== reply.artifact?.id)]
    : state.artifacts;
  const progress =
    reply.advanceProgress && reply.artifact
      ? advancePreviewProgress(state.progress)
      : state.progress;

  commitPreview({
    sending: false,
    messages: finalMessages,
    conversations,
    activeConversationId: activeId,
    artifacts,
    progress,
  });
}

function advancePreviewProgress(progress: StudyProgress | null): StudyProgress | null {
  if (!progress || !progress.topics.length) return progress;
  const topics = progress.topics.map((topic) => ({ ...topic }));
  const nextIndex = topics.findIndex((topic) => topic.status !== "completed");
  if (nextIndex < 0) return progress;
  topics.forEach((topic, index) => {
    if (index < nextIndex) topic.status = "completed";
    else if (index === nextIndex) topic.status = "completed";
    else if (index === nextIndex + 1) topic.status = "current";
    else topic.status = "upcoming";
  });
  const completed = topics.filter((topic) => topic.status === "completed").length;
  const total = topics.length;
  return {
    ...progress,
    completed,
    total,
    percent: total ? Math.round((completed / total) * 100) : 0,
    topics,
    latest_artifact_at: new Date().toISOString(),
  };
}

let activeSendController: AbortController | null = null;
let sendInterrupted = false;

/**
 * Interrupt the in-flight request (Stop button). Silent by design: the
 * pending bubble disappears, no error is shown, as if nothing happened.
 */
export function interruptSending(): void {
  if (!state.sending) return;
  sendInterrupted = true;
  activeSendController?.abort();
  setState({
    sending: false,
    sendError: null,
    failedRequest: null,
    messages: state.messages.filter(
      (message) => !message.id.startsWith("pending-assistant"),
    ),
  });
}

async function sendLiveMessage(message: string, agentChoice: StudyAgentChoice): Promise<void> {
  const sessionKey = state.sessionKey;
  const fileIds = state.selectedFileIds;
  const priorMessages = state.messages;
  const optimisticUser: StudyMessage = {
    id: makeId("pending-user"),
    role: "user",
    content: message,
    created_at: new Date().toISOString(),
  };
  const pendingAssistant: StudyMessage = {
    id: makeId("pending-assistant"),
    role: "assistant",
    content: "",
    created_at: "",
    tool: {
      id: agentChoice === "auto" ? "auto" : agentChoice,
      label: pendingToolLabel(agentChoice),
      status: "running",
    },
  };
  setState({
    sending: true,
    sendError: null,
    failedRequest: null,
    messages: [...priorMessages, optimisticUser, pendingAssistant],
  });

  try {
    let conversationId = state.activeConversationId;
    if (!conversationId) {
      const created = await api.createConversation({
        title: deriveTitle(message),
        file_ids: fileIds,
      });
      if (state.sessionKey !== sessionKey) return;
      conversationId = created.id;
      setState({ activeConversationId: conversationId });
    }
    const agent: StudyAgentId | null = agentChoice === "auto" ? null : agentChoice;
    sendInterrupted = false;
    activeSendController = new AbortController();
    const response = await api.sendMessage(
      conversationId,
      { message, file_ids: fileIds, agent },
      activeSendController.signal,
    );
    if (state.sessionKey !== sessionKey) return;

    setState({
      sending: false,
      messages: [...priorMessages, response.user_message, response.message],
    });

    const [artifacts, conversations] = await Promise.all([
      api.listArtifacts().catch(() => state.artifacts),
      api.listConversations().catch(() => state.conversations),
    ]);
    if (state.sessionKey !== sessionKey) return;
    const progress = await fetchProgress(fileIds.length ? fileIds : state.selectedFileIds);
    if (state.sessionKey !== sessionKey) return;
    setState({
      artifacts,
      conversations,
      messages: reconcileMessages(state.messages, artifacts),
      ...(progress ? { progress } : {}),
    });
    if (artifacts.some(isPendingArtifact)) schedulePoll(initToken);
  } catch (error) {
    if (state.sessionKey !== sessionKey) return;
    // Interrupted by the student: stay silent, keep their message, no error.
    if (sendInterrupted || (error instanceof DOMException && error.name === "AbortError")) {
      sendInterrupted = false;
      setState({
        sending: false,
        sendError: null,
        failedRequest: null,
        messages: state.messages.filter(
          (item) => !item.id.startsWith("pending-assistant"),
        ),
      });
      return;
    }
    const detail = errorMessage(error, "The message could not be sent to the Study Agent.");
    setState({
      sending: false,
      messages: priorMessages,
      sendError: detail,
      failedRequest: { message, fileIds, agent: agentChoice },
    });
  }
}

export async function retrySend(): Promise<void> {
  const failed = state.failedRequest;
  if (!failed || state.sending) return;
  const fileIds = failed.fileIds.filter((id) => state.files.some((file) => file.id === id));
  setState({
    sendError: null,
    failedRequest: null,
    selectedFileIds: fileIds.length ? fileIds : state.selectedFileIds,
  });
  await sendMessage(failed.message, { agent: failed.agent });
}

export function dismissSendError(): void {
  setState({ sendError: null, failedRequest: null });
}

export function setActiveAgent(agent: StudyAgentChoice): void {
  setState({ activeAgent: agent });
}

export function newChat(): void {
  setState({
    activeConversationId: null,
    messages: [],
    sendError: null,
    failedRequest: null,
  });
  if (state.mode === "preview") persistPreview();
}

export async function selectConversation(conversationId: string): Promise<void> {
  if (state.mode === "preview") {
    const conversation = state.conversations.find((item) => item.id === conversationId);
    if (!conversation) return;
    const validFiles = conversation.file_ids.filter((id) =>
      state.files.some((file) => file.id === id),
    );
    commitPreview({
      activeConversationId: conversation.id,
      messages: conversation.messages,
      selectedFileIds: validFiles.length ? validFiles : state.selectedFileIds,
      sendError: null,
      failedRequest: null,
    });
    return;
  }
  if (state.mode !== "live") return;
  const token = initToken;
  const detail = await api.getConversation(conversationId);
  if (token !== initToken || state.mode !== "live") return;
  const validFiles = detail.file_ids.filter((id) => state.files.some((file) => file.id === id));
  const selected = validFiles.length ? validFiles : state.selectedFileIds;
  const progress = await fetchProgress(selected);
  if (token !== initToken || state.mode !== "live") return;
  setState({
    activeConversationId: detail.id,
    messages: detail.messages,
    selectedFileIds: selected,
    sendError: null,
    failedRequest: null,
    ...(progress ? { progress } : {}),
  });
}

export async function deleteConversationById(conversationId: string): Promise<void> {
  if (state.mode === "preview") {
    const conversations = state.conversations.filter((item) => item.id !== conversationId);
    const wasActive = state.activeConversationId === conversationId;
    commitPreview({
      conversations,
      ...(wasActive ? { activeConversationId: null, messages: [] } : {}),
    });
    return;
  }
  if (state.mode !== "live") return;
  await api.deleteConversation(conversationId);
  const conversations = state.conversations.filter((item) => item.id !== conversationId);
  const wasActive = state.activeConversationId === conversationId;
  setState({
    conversations,
    ...(wasActive ? { activeConversationId: null, messages: [] } : {}),
  });
}

// ---------------------------------------------------------------------------
// File and context actions
// ---------------------------------------------------------------------------

export function toggleFileSelection(fileId: string): void {
  const selected = state.selectedFileIds.includes(fileId)
    ? state.selectedFileIds.filter((id) => id !== fileId)
    : [...state.selectedFileIds, fileId];
  setState({ selectedFileIds: selected });
  if (state.mode === "preview") {
    persistPreview();
    return;
  }
  if (state.mode === "live") {
    const sessionKey = state.sessionKey;
    void fetchProgress(selected).then((progress) => {
      if (state.sessionKey === sessionKey && progress) setState({ progress });
    });
  }
}

export async function uploadFiles(list: File[]): Promise<{ uploaded: number; errors: string[] }> {
  if (state.mode !== "live") throw new Error(previewDisabledUploadMessage());
  if (!list.length) return { uploaded: 0, errors: [] };
  const token = initToken;
  setState({ uploading: true });
  const errors: string[] = [];
  let uploaded = 0;
  let lastId: string | null = null;
  for (const file of list) {
    try {
      const created = await api.uploadFile(file);
      uploaded += 1;
      lastId = created.id;
      setState({
        files: [created, ...state.files.filter((item) => item.id !== created.id)],
        selectedFileIds: [created.id],
        progress: null,
      });
    } catch (error) {
      errors.push(`${file.name}: ${errorMessage(error, "upload failed")}`);
    }
  }
  const files = await api.listFiles().catch(() => state.files);
  if (token === initToken) {
    const collections = await api.listCollections().catch(() => state.collections);
    setState({
      uploading: false,
      files,
      collections,
      ...(lastId ? { selectedFileIds: [lastId] } : {}),
    });
    if (files.some(isPendingFile)) schedulePoll(token);
  }
  return { uploaded, errors };
}

export async function retryFileProcessing(fileId: string): Promise<void> {
  if (state.mode !== "live") throw new Error(previewDisabledUploadMessage());
  const token = initToken;
  const updated = await api.retryFile(fileId);
  setState({
    files: state.files.map((file) => (file.id === updated.id ? updated : file)),
  });
  if (token === initToken) schedulePoll(token);
}

export async function renameOrMoveFile(
  fileId: string,
  name: string,
  collectionId: string | null,
): Promise<void> {
  const cleanName = name.trim();
  if (!cleanName) throw new Error("Enter a file name.");
  if (state.mode === "preview") {
    const files = state.files.map((file) =>
      file.id === fileId
        ? {
            ...file,
            name: cleanName,
            collection_id: collectionId,
            updated_at: new Date().toISOString(),
          }
        : file,
    );
    const collections = state.collections.map((collection) => {
      if (collection.id === collectionId) {
        const memberIds = (SAMPLE_COLLECTION_FILES[collection.id] ?? []).includes(fileId)
          ? (SAMPLE_COLLECTION_FILES[collection.id] ?? [])
          : [...(SAMPLE_COLLECTION_FILES[collection.id] ?? []), fileId];
        return { ...collection, file_count: Math.max(collection.file_count, memberIds.length) };
      }
      return collection;
    });
    commitPreview({ files, collections });
    return;
  }
  if (state.mode !== "live") return;
  await api.patchFile(fileId, { name: cleanName, collection_id: collectionId });
  const [files, collections] = await Promise.all([api.listFiles(), api.listCollections()]);
  setState({ files, collections });
}

export async function deleteFileById(fileId: string): Promise<void> {
  if (state.mode === "preview") {
    const files = state.files.filter((file) => file.id !== fileId);
    const selectedFileIds = state.selectedFileIds.filter((id) => id !== fileId);
    const conversations = state.conversations.map((conversation) => ({
      ...conversation,
      file_ids: conversation.file_ids.filter((id) => id !== fileId),
    }));
    const progress = state.progress?.file_id === fileId ? null : state.progress;
    commitPreview({
      files,
      conversations,
      selectedFileIds: selectedFileIds.length
        ? selectedFileIds
        : files.length
          ? [files[0]!.id]
          : [],
      progress,
    });
    return;
  }
  if (state.mode !== "live") return;
  await api.deleteFile(fileId);
  const [files, collections, conversations, artifacts] = await Promise.all([
    api.listFiles(),
    api.listCollections(),
    api.listConversations().catch(() => state.conversations),
    api.listArtifacts().catch(() => state.artifacts),
  ]);
  const selectedFileIds = state.selectedFileIds.filter(
    (id) => id !== fileId && files.some((file) => file.id === id),
  );
  const nextSelected = selectedFileIds.length ? selectedFileIds : defaultSelection(files);
  const progress = await fetchProgress(nextSelected);
  const activeStillExists =
    state.activeConversationId && conversations.some((c) => c.id === state.activeConversationId);
  setState({
    files,
    collections,
    conversations,
    artifacts,
    selectedFileIds: nextSelected,
    progress,
    ...(activeStillExists ? {} : { activeConversationId: null, messages: [] }),
  });
}

export async function createNewCollection(name: string): Promise<void> {
  const clean = name.trim();
  if (!clean) throw new Error("Enter a collection name.");
  if (state.mode === "preview") {
    const collection: StudyCollection = {
      id: makeId("sample-collection"),
      name: clean,
      file_count: 0,
      created_at: new Date().toISOString(),
      sample: true,
    };
    commitPreview({ collections: [...state.collections, collection] });
    return;
  }
  if (state.mode !== "live") return;
  await api.createCollection(clean);
  const collections = await api.listCollections();
  setState({ collections });
}

export async function deleteCollectionById(collectionId: string): Promise<void> {
  if (state.mode === "preview") {
    const collections = state.collections.filter((item) => item.id !== collectionId);
    const files = state.files.map((file) =>
      file.collection_id === collectionId ? { ...file, collection_id: null } : file,
    );
    commitPreview({ collections, files });
    return;
  }
  if (state.mode !== "live") return;
  await api.deleteCollection(collectionId);
  const [collections, files] = await Promise.all([api.listCollections(), api.listFiles()]);
  setState({ collections, files });
}

export async function deleteArtifactById(artifactId: string): Promise<void> {
  if (state.mode === "preview") {
    const artifacts = state.artifacts.filter((artifact) => artifact.id !== artifactId);
    const strip = (messages: StudyMessage[]) =>
      messages.map((message) =>
        message.artifact?.id === artifactId ? { ...message, artifact: null } : message,
      );
    const conversations = state.conversations.map((conversation) => ({
      ...conversation,
      messages: strip(conversation.messages),
    }));
    commitPreview({ artifacts, conversations, messages: strip(state.messages) });
    return;
  }
  if (state.mode !== "live") return;
  await api.deleteArtifact(artifactId);
  const artifacts = await api.listArtifacts();
  setState({ artifacts });
}
