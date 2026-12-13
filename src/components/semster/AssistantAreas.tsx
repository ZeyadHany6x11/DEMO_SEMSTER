import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import {
  ArrowRight,
  Bell,
  BookOpen,
  BriefcaseBusiness,
  CalendarDays,
  Check,
  CircleHelp,
  FileText,
  GraduationCap,
  Lightbulb,
  Plus,
  Sparkles,
  UserRound,
  Wrench,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { Link } from "@tanstack/react-router";
import { Button } from "@/components/ui/button";
import { Card, EmptyState } from "@/components/semster/bits";
import { PrototypeBadge } from "@/components/semster/AppShell";
import { PrototypeNotice } from "@/components/semster/PrototypeNotice";
import { useIsArabic } from "@/lib/i18n";
import { useSession } from "@/lib/semster-store";
import { cn } from "@/lib/utils";

function useLocalDemoValue<T>(key: string, initialValue: T) {
  const session = useSession();
  const initial = useRef(initialValue);
  const owner = session?.guest ? session.guestId : session?.id;
  const storageKey = `semster-demo:${owner ?? "preview"}:${key}`;
  const [value, setValue] = useState<T>(initialValue);
  const [loadedKey, setLoadedKey] = useState("");

  useEffect(() => {
    try {
      const saved = localStorage.getItem(storageKey);
      setValue(saved ? (JSON.parse(saved) as T) : initial.current);
    } catch {
      setValue(initial.current);
    }
    setLoadedKey(storageKey);
  }, [storageKey]);

  useEffect(() => {
    if (loadedKey === storageKey) localStorage.setItem(storageKey, JSON.stringify(value));
  }, [loadedKey, storageKey, value]);

  return [value, setValue] as const;
}

function PageIntro({
  icon: Icon,
  title,
  subtitle,
  ar,
}: {
  icon: LucideIcon;
  title: string;
  subtitle: string;
  ar: boolean;
}) {
  return (
    <header className="flex flex-wrap items-start gap-4">
      <div className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-info-soft text-info">
        <Icon className="h-6 w-6" />
      </div>
      <div className="min-w-0 flex-1">
        <p className="text-xs font-semibold uppercase tracking-wider text-primary">
          {ar ? "مساعد الجامعة الأكاديمي" : "Academic AI Assistant"}
        </p>
        <h1 className="mt-1 font-display text-2xl font-bold sm:text-3xl">{title}</h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">{subtitle}</p>
      </div>
      <PrototypeBadge />
    </header>
  );
}

function DemoNotice({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-xl border border-warning/30 bg-warning/5 px-4 py-3 text-sm leading-6 text-muted-foreground">
      {children}
    </div>
  );
}

function PageFrame({ children, ar }: { children: ReactNode; ar: boolean }) {
  return (
    <div dir={ar ? "rtl" : "ltr"} className="mx-auto w-full max-w-7xl space-y-6 p-5 sm:p-8">
      {children}
    </div>
  );
}

function FeatureCard({
  icon: Icon,
  title,
  description,
}: {
  icon: LucideIcon;
  title: string;
  description: string;
}) {
  return (
    <Card>
      <div className="flex items-start gap-3">
        <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-accent text-accent-foreground">
          <Icon className="h-4 w-4" />
        </span>
        <div>
          <h2 className="font-semibold">{title}</h2>
          <p className="mt-1 text-sm leading-6 text-muted-foreground">{description}</p>
        </div>
      </div>
    </Card>
  );
}

export function StudyAssistantPage() {
  const ar = useIsArabic();
  const [courseCode, setCourseCode] = useState("");
  const [topic, setTopic] = useState("");
  const [preview, setPreview] = useState(false);
  const [tool, setTool] = useState("review");
  const tx = (en: string, arabic: string) => (ar ? arabic : en);
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (topic.trim()) setPreview(true);
  };

  return (
    <PageFrame ar={ar}>
      <PageIntro
        icon={GraduationCap}
        title={tx("AI Study Assistant", "مساعد الدراسة الذكي")}
        subtitle={tx(
          "A focused study workspace for course explanations, review plans, summaries, and practice.",
          "مساحة دراسية مركزة لشرح المقررات ومراجعة الموضوعات وإنشاء ملخصات وتدريبات.",
        )}
        ar={ar}
      />
      <DemoNotice>
        {tx(
          "Study tools shown here are a frontend preview. They do not generate course materials yet; use SEMSTER AI for answers grounded in the available course and study-plan records.",
          "أدوات الدراسة هنا معاينة للواجهة فقط ولا تنشئ مواد دراسية بعد. استخدم SEMSTER AI للإجابات المستندة إلى بيانات المقررات والخطط المتاحة.",
        )}
      </DemoNotice>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1.15fr)_minmax(18rem,0.85fr)]">
        <Card className="space-y-4">
          <div>
            <h2 className="font-display text-lg font-bold">
              {tx("Build a study session", "جهّز جلسة مذاكرة")}
            </h2>
            <p className="mt-1 text-sm text-muted-foreground">
              {tx(
                "Choose a study activity and enter the course or topic you want to review.",
                "اختر نشاطًا دراسيًا واكتب المقرر أو الموضوع الذي تريد مراجعته.",
              )}
            </p>
          </div>
          <form onSubmit={submit} className="space-y-4">
            <label className="block text-sm font-medium">
              {tx("Study activity", "النشاط الدراسي")}
              <select
                value={tool}
                onChange={(event) => setTool(event.target.value)}
                className="mt-1.5 h-11 w-full rounded-xl border bg-background px-3"
              >
                <option value="review">{tx("Review a difficult topic", "مراجعة موضوع صعب")}</option>
                <option value="summary">{tx("Create a summary outline", "إنشاء مخطط ملخص")}</option>
                <option value="practice">
                  {tx("Practice questions and quiz", "أسئلة تدريب واختبار قصير")}
                </option>
                <option value="resources">
                  {tx("Find related learning resources", "العثور على مصادر تعلم مرتبطة")}
                </option>
              </select>
            </label>
            <label className="block text-sm font-medium">
              {tx("Course code (optional)", "رمز المقرر (اختياري)")}
              <input
                value={courseCode}
                onChange={(event) => setCourseCode(event.target.value.toUpperCase())}
                placeholder="CS111"
                className="mt-1.5 h-11 w-full rounded-xl border bg-background px-3 font-mono"
              />
            </label>
            <label className="block text-sm font-medium">
              {tx("Topic to study", "الموضوع الذي تريد دراسته")}
              <textarea
                value={topic}
                onChange={(event) => {
                  setTopic(event.target.value);
                  setPreview(false);
                }}
                required
                rows={3}
                placeholder={tx(
                  "For example: recursion, database normalization, or probability…",
                  "مثال: الاستدعاء الذاتي أو تطبيع قواعد البيانات أو الاحتمالات…",
                )}
                className="mt-1.5 w-full rounded-xl border bg-background px-3 py-2.5 text-sm leading-6"
              />
            </label>
            <Button type="submit" className="gap-2">
              <Sparkles className="h-4 w-4" />
              {tx("Preview study activity", "معاينة النشاط الدراسي")}
            </Button>
          </form>
        </Card>
        <Card className="space-y-4">
          <div className="flex items-center gap-2">
            <Lightbulb className="h-4 w-4 text-primary" />
            <h2 className="font-semibold">{tx("Study activity preview", "معاينة النشاط")}</h2>
          </div>
          {preview ? (
            <div className="space-y-3 rounded-xl bg-muted/40 p-4 text-sm leading-6">
              <p className="font-semibold">
                {tx(
                  "Template preview · not AI-generated",
                  "معاينة قالب · غير منشأة بالذكاء الاصطناعي",
                )}
              </p>
              <p>
                {courseCode ? `${courseCode} · ` : ""}
                {topic}
              </p>
              {tool === "practice" ? (
                <ol className="list-decimal space-y-2 ps-5">
                  <li>
                    {tx(
                      `Explain the main idea behind ${topic} in your own words.`,
                      `اشرح الفكرة الأساسية في ${topic} بأسلوبك.`,
                    )}
                  </li>
                  <li>
                    {tx(
                      `Give one example that uses ${topic}.`,
                      `اذكر مثالًا واحدًا يستخدم ${topic}.`,
                    )}
                  </li>
                </ol>
              ) : (
                <p>
                  {tx(
                    "Write what you already know, identify one question you still have, then review the matching course material.",
                    "اكتب ما تعرفه بالفعل، وحدد سؤالًا ما زال لديك، ثم راجع المادة الدراسية المرتبطة.",
                  )}
                </p>
              )}
            </div>
          ) : (
            <EmptyState
              icon={<BookOpen className="h-5 w-5" />}
              title={tx("Your study preview will appear here", "ستظهر معاينة المذاكرة هنا")}
              body={tx(
                "Enter a topic to see the demo template for your selected study activity.",
                "اكتب موضوعًا لعرض قالب تجريبي للنشاط الذي اخترته.",
              )}
            />
          )}
          <Link
            to="/chat"
            className="inline-flex items-center gap-2 text-sm font-semibold text-primary hover:underline"
          >
            {tx("Ask SEMSTER AI about a course", "اسأل SEMSTER AI عن مقرر")}{" "}
            <ArrowRight className="h-4 w-4" />
          </Link>
        </Card>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <FeatureCard
          icon={CircleHelp}
          title={tx("Concept explanations", "شرح المفاهيم")}
          description={tx(
            "Break a difficult topic into smaller questions and examples.",
            "قسّم الموضوع الصعب إلى أسئلة وأمثلة أصغر.",
          )}
        />
        <FeatureCard
          icon={FileText}
          title={tx("Summaries", "الملخصات")}
          description={tx(
            "Create a review outline from course materials when they are connected.",
            "أنشئ مخطط مراجعة عند ربط مواد المقرر.",
          )}
        />
        <FeatureCard
          icon={Check}
          title={tx("Practice and quizzes", "التدريب والاختبارات")}
          description={tx(
            "Review with practice questions and short quizzes.",
            "راجع من خلال أسئلة تدريب واختبارات قصيرة.",
          )}
        />
        <FeatureCard
          icon={BookOpen}
          title={tx("Learning resources", "مصادر التعلم")}
          description={tx(
            "Organize related videos, articles, and course materials in one place.",
            "نظّم الفيديوهات والمقالات ومواد المقرر المرتبطة في مكان واحد.",
          )}
        />
      </div>
    </PageFrame>
  );
}

