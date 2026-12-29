import { makeId } from "./sample";
import { SAMPLE_ARTIFACTS } from "./sample";
import type {
  StudyAgentChoice,
  StudyAgentId,
  StudyArtifact,
  StudyExamSection,
  StudyFile,
  StudyMessage,
  StudyQuizQuestion,
} from "./types";

/**
 * Browser-side sample responder used ONLY when the live Python backend cannot
 * be used (guest preview or backend unreachable). Every reply is explicitly
 * marked as a sample preview and never claims that real processing, web
 * search, or rendering happened.
 */

export type PreviewIntent = StudyAgentId;

const PREVIEW_PATTERNS: Array<[PreviewIntent, RegExp]> = [
  [
    "video",
    /\b(video|animation|animated lesson|video lesson|make a lesson|render)\b|فيديو|فديو|أنيميشن|انيميشن/i,
  ],
  [
    "exam",
    /\b(exam|midterm|final exam|test paper|mock exam|mock test)\b|امتحان|اختبار نهائي|نموذج امتحان/i,
  ],
  [
    "quiz",
    /\b(quiz|mcq|multiple choice|true or false|practice questions?|test me|ask me questions?)\b|كويز|اختبرني|أسئلة تدريب|اسئلة تدريب/i,
  ],
  [
    "course_search",
    /\b(similar courses?|find (me )?(a |some )?courses?|course recommendations?|online courses?|web search|search the web|related courses?)\b|دورات مشابهة|دورة مشابهة|كورسات|ابحث عن دورة/i,
  ],
  [
    "summarizer",
    /\b(summar(y|ize|ise|izing|ising)|summary|revision notes|revision sheet|outline the (file|document|chapter)|tl;?dr)\b|ملخص|لخص|تلخيص|ملاحظات مراجعة/i,
  ],
];

export function previewIntent(
  message: string,
  agentHint: StudyAgentChoice = "auto",
): PreviewIntent {
  if (agentHint !== "auto") return agentHint;
  for (const [intent, pattern] of PREVIEW_PATTERNS) {
    if (pattern.test(message)) return intent;
  }
  return "tutor";
}

const FILE_REQUIRED: Record<PreviewIntent, string> = {
  tutor: "",
  summarizer:
    "Choose a file from **Study context** first, then ask me to summarize it. In this sample preview, **Neural Networks.pdf** has a sample summary.",
  quiz: "Choose **Neural Networks.pdf** from **Study context** first, then ask me to quiz you. It is the sample quiz available in preview mode.",
  exam: "Choose **Neural Networks.pdf** from **Study context** first, then ask me to create an exam. It is the sample exam available in preview mode.",
  video:
    "Choose **Neural Networks.pdf** from **Study context** first, then ask for a video lesson. It is the sample lesson plan available in preview mode.",
  course_search: "",
};

const SAMPLE_FILE_ID = "neural-networks";

function tool(id: string, label: string, status: "done" | "error" = "done") {
  return { id, label, status };
}

function sampleReply(
  content: string,
  options: {
    id: string;
    toolLabel: string;
    toolStatus?: "done" | "error";
    artifact?: StudyArtifact | null;
    advanceProgress?: boolean;
  },
): PreviewReply {
  const artifact = options.artifact ?? null;
  return {
    artifact,
    advanceProgress: options.advanceProgress ?? false,
    message: {
      id: makeId("sample-reply"),
      role: "assistant",
      content,
      tool: tool(options.id, options.toolLabel, options.toolStatus ?? "done"),
      artifact,
      citations: [],
      sample: true,
      created_at: new Date().toISOString(),
    },
  };
}

function fileNames(files: StudyFile[]): string {
  if (!files.length) return "your files";
  return files.map((file) => file.name).join(", ");
}

function sampleQuizQuestions(): StudyQuizQuestion[] {
  const artifact = SAMPLE_ARTIFACTS.find((item) => item.type === "quiz");
  const questions = artifact?.metadata.questions;
  return questions
    ? questions.map((question) => ({ ...question, options: [...question.options] }))
    : [];
}

function sampleVideoMetadata() {
  const artifact = SAMPLE_ARTIFACTS.find((item) => item.type === "video_plan");
  return artifact?.metadata;
}

