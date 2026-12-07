import { createFileRoute } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { Check, CheckCheck, ChevronDown, Download, GraduationCap, Loader2, MessageCircleQuestion, Search, Users, X, Save } from "lucide-react";
import { toast } from "sonner";
import { AppShell, PageHeader, PrototypeBadge } from "@/components/semster/AppShell";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { courseByCode } from "@/lib/semster-data";
import { filterFaqs, getCourseFaqs, PROFESSORS, reviewCourseFaq } from "@/lib/professor-faq";
import { createFaqPdf } from "@/lib/faq-pdf";
import { pageMeta } from "@/lib/page-meta";
import { useIsArabic } from "@/lib/i18n";

export const Route = createFileRoute("/professor-faq")({
  head: () => pageMeta("Professor course FAQs", "Explore anonymous sample student questions by course, review answers and download question-and-answer reports in SEMSTER."),
  component: ProfessorFaq,
});

function ProfessorFaq() {
  const ar = useIsArabic();
  const [professorId, setProfessorId] = useState("p1");
  const [course, setCourse] = useState("BCS301");
  const [query, setQuery] = useState("");
  const [topic, setTopic] = useState("All topics");
  const [status, setStatus] = useState("all");
  const [rows, setRows] = useState(() => getCourseFaqs("BCS301"));
  const [drafts, setDrafts] = useState<Record<string, { answer: string; note: string }>>({});
  const [busy, setBusy] = useState(false);
  const professor = PROFESSORS.find((p) => p.id === professorId) ?? PROFESSORS[0];
  const visible = useMemo(() => filterFaqs(rows, course, query, topic, status), [rows, course, query, topic, status]);
  const all = rows.filter((r) => r.course === course);
  const pending = all.filter((r) => !r.reviewed).length;
  const topics = [...new Set(all.map((r) => r.topic))];
  if (!professor) return <AppShell><p className="p-8">No sample professor available.</p></AppShell>;
  const reset = () => { setQuery(""); setTopic("All topics"); setStatus("all"); };
  const download = async () => {
    if (!visible.length) return;
    setBusy(true);
    try {
      const pdf = await createFaqPdf(`${course} - ${courseByCode(course)?.en ?? course}`, professor.name, visible);
      pdf.save(`SEMSTER-${course}-FAQs.pdf`);
      toast.success(`${visible.length} questions and answers exported`);
    } catch { toast.error("The PDF could not be generated. Please try again."); }
    finally { setBusy(false); }
  };

  return <AppShell><div className="mx-auto max-w-6xl space-y-7 p-5 sm:p-8">
    <PageHeader title={ar ? "أسئلة المقررات" : "Course questions"} subtitle={ar ? "مساحة عمل أعضاء هيئة التدريس" : "Faculty workspace"}><PrototypeBadge /></PageHeader>
    <div className="flex flex-wrap items-center justify-between gap-5 border-y py-5">
      <div className="flex min-w-0 items-center gap-3"><div className="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-info-soft text-info"><GraduationCap className="h-6 w-6" /></div><div><p className="text-xs text-muted-foreground">{ar ? "الأستاذ · ملف تجريبي" : "Professor · Sample profile"}</p><Select value={professorId} onValueChange={(id) => { const next = PROFESSORS.find((p) => p.id === id); const firstCourse = next?.courses[0]; if (!firstCourse) return; setProfessorId(id); setCourse(firstCourse); setRows(getCourseFaqs(firstCourse)); setDrafts({}); reset(); }}><SelectTrigger aria-label={ar ? "الأستاذ" : "Professor"} className="mt-1 h-9 w-52 font-semibold"><SelectValue /></SelectTrigger><SelectContent>{PROFESSORS.map((p) => <SelectItem key={p.id} value={p.id}>{p.name}</SelectItem>)}</SelectContent></Select></div></div>
      <div className="w-full sm:w-80"><p className="mb-1.5 text-xs text-muted-foreground">{ar ? `المقرر · ${professor.courses.length} مقررات مسندة` : `Course · ${professor.courses.length} assigned`}</p><Select value={course} onValueChange={(value) => { setCourse(value); setRows(getCourseFaqs(value)); setDrafts({}); reset(); }}><SelectTrigger aria-label={ar ? "المقرر" : "Course"} className="h-11"><SelectValue /></SelectTrigger><SelectContent>{professor.courses.map((code) => <SelectItem key={code} value={code}>{code} · {ar ? courseByCode(code)?.ar : courseByCode(code)?.en}</SelectItem>)}</SelectContent></Select></div>
    </div>
    <section className="grid grid-cols-3 gap-3 border-b pb-6 sm:gap-8" aria-label={ar ? "ملخص أسئلة المقرر" : "Course question summary"}>
      {[{ icon: Users, value: all.reduce((sum, r) => sum + r.asked, 0), label: ar ? "مرات السؤال" : "Questions asked" }, { icon: MessageCircleQuestion, value: all.length, label: ar ? "أسئلة مختلفة" : "Unique questions" }, { icon: CheckCheck, value: pending, label: ar ? "بانتظار المراجعة" : "Awaiting review" }].map(({ icon: Icon, value, label }) => <div key={label}><Icon className="mb-3 h-5 w-5 text-primary" /><p className="text-3xl font-bold">{value}</p><p className="mt-1 text-xs text-muted-foreground sm:text-sm">{label}</p></div>)}
    </section>
    <section className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4"><div><h2 className="text-xl font-semibold">{ar ? "الأسئلة الشائعة" : "Frequently asked questions"}</h2><p className="mt-1 text-sm text-muted-foreground">{ar ? courseByCode(course)?.ar : courseByCode(course)?.en} · {ar ? "نشاط مجهول الهوية" : "Anonymous sample activity"}</p></div><Button onClick={download} disabled={busy || !visible.length}>{busy ? <Loader2 className="animate-spin" /> : <Download />}{busy ? (ar ? "جارٍ إنشاء PDF…" : "Generating PDF…") : (ar ? "إنشاء PDF" : "Generate PDF")}</Button></div>
      <div className="flex flex-wrap items-center gap-3"><label className="flex h-10 min-w-0 flex-1 items-center gap-2 rounded-md border bg-card px-3"><Search className="h-4 w-4 shrink-0 text-muted-foreground" /><input aria-label={ar ? "ابحث في الأسئلة" : "Search questions"} placeholder={ar ? "ابحث في الأسئلة والإجابات…" : "Search questions and answers…"} className="w-full min-w-0 bg-transparent text-sm outline-none" value={query} onChange={(e) => setQuery(e.target.value)} /></label><Select value={topic} onValueChange={setTopic}><SelectTrigger aria-label={ar ? "الموضوع" : "Topic"} className="h-10 w-40"><SelectValue /></SelectTrigger><SelectContent>{["All topics", ...topics].map((t) => <SelectItem key={t} value={t}>{ar && t === "All topics" ? "كل الموضوعات" : t}</SelectItem>)}</SelectContent></Select></div>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b"><div className="flex gap-1" role="group" aria-label={ar ? "تصفية مراجعة الإجابات" : "Answer review filter"}>{[{ value: "all", label: ar ? "كل الأسئلة" : "All questions" }, { value: "pending", label: ar ? "بحاجة إلى مراجعة" : "Needs review" }, { value: "reviewed", label: ar ? "تمت مراجعتها" : "Reviewed" }].map((tab) => <Button key={tab.value} variant="ghost" size="sm" aria-pressed={status === tab.value} onClick={() => setStatus(tab.value)} className={status === tab.value ? "rounded-none border-b-2 border-primary text-primary" : "text-muted-foreground"}>{tab.label}</Button>)}</div><span className="pb-2 text-xs text-muted-foreground">{visible.length} {ar ? "نتيجة · يتضمن PDF النتائج الحالية" : "results · PDF includes current results"}</span></div>
      <div className="space-y-3">{visible.map((faq, i) => {
        const draft = drafts[faq.id] ?? { answer: faq.answer, note: faq.instructorNote ?? "" };
        const saveReview = (status: "reviewed" | "declined") => {
          reviewCourseFaq(faq.id, { status, answer: draft.answer, ...(draft.note.trim() ? { instructorNote: draft.note.trim() } : {}) });
          setRows(getCourseFaqs(course));
          toast.success(ar ? (status === "reviewed" ? "تم اعتماد الإجابة وحفظها" : "تم رفض الإجابة وإعادتها للتصحيح") : (status === "reviewed" ? "Answer approved and saved" : "Answer declined and sent back for correction"));
        };
        const state = faq.status ?? (faq.reviewed ? "reviewed" : "pending");
        return <details key={faq.id} open={i === 0} className="group rounded-lg border bg-card"><summary className="flex cursor-pointer list-none items-start gap-3 p-4 sm:p-5"><span className="mt-0.5 font-mono text-sm text-muted-foreground">{String(i + 1).padStart(2, "0")}</span><div className="min-w-0 flex-1"><h3 className="text-sm font-semibold leading-6 sm:text-base">{faq.question}</h3><div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-muted-foreground"><span>{faq.topic}</span><span>{ar ? `طُرح ${faq.asked} مرة` : `Asked ${faq.asked} times`}</span><span className={state === "reviewed" ? "text-success" : state === "declined" ? "text-destructive" : "text-muted-foreground"}>{state === "reviewed" ? (ar ? "معتمد" : "Approved") : state === "declined" ? (ar ? "مرفوض · يحتاج إلى تصحيح" : "Declined · needs correction") : (ar ? "بحاجة إلى مراجعة" : "Needs review")}</span></div></div><ChevronDown className="mt-1 h-4 w-4 shrink-0 text-muted-foreground transition group-open:rotate-180" /></summary><div className="space-y-4 border-t px-4 py-5 sm:px-12"><p className="text-xs font-semibold text-primary">{faq.reviewed ? (ar ? "إجابة راجعها الأستاذ" : "INSTRUCTOR-REVIEWED ANSWER") : (ar ? "مسودة إجابة" : "DRAFT ANSWER")}</p><label className="block space-y-2 text-sm font-medium">{ar ? "الإجابة" : "Answer"}<textarea value={draft.answer} onChange={(event) => setDrafts((old) => ({ ...old, [faq.id]: { ...draft, answer: event.target.value } }))} rows={4} className="w-full rounded-md border bg-background p-3 text-sm font-normal leading-6" /></label><label className="block space-y-2 text-sm font-medium">{ar ? "ملاحظة الأستاذ" : "Instructor note"}<textarea value={draft.note} onChange={(event) => setDrafts((old) => ({ ...old, [faq.id]: { ...draft, note: event.target.value } }))} rows={2} placeholder={ar ? "أضف ملاحظات لمراجعة الإجابة…" : "Add feedback for the answer review…"} className="w-full rounded-md border bg-background p-3 text-sm font-normal" /></label><div className="flex flex-wrap gap-2"><Button size="sm" onClick={() => saveReview("reviewed")}><Check />{ar ? "اعتماد وحفظ" : "Approve and save"}</Button><Button variant="outline" size="sm" onClick={() => saveReview("declined")}><X />{ar ? "رفض · يحتاج إلى تصحيح" : "Decline · needs correction"}</Button><Button variant="ghost" size="sm" onClick={() => { reviewCourseFaq(faq.id, { status: state === "reviewed" ? "reviewed" : "pending", answer: draft.answer, ...(draft.note.trim() ? { instructorNote: draft.note.trim() } : {}) }); setRows(getCourseFaqs(course)); toast.success(ar ? "تم حفظ الملاحظة والإجابة" : "Review note and answer saved"); }}><Save />{ar ? "حفظ الملاحظة" : "Save note"}</Button></div>{faq.instructorNote && <p className="rounded-md bg-muted p-3 text-sm"><span className="font-semibold">{ar ? "ملاحظة الأستاذ السابقة: " : "Previous instructor note: "}</span>{faq.instructorNote}</p>}</div></details>;
      })}</div>
      {!visible.length && <div className="py-12 text-center"><MessageCircleQuestion className="mx-auto mb-3 h-8 w-8 text-muted-foreground" /><h3 className="font-semibold">{ar ? "لا توجد أسئلة مطابقة" : "No matching questions"}</h3><Button variant="link" onClick={reset}>{ar ? "مسح عوامل التصفية" : "Clear filters"}</Button></div>}
    </section>
  </div></AppShell>;
}