type CareerDraft = { goal: string; summary: string };
export function CareerProfilePage() {
  const ar = useIsArabic();
  const session = useSession();
  const tx = (en: string, arabic: string) => (ar ? arabic : en);
  const [draft, setDraft] = useLocalDemoValue<CareerDraft>("career-profile", {
    goal: "",
    summary: "",
  });
  const [saved, setSaved] = useState(false);
  return (
    <PageFrame ar={ar}>
      <PageIntro
        icon={UserRound}
        title={tx("CV & Career Profile", "السيرة الذاتية والملف المهني")}
        subtitle={tx(
          "Keep a draft of your goals and professional summary in your student workspace.",
          "احتفظ بمسودة لأهدافك وملخصك المهني في مساحة الطالب.",
        )}
        ar={ar}
      />
      <PrototypeNotice variant="local-draft" />
      <div className="grid gap-5 lg:grid-cols-[0.8fr_1.2fr]">
        <Card className="space-y-4">
          <div className="grid h-14 w-14 place-items-center rounded-2xl bg-navy text-brand">
            <UserRound className="h-7 w-7" />
          </div>
          <div>
            <h2 className="text-lg font-bold">
              {(ar ? session?.displayNameAr : session?.displayName) ||
                tx("Student profile", "ملف الطالب")}
            </h2>
            <p className="mt-1 text-sm text-muted-foreground">
              {(ar ? session?.programNameAr : session?.programName) ||
                tx("Program not available", "البرنامج غير متاح")}
            </p>
          </div>
          <div className="rounded-xl bg-muted/40 p-3 text-sm">
            <p className="text-xs text-muted-foreground">{tx("Student ID", "الرقم الجامعي")}</p>
            <p className="mt-1 font-mono">{session?.id || "—"}</p>
          </div>
          <p className="text-xs text-muted-foreground">
            {tx(
              "University identity comes from the signed-in student session.",
              "تُؤخذ هوية الجامعة من جلسة دخول الطالب.",
            )}
          </p>
        </Card>
        <Card>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              setSaved(true);
            }}
            className="space-y-4"
          >
            <h2 className="font-display text-lg font-bold">
              {tx("Profile draft", "مسودة الملف المهني")}
            </h2>
            <label className="block text-sm font-medium">
              {tx("Career goal", "الهدف المهني")}
              <input
                value={draft.goal}
                onChange={(event) => {
                  setSaved(false);
                  setDraft({ ...draft, goal: event.target.value });
                }}
                placeholder={tx(
                  "What kind of role are you working toward?",
                  "ما نوع الوظيفة التي تطمح إليها؟",
                )}
                className="mt-1.5 h-11 w-full rounded-xl border bg-background px-3"
              />
            </label>
            <label className="block text-sm font-medium">
              {tx("Professional summary", "الملخص المهني")}
              <textarea
                value={draft.summary}
                onChange={(event) => {
                  setSaved(false);
                  setDraft({ ...draft, summary: event.target.value });
                }}
                rows={5}
                placeholder={tx(
                  "Add a short introduction for your CV…",
                  "أضف نبذة قصيرة لسيرتك الذاتية…",
                )}
                className="mt-1.5 w-full rounded-xl border bg-background px-3 py-2.5"
              />
            </label>
            <Button type="submit">
              {saved
                ? tx("Draft saved in this browser", "حُفظت المسودة في هذا المتصفح")
                : tx("Save profile draft", "حفظ مسودة الملف")}
            </Button>
          </form>
        </Card>
      </div>
    </PageFrame>
  );
}