function buildSampleExam(file: StudyFile): {
  metadata: Record<string, unknown>;
  sections: StudyExamSection[];
} {
  const sections: StudyExamSection[] = [
    {
      title: "Section A — Multiple Choice",
      marks: 10,
      questions: [
        {
          id: "a1",
          type: "multiple_choice",
          prompt: "During the forward pass of a neural network, what happens?",
          options: [
            "Gradients are computed for every weight",
            "Input data flows through the network and produces a prediction",
            "Weights are reset to zero",
            "The loss function updates the labels",
          ],
          answer_index: 1,
          answer: "Input data flows through the network and produces a prediction",
          marks: 5,
          rubric: "5 marks for option B only.",
        },
        {
          id: "a2",
          type: "true_false",
          prompt:
            "Backpropagation uses the chain rule to compute how much each weight contributed to the error.",
          options: ["True", "False"],
          answer_index: 0,
          answer: "True",
          marks: 5,
          rubric: "5 marks for True; no partial credit.",
        },
      ],
    },
    {
      title: "Section B — Short Answer",
      marks: 20,
      questions: [
        {
          id: "b1",
          type: "short_answer",
          prompt:
            "Explain in your own words why a loss function is needed before backpropagation can update weights.",
          options: [],
          answer_index: null,
          answer:
            "The loss measures how wrong the prediction is compared with the true answer, giving a number that backpropagation can differentiate with respect to each weight.",
          marks: 10,
          rubric:
            "Award full marks for linking the loss to the prediction error and to gradients; 5 marks if only one of the two is mentioned.",
        },
        {
          id: "b2",
          type: "problem",
          prompt:
            "A weight update rule is w = w − η · ∂L/∂w. Describe what happens if η is set far too large.",
          options: [],
          answer_index: null,
          answer:
            "Large steps can overshoot the minimum of the loss, making the loss oscillate or grow instead of decreasing.",
          marks: 10,
          rubric:
            "Award up to 6 marks for overshooting/instability and up to 4 marks for connecting it to the size of η.",
        },
      ],
    },
  ];
  return {
    sections,
    metadata: {
      title: "Backpropagation sample exam",
      duration_minutes: 45,
      total_marks: 30,
      instructions: "Answer all questions. This is a sample exam paper for preview layout only.",
      sections,
      file_ids: [file.id],
      file_names: [file.name],
    },
  };
}

export type PreviewReplyInput = {
  message: string;
  files: StudyFile[];
  selectedFileIds: string[];
  agent: StudyAgentChoice;
};

export type PreviewReply = {
  message: StudyMessage;
  artifact: StudyArtifact | null;
  advanceProgress: boolean;
};

