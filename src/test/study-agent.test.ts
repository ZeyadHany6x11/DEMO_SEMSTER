import { QueryClient } from "@tanstack/react-query";
import { createRouter, rootRouteId } from "@tanstack/react-router";
import { describe, expect, it } from "vitest";
import { routeTree } from "@/routeTree.gen";
import { buildPreviewReply, previewIntent } from "@/lib/study-agent/demo-agent";
import {
  gradeExamObjective,
  gradeQuiz,
  gradeQuizAnswer,
  normalizeAnswerText,
} from "@/lib/study-agent/grading";
import {
  SAMPLE_ARTIFACTS,
  SAMPLE_FILES,
  SAMPLE_MESSAGES,
  SAMPLE_PROGRESS,
  SAMPLE_SUGGESTIONS,
  fileTypeLabel,
  formatBytes,
  makeId,
} from "@/lib/study-agent/sample";
import { STUDY_AGENTS, STUDY_VIEWS, type StudyQuizQuestion } from "@/lib/study-agent/types";
import {
  STUDY_NAV_ITEMS,
  activeStudyNavView,
  normalizeStudyView,
  studyViewSearch,
} from "@/lib/study-agent/navigation";

describe("Study Agent sample data", () => {
  it("marks every sample file, message and artifact as preview data", () => {
    expect(SAMPLE_FILES.length).toBeGreaterThan(0);
    expect(SAMPLE_FILES.every((file) => file.sample === true && file.collection_id)).toBe(true);
    expect(SAMPLE_MESSAGES.every((message) => message.sample === true)).toBe(true);
    expect(SAMPLE_ARTIFACTS.every((artifact) => artifact.sample === true)).toBe(true);
    expect(SAMPLE_PROGRESS.file_id).toBe("neural-networks");
    expect(SAMPLE_PROGRESS.topics.some((topic) => topic.status === "current")).toBe(true);
  });

  it("keeps the backpropagation sample answer structured for the reference layout", () => {
    const answer = SAMPLE_MESSAGES.find((message) => message.role === "assistant");
    expect(answer?.steps?.length).toBeGreaterThanOrEqual(4);
    expect(answer?.equation?.numerator).toBeTruthy();
    expect(answer?.equation?.denominator).toBeTruthy();
    expect(answer?.takeaway).toBeTruthy();
    expect(answer?.citations?.[0]?.page).toBe(18);
  });

  it("describes each agent capability and every view", () => {
    expect(STUDY_AGENTS.map((agent) => agent.id)).toEqual([
      "tutor",
      "summarizer",
      "quiz",
      "exam",
      "course_search",
      "video",
    ]);
    expect(STUDY_VIEWS).toContain("agent");
    expect(STUDY_VIEWS).toContain("settings");
    expect(SAMPLE_SUGGESTIONS.length).toBeGreaterThan(0);
  });

  it("formats upload metadata and creates unique ids", () => {
    expect(fileTypeLabel("PDF")).toBe("PDF");
    expect(fileTypeLabel("docx")).toBe("DOC");
    expect(fileTypeLabel("pptx")).toBe("PPT");
    expect(fileTypeLabel("png")).toBe("IMG");
    expect(formatBytes(0)).toMatch(/0/);
    expect(formatBytes(3 * 1024 * 1024)).toMatch(/MB/);
    expect(makeId("study")).not.toBe(makeId("study"));
  });
});

