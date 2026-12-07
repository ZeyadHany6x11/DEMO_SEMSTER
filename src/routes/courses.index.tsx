import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";
import { Search, BookOpen } from "lucide-react";
import { AppShell, PageHeader, PrototypeBadge } from "@/components/semster/AppShell";
import { CourseTile } from "@/components/semster/CourseTile";
import { EmptyState } from "@/components/semster/bits";
import { COURSES, PROGRAMS, courseState } from "@/lib/semster-data";
import { Button } from "@/components/ui/button";
import { pageMeta } from "@/lib/page-meta";
import { useIsArabic } from "@/lib/i18n";

export const Route = createFileRoute("/courses/")({ head: () => pageMeta("Courses", "Search SEMSTER courses by program, level and academic status."), component: Courses });
function Courses() {
  const ar = useIsArabic();
  const [q,setQ] = useState("");
  const [program,setProgram] = useState("all");
  const [level,setLevel] = useState("all");
  const [status,setStatus] = useState("all");
  const filtered = COURSES.filter((c) => `${c.code} ${c.en} ${c.ar}`.toLowerCase().includes(q.toLowerCase()) && (program === "all" || c.programs.some((p) => p === program)) && (level === "all" || c.level === Number(level)) && (status === "all" || courseState(c.code) === status));
  return <AppShell><div className="mx-auto max-w-6xl space-y-6 p-5 sm:p-8"><PageHeader title={ar ? "دليل المقررات" : "Course Catalog"} subtitle={ar ? "ابحث عن مقررك التالي وتعرّف على مكانه في خطتك." : "Find your next subject. See how it fits."}><PrototypeBadge /></PageHeader>
    <div className="grid gap-3 border-y py-5 sm:grid-cols-2 xl:grid-cols-[2fr_1.5fr_1fr_1fr]"><label className="flex items-center gap-2 rounded-lg border bg-card px-3"><Search className="h-4 w-4 text-muted-foreground" /><input aria-label={ar ? "ابحث عن المقررات" : "Search courses"} value={q} onChange={(e) => setQ(e.target.value)} placeholder={ar ? "اسم المقرر أو رمزه" : "Course name or code"} className="h-11 min-w-0 w-full bg-transparent text-sm outline-none" /></label>
      <select aria-label={ar ? "البرنامج" : "Program"} value={program} onChange={(e) => setProgram(e.target.value)} className="h-11 min-w-0 rounded-lg border bg-card px-3 text-sm"><option value="all">{ar ? "كل البرامج" : "All programs"}</option>{Object.entries(PROGRAMS).map(([p,v]) => <option key={p} value={p}>{ar ? v.ar : v.en}</option>)}</select>
      <select aria-label={ar ? "المستوى" : "Level"} value={level} onChange={(e) => setLevel(e.target.value)} className="h-11 rounded-lg border bg-card px-3 text-sm"><option value="all">{ar ? "كل المستويات" : "All levels"}</option>{[1,2,3,4].map((l) => <option key={l} value={l}>{ar ? `المستوى ${l}` : `Level ${l}`}</option>)}</select>
      <select aria-label={ar ? "حالة المقرر" : "Course status"} value={status} onChange={(e) => setStatus(e.target.value)} className="h-11 rounded-lg border bg-card px-3 text-sm"><option value="all">{ar ? "كل الحالات" : "All statuses"}</option><option value="completed">{ar ? "مكتمل" : "Completed"}</option><option value="current">{ar ? "قيد الدراسة" : "In progress"}</option><option value="upcoming">{ar ? "قادم" : "Upcoming"}</option></select></div>
    <div className="flex items-center justify-between"><p className="text-sm text-muted-foreground">{filtered.length} {ar ? "مقررات" : "courses"}</p><Button variant="ghost" size="sm" onClick={() => {setQ("");setProgram("all");setLevel("all");setStatus("all");}}>{ar ? "مسح عوامل التصفية" : "Clear filters"}</Button></div>
    {filtered.length ? <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{filtered.map((course) => <CourseTile key={course.code} course={course} />)}</div> : <EmptyState icon={<BookOpen className="h-5 w-5" />} title={ar ? "لم يتم العثور على مقررات" : "No courses found"} body={ar ? "لا توجد مقررات تجريبية تطابق عوامل التصفية." : "No sample courses match these filters."} />}
  </div></AppShell>;
}
