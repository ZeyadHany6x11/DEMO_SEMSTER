import { beforeEach, describe, expect, it } from "vitest";
import { filterFaqs, getCourseFaqs, reviewCourseFaq, SAMPLE_FAQS, trackCourseQuestion } from "@/lib/professor-faq";
import { createFaqPdf } from "@/lib/faq-pdf";

describe("Professor course FAQs", () => {
  beforeEach(() => localStorage.clear());

  it("shows questions only for the selected course", () => {
    const rows = filterFaqs(SAMPLE_FAQS, "BCS301");
    expect(rows.map((r) => r.id)).toEqual(["ml1", "ml2", "ml3", "ml4"]);
    expect(filterFaqs(SAMPLE_FAQS, "BCS203").map((r) => r.id)).toEqual(["db1", "db2"]);
  });
  it("exports questions and their answers together in a real PDF", async () => {
    const question = SAMPLE_FAQS[0];
    if (!question) throw new Error("Expected a sample question");
    const pdf = await createFaqPdf("BCS301", "Dr. Sara Ahmed", [question]);
    const output = pdf.output();
    expect(output.startsWith("%PDF-")).toBe(true);
    expect(output).toContain(question.question);
    expect(output).toContain("Overfitting happens when a model learns training-set noise");
  });
  it("filters by answer content and review state", () => {
    expect(filterFaqs(SAMPLE_FAQS, "BCS301", "test set", "All topics", "pending").map((r) => r.id)).toEqual(["ml3"]);
  });

  it("shows a repeated student question only for the matching course", () => {
    const question = "How do I choose a model?";
    trackCourseQuestion("BCS301", question, "Compare candidate models on held-out data.");
    expect(getCourseFaqs("BCS301").some((row) => row.question === question)).toBe(false);
    trackCourseQuestion("BCS301", question, "Compare candidate models on validation data.");
    expect(getCourseFaqs("BCS301").find((row) => row.question === question)?.asked).toBe(2);
    expect(getCourseFaqs("BCS302").some((row) => row.question === question)).toBe(false);
  });

  it("persists an instructor correction, note, and declined status", () => {
    const question = "How do I choose a model?";
    trackCourseQuestion("BCS301", question, "Draft answer");
    trackCourseQuestion("BCS301", question, "Draft answer");
    const faq = getCourseFaqs("BCS301").find((row) => row.question === question);
    if (!faq) throw new Error("Expected the repeated question to appear");
    reviewCourseFaq(faq.id, { status: "declined", answer: "Corrected answer", instructorNote: "Check the course slides first." });
    expect(getCourseFaqs("BCS301").find((row) => row.id === faq.id)).toMatchObject({ answer: "Corrected answer", instructorNote: "Check the course slides first.", status: "declined", reviewed: false });
  });
});
