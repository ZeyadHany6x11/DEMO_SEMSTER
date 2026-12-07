import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";
import { GraduationCap } from "lucide-react";
import { AppShell, PageHeader, PrototypeBadge } from "@/components/semster/AppShell";
import { CourseTile } from "@/components/semster/CourseTile";
import { PROGRAMS, STUDENT, planFor, type ProgramId } from "@/lib/semster-data";
import { Button } from "@/components/ui/button";
import { pageMeta } from "@/lib/page-meta";
import { useIsArabic } from "@/lib/i18n";

export const Route = createFileRoute("/study-plans")({ head: () => pageMeta("Study Plans", "Explore SEMSTER program pathways, semesters and course prerequisites."), component: StudyPlans });

function StudyPlans() {
  const ar = useIsArabic();
  const [program, setProgram] = useState<ProgramId>(STUDENT.program);
  const [level, setLevel] = useState(3);
  const courses = planFor(program);
  return <AppShell><div className="mx-auto max-w-6xl space-y-8 p-5 sm:p-8">
    <PageHeader title={ar ? "الخطط الدراسية" : "Study Plans"} subtitle={ar ? "مسارك الدراسي من الأساسيات حتى التخرج." : "Your pathway, from foundations to graduation."}><PrototypeBadge /></PageHeader>
    <div className="grid gap-3 md:grid-cols-3">{(Object.keys(PROGRAMS) as ProgramId[]).map((p) => <Button key={p} variant={p === program ? "default" : "outline"} onClick={() => setProgram(p)} className="h-auto min-h-20 justify-start whitespace-normal p-4 text-start"><GraduationCap className="shrink-0" /><span>{ar ? PROGRAMS[p].ar : PROGRAMS[p].en}{p === STUDENT.program && <span className="mt-1 block text-xs opacity-70">{ar ? "برنامجك" : "Your program"}</span>}</span></Button>)}</div>
    <div className="flex flex-wrap items-center justify-between gap-4 border-b pb-4"><h2 className="text-xl font-semibold">{ar ? PROGRAMS[program].ar : PROGRAMS[program].en}</h2><div className="flex gap-1 rounded-lg bg-muted p-1" role="tablist" aria-label={ar ? "المستوى الدراسي" : "Study level"}>{[1,2,3,4].map((l) => <Button key={l} role="tab" aria-selected={level === l} variant={level === l ? "default" : "ghost"} size="sm" onClick={() => setLevel(l)}>{ar ? `المستوى ${l}` : `Level ${l}`}</Button>)}</div></div>
    {[1,2].map((semester) => { const term = courses.filter((c) => c.level === level && c.semester === semester); return <section key={semester} className="space-y-4"><div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold">{ar ? `المستوى ${level} · الفصل ${semester}` : `Level ${level} · Semester ${semester}`}</h3><span className="text-sm text-muted-foreground">{term.length} {ar ? "مقررات مدرجة" : "listed courses"} · {term.reduce((sum,c) => sum+c.credits,0)} {ar ? "ساعات معتمدة" : "credit hours"}</span></div><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{term.map((course) => <CourseTile key={course.code} course={course} />)}</div></section>; })}
    <p className="border-t pt-4 text-xs text-muted-foreground">{ar ? "مخطط برنامج تجريبي · متطلبات الجامعة والاختيارات غير مدرجة بالكامل." : "Sample program outline · University and elective requirements are not fully listed."}</p>
  </div></AppShell>;
}
