import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowLeft, Sparkles, BookOpen, CheckCircle2 } from "lucide-react";
import { AppShell, PageHeader, PrototypeBadge } from "@/components/semster/AppShell";
import { StatePill, EmptyState } from "@/components/semster/bits";
import { CourseTile } from "@/components/semster/CourseTile";
import { COURSES, STUDENT, PROGRAMS, courseByCode, courseState } from "@/lib/semster-data";
import { Button } from "@/components/ui/button";
import { pageMeta } from "@/lib/page-meta";

export const Route = createFileRoute("/courses/$code")({ head: ({ params }) => pageMeta(courseByCode(params.code)?.en ?? "Course unavailable", courseByCode(params.code)?.description ?? "Course details in SEMSTER."), component: CourseDetails });
function CourseDetails() {
  const { code } = Route.useParams();
  const course = courseByCode(code);
  if (!course) return <AppShell><div className="p-8"><EmptyState icon={<BookOpen />} title="Course not found" body="This code is not in the sample catalog." /><Button asChild variant="link"><Link to="/courses">Back to courses</Link></Button></div></AppShell>;
  const record = STUDENT.completed.find((r) => r.code === code);
  const next = COURSES.filter((c) => c.prerequisites.includes(course.code));
  return <AppShell><div className="mx-auto max-w-5xl space-y-8 p-5 sm:p-8">
    <Button asChild variant="ghost" className="px-0"><Link to="/courses"><ArrowLeft />Course Catalog</Link></Button>
    <PageHeader title={course.en} subtitle={course.ar}><PrototypeBadge /></PageHeader>
    <div className="flex flex-wrap items-center gap-4 border-y py-4"><span className="font-mono font-semibold text-primary">{course.code}</span><StatePill state={courseState(code)} /><span className="text-sm text-muted-foreground">{course.credits} credit hours</span><span className="text-sm text-muted-foreground">Level {course.level} · Semester {course.semester}</span></div>
    <div className="grid gap-8 lg:grid-cols-[1.5fr_1fr]"><section className="space-y-7"><div><h2 className="text-lg font-semibold">About this course</h2><p className="mt-3 leading-7 text-muted-foreground">{course.description}</p></div><div><h2 className="text-lg font-semibold">Programs</h2><ul className="mt-3 space-y-2">{course.programs.map((p) => <li key={p} className="flex items-center gap-2 text-sm"><GraduationIcon />{PROGRAMS[p].en}</li>)}</ul></div><div><h2 className="text-lg font-semibold">Prerequisites</h2>{course.prerequisites.length ? <div className="mt-3 divide-y">{course.prerequisites.map((p) => <Link key={p} to="/courses/$code" params={{code:p}} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm"><span><span className="font-mono text-primary">{p}</span> · {courseByCode(p)?.en}</span><StatePill state={courseState(p)} /></Link>)}</div> : <p className="mt-3 text-sm text-muted-foreground">No prerequisites listed.</p>}</div></section>
      <aside className="space-y-5 border-s-0 lg:border-s lg:ps-8"><h2 className="text-lg font-semibold">Your course record</h2><div className="rounded-xl border bg-card p-5"><StatePill state={courseState(code)} /><p className="mt-4 text-sm text-muted-foreground">{record ? `Completed in ${record.term}` : STUDENT.current.includes(code) ? "Registered this semester" : "Not yet registered"}</p>{record && <p className="mt-2 text-3xl font-bold">{record.grade}<span className="ms-2 text-sm font-normal text-muted-foreground">{record.points?.toFixed(1)} grade points</span></p>}</div><Button asChild className="w-full"><Link to="/chat" search={{ course: course.code }}><Sparkles />Ask SEMSTER AI</Link></Button><div className="border-t pt-4 text-xs leading-6 text-muted-foreground"><BookOpen className="mb-2 h-4 w-4 text-primary" />Sample Course Catalog · {course.code}<br />Program Study Plan · Level {course.level}, Semester {course.semester}</div></aside></div>
    {next.length > 0 && <section className="space-y-4 border-t pt-6"><h2 className="text-lg font-semibold">Courses this unlocks</h2><div className="grid gap-4 sm:grid-cols-2">{next.map((c) => <CourseTile key={c.code} course={c} />)}</div></section>}
  </div></AppShell>;
}
function GraduationIcon() { return <CheckCircle2 className="h-4 w-4 text-primary" />; }