describe("Study Agent sample preview replies", () => {
  it("routes sample prompts to the right agent", () => {
    expect(previewIntent("Summarize this document for revision.")).toBe("summarizer");
    expect(previewIntent("Quiz me on this topic, one question at a time.")).toBe("quiz");
    expect(previewIntent("Make a 5-minute video lesson from this lecture.")).toBe("video");
    expect(previewIntent("Create a mock exam from my notes.")).toBe("exam");
    expect(previewIntent("Find similar courses that explain this topic.")).toBe("course_search");
    expect(previewIntent("Explain backpropagation to me in simple steps.")).toBe("tutor");
    expect(previewIntent("Explain it simply", "exam")).toBe("exam");
  });

  it("answers the backpropagation tutor prompt with the sample steps, equation and citations", () => {
    const reply = buildPreviewReply({
      message: "Explain backpropagation to me in simple steps.",
      files: SAMPLE_FILES,
      selectedFileIds: ["neural-networks"],
      agent: "auto",
    });
    expect(reply.message.sample).toBe(true);
    expect(reply.message.role).toBe("assistant");
    expect(reply.message.steps?.length).toBeGreaterThan(0);
    expect(reply.message.equation?.numerator).toBeTruthy();
    expect(reply.message.takeaway).toBeTruthy();
    expect(reply.message.citations?.[0]?.file_name).toBe("Neural Networks.pdf");
    expect(reply.artifact).toBeNull();
  });

  it("refuses to invent a summary for a file without sample content", () => {
    const reply = buildPreviewReply({
      message: "Summarize this document for revision.",
      files: SAMPLE_FILES,
      selectedFileIds: ["database-notes"],
      agent: "auto",
    });
    expect(reply.message.sample).toBe(true);
    expect(reply.message.tool?.status).toBe("error");
    expect(reply.artifact).toBeNull();
    expect(reply.message.content).toMatch(/Sample preview only/i);
  });

  it("asks for a selected file before creating a sample quiz", () => {
    const reply = buildPreviewReply({
      message: "Quiz me on this topic, one question at a time.",
      files: SAMPLE_FILES,
      selectedFileIds: [],
      agent: "quiz",
    });
    expect(reply.artifact).toBeNull();
    expect(reply.message.tool?.status).toBe("error");
    expect(reply.message.content).toMatch(/Study context/i);
  });

  it("returns labelled sample artifacts for quiz, exam, video plan and course search", () => {
    const quiz = buildPreviewReply({
      message: "Quiz me on backpropagation.",
      files: SAMPLE_FILES,
      selectedFileIds: ["neural-networks"],
      agent: "quiz",
    });
    expect(quiz.artifact?.type).toBe("quiz");
    expect(quiz.artifact?.sample).toBe(true);
    expect(quiz.artifact?.metadata.questions?.length).toBeGreaterThan(0);
    expect(quiz.advanceProgress).toBe(true);

    const exam = buildPreviewReply({
      message: "Create an exam from these materials.",
      files: SAMPLE_FILES,
      selectedFileIds: ["neural-networks"],
      agent: "exam",
    });
    expect(exam.artifact?.type).toBe("exam");
    expect(exam.artifact?.metadata.sections?.length).toBeGreaterThan(0);

    const video = buildPreviewReply({
      message: "Make a 7-minute video lesson.",
      files: SAMPLE_FILES,
      selectedFileIds: ["neural-networks"],
      agent: "video",
    });
    expect(video.artifact?.type).toBe("video_plan");
    expect(video.artifact?.metadata["render_state"]).toBe("not_rendered");
    expect(video.artifact?.metadata.scenes?.length).toBeGreaterThan(0);

    const courses = buildPreviewReply({
      message: "Find similar courses.",
      files: SAMPLE_FILES,
      selectedFileIds: ["neural-networks"],
      agent: "course_search",
    });
    // Sample preview never invents external course links; it explains where live search runs.
    expect(courses.artifact).toBeNull();
    expect(courses.message.tool?.status).toBe("error");
    expect(courses.message.content).toMatch(/sample preview/i);
    expect(courses.message.content).toMatch(/keyless DuckDuckGo, Wikipedia and OpenAlex/i);
  });
});