type DemoSkill = { id: string; name: string };
type DemoProject = { id: string; name: string; detail: string };
export function SkillsProjectsPage() {
  const ar = useIsArabic();
  const tx = (en: string, arabic: string) => (ar ? arabic : en);
  const [skills, setSkills] = useLocalDemoValue<DemoSkill[]>("skills", []);
  const [projects, setProjects] = useLocalDemoValue<DemoProject[]>("projects", []);
  const [skill, setSkill] = useState("");
  const [project, setProject] = useState("");
  const [detail, setDetail] = useState("");
  return (
    <PageFrame ar={ar}>
      <PageIntro
        icon={Wrench}
        title={tx("Skills & Projects", "المهارات والمشروعات")}
        subtitle={tx(
          "Collect skills, courses, projects, and achievements you choose to add to your profile.",
          "اجمع المهارات والمقررات والمشروعات والإنجازات التي تضيفها إلى ملفك.",
        )}
        ar={ar}
      />
      <PrototypeNotice variant="local-draft" />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card className="space-y-4">
          <div>
            <h2 className="font-display text-lg font-bold">{tx("Skills", "المهارات")}</h2>
            <p className="text-sm text-muted-foreground">
              {tx("Add skills you want to track.", "أضف المهارات التي تريد متابعتها.")}
            </p>
          </div>
          <form
            className="flex gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              const value = skill.trim();
              if (!value) return;
              setSkills([...skills, { id: crypto.randomUUID(), name: value }]);
              setSkill("");
            }}
          >
            <input
              value={skill}
              onChange={(event) => setSkill(event.target.value)}
              placeholder={tx("e.g. Python, teamwork", "مثال: Python، العمل الجماعي")}
              className="h-10 min-w-0 flex-1 rounded-xl border bg-background px-3 text-sm"
            />
            <Button type="submit" size="icon" aria-label={tx("Add skill", "إضافة مهارة")}>
              <Plus className="h-4 w-4" />
            </Button>
          </form>
          <div className="flex flex-wrap gap-2">
            {skills.map((item) => (
              <span
                key={item.id}
                className="inline-flex items-center gap-2 rounded-full border bg-muted/30 px-3 py-1.5 text-sm"
              >
                {item.name}
                <button
                  type="button"
                  onClick={() => setSkills(skills.filter((skillItem) => skillItem.id !== item.id))}
                  className="text-muted-foreground hover:text-destructive"
                  aria-label={`${tx("Remove", "حذف")} ${item.name}`}
                >
                  ×
                </button>
              </span>
            ))}
          </div>
          {!skills.length && (
            <p className="text-sm text-muted-foreground">
              {tx("No skills added yet.", "لم تُضف مهارات بعد.")}
            </p>
          )}
        </Card>
        <Card className="space-y-4">
          <div>
            <h2 className="font-display text-lg font-bold">
              {tx("Projects & achievements", "المشروعات والإنجازات")}
            </h2>
            <p className="text-sm text-muted-foreground">
              {tx(
                "Record projects and accomplishments for your career profile.",
                "سجّل المشروعات والإنجازات لإضافتها إلى ملفك المهني.",
              )}
            </p>
          </div>
          <form
            className="space-y-2"
            onSubmit={(event) => {
              event.preventDefault();
              if (!project.trim()) return;
              setProjects([
                ...projects,
                { id: crypto.randomUUID(), name: project.trim(), detail: detail.trim() },
              ]);
              setProject("");
              setDetail("");
            }}
          >
            <input
              value={project}
              onChange={(event) => setProject(event.target.value)}
              placeholder={tx("Project or achievement title", "عنوان المشروع أو الإنجاز")}
              className="h-10 w-full rounded-xl border bg-background px-3 text-sm"
            />
            <input
              value={detail}
              onChange={(event) => setDetail(event.target.value)}
              placeholder={tx("Short note (optional)", "ملاحظة قصيرة (اختياري)")}
              className="h-10 w-full rounded-xl border bg-background px-3 text-sm"
            />
            <Button type="submit" size="sm" className="gap-2">
              <Plus className="h-4 w-4" />
              {tx("Add entry", "إضافة")}
            </Button>
          </form>
          <div className="space-y-2">
            {projects.map((item) => (
              <div
                key={item.id}
                className="flex items-start justify-between gap-3 rounded-xl border p-3"
              >
                <div>
                  <p className="font-medium">{item.name}</p>
                  {item.detail && (
                    <p className="mt-1 text-sm text-muted-foreground">{item.detail}</p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => setProjects(projects.filter((entry) => entry.id !== item.id))}
                  className="text-sm text-muted-foreground hover:text-destructive"
                >
                  {tx("Remove", "حذف")}
                </button>
              </div>
            ))}
            {!projects.length && (
              <p className="text-sm text-muted-foreground">
                {tx("No projects added yet.", "لم تُضف مشروعات بعد.")}
              </p>
            )}
          </div>
        </Card>
      </div>
    </PageFrame>
  );
}

