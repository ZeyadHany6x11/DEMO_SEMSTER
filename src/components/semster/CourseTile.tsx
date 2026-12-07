import { Link } from "@tanstack/react-router";
import { ArrowUpRight, BookOpen } from "lucide-react";
import { type Course, courseState } from "@/lib/semster-data";
import { usePrefs } from "@/lib/semster-store";
import { StatePill } from "./bits";

export function CourseTile({ course }: { course: Course }) {
  const { lang } = usePrefs();
  return <Link to="/courses/$code" params={{ code: course.code }} className="group flex min-w-0 flex-col rounded-xl border bg-card p-5 shadow-soft transition hover:border-primary hover:shadow-glow">
    <div className="flex items-center justify-between gap-2"><span className="font-mono text-xs font-semibold text-primary">{course.code}</span><StatePill state={courseState(course.code)} /></div>
    <h3 className="mt-4 min-h-14 text-base font-semibold leading-6">{lang === "ar" ? course.ar : course.en}</h3>
    <p className="mt-2 line-clamp-2 text-sm text-muted-foreground">{course.description}</p>
    <div className="mt-5 flex items-center justify-between border-t pt-3 text-xs text-muted-foreground"><span className="flex items-center gap-1.5"><BookOpen className="h-3.5 w-3.5" />{lang === "ar" ? `${course.credits} ساعات معتمدة · المستوى ${course.level} / الفصل ${course.semester}` : `${course.credits} credits · L${course.level} / S${course.semester}`}</span><ArrowUpRight className="h-4 w-4 text-primary" /></div>
  </Link>;
}