describe("Study Agent grading helpers", () => {
  const questions: StudyQuizQuestion[] = [
    {
      id: "q1",
      type: "multiple_choice",
      prompt: "Which pass produces the prediction?",
      options: ["Backward pass", "Forward pass", "Update step", "Loss"],
      answer_index: 1,
      explanation: "The forward pass computes the prediction.",
      topic: "Forward Propagation",
    },
    {
      id: "q2",
      type: "true_false",
      prompt: "Backpropagation applies the chain rule.",
      options: ["True", "False"],
      answer_index: 0,
      explanation: "Gradients are computed with the chain rule.",
      topic: "Backpropagation",
    },
    {
      id: "q3",
      type: "short_answer",
      prompt: "What symbol denotes the learning rate in the update rule?",
      options: [],
      answer_index: "eta / η",
      explanation: "η controls the step size.",
      topic: "Optimization & Gradient Descent",
    },
  ];

  it("normalizes answers consistently", () => {
    expect(normalizeAnswerText("  Back-Propagation! ")).toBe("back-propagation");
    expect(normalizeAnswerText("Input’s")).toBe("inputs");
  });

  it("grades multiple choice, true/false and short answers", () => {
    expect(gradeQuizAnswer(questions[0]!, 1)).toBe(true);
    expect(gradeQuizAnswer(questions[0]!, 0)).toBe(false);
    expect(gradeQuizAnswer(questions[0]!, undefined)).toBe(false);
    expect(gradeQuizAnswer(questions[1]!, 0)).toBe(true);
    expect(gradeQuizAnswer(questions[2]!, "Eta")).toBe(true);
    expect(gradeQuizAnswer(questions[2]!, "η")).toBe(true);
    expect(gradeQuizAnswer(questions[2]!, "alpha")).toBe(false);
  });

  it("summarizes a quiz attempt", () => {
    const grade = gradeQuiz(questions, { q1: 1, q2: 1, q3: "eta" });
    expect(grade).toMatchObject({ correct: 2, total: 3, percent: 67 });
    expect(grade.results.map((result) => result.correct)).toEqual([true, false, true]);
  });

  it("grades exam objective questions against the model answer", () => {
    expect(
      gradeExamObjective(
        {
          id: "a1",
          type: "multiple_choice",
          prompt: "What happens during the forward pass?",
          options: ["Gradients", "Prediction"],
          answer_index: 1,
          answer: "Prediction",
          marks: 5,
        },
        1,
      ),
    ).toBe(true);
    expect(
      gradeExamObjective(
        {
          id: "b1",
          type: "short_answer",
          prompt: "Name the algorithm used to train neural networks.",
          options: [],
          answer_index: null,
          answer: "Backpropagation",
          marks: 5,
        },
        " backpropagation ",
      ),
    ).toBe(true);
  });
});

describe("Study Assistant native navigation", () => {
  it("exposes the required nested submenu entries and maps them to study views", () => {
    expect(STUDY_NAV_ITEMS.map((item) => item.label[0])).toEqual([
      "Study Chat",
      "My Library",
      "Summaries",
      "Quizzes",
      "Exams",
      "Study Materials",
      "Generated Content",
      "Video Lessons",
    ]);
    expect(STUDY_NAV_ITEMS.map((item) => item.view)).toEqual([
      "agent",
      "library",
      "summaries",
      "quizzes",
      "exams",
      "materials",
      "generated",
      "videos",
    ]);
    for (const item of STUDY_NAV_ITEMS) {
      expect(STUDY_VIEWS).toContain(item.view);
      expect(studyViewSearch(item.view)).toEqual(
        item.view === "agent" ? {} : { view: item.view },
      );
    }
    expect(normalizeStudyView(undefined)).toBe("agent");
    expect(normalizeStudyView("collections")).toBe("collections");
    expect(normalizeStudyView("not-a-view")).toBe("agent");
    expect(activeStudyNavView("collections")).toBe("materials");
    expect(activeStudyNavView("work")).toBe("generated");
  });

  it("matches /study-assistant with an optional validated view inside the main shell", () => {
    const router = createRouter({ routeTree, context: { queryClient: new QueryClient() } });
    const matches = router.matchRoutes("/study-assistant", { view: "library" });
    expect(matches.at(-1)?.routeId).not.toBe(rootRouteId);
    expect(matches.at(-1)?.routeId).toBe("/study-assistant");
    expect(matches.at(-1)?.search).toEqual({ view: "library" });
  });

  it("keeps /study-agent as a compatibility alias with validated view search", () => {
    const router = createRouter({ routeTree, context: { queryClient: new QueryClient() } });
    const matches = router.matchRoutes("/study-agent", { view: "summaries" });
    expect(matches.at(-1)?.routeId).not.toBe(rootRouteId);
    expect(matches.at(-1)?.routeId).toBe("/study-agent");
    expect(matches.at(-1)?.search).toEqual({ view: "summaries" });
  });
});