const demoOpportunities = [
  { id: "frontend", title: "Frontend internship example", area: "Software development" },
  { id: "data", title: "Data analyst internship example", area: "Data and analytics" },
  { id: "qa", title: "QA trainee role example", area: "Software quality" },
];
export function InternshipsJobsPage() {
  const ar = useIsArabic();
  const tx = (en: string, arabic: string) => (ar ? arabic : en);
  const [query, setQuery] = useState("");
  const [saved, setSaved] = useLocalDemoValue<string[]>("saved-opportunities", []);
  const results = useMemo(
    () =>
      demoOpportunities.filter((item) =>
        `${item.title} ${item.area}`.toLowerCase().includes(query.toLowerCase()),
      ),
    [query],
  );
  return (
    <PageFrame ar={ar}>
      <PageIntro
        icon={BriefcaseBusiness}
        title={tx("Internships & Jobs", "التدريب والوظائف")}
        subtitle={tx(
          "A place to explore opportunities and prepare applications when a verified listings source is available.",
          "مساحة لاستكشاف الفرص وتجهيز طلبات التقديم عند توفر مصدر موثوق للوظائف.",
        )}
        ar={ar}
      />
      <PrototypeNotice variant="sample-opportunities" />
      <Card className="space-y-4">
        <label className="block max-w-xl text-sm font-medium">
          {tx("Filter sample opportunities", "تصفية الفرص التجريبية")}
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            className="mt-1.5 h-11 w-full rounded-xl border bg-background px-3"
            placeholder={tx("Search by role or area…", "ابحث عن وظيفة أو مجال…")}
          />
        </label>
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {results.map((item) => (
            <article key={item.id} className="rounded-2xl border p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-[10px] font-semibold uppercase tracking-wider text-warning">
                    {tx("Sample listing", "فرصة تجريبية")}
                  </p>
                  <h2 className="mt-2 font-semibold">{item.title}</h2>
                  <p className="mt-1 text-sm text-muted-foreground">{item.area}</p>
                </div>
                <BriefcaseBusiness className="h-5 w-5 shrink-0 text-primary" />
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="mt-4"
                onClick={() =>
                  setSaved(
                    saved.includes(item.id)
                      ? saved.filter((id) => id !== item.id)
                      : [...saved, item.id],
                  )
                }
              >
                {saved.includes(item.id)
                  ? tx("Saved in demo", "حُفظت تجريبيًا")
                  : tx("Save example", "حفظ المثال")}
              </Button>
            </article>
          ))}
        </div>
        {!results.length && (
          <EmptyState
            icon={<BriefcaseBusiness className="h-5 w-5" />}
            title={tx("No examples match", "لا توجد أمثلة مطابقة")}
            body={tx("Try another search term.", "جرّب كلمة بحث أخرى.")}
          />
        )}
      </Card>
      <p className="text-xs text-muted-foreground">
        {tx(
          `${saved.length} sample ${saved.length === 1 ? "opportunity" : "opportunities"} saved in this browser.`,
          `تم حفظ ${saved.length} فرص تجريبية في هذا المتصفح.`,
        )}
      </p>
    </PageFrame>
  );
}