export function buildPreviewReply(input: PreviewReplyInput): PreviewReply {
  const { message, agent } = input;
  const intent = previewIntent(message, agent);
  const selectedFiles = input.files.filter((file) => input.selectedFileIds.includes(file.id));
  const readySelected = selectedFiles.filter(
    (file) => file.status === "READY" || file.status === "PARTIALLY_PROCESSED",
  );
  const names = fileNames(selectedFiles);
  const sampleReady = readySelected.find((file) => file.id === SAMPLE_FILE_ID);
  const hasSampleFile = Boolean(sampleReady);
  const sampleFile = input.files.find((file) => file.id === SAMPLE_FILE_ID) ?? input.files[0];
  const created = new Date().toISOString();

  if (intent !== "tutor" && (!selectedFiles.length || !readySelected.length)) {
    return sampleReply(FILE_REQUIRED[intent], {
      id: intent,
      toolLabel: "Sample preview — waiting for a file",
      toolStatus: "error",
    });
  }

  switch (intent) {
    case "summarizer": {
      if (!hasSampleFile) {
        return sampleReply(
          `**Sample preview only.** There is no extracted text for ${names} while the backend is offline, so I won't invent a summary. Select **Neural Networks.pdf** to preview the sample summary layout, or connect the backend to summarize ${names}.`,
          {
            id: "summarizer",
            toolLabel: "Sample preview — summary unavailable",
            toolStatus: "error",
          },
        );
      }
      const artifact: StudyArtifact = {
        id: makeId("sample-summary"),
        type: "summary",
        title: "Summary — Neural Networks.pdf",
        status: "SAMPLE",
        created_at: created,
        updated_at: created,
        sample: true,
        metadata: {
          file_ids: [SAMPLE_FILE_ID],
          file_names: ["Neural Networks.pdf"],
          scope: "sample-preview",
        },
      };
      const content = `**Sample preview** — this summary is an example of the layout, not text extracted from your file.

## Neural Networks.pdf — Revision Summary

### Core idea
A neural network learns by adjusting its weights so its predictions get closer to the correct answers. **Backpropagation** is the algorithm that works out how each weight should change.

### Key steps
1. **Forward pass** — inputs flow through the network and produce a prediction (ŷ).
2. **Loss** — a loss function such as MSE or cross-entropy measures the prediction error.
3. **Backward pass** — the chain rule propagates the error backward and computes a gradient for every weight.
4. **Weight update** — gradient descent adjusts each weight: \`w = w − η · ∂L/∂w\`, where η is the learning rate.

### Likely exam points
- The role of the learning rate η.
- Why the chain rule makes layer-by-layer gradient computation efficient.
- The difference between the forward pass and the backward pass.

### Revision checklist
- Can you describe the four steps in order?
- Can you explain what \`∂L/∂w\` represents?
- What happens when η is too large or too small?`;
      return sampleReply(content, {
        id: "summarizer",
        toolLabel: "Sample preview — prepared a sample summary",
        artifact,
        advanceProgress: true,
      });
    }

    case "quiz": {
      if (!hasSampleFile) {
        return sampleReply(
          `**Sample preview only.** The preview includes a sample quiz for **Neural Networks.pdf** only. Select it to try the interactive quiz, or connect the backend to build a quiz from ${names}.`,
          { id: "quiz", toolLabel: "Sample preview — quiz unavailable", toolStatus: "error" },
        );
      }
      const questions = sampleQuizQuestions();
      const artifact: StudyArtifact = {
        id: makeId("sample-quiz"),
        type: "quiz",
        title: "Backpropagation practice quiz",
        status: "SAMPLE",
        created_at: created,
        updated_at: created,
        sample: true,
        metadata: {
          title: "Backpropagation practice quiz",
          questions,
          file_ids: [SAMPLE_FILE_ID],
          file_names: ["Neural Networks.pdf"],
          scope: "sample-preview",
        },
      };
      return sampleReply(
        `Here is a sample practice quiz on **Neural Networks.pdf** with ${questions.length} questions. Answer them one at a time — the explanation appears after you choose.`,
        {
          id: "quiz",
          toolLabel: "Sample preview — prepared a sample quiz",
          artifact,
          advanceProgress: true,
        },
      );
    }

    case "exam": {
      if (!hasSampleFile) {
        return sampleReply(
          `**Sample preview only.** The preview includes a sample exam paper for **Neural Networks.pdf** only. Select it to preview the exam layout, or connect the backend to create a paper from ${names}.`,
          { id: "exam", toolLabel: "Sample preview — exam unavailable", toolStatus: "error" },
        );
      }
      const file = sampleFile;
      if (!file) {
        return sampleReply(FILE_REQUIRED.exam, {
          id: "exam",
          toolLabel: "Sample preview — waiting for a file",
          toolStatus: "error",
        });
      }
      const { metadata, sections } = buildSampleExam(file);
      const questionCount = sections.reduce((sum, section) => sum + section.questions.length, 0);
      const artifact: StudyArtifact = {
        id: makeId("sample-exam"),
        type: "exam",
        title: "Backpropagation sample exam",
        status: "SAMPLE",
        created_at: created,
        updated_at: created,
        sample: true,
        metadata: { ...metadata, scope: "sample-preview" },
      };
      return sampleReply(
        `I created a sample exam paper, **Backpropagation sample exam**, from Neural Networks.pdf: ${questionCount} questions across 2 sections, 30 marks, suggested time 45 minutes.`,
        {
          id: "exam",
          toolLabel: "Sample preview — prepared a sample exam",
          artifact,
          advanceProgress: true,
        },
      );
    }

    case "video": {
      if (!hasSampleFile) {
        return sampleReply(
          `**Sample preview only.** The preview includes a sample lesson plan for **Neural Networks.pdf** only. Select it to preview the scene layout, or connect the backend to plan a lesson from ${names}.`,
          {
            id: "video",
            toolLabel: "Sample preview — lesson plan unavailable",
            toolStatus: "error",
          },
        );
      }
      const source = sampleVideoMetadata();
      const scenes = source?.scenes ?? [];
      const sourceTitle =
        source && typeof source["title"] === "string"
          ? source["title"]
          : "Backpropagation in 7 minutes";
      const artifact: StudyArtifact = {
        id: makeId("sample-video"),
        type: "video_plan",
        title: sourceTitle,
        status: "SAMPLE",
        created_at: created,
        updated_at: created,
        sample: true,
        metadata: {
          ...source,
          status: "SCRIPTED",
          render_state: "not_rendered",
          scope: "sample-preview",
          note: "Sample script and scene plan only. In the live workspace a background job renders narration and an MP4; this preview never creates a video file.",
        },
      };
      const outline = scenes
        .map(
          (scene) =>
            `${scene.index}. **${scene.title}** (${scene.start_seconds}s–${scene.end_seconds}s) — ${scene.visual}`,
        )
        .join("\n");
      return sampleReply(
        `I prepared a sample **7-minute lesson plan** for Neural Networks.pdf: **${artifact.title}**.\n\n${outline}\n\n> **Render status:** This is a sample script and scene plan. In the live workspace, a background job renders narration and a real MP4; this preview does not create a video file.`,
        {
          id: "video",
          toolLabel: "Sample preview — prepared a sample lesson plan",
          artifact,
          advanceProgress: true,
        },
      );
    }

    case "course_search": {
      return sampleReply(
        `**This is a sample preview**, so it cannot search the web or verify external courses and links.\n\n- No course links have been invented.\n- In the live workspace, the Study Assistant searches real sources: Tavily/Exa when a backend key is configured, or keyless DuckDuckGo, Wikipedia and OpenAlex.\n- Sign in with your Student ID and ask again to see verified results with their exact URLs.`,
        {
          id: "course_search",
          toolLabel: "Sample preview — web search not configured",
          toolStatus: "error",
        },
      );
    }

    case "tutor":
    default: {
      const asksBackprop = /backprop|neural|انتشار عكسي|الشبكات العصبية|الشبكة العصبية/i.test(
        message,
      );
      if (asksBackprop) {
        const file = sampleReady ?? sampleFile;
        const reply = sampleReply(
          `Sure! Let's break down backpropagation step by step in a simple and visual way.

## What is Backpropagation?
Backpropagation is the core algorithm used to train a neural network. It helps the model learn by updating its weights to reduce the error between its predictions and the actual answers.`,
          { id: "tutor", toolLabel: "Sample preview — sample explanation layout" },
        );
        return attachSampleTutorDetails(reply, {
          fileId: file?.id ?? SAMPLE_FILE_ID,
          fileName: file?.name ?? "Neural Networks.pdf",
          page: 18,
        });
      }
      return sampleReply(
        `**Sample preview only** — the live tutor model is not connected, so I did not generate an answer from ${names}.\n\n- The sample preview shows a fixed example for *“Explain backpropagation to me”*.\n- Start the Python backend and sign in with your Student ID to ask the Qwen-powered Study Agent about your own files.\n- Until then, nothing here is generated from your documents.`,
        {
          id: "tutor",
          toolLabel: "Sample preview — live model not connected",
          toolStatus: "error",
        },
      );
    }
  }
}

function attachSampleTutorDetails(
  reply: PreviewReply,
  source: { fileId: string; fileName: string; page: number },
): PreviewReply {
  const steps = [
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
  ];
  return {
    ...reply,
    message: {
      ...reply.message,
      steps,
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
          file_id: source.fileId,
          file_name: source.fileName,
          page: source.page,
          section: "Backpropagation",
          snippet:
            "Backpropagation applies the chain rule to propagate the error backward through the network.",
        },
      ],
    },
  };
}
