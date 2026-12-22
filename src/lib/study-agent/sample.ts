import type {
  StudyArtifact,
  StudyCollection,
  StudyConversation,
  StudyFile,
  StudyFileStatus,
  StudyMessage,
  StudyProgress,
} from "./types";
import { STUDY_FILE_STATUS_LABEL } from "./types";

/**
 * Browser-safe sample workspace used for the visual preview and demo mode.
 * Everything here is clearly marked as sample data; real files and answers
 * come from `/api/study/*` when the Python backend is reachable.
 */

const SAMPLE_CREATED = "2026-01-12T09:00:00.000Z";

export const SAMPLE_FILES: StudyFile[] = [
  {
    id: "neural-networks",
    name: "Neural Networks.pdf",
    type: "pdf",
    mime_type: "application/pdf",
    size_bytes: 3_355_443,
    page_count: 42,
    status: "READY",
    collection_id: "machine-learning-collection",
    created_at: SAMPLE_CREATED,
    updated_at: SAMPLE_CREATED,
    sample: true,
  },
  {
    id: "machine-learning",
    name: "Machine Learning.pptx",
    type: "pptx",
    mime_type: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    size_bytes: 8_912_000,
    page_count: 28,
    status: "READY",
    collection_id: "machine-learning-collection",
    created_at: SAMPLE_CREATED,
    updated_at: SAMPLE_CREATED,
    sample: true,
  },
  {
    id: "database-notes",
    name: "Database Notes.docx",
    type: "docx",
    mime_type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    size_bytes: 1_258_291,
    page_count: 35,
    status: "READY",
    collection_id: "database-systems",
    created_at: SAMPLE_CREATED,
    updated_at: SAMPLE_CREATED,
    sample: true,
  },
];

export const SAMPLE_COLLECTIONS: StudyCollection[] = [
  { id: "machine-learning-collection", name: "Machine Learning", file_count: 12, sample: true },
  { id: "database-systems", name: "Database Systems", file_count: 8, sample: true },
  { id: "mathematics", name: "Mathematics", file_count: 5, sample: true },
];

export const SAMPLE_COLLECTION_FILES: Record<string, string[]> = {
  "machine-learning-collection": ["neural-networks", "machine-learning"],
  "database-systems": ["database-notes"],
  mathematics: [],
};

export const SAMPLE_PROGRESS: StudyProgress = {
  file_id: "neural-networks",
  file_name: "Neural Networks.pdf",
  percent: 68,
  completed: 3,
  total: 5,
  topics: [
    { id: "intro", label: "Introduction to Neural Networks", status: "completed" },
    { id: "forward", label: "Forward Propagation", status: "completed" },
    { id: "backprop", label: "Backpropagation", status: "current" },
    { id: "optimization", label: "Optimization & Gradient Descent", status: "upcoming" },
    { id: "regularization", label: "Regularization", status: "upcoming" },
  ],
};

export const SAMPLE_USER_MESSAGE: StudyMessage = {
  id: "sample-user-backprop",
  role: "user",
  content: "Explain backpropagation to me. I find it difficult to understand.",
  created_at: "2026-01-15T10:24:00.000Z",
  timeLabel: "10:24 AM",
  sample: true,
};

export const SAMPLE_ASSISTANT_MESSAGE: StudyMessage = {
  id: "sample-assistant-backprop",
  role: "assistant",
  sample: true,
  created_at: "2026-01-15T10:24:05.000Z",
  content: `Sure! Let's break down backpropagation step by step in a simple and visual way.

## What is Backpropagation?
Backpropagation is the core algorithm used to train a neural network. It helps the model learn by updating its weights to reduce the error between its predictions and the actual answers.`,
  steps: [
    {
      index: 1,
      title: "Forward Pass",
      body: "The input goes through the network and produces a prediction (ŷ).",
    },
    {
      index: 2,
      title: "Compute the Loss",
      body: "Measure how wrong the prediction is using a loss function, e.g. Mean Squared Error (MSE) or Cross-Entropy.",
    },
    {
      index: 3,
      title: "Backward Pass (Backpropagation)",
      body: "The error is propagated backward through the network using the chain rule, calculating how much each weight contributed to the error (the gradient).",
    },
    {
      index: 4,
      title: "Update the Weights",
      body: "Adjust the weights using the gradient (e.g. with Gradient Descent):",
    },
  ],
  equation: {
    latex: "w = w − η · ∂L/∂w",
    numerator: "∂L",
    denominator: "∂w",
    caption: "where η is the learning rate (a small number that controls the update size).",
  },
  takeaway:
    "Backpropagation uses the chain rule to efficiently compute how to change each weight so the network learns from its mistakes and makes better predictions over time.",
  citations: [
    {
      file_id: "neural-networks",
      file_name: "Neural Networks.pdf",
      page: 18,
      section: "Backpropagation",
      snippet:
        "Backpropagation applies the chain rule to propagate the error backward through the network.",
    },
  ],
  tool: {
    id: "tutor",
    label: "Sample preview — explained from Neural Networks.pdf",
    status: "done",
  },
};