export function AnnouncementsPage() {
  const ar = useIsArabic();
  const tx = (en: string, arabic: string) => (ar ? arabic : en);
  return (
    <PageFrame ar={ar}>
      <PageIntro
        icon={Bell}
        title={tx("Announcements", "الإعلانات الجامعية")}
        subtitle={tx(
          "University notices can be gathered here when an official announcements feed is connected.",
          "يمكن عرض الإعلانات الجامعية هنا عند ربط مصدر رسمي للإعلانات.",
        )}
        ar={ar}
      />
      <PrototypeNotice variant="no-announcement-feed" />
      <div className="grid gap-4 md:grid-cols-2">
        <FeatureCard
          icon={Bell}
          title={tx("Announcement feed preview", "معاينة الإعلانات")}
          description={tx(
            "Sample announcement placeholder — official faculty updates will appear here when a verified source is available.",
            "مثال توضيحي لإعلان — ستظهر تحديثات الكلية الرسمية هنا عند توفر مصدر موثوق.",
          )}
        />
        <FeatureCard
          icon={GraduationCap}
          title={tx("Academic updates preview", "معاينة التحديثات الأكاديمية")}
          description={tx(
            "Sample academic update placeholder. No date, deadline, or university action is being reported.",
            "مثال توضيحي لتحديث أكاديمي. لا يعرض تاريخًا أو موعدًا نهائيًا أو إجراءً جامعيًا.",
          )}
        />
      </div>
    </PageFrame>
  );
}

