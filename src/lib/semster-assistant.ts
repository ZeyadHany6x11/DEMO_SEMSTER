/**
 * PROTOTYPE answer engine. Mirrors the production contract:
 *   POST /api/chat -> { answer, basis, sources[] }
 * where the FastAPI backend routes between student DB, ChromaDB retrieval, or both.
 * Here we answer only from local sample records and refuse when nothing supports the answer.
 */
import { COURSES, PROGRAMS, REGULATIONS, STUDENT, courseByCode, planFor, studentStats, type Course } from "./semster-data";
import type { Basis, Source } from "./semster-store";

export type Answer = { text: string; basis: Basis; sources: Source[] };

const prog = PROGRAMS[STUDENT.program].en;
const catalogSource = (x: Course): Source => ({
  id: `cat-${x.code}`, title: `${PROGRAMS[x.programs[0]!].en} Course Catalog`, type: "Course Catalog", program: PROGRAMS[x.programs[0]!].en,
  courseCode: x.code, section: "Course Information", passage: `${x.code} — ${x.en} (${x.ar}). ${x.credits} credit hours. ${x.description}${x.prerequisites.length ? ` Prerequisites: ${x.prerequisites.join(", ")}.` : " No prerequisites."}`,
  reference: "University Knowledge Base · course_catalog.json",
});
const planSource = (level: number, semester: number): Source => {
  const list = planFor(STUDENT.program).filter((x) => x.level === level && x.semester === semester);
  return {
    id: `plan-${level}-${semester}`, title: `${prog} Study Plan`, type: "Study Plan", program: prog, level, semester, section: `Level ${level} · Semester ${semester}`,
    passage: list.map((x) => `${x.code} ${x.en} (${x.credits} CH)`).join("; "), reference: "University Knowledge Base · study_plans.json",
  };
};

function findCourse(q: string) {
  const lq = q.toLowerCase();
  return COURSES.find((x) => lq.includes(x.code.toLowerCase()) || lq.includes(x.en.toLowerCase()) || q.includes(x.ar));
}

export function answer(q: string): Answer {
  const lq = q.toLowerCase();
  const s = studentStats();
  const course = findCourse(q);

  if (course && /prereq|متطلب/.test(lq)) {
    const pre = course.prerequisites.map((p) => courseByCode(p)!);
    const done = pre.filter((p) => STUDENT.completed.some((r) => r.code === p.code));
    return {
      basis: "both",
      sources: [catalogSource(course)],
      text: pre.length
        ? `**${course.en} (${course.code})** requires: ${pre.map((p) => `**${p.code}** ${p.en}`).join(", ")}.\n\nAccording to your academic record, you have completed ${done.length} of ${pre.length} prerequisite${pre.length > 1 ? "s" : ""}${done.length === pre.length ? " — you are eligible to register." : "."}`
        : `**${course.en} (${course.code})** has no listed prerequisites in the course catalog.`,
    };
  }
  if (course) {
    return {
      basis: "documents", sources: [catalogSource(course), planSource(course.level, course.semester)],
      text: `**${course.en}** · ${course.ar}\n\n${course.description}\n\n- Course code: **${course.code}**\n- Credit hours: **${course.credits}**\n- Listed in Level ${course.level}, Semester ${course.semester} of the study plan\n- Prerequisites: ${course.prerequisites.join(", ") || "none"}`,
    };
  }
  if (/current|studying|registered|this semester|حالي/.test(lq)) {
    return {
      basis: "record", sources: [],
      text: `You are currently registered in **${s.currentCourses.length} courses** (Level ${STUDENT.level}, Semester ${STUDENT.currentSemester}):\n\n${s.currentCourses.map((x) => `- **${x.code}** ${x.en} — ${x.credits} CH`).join("\n")}\n\nThat's **${s.currentCourses.reduce((a, x) => a + x.credits, 0)} credit hours** this semester.`,
    };
  }
  if (/next semester|should i (study|take)|القادم/.test(lq)) {
    const next = STUDENT.currentSemester === 1 ? { l: STUDENT.level, sm: 2 } : { l: STUDENT.level + 1, sm: 1 };
    const list = planFor(STUDENT.program).filter((x) => x.level === next.l && x.semester === next.sm);
    return {
      basis: "both", sources: [planSource(next.l, next.sm)],
      text: `Based on your current level and completed courses, the study plan lists these courses for **Level ${next.l}, Semester ${next.sm}**:\n\n${list.map((x) => `- **${x.code}** ${x.en} (${x.credits} CH)${x.prerequisites.some((p) => STUDENT.current.includes(p)) ? " — requires passing a course you're taking now" : ""}`).join("\n")}\n\nFinal registration depends on your results this semester.`,
    };
  }
  if (/left|remaining|متبقي/.test(lq) || (/how many/.test(lq) && /course/.test(lq))) {
    return {
      basis: "record", sources: [],
      text: `Based on your academic record, you have **${s.remainingCourses.length} courses remaining** in the sample ${prog} plan (including the ${STUDENT.current.length} you're currently taking), and **${s.remainingCredits} credit hours** left of the ${STUDENT.totalRequiredCredits} required.`,
    };
  }
  if (/credit/.test(lq)) {
    return { basis: "record", sources: [], text: `You have completed **${s.completedCredits} credit hours** out of **${STUDENT.totalRequiredCredits}** required — **${s.progress}%** of your degree. ${s.remainingCredits} credit hours remain.` };
  }
  if (/progress|gpa.*(my|mine)|my gpa|explain my/.test(lq)) {
    return {
      basis: "record", sources: [],
      text: `Here's your progress so far:\n\n- **Cumulative GPA:** ${s.gpa.toFixed(2)} / 4.00\n- **Completed:** ${s.completedCourses} courses · ${s.completedCredits} CH (${s.progress}%)\n- **Current:** Level ${STUDENT.level}, Semester ${STUDENT.currentSemester} — ${s.currentCourses.length} courses\n- **Standing:** ${STUDENT.standing}\n\nYour strongest semester was ${s.terms.reduce((a, b) => (b.gpa > a.gpa ? b : a)).label} (GPA ${Math.max(...s.terms.map((t) => t.gpa)).toFixed(2)}).`,
    };
  }
  if (/study plan|plan/.test(lq)) {
    return {
      basis: "both", sources: [planSource(STUDENT.level, 1), planSource(STUDENT.level, 2)],
      text: `Your program is **${prog}**. For Level ${STUDENT.level}:\n\n${[1, 2].map((sm) => `**Semester ${sm}:** ` + planFor(STUDENT.program).filter((x) => x.level === STUDENT.level && x.semester === sm).map((x) => x.code).join(", ")).join("\n\n")}\n\nOpen the Study Plans page to see every level with your completion status.`,
    };
  }
  if (/gpa|probation|minimum|regulation|load|graduat|لائحة/.test(lq)) {
    const regs = REGULATIONS.filter((r) => (/gpa|minimum|probation/.test(lq) && r.id === "reg-gpa") || (/load|register/.test(lq) && r.id === "reg-load") || (/graduat/.test(lq) && r.id === "reg-grad") || /regulation/.test(lq));
    const list = regs.length ? regs : [REGULATIONS[0]!];
    return {
      basis: "documents",
      sources: list.map((r) => ({ id: r.id, title: r.title, type: "Regulations", section: r.section, passage: r.text, reference: "University Knowledge Base · regulations" })),
      text: list.map((r) => `**${r.section}:** ${r.text}`).join("\n\n"),
    };
  }
  return {
    basis: "none", sources: [],
    text: "I couldn't find a verified answer to that in the available university sources or your academic record. Try asking about a specific course, your study plan, credit hours, or university regulations.",
  };
}