export const SAMPLE_MESSAGES: StudyMessage[] = [SAMPLE_USER_MESSAGE, SAMPLE_ASSISTANT_MESSAGE];

export const SAMPLE_CONVERSATION: StudyConversation = {
  id: "sample-conversation-backprop",
  title: "Explain backpropagation",
  file_ids: ["neural-networks"],
  created_at: "2026-01-15T10:24:00.000Z",
  updated_at: "2026-01-15T10:24:05.000Z",
  messages: SAMPLE_MESSAGES,
};

export const SAMPLE_ARTIFACTS: StudyArtifact[] = [
  {
    id: "sample-artifact-summary",
    type: "summary",
    title: "Neural Networks — Revision Summary",
    status: "READY",
    created_at: "2026-01-15T10:30:00.000Z",
    sample: true,
    metadata: {
      file_ids: ["neural-networks"],
      file_names: ["Neural Networks.pdf"],
    },
  },
  {
    id: "sample-artifact-quiz",
    type: "quiz",
    title: "Backpropagation practice quiz",
    status: "READY",
    created_at: "2026-01-15T10:36:00.000Z",
    sample: true,
    metadata: {
      file_ids: ["neural-networks"],
      file_names: ["Neural Networks.pdf"],
      questions: [
        {
          id: "q1",
          type: "multiple_choice",
          prompt: "What is the main goal of backpropagation?",
          options: [
            "To generate new training examples",
            "To compute how much each weight contributed to the error",
            "To store the network's predictions",
            "To remove hidden layers from the network",
          ],
          answer_index: 1,
          explanation:
            "Backpropagation propagates the error backward through the network to compute the gradient of the loss with respect to each weight.",
          topic: "Backpropagation",
          difficulty: "easy",
        },
        {
          id: "q2",
          type: "true_false",
          prompt: "The learning rate η controls the size of each weight update.",
          options: ["True", "False"],
          answer_index: 0,
          explanation:
            "η is a small positive number that scales the gradient step during gradient descent.",
          topic: "Optimization",
          difficulty: "easy",
        },
        {
          id: "q3",
          type: "short_answer",
          prompt: "Which rule lets backpropagation compute gradients layer by layer?",
          options: [],
          answer_index: "chain rule",
          explanation:
            "The chain rule of calculus expresses the derivative of a composition of functions as a product of derivatives.",
          topic: "Backpropagation",
          difficulty: "medium",
        },
      ],
    },
  },
  {
    id: "sample-artifact-video",
    type: "video_plan",
    title: "Backpropagation in 7 minutes",
    status: "SCRIPTED",
    created_at: "2026-01-15T10:42:00.000Z",
    sample: true,
    metadata: {
      file_ids: ["neural-networks"],
      file_names: ["Neural Networks.pdf"],
      duration_minutes: 7,
      learning_objectives: [
        "Describe the forward pass and how a prediction is produced",
        "Explain how the loss measures prediction error",
        "Show how the chain rule propagates error backward",
        "Apply the gradient descent update rule to a simple weight",
      ],
      note: "Sample scene plan. Rendering and narration are not connected in preview mode.",
      scenes: [
        {
          index: 1,
          title: "Why networks need to learn",
          start_seconds: 0,
          end_seconds: 75,
          narration:
            "A neural network starts with random weights. Training is the process of adjusting those weights until the predictions match the answers.",
          on_screen_text: ["Random weights → training → better predictions"],
          visual: "Simple network diagram with adjustable weight arrows.",
        },
        {
          index: 2,
          title: "Forward pass",
          start_seconds: 75,
          end_seconds: 165,
          narration:
            "During the forward pass, the input flows from left to right and each layer transforms it until the network produces a prediction.",
          on_screen_text: ["Input → hidden layers → prediction ŷ"],
          visual: "Animated forward pass with moving tokens through blue and purple nodes.",
        },
        {
          index: 3,
          title: "Measuring the error",
          start_seconds: 165,
          end_seconds: 255,
          narration:
            "The loss function compares the prediction with the true answer. A larger loss means the network is further from the right output.",
          on_screen_text: ["Loss = how wrong the prediction is", "MSE · Cross-Entropy"],
          visual: "Highlight the output node and show the gap between ŷ and y.",
        },
        {
          index: 4,
          title: "Backward pass and weight update",
          start_seconds: 255,
          end_seconds: 360,
          narration:
            "Backpropagation sends the error backward using the chain rule, computing a gradient for every weight. Gradient descent then nudges each weight in the direction that lowers the loss.",
          on_screen_text: ["w = w − η · ∂L/∂w", "Repeat until the loss is small"],
          visual: "Red backward arrows overlaying the network, followed by the update equation.",
        },
        {
          index: 5,
          title: "Quick recap",
          start_seconds: 360,
          end_seconds: 420,
          narration:
            "Forward pass makes a prediction, the loss measures the mistake, backpropagation assigns blame through gradients, and gradient descent updates the weights.",
          on_screen_text: ["Forward → Loss → Backward → Update"],
          visual: "Four-step cycle diagram with the network in the center.",
        },
      ],
    },
  },
];

