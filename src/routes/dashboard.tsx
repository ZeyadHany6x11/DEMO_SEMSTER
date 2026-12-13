import { createFileRoute } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import {
  Award,
  BookCheck,
  BookOpen,
  CircleAlert,
  CircleCheck,
  Clock3,
  GraduationCap,
  Layers3,
  LoaderCircle,
  ShieldCheck,
} from "lucide-react";
import { AppShell, PrototypeBadge, initials } from "@/components/semster/AppShell";
import { Card, StatCard } from "@/components/semster/bits";
import { SystemHealthCard } from "@/components/semster/SystemHealthCard";
import { useIsArabic } from "@/lib/i18n";
import {
  getMyAcademicRecord,
  type AcademicCourse,
  type AcademicStudentRecord,
} from "@/lib/academic-api";
import { signOut, useSession } from "@/lib/semster-store";

export const Route = createFileRoute("/dashboard")({
  head: () => ({
    meta: [
      { title: "Dashboard — SEMSTER" },
      { name: "description", content: "Your academic status, courses and study-plan progress." },
    ],
  }),
  component: Dashboard,
});

function Dashboard() {
  const session = useSession();
  const sessionId = session?.id;
  const isGuestSession = Boolean(session?.guest);
  const hasStudentSession = Boolean(sessionId && !isGuestSession);
  const ar = useIsArabic();
  const [record, setRecord] = useState<AcademicStudentRecord | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    if (!hasStudentSession) {
      setError(
        ar
          ? "سجّل الدخول برقمك الجامعي لعرض سجلك."
          : "Sign in with your student ID to view your record.",
      );
      setLoading(false);
      return;
    }
    setLoading(true);
    getMyAcademicRecord()
      .then((data) => {
        if (active) setRecord(data);
      })
      .catch((cause: unknown) => {
        if (!active) return;
        if (cause instanceof Error && /session|sign in/i.test(cause.message)) signOut();
        setError(
          cause instanceof Error
            ? cause.message
            : ar
              ? "تعذر تحميل السجل الأكاديمي."
              : "Could not load the academic record.",
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [sessionId, isGuestSession, hasStudentSession, ar]);

  const tx = (en: string, arabic: string) => (ar ? arabic : en);
  const name = record ? (ar ? record.display_name_ar : record.display_name) : "";
  const statusLabel = record
    ? (
        {
          active: tx("Active", "مستمر"),
          academic_probation: tx("Academic probation", "إنذار أكاديمي"),
          graduated: tx("Graduated", "متخرج"),
        } as const
      )[record.academic_status]
    : "";
  const progress = record
    ? Math.round(
        (record.progress_counts.passed_placements /
          Math.max(
            1,
            record.progress_counts.passed_placements + record.progress_counts.remaining_placements,
          )) *
          100,
      )
    : 0;

  return (
    <AppShell>
      <main className="mx-auto max-w-7xl space-y-6 p-5 sm:p-8">
        {loading ? (
          <div className="flex min-h-[55vh] items-center justify-center gap-3 text-muted-foreground">
            <LoaderCircle className="h-5 w-5 animate-spin" />
            {tx("Loading your academic record…", "جارٍ تحميل سجلك الأكاديمي…")}
          </div>
        ) : error ? (
          <Card className="mx-auto mt-12 max-w-xl text-center">
            <CircleAlert className="mx-auto h-8 w-8 text-warning" />
            <h1 className="mt-3 text-xl font-semibold">
              {tx("Your dashboard is unavailable", "لوحة التحكم غير متاحة")}
            </h1>
            <p className="mt-2 text-sm text-muted-foreground">{error}</p>
          </Card>
        ) : record ? (
          <>
            <section className="relative overflow-hidden rounded-3xl bg-hero p-6 text-navy-foreground sm:p-8">
              <div className="absolute -end-10 -top-10 h-56 w-56 rounded-full bg-cyan/20 blur-3xl" />
              <div className="relative flex flex-wrap items-start justify-between gap-6">
                <div className="flex items-center gap-4">
                  <div className="grid h-16 w-16 shrink-0 place-items-center rounded-2xl bg-brand font-display text-xl font-bold text-navy">
                    {initials(name)}
                  </div>
                  <div>
                    <p className="text-sm text-navy-foreground/70">
                      {tx("Welcome back", "مرحبًا بعودتك")}
                    </p>
                    <h1 className="text-2xl font-bold sm:text-3xl">{name}</h1>
                    <p className="mt-1 text-sm text-navy-foreground/75">
                      {ar ? record.program_name_ar : record.program_name}
                    </p>
                  </div>
                </div>
                <div className="flex flex-col items-start gap-2 sm:items-end">
                  <span className="rounded-full border border-white/20 bg-white/10 px-3 py-1 text-xs font-semibold">
                    {tx("Synthetic test account", "حساب تجريبي")}
                  </span>
                  <span className="inline-flex items-center gap-2 rounded-xl bg-brand px-4 py-2 text-sm font-bold text-navy">
                    <ShieldCheck className="h-4 w-4" />
                    {statusLabel}
                  </span>
                </div>
              </div>
              <dl className="relative mt-7 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
                <Info label={tx("Student ID", "الرقم الجامعي")} value={record.student_id} />
                <Info
                  label={tx("Program", "البرنامج")}
                  value={ar ? record.program_name_ar : record.program_name}
                />
                <Info
                  label={tx("Academic level", "المستوى الدراسي")}
                  value={
                    record.current_level
                      ? `${tx("Level", "المستوى")} ${record.current_level}`
                      : tx("Completed", "مكتمل")
                  }
                />
                <Info
                  label={tx("Semester", "الفصل الدراسي")}
                  value={
                    record.current_semester
                      ? `${tx("Semester", "الفصل")} ${record.current_semester}`
                      : tx("Not enrolled", "غير مقيد")
                  }
                />
              </dl>
            </section>

            <div className="flex justify-end">
              <PrototypeBadge />
            </div>

            <section
              aria-label={tx("Academic summary", "ملخص أكاديمي")}
              className="grid grid-cols-2 gap-4 lg:grid-cols-4"
            >
              <StatCard
                accent
                label={tx("Academic status", "الحالة الأكاديمية")}
                value={<span className="text-2xl">{statusLabel}</span>}
                sub={tx("Current record status", "الحالة المسجلة حاليًا")}
                icon={<ShieldCheck className="h-4 w-4" />}
              />
              <StatCard
                label={tx("GPA", "المعدل التراكمي")}
                value={record.gpa === null ? "—" : record.gpa.toFixed(2)}
                sub={
                  record.gpa === null
                    ? tx("No GPA recorded yet", "لم يُسجل معدل بعد")
                    : tx("Synthetic scale: out of 4.00", "معدل تجريبي من ٤٫٠٠")
                }
                icon={<Award className="h-4 w-4" />}
                delay={60}
              />
              <StatCard
                label={tx("Passed plan slots", "مقررات اجتازها")}
                value={record.progress_counts.passed_placements}
                sub={tx("Passed placements", "مقررات في الخطة")}
                icon={<BookCheck className="h-4 w-4" />}
                delay={120}
              />
              <StatCard
                label={tx("Plan progress", "التقدم في الخطة")}
                value={`${progress}%`}
                sub={`${record.progress_counts.remaining_placements} ${tx("placements remaining", "مقرر متبقٍ")}`}
                icon={<Layers3 className="h-4 w-4" />}
                delay={180}
              />
            </section>

            <section className="grid gap-6 lg:grid-cols-3">
              <CourseList
                title={tx("Current enrollments", "المقررات المسجلة حاليًا")}
                courses={record.current_enrollments}
                empty={tx("No current courses are listed.", "لا توجد مقررات مسجلة حاليًا.")}
                ar={ar}
                kind="current"
              />
              <CourseList
                title={tx("Failed courses", "المقررات غير المجتازة")}
                courses={record.failed_courses}
                empty={tx("No currently failed courses.", "لا توجد مقررات غير مجتازة حاليًا.")}
                ar={ar}
                kind="failed"
              />
              <SystemHealthCard className="lg:col-span-1" />
            </section>

            <Card>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="flex items-center gap-2 font-semibold">
                    <GraduationCap className="h-4 w-4 text-primary" />
                    {tx("Study-plan progress", "التقدم في الخطة الدراسية")}
                  </h2>
                  <p className="mt-1 text-sm text-muted-foreground">
                    {tx("Passed", "اجتاز")} {record.progress_counts.passed_placements}{" "}
                    {tx("of", "من")}{" "}
                    {record.progress_counts.passed_placements +
                      record.progress_counts.remaining_placements}{" "}
                    {tx("listed placements", "مقررًا في الخطة")}
                  </p>
                </div>
                <div className="flex items-center gap-2 text-sm font-semibold">
                  <CircleCheck className="h-4 w-4 text-success" />
                  {progress}%
                </div>
              </div>
              <div className="mt-4 h-2.5 overflow-hidden rounded-full bg-muted">
                <div
                  className="h-full rounded-full bg-brand transition-all"
                  style={{ width: `${progress}%` }}
                />
              </div>
              {record.remaining_study_plan.length > 0 && (
                <p className="mt-3 flex items-center gap-2 text-xs text-muted-foreground">
                  <Clock3 className="h-3.5 w-3.5" />
                  {tx(
                    "Remaining list includes future courses and any failed or currently enrolled placements.",
                    "تشمل القائمة المقررات القادمة وأي مقرر غير مجتاز أو مسجل حاليًا.",
                  )}
                </p>
              )}
            </Card>
          </>
        ) : null}
      </main>
    </AppShell>
  );
}

function Info({ label, value }: { label: string; value: string }) {
  return (
    <div className="glass min-w-0 rounded-xl px-3 py-2.5">
      <dt className="text-[11px] uppercase tracking-wider text-navy-foreground/55">{label}</dt>
      <dd className="mt-0.5 truncate font-semibold">{value}</dd>
    </div>
  );
}

function CourseList({
  title,
  courses,
  empty,
  ar,
  kind,
}: {
  title: string;
  courses: AcademicCourse[];
  empty: string;
  ar: boolean;
  kind: "current" | "failed";
}) {
  return (
    <Card>
      <h2 className="flex items-center gap-2 font-semibold">
        {kind === "current" ? (
          <BookOpen className="h-4 w-4 text-info" />
        ) : (
          <CircleAlert className="h-4 w-4 text-warning" />
        )}
        {title}
        <span className="ms-auto rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">
          {courses.length}
        </span>
      </h2>
      {courses.length === 0 ? (
        <p className="mt-4 text-sm text-muted-foreground">{empty}</p>
      ) : (
        <ul className="mt-3 divide-y">
          {courses.map((course) => (
            <li
              key={`${course.placement_id}-${course.course_code}`}
              className="flex items-center gap-3 py-3"
            >
              <span className="grid h-10 w-12 shrink-0 place-items-center rounded-lg bg-muted font-mono text-[10px] font-bold">
                {course.course_code}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-medium">
                  {ar ? course.name_ar || course.name_en : course.name_en}
                </span>
                <span className="text-xs text-muted-foreground">
                  {ar
                    ? `المستوى ${course.level_no} · الفصل ${course.semester_no}`
                    : `Level ${course.level_no} · Semester ${course.semester_no}`}
                </span>
              </span>
              {course.is_retake === 1 && (
                <span className="rounded-full bg-warning/10 px-2 py-1 text-[10px] font-semibold text-warning">
                  {ar ? "إعادة" : "Retake"}
                </span>
              )}
              {kind === "failed" && (
                <span className="font-mono text-xs font-semibold text-destructive">
                  {course.letter_grade}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