export function ExamsDeadlinesPage() {
  const ar = useIsArabic();
  const tx = (en: string, arabic: string) => (ar ? arabic : en);
  const [preferences, setPreferences] = useLocalDemoValue("reminder-preferences", {
    exams: true,
    assignments: true,
    universityUpdates: true,
  });
  const items = [
    ["exams", tx("Exam reminders", "تذكيرات الاختبارات")],
    ["assignments", tx("Assignment and quiz reminders", "تذكيرات الواجبات والاختبارات القصيرة")],
    ["universityUpdates", tx("University updates", "تحديثات الجامعة")],
  ] as const;
  return (
    <PageFrame ar={ar}>
      <PageIntro
        icon={CalendarDays}
        title={tx("Exams & Deadlines", "الاختبارات والمواعيد النهائية")}
        subtitle={tx(
          "Review academic dates and manage reminder preferences once official schedules are available.",
          "راجع المواعيد الأكاديمية واضبط التذكيرات عند توفر الجداول الرسمية.",
        )}
        ar={ar}
      />
      <PrototypeNotice variant="no-exam-feed" />
      <div className="grid gap-5 lg:grid-cols-[1.1fr_0.9fr]">
        <Card>
          <EmptyState
            icon={<CalendarDays className="h-5 w-5" />}
            title={tx("No official dates loaded", "لا توجد مواعيد رسمية محمّلة")}
            body={tx(
              "Exam dates and deadlines will appear here after the university provides a verified schedule.",
              "ستظهر مواعيد الاختبارات والمهام هنا بعد توفير جدول جامعي موثوق.",
            )}
          />
        </Card>
        <Card className="space-y-3">
          <h2 className="font-display text-lg font-bold">
            {tx("Reminder preferences", "تفضيلات التذكير")}
          </h2>
          {items.map(([key, label]) => (
            <label
              key={key}
              className="flex items-center justify-between gap-3 rounded-xl border p-3 text-sm"
            >
              <span>{label}</span>
              <input
                type="checkbox"
                checked={preferences[key]}
                onChange={(event) =>
                  setPreferences({ ...preferences, [key]: event.target.checked })
                }
                className="h-4 w-4 accent-primary"
              />
            </label>
          ))}
          <p className="text-xs text-muted-foreground">
            {tx(
              "These switches save a demo preference in this browser; they do not send reminders.",
              "تُحفظ هذه الخيارات تجريبيًا في المتصفح ولا ترسل تذكيرات.",
            )}
          </p>
        </Card>
      </div>
    </PageFrame>
  );
}