/* Guest mode: general university questions only — never reads a student record. */
export function guestAnswer(q: string): Answer {
  const lq = q.toLowerCase();
  const course = findCourse(q);
  if (course) {
    const pre = course.prerequisites.map((c) => courseByCode(c)).filter(Boolean) as Course[];
    return {
      basis: "documents",
      sources: [{ id: `cat-${course.code}`, title: `${course.code} ${course.en}`, type: "Course Catalog", courseCode: course.code, level: course.level, semester: course.semester, passage: course.description, reference: "University Knowledge Base · course catalog" }],
      text: `**${course.code} — ${course.en}** (${course.ar})\n\n${course.description}\n\n- **Credit hours:** ${course.credits}\n- **Level ${course.level}, Semester ${course.semester}**\n- **Programs:** ${course.programs.map((p) => PROGRAMS[p].en).join(", ")}\n- **Prerequisites:** ${pre.length ? pre.map((p) => `${p.code} ${p.en}`).join(", ") : "None"}`,
    };
  }
  if (/program|department|major|برنامج/.test(lq)) {
    return { basis: "documents", sources: [], text: `The faculty offers these programs:\n\n${Object.values(PROGRAMS).map((p) => `- **${p.en}**`).join("\n")}\n\nAsk about any course code or name for details.` };
  }
  if (/gpa|probation|minimum|regulation|load|graduat|register|لائحة/.test(lq)) return answer(q);
  if (/\b(my|i|me|am)\b|درجاتي|معدلي/.test(lq)) {
    return { basis: "none", sources: [], text: "You're using SEMSTER as a guest, so I can't see any personal academic record. Sign in with your Student ID to ask about your own courses, GPA or progress." };
  }
  return { basis: "none", sources: [], text: "I couldn't find a verified answer in the university sources. As a guest you can ask about programs, specific courses, prerequisites or university regulations." };
}

export function guestSuggestions() {
  return [
    "What programs does the faculty offer?",
    "What are the prerequisites for Machine Learning?",
    "What is the minimum GPA requirement?",
    "What are the graduation requirements?",
  ];
}

export function suggestions() {
  const s = studentStats();
  const nextCourse = planFor(STUDENT.program).find((x) => x.level === STUDENT.level && x.semester === 2);
  return [
    "What courses am I currently studying?",
    "How many credit hours have I completed?",
    "What courses should I take next semester?",
    "Explain my academic progress.",
    `What are the prerequisites for ${nextCourse?.en ?? "Machine Learning"}?`,
    "What is the minimum GPA requirement?",
    s.remainingCourses.length ? "How many courses do I have left?" : "Show me my current study plan.",
    "Explain the university regulations.",
  ];
}