export const STUDY_QUICK_ACTIONS = [
  {
    id: "summarize",
    label: "Summarize this document",
    prompt: "Summarize this document for revision.",
    agent: "summarizer" as const,
    icon: "summarize" as const,
  },
  {
    id: "quiz",
    label: "Quiz me on this topic",
    prompt: "Quiz me on this topic, one question at a time.",
    agent: "quiz" as const,
    icon: "quiz" as const,
  },
  {
    id: "exam",
    label: "Create an exam",
    prompt:
      "Create an exam from these materials with a mix of question types and difficulty levels.",
    agent: "exam" as const,
    icon: "exam" as const,
  },
  {
    id: "video",
    label: "Make a video lesson",
    prompt: "Turn this lecture into a 7-minute video lesson and solve two examples in it.",
    agent: "video" as const,
    icon: "video" as const,
  },
  {
    id: "courses",
    label: "Find similar courses",
    prompt: "Find similar courses that explain this topic more deeply.",
    agent: "course_search" as const,
    icon: "courses" as const,
  },
];

export const SAMPLE_SUGGESTIONS = [
  "Explain backpropagation to me in simple steps.",
  "Summarize this document for revision.",
  "Quiz me on this topic, one question at a time.",
  "Make a 5-minute video lesson from this lecture.",
];

export function fileTypeLabel(type: string): string {
  const normalized = type.toLowerCase().replace(/^\./, "");
  if (
    normalized === "jpeg" ||
    normalized === "jpg" ||
    normalized === "png" ||
    normalized === "image"
  ) {
    return "IMG";
  }
  if (normalized === "pptx" || normalized === "ppt") return "PPT";
  if (normalized === "docx" || normalized === "doc") return "DOC";
  if (normalized === "xlsx" || normalized === "xls") return "XLS";
  return (normalized || "FILE").slice(0, 4).toUpperCase();
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 KB";
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function statusLabel(status: StudyFileStatus | string): string {
  return STUDY_FILE_STATUS_LABEL[status as StudyFileStatus] ?? status;
}

export function fileMeta(file: StudyFile): string {
  const unit = file.type.toLowerCase() === "pptx" ? "slides" : "pages";
  const count = file.page_count ? `${file.page_count} ${unit}` : formatBytes(file.size_bytes);
  return `${count} · ${statusLabel(file.status)}`;
}

export function formatClock(value?: string): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

export function formatDate(value?: string): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export function makeId(prefix = "study"): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return `${prefix}-${crypto.randomUUID()}`;
  }
  return `${prefix}-${Math.random().toString(36).slice(2, 10)}${Date.now().toString(36)}`;
}
