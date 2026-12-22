export type StudyView =
  "home" | "agent" | "library" | "work" | "collections" | "progress" | "calendar" | "settings";

export const STUDY_VIEWS: StudyView[] = [
  "home",
  "agent",
  "library",
  "work",
  "collections",
  "progress",
  "calendar",
  "settings",
];

export type StudyAgentId = "tutor" | "summarizer" | "quiz" | "exam" | "course_search" | "video";
export type StudyAgentChoice = StudyAgentId | "auto";

export type StudyFileStatus =
  "UPLOADING" | "QUEUED" | "PROCESSING" | "READY" | "PARTIALLY_PROCESSED" | "FAILED";

export type StudyFile = {
  id: string;
  name: string;
  type: string;
  mime_type?: string;
  size_bytes: number;
  page_count?: number | null;
  status: StudyFileStatus;
  error?: string | null;
  collection_id?: string | null;
  created_at: string;
  updated_at?: string;
  /** Marks browser-only sample files used when the backend is unavailable. */
  sample?: boolean;
};

export type StudyCollection = {
  id: string;
  name: string;
  file_count: number;
  created_at?: string;
  sample?: boolean;
};

export type StudyCitation = {
  file_id?: string;
  file_name: string;
  page?: number | null;
  slide?: number | null;
  section?: string | null;
  snippet?: string | null;
};

export type StudyTool = {
  id: string;
  label: string;
  status: "queued" | "running" | "done" | "error";
};

export type StudyStep = {
  index: number;
  title: string;
  body: string;
};

export type StudyEquation = {
  latex: string;
  numerator?: string;
  denominator?: string;
  caption?: string;
};

export type StudyQuizQuestion = {
  id: string;
  type: "multiple_choice" | "true_false" | "short_answer" | "fill_blank";
  prompt: string;
  options: string[];
  answer_index: number | string;
  explanation: string;
  topic: string;
  difficulty: string;
};

export type StudyExamQuestion = {
  id: string;
  type: string;
  prompt: string;
  options: string[];
  answer_index: number | null;
  answer: string;
  marks: number;
  rubric: string;
};

export type StudyExamSection = {
  title: string;
  marks: number;
  questions: StudyExamQuestion[];
};

export type StudyArtifactMetadata = Record<string, unknown> & {
  questions?: StudyQuizQuestion[];
  sections?: StudyExamSection[];
  scenes?: Array<{
    index: number;
    title: string;
    start_seconds: number;
    end_seconds: number;
    narration: string;
    on_screen_text: string[];
    visual: string;
  }>;
  duration_minutes?: number;
  total_marks?: number;
  instructions?: string;
  results?: Array<{ title: string; url: string; snippet: string; provider?: string }>;
  file_ids?: string[];
  file_names?: string[];
  learning_objectives?: string[];
  note?: string;
};

export type StudyArtifact = {
  id: string;
  type: string;
  title: string;
  status: string;
  metadata: StudyArtifactMetadata;
  conversation_id?: string | null;
  created_at: string;
  updated_at?: string;
  sample?: boolean;
};

export type StudyMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: StudyCitation[];
  tool?: StudyTool;
  steps?: StudyStep[];
  equation?: StudyEquation;
  takeaway?: string;
  artifact?: StudyArtifact | null;
  created_at?: string;
  timeLabel?: string;
  feedback?: "up" | "down";
  sample?: boolean;
};

export type StudyConversation = {
  id: string;
  title: string;
  file_ids: string[];
  created_at: string;
  updated_at: string;
  messages: StudyMessage[];
};

export type StudyProgressTopic = {
  id: string;
  label: string;
  status: "completed" | "current" | "upcoming";
};

export type StudyProgress = {
  file_id?: string | null;
  file_name?: string | null;
  percent: number;
  completed: number;
  total: number;
  topics: StudyProgressTopic[];
  latest_artifact_at?: string | null;
};

export type StudyHealth = {
  status: "ok" | "degraded";
  model: string;
  base_url: string;
  llm_configured: boolean;
  llm_available: boolean;
  embeddings_available: boolean;
  web_search_configured: boolean;
  supported_extensions: string[];
};

export type StudyChatResponse = {
  conversation_id: string;
  user_message: StudyMessage;
  message: StudyMessage;
};

export type StudyAgentDefinition = {
  id: StudyAgentId;
  label: string;
  description: string;
  placeholder: string;
};

export const STUDY_AGENTS: StudyAgentDefinition[] = [
  {
    id: "tutor",
    label: "Tutor",
    description: "Explains concepts step by step from your files.",
    placeholder: "Ask anything about your materials…",
  },
  {
    id: "summarizer",
    label: "Summarizer",
    description: "Builds document-aware summaries and revision notes.",
    placeholder: "Summarize this document for revision…",
  },
  {
    id: "quiz",
    label: "Quiz",
    description: "Runs one-question-at-a-time practice quizzes.",
    placeholder: "Quiz me on this topic…",
  },
  {
    id: "exam",
    label: "Exam builder",
    description: "Creates structured exam papers with mark schemes.",
    placeholder: "Create an exam from these files…",
  },
  {
    id: "course_search",
    label: "Course finder",
    description: "Searches the web for verified related courses.",
    placeholder: "Find similar courses for this topic…",
  },
  {
    id: "video",
    label: "Video planner",
    description: "Plans lesson scripts and scene breakdowns.",
    placeholder: "Turn this lecture into a 5-minute lesson plan…",
  },
];

export const STUDY_FILE_STATUS_LABEL: Record<StudyFileStatus, string> = {
  UPLOADING: "Uploading",
  QUEUED: "Queued",
  PROCESSING: "Processing",
  READY: "Ready",
  PARTIALLY_PROCESSED: "Keyword search only",
  FAILED: "Failed",
};