function TelegramMark({ className }: { className?: string }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className={className} fill="currentColor">
      <path d="M21.9 3.2 18.7 20c-.2 1.2-.9 1.5-1.9.9l-5.4-4-2.6 2.5c-.3.3-.5.5-1 .5l.4-5.5 10-9c.4-.4-.1-.6-.6-.3L5.2 13l-5.2-1.6c-1.1-.3-1.1-1.1.2-1.6L20.5 2c.9-.3 1.7.2 1.4 1.2ZM8.8 15.4l-.4 3.8 2-2.1-1.6-1.7Z" />
    </svg>
  );
}

export function TelegramPage() {
  const ar = useIsArabic();
  const tx = (en: string, arabic: string) => (ar ? arabic : en);
  const [connected, setConnected] = useLocalDemoValue("telegram-demo-connected", false);
  return (
    <PageFrame ar={ar}>
      <PageIntro
        icon={Bell}
        title={tx("Telegram Notifications", "إشعارات تيليجرام")}
        subtitle={tx(
          "Manage the prototype connection state for university reminders and updates.",
          "أدر حالة الاتصال التجريبية لتذكيرات الجامعة وتحديثاتها.",
        )}
        ar={ar}
      />
      <PrototypeNotice variant="telegram-placeholder" />
      <div className="mx-auto w-full max-w-2xl">
        <Card className="space-y-5 p-6 sm:p-8">
          <div className="flex items-center gap-4">
            <span className="grid h-14 w-14 place-items-center rounded-2xl bg-[#229ED9] text-white">
              <TelegramMark className="h-8 w-8" />
            </span>
            <div>
              <h2 className="font-display text-xl font-bold">
                {tx("Connect Telegram", "ربط تيليجرام")}
              </h2>
              <p className="mt-1 text-sm text-muted-foreground">
                {tx(
                  "Connect Telegram to receive university reminders and updates.",
                  "اربط تيليجرام لاستقبال تذكيرات الجامعة وتحديثاتها.",
                )}
              </p>
            </div>
          </div>
          <div className="flex items-center justify-between rounded-xl border bg-muted/30 px-4 py-3">
            <span className="text-sm font-medium">{tx("Status", "الحالة")}</span>
            <span
              className={cn(
                "rounded-full px-3 py-1 text-xs font-semibold",
                connected ? "bg-success-soft text-success" : "bg-muted text-muted-foreground",
              )}
            >
              {connected ? tx("Demo connected", "متصل تجريبيًا") : tx("Not connected", "غير متصل")}
            </span>
          </div>
          <Button type="button" onClick={() => setConnected(!connected)} className="w-full gap-2">
            {connected ? <Check className="h-4 w-4" /> : <TelegramMark className="h-4 w-4" />}
            {connected
              ? tx("Reset demo state", "إعادة الحالة التجريبية")
              : tx("Connect Telegram", "ربط تيليجرام")}
          </Button>
        </Card>
      </div>
    </PageFrame>
  );
}
