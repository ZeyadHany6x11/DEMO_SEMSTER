import type { StudyView } from "./types";
import { STUDY_VIEWS } from "./types";

export type StudyNavItem = {
  view: StudyView;
  label: [string, string];
};

/** Nested Study Assistant entries shown under the main SEMSTER sidebar item. */
export const STUDY_NAV_ITEMS: StudyNavItem[] = [
  { view: "agent", label: ["Study Chat", "الدردشة الدراسية"] },
  { view: "library", label: ["My Library", "مكتبتي"] },
  { view: "summaries", label: ["Summaries", "الملخصات"] },
  { view: "quizzes", label: ["Quizzes", "الاختبارات القصيرة"] },
  { view: "exams", label: ["Exams", "الامتحانات"] },
  { view: "materials", label: ["Study Materials", "المواد الدراسية"] },
  { view: "generated", label: ["Generated Content", "المحتوى المُنشأ"] },
  { view: "videos", label: ["Video Lessons", "دروس الفيديو"] },
];

export function isStudyView(value: unknown): value is StudyView {
  return typeof value === "string" && (STUDY_VIEWS as string[]).includes(value);
}

export function normalizeStudyView(value: unknown): StudyView {
  return isStudyView(value) ? value : "agent";
}

/** Search params for the native /study-assistant route. */
export function studyViewSearch(view: StudyView): { view?: StudyView } {
  return view === "agent" ? {} : { view };
}

/** The nested sidebar entry that should look active for a given view. */
export function activeStudyNavView(view: StudyView): StudyView {
  if (view === "collections") return "materials";
  if (view === "work") return "generated";
  return view;
}
