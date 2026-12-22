import {
  BellRing,
  BookOpenCheck,
  Bot,
  BrainCircuit,
  BriefcaseBusiness,
  CalendarCheck2,
  FileSearch,
  GraduationCap,
  LineChart,
  Map,
  Mic2,
  SearchCheck,
  ShieldCheck,
  Sparkles,
  Target,
  type LucideIcon,
} from "lucide-react";

export type Lang = "en" | "ar";
export type LocalText = { en: string; ar: string };
export type AgentStatus = "live" | "prototype" | "integration_required";
export type AgentCategory = "academic_ai" | "my_academics" | "career_development" | "university_updates";
export type AgentId =
  | "study-assistant"
  | "academic-advisor"
  | "learning-path"
  | "career-development"
  | "internship-job"
  | "exam-preparation"
  | "research-assistant"
  | "notification-agent"
  | "performance-analytics"
  | "voice-tutor";

export type AgentCapability = { title: LocalText; description: LocalText };

export type SemsterAgent = {
  id: AgentId;
  number: string;
  title: LocalText;
  shortTitle: LocalText;
  tagline: LocalText;
  subtitle: LocalText;
  category: AgentCategory;
  status: AgentStatus;
  statusLabel: LocalText;
  route: LocalText;
  workspacePath: string | null;
  relatedPaths: { label: LocalText; path: string }[];
  promptAction: "chat" | "copy_only";
  icon: LucideIcon;
  accent: { soft: string; text: string; border: string; gradient: string; glow: string };
  capabilities: AgentCapability[];
  dataSources: LocalText[];
  examplePrompts: Record<Lang, string[]>;
  collaboration: LocalText;
  limitation: LocalText;
};

export function localText(text: LocalText, lang: Lang): string {
  return text[lang];
}

export const statusCopy: Record<AgentStatus, { label: LocalText; description: LocalText; className: string }> = {
  live: {
    label: { en: "Live", ar: "فعّال" },
    description: { en: "This capability is connected to a working SEMSTER feature.", ar: "هذه القدرة متصلة بميزة عاملة داخل سمستر." },
    className: "border-emerald-500/25 bg-emerald-500/10 text-emerald-700 dark:text-emerald-200",
  },
  prototype: {
    label: { en: "Prototype", ar: "نموذج أولي" },
    description: { en: "An interactive preview or sample-data feature; the full AI workflow is not connected yet.", ar: "معاينة تفاعلية أو ميزة ببيانات تجريبية؛ مسار الذكاء الاصطناعي الكامل غير متصل بعد." },
    className: "border-amber-500/25 bg-amber-500/10 text-amber-700 dark:text-amber-200",
  },
  integration_required: {
    label: { en: "Integration required", ar: "يتطلب تكاملًا" },
    description: { en: "Needs an external source, upload pipeline, or speech service before it can work as described.", ar: "يحتاج إلى مصدر خارجي أو مسار رفع أو خدمة صوت قبل أن يعمل بالشكل الموضح." },
    className: "border-sky-500/25 bg-sky-500/10 text-sky-700 dark:text-sky-200",
  },
};

export const agentCategories: Record<AgentCategory, { title: LocalText; description: LocalText }> = {
  academic_ai: {
    title: { en: "Academic AI", ar: "الذكاء الأكاديمي" },
    description: { en: "Study, explain, retrieve, and prepare.", ar: "الدراسة والشرح والاسترجاع والاستعداد." },
  },
  my_academics: {
    title: { en: "My Academics", ar: "أكاديمياتي" },
    description: { en: "Student records, GPA, credits, and progress.", ar: "سجل الطالب والمعدل والساعات والتقدم." },
  },
  career_development: {
    title: { en: "Career & Development", ar: "المسار المهني والتطوير" },
    description: { en: "Profile drafts, skills, projects, and opportunities.", ar: "مسودات الملف والمهارات والمشروعات والفرص." },
  },
  university_updates: {
    title: { en: "University Updates", ar: "تحديثات الجامعة" },
    description: { en: "Announcements, reminders, schedules, and delivery.", ar: "الإعلانات والتذكيرات والجداول والإرسال." },
  },
};

const sharedChatSources = [
  { en: "SEMSTER academic SQLite records", ar: "السجلات الأكاديمية في قاعدة SQLite الخاصة بسمستر" },
  { en: "University keyword and semantic retrieval index", ar: "فهرس البحث بالكلمات والمعنى للجامعة" },
];

export const semsterAgents: SemsterAgent[] = [
  {
    id: "study-assistant", number: "01",
    title: { en: "AI Study Assistant Agent", ar: "وكيل المذاكرة الذكي" },
    shortTitle: { en: "Study Assistant", ar: "مساعد المذاكرة" },
    tagline: { en: "Ask about courses and study-plan records.", ar: "اسأل عن المقررات وسجلات الخطط الدراسية." },
    subtitle: { en: "Answers course questions through SEMSTER AI. Lecture uploads, summaries, and generated quizzes are not connected yet.", ar: "يجيب عن أسئلة المقررات عبر سمستر AI. رفع المحاضرات وتلخيصها وإنشاء الاختبارات غير متصل بعد." },
    category: "academic_ai", status: "live",
    statusLabel: { en: "Course Q&A available; no lecture uploads", ar: "أسئلة المقررات متاحة؛ لا يوجد رفع للمحاضرات" },
    route: { en: "SEMSTER AI chat", ar: "محادثة سمستر AI" }, workspacePath: "/chat", relatedPaths: [{ label: { en: "Study activity preview", ar: "معاينة نشاط دراسي" }, path: "/study-assistant" }], promptAction: "chat", icon: BookOpenCheck,
    accent: { soft: "bg-blue-500/10", text: "text-blue-600 dark:text-blue-300", border: "border-blue-500/25", gradient: "from-blue-500 via-cyan-400 to-sky-300", glow: "shadow-[0_0_36px_rgba(59,99,255,.22)]" },
    capabilities: [
      { title: { en: "Course Q&A", ar: "أسئلة المقررات" }, description: { en: "Uses structured lookup, hybrid retrieval, or Agentic RAG for university course questions.", ar: "يستخدم البحث المنظم أو الهجين أو RAG الوكيل للإجابة عن أسئلة المقررات الجامعية." } },
      { title: { en: "Arabic and English chat", ar: "محادثة بالعربية والإنجليزية" }, description: { en: "SEMSTER AI responds in the language of the student's question.", ar: "يرد سمستر AI بلغة سؤال الطالب." } },
      { title: { en: "Source cards", ar: "بطاقات المصادر" }, description: { en: "Shows retrieved university records when the backend returns source details.", ar: "يعرض السجلات الجامعية المسترجعة عندما يعيد الخادم تفاصيل المصدر." } },
    ],
    dataSources: sharedChatSources,
    examplePrompts: { en: ["What does AI312 cover in the Data Science program?", "What courses are in the first semester of Data Science?"], ar: ["ماذا يغطي AI312 في برنامج علوم البيانات؟", "ما مقررات الفصل الدراسي الأول في برنامج علوم البيانات؟"] },
    collaboration: { en: "This is the chat-facing academic assistant. The backend routes each question through its retrieval workflows; it does not call ten separate LLM agents.", ar: "هذا هو المساعد الأكاديمي داخل المحادثة. يوجه الخادم كل سؤال إلى مسارات الاسترجاع، ولا يستدعي عشرة وكلاء لغويين منفصلين." },
    limitation: { en: "There is no private lecture upload/search pipeline, lecture summariser, or generated flashcard/quiz engine yet.", ar: "لا يوجد بعد مسار لرفع المحاضرات الخاصة والبحث فيها أو تلخيصها أو إنشاء بطاقات واختبارات منها." },
  },
  {
    id: "academic-advisor", number: "02",
    title: { en: "Academic Advisor Agent", ar: "وكيل الإرشاد الأكاديمي" },
    shortTitle: { en: "Academic Advisor", ar: "الإرشاد الأكاديمي" },
    tagline: { en: "Review your own academic record and course progress.", ar: "راجع سجلك الأكاديمي وتقدمك في المقررات." },
    subtitle: { en: "The signed-in student dashboard reads the student's own stored program, level, GPA, courses, and academic status.", ar: "تعرض لوحة الطالب المسجل برنامجه ومستواه ومعدله ومقرراته وحالته الأكاديمية من سجله الخاص." },
    category: "my_academics", status: "live",
    statusLabel: { en: "Authenticated student records connected", ar: "سجلات الطالب المسجل متصلة" },
    route: { en: "Student dashboard", ar: "لوحة الطالب" }, workspacePath: "/dashboard", relatedPaths: [{ label: { en: "Ask about my record", ar: "اسأل عن سجلي" }, path: "/chat" }], promptAction: "chat", icon: GraduationCap,
    accent: { soft: "bg-emerald-500/10", text: "text-emerald-600 dark:text-emerald-300", border: "border-emerald-500/25", gradient: "from-emerald-500 via-teal-400 to-cyan-300", glow: "shadow-[0_0_36px_rgba(16,185,129,.22)]" },
    capabilities: [
      { title: { en: "Own-record lookup", ar: "بحث في السجل الشخصي" }, description: { en: "Dashboard and chat requests are scoped to the authenticated student's record.", ar: "تقتصر اللوحة وأسئلة المحادثة على سجل الطالب المسجل نفسه." } },
      { title: { en: "Course progress", ar: "تقدم المقررات" }, description: { en: "Shows passed, failed, current, and remaining course information when present in the record.", ar: "يعرض بيانات المقررات المجتازة والراسبة والحالية والمتبقية عند وجودها في السجل." } },
      { title: { en: "Prerequisite checks", ar: "فحص المتطلبات السابقة" }, description: { en: "Chat can compare completed courses with prerequisites recorded in the catalogue.", ar: "يمكن للمحادثة مقارنة المقررات المجتازة بالمتطلبات المسجلة في الكتالوج." } },
      { title: { en: "Next-course guidance", ar: "إرشاد للمقررات القادمة" }, description: { en: "SEMSTER AI can discuss possible next courses using recorded plan and prerequisite data; this is guidance, not registration approval.", ar: "يمكن لسمستر AI مناقشة المقررات التالية المحتملة باستخدام بيانات الخطة والمتطلبات المسجلة؛ وهذا إرشاد وليس موافقة تسجيل." } },
    ],
    dataSources: [{ en: "Authenticated student record", ar: "سجل الطالب المسجل" }, { en: "Academic SQLite database", ar: "قاعدة البيانات الأكاديمية SQLite" }, { en: "Course catalogue and study plan", ar: "كتالوج المقررات والخطة الدراسية" }],
    examplePrompts: { en: ["Which courses are still remaining for me?", "What is my current academic status?", "Which recorded prerequisites am I missing?"], ar: ["ما المقررات المتبقية لي؟", "ما حالتي الأكاديمية الحالية؟", "ما المتطلبات السابقة المسجلة التي لم أكملها؟"] },
    collaboration: { en: "Uses the same academic records as the dashboard and can ask SEMSTER AI to combine them with course or study-plan facts.", ar: "يعتمد على السجلات الأكاديمية نفسها التي تعرضها اللوحة، ويمكنه الجمع بينها وبين معلومات المقررات أو الخطة عبر سمستر AI." },
    limitation: { en: "Included student profiles are synthetic test data. Suggestions are guidance only and do not approve registration.", ar: "ملفات الطلاب المضمنة بيانات اختبار اصطناعية. الاقتراحات إرشادية ولا تمثل موافقة تسجيل." },
  },
  {
    id: "learning-path", number: "03",
    title: { en: "AI Learning Path Agent", ar: "وكيل مسار التعلم الذكي" },
    shortTitle: { en: "Learning Path", ar: "مسار التعلم" },
    tagline: { en: "Plan what to study next and track learning goals.", ar: "خطط لما ستدرسه لاحقًا وتابع أهداف التعلم." },
    subtitle: { en: "The Study Assistant page is an interactive activity preview; it does not yet generate personalized roadmaps or adapt them to progress.", ar: "صفحة مساعد الدراسة معاينة تفاعلية للأنشطة؛ ولا تنشئ حتى الآن مسارات شخصية أو تعدلها حسب التقدم." },
    category: "academic_ai", status: "prototype",
    statusLabel: { en: "Study activity preview only", ar: "معاينة نشاط دراسي فقط" },
    route: { en: "Study activity preview", ar: "معاينة النشاط الدراسي" }, workspacePath: "/study-assistant", relatedPaths: [{ label: { en: "Study plans", ar: "الخطط الدراسية" }, path: "/study-plans" }], promptAction: "copy_only", icon: Map,
    accent: { soft: "bg-cyan-500/10", text: "text-cyan-600 dark:text-cyan-300", border: "border-cyan-500/25", gradient: "from-cyan-400 via-blue-500 to-indigo-500", glow: "shadow-[0_0_36px_rgba(56,213,255,.2)]" },
    capabilities: [
      { title: { en: "Choose a study activity", ar: "اختيار نشاط دراسي" }, description: { en: "The page lets students select a review, summary, practice, or resource-search activity.", ar: "تتيح الصفحة اختيار نشاط للمراجعة أو الملخص أو التدريب أو البحث عن مصادر." } },
      { title: { en: "Enter course and topic", ar: "إدخال المقرر والموضوع" }, description: { en: "Students can enter an optional course code and a topic to preview.", ar: "يمكن للطالب إدخال كود مقرر اختياري وموضوع لمعاينته." } },
      { title: { en: "Inspect study-plan structure", ar: "استعراض هيكل الخطة" }, description: { en: "A separate study-plan page lists the programme plan and course placements.", ar: "تعرض صفحة الخطط الدراسية خطة البرنامج ومواضع المقررات." } },
    ],
    dataSources: [{ en: "User-entered course and topic", ar: "المقرر والموضوع اللذان يدخلهما الطالب" }, { en: "Programme study-plan records", ar: "سجلات خطة البرنامج الدراسية" }],
    examplePrompts: { en: ["Create a 4-week plan to improve in databases.", "Build a roadmap to prepare for machine learning."], ar: ["أنشئ خطة ٤ أسابيع لتحسين مستواي في قواعد البيانات.", "ابنِ مسار تعلم للاستعداد لتعلم الآلة."] },
    collaboration: { en: "The preview and study-plan pages are available separately. There is no generated learning plan shared with the academic chat yet.", ar: "المعاينة وصفحة الخطة متاحتان كلٌ على حدة. لا توجد حتى الآن خطة تعلم مولدة ومتصلة بالمحادثة الأكاديمية." },
    limitation: { en: "The current preview does not generate study plans, fetch learning resources, or adapt to student performance.", ar: "المعاينة الحالية لا تنشئ خطط مذاكرة أو تجلب مصادر تعلم أو تتكيف مع أداء الطالب." },
  },
  {
    id: "career-development", number: "04",
    title: { en: "AI Career Development Agent", ar: "وكيل التطوير المهني الذكي" },
    shortTitle: { en: "Career Development", ar: "التطوير المهني" },
    tagline: { en: "Keep a career profile, skills, and project history.", ar: "احتفظ بملف مهني ومهاراتك ومشروعاتك." },
    subtitle: { en: "Career and skills pages save student-entered drafts in this browser; automated CV analysis and skill-gap recommendations are not implemented.", ar: "تحفظ صفحات الملف المهني والمهارات مسودات الطالب في هذا المتصفح؛ تحليل السيرة والفجوات آليًا غير منفذ." },
    category: "career_development", status: "prototype",
    statusLabel: { en: "Browser-local profile and skills drafts", ar: "مسودات للملف والمهارات محفوظة محليًا" },
    route: { en: "Career profile", ar: "الملف المهني" }, workspacePath: "/career-profile", relatedPaths: [{ label: { en: "Skills & projects", ar: "المهارات والمشروعات" }, path: "/skills-projects" }], promptAction: "copy_only", icon: BriefcaseBusiness,
    accent: { soft: "bg-amber-500/10", text: "text-amber-600 dark:text-amber-300", border: "border-amber-500/25", gradient: "from-amber-400 via-orange-500 to-rose-500", glow: "shadow-[0_0_36px_rgba(245,158,11,.22)]" },
    capabilities: [
      { title: { en: "Career profile draft", ar: "مسودة الملف المهني" }, description: { en: "Save a career goal and professional summary locally in the browser.", ar: "حفظ الهدف المهني والملخص الاحترافي محليًا في المتصفح." } },
      { title: { en: "Skills and project log", ar: "سجل المهارات والمشروعات" }, description: { en: "Add or remove skills, projects, and achievements in the local workspace.", ar: "إضافة أو حذف المهارات والمشروعات والإنجازات في مساحة العمل المحلية." } },
      { title: { en: "Student-owned data", ar: "بيانات يضيفها الطالب" }, description: { en: "The student chooses which profile details and skills to record.", ar: "يختار الطالب تفاصيل الملف والمهارات التي يريد تسجيلها." } },
    ],
    dataSources: [{ en: "Student-entered career draft", ar: "مسودة مهنية يدخلها الطالب" }, { en: "Browser-local skills and projects", ar: "المهارات والمشروعات المحلية في المتصفح" }],
    examplePrompts: { en: ["Analyze my CV for an AI internship.", "What projects should I build for a data science track?"], ar: ["حلل سيرتي الذاتية لتدريب في الذكاء الاصطناعي.", "ما المشروعات التي أبنيها لمسار علوم البيانات؟"] },
    collaboration: { en: "The profile and skills pages are related workspaces, but their drafts are not currently analyzed by SEMSTER AI.", ar: "صفحتا الملف والمهارات مساحتا عمل مرتبطتان، لكن سمستر AI لا يحلل مسوداتهما حاليًا." },
    limitation: { en: "Drafts are browser-local. There is no CV upload/parser, AI profile analysis, or backend synchronization yet.", ar: "المسودات محلية للمتصفح. لا يوجد بعد رفع أو تحليل للسيرة أو تحليل آلي للملف أو مزامنة مع الخادم." },
  },
  {
    id: "internship-job", number: "05",
    title: { en: "AI Internship & Job Agent", ar: "وكيل التدريب والوظائف الذكي" },
    shortTitle: { en: "Internship & Job", ar: "التدريب والوظائف" },
    tagline: { en: "Explore sample opportunities and save ones to review.", ar: "استكشف فرصًا تجريبية واحفظ ما تريد مراجعته." },
    subtitle: { en: "The current page filters and saves three sample listings. It does not search live jobs or match them with the student's profile.", ar: "تصفّي الصفحة الحالية ثلاث فرص تجريبية وتحفظها. ولا تبحث عن وظائف مباشرة أو تطابقها مع ملف الطالب." },
    category: "career_development", status: "prototype",
    statusLabel: { en: "Three sample listings only", ar: "ثلاث فرص تجريبية فقط" },
    route: { en: "Internships & jobs", ar: "التدريب والوظائف" }, workspacePath: "/internships-jobs", relatedPaths: [{ label: { en: "Career profile", ar: "الملف المهني" }, path: "/career-profile" }], promptAction: "copy_only", icon: Target,
    accent: { soft: "bg-orange-500/10", text: "text-orange-600 dark:text-orange-300", border: "border-orange-500/25", gradient: "from-orange-400 via-amber-400 to-yellow-300", glow: "shadow-[0_0_36px_rgba(249,115,22,.22)]" },
    capabilities: [
      { title: { en: "Filter sample listings", ar: "تصفية فرص تجريبية" }, description: { en: "Search the included demo opportunities by role or area.", ar: "البحث في فرص العرض المضمنة حسب المسمى أو المجال." } },
      { title: { en: "Save an example", ar: "حفظ فرصة تجريبية" }, description: { en: "Keep or remove a sample opportunity in browser-local state.", ar: "حفظ فرصة تجريبية أو حذفها من حالة محلية في المتصفح." } },
      { title: { en: "Review the boundary", ar: "معرفة حدود الميزة" }, description: { en: "The page marks each listing as a sample rather than a current vacancy.", ar: "توضح الصفحة أن كل فرصة مثال تجريبي وليست وظيفة شاغرة حاليًا." } },
    ],
    dataSources: [{ en: "Three hard-coded sample opportunities", ar: "ثلاث فرص تجريبية مضافة للعرض" }, { en: "Browser-local saved opportunity IDs", ar: "معرفات الفرص المحفوظة محليًا في المتصفح" }],
    examplePrompts: { en: ["Find current AI internships near me.", "Match my skills to this backend internship."], ar: ["ابحث عن تدريبات ذكاء اصطناعي متاحة حاليًا بالقرب مني.", "طابق مهاراتي مع فرصة تدريب باك إند." ] },
    collaboration: { en: "The sample listings page and career-profile page are separate. There is no live matching between them.", ar: "صفحة الفرص التجريبية وصفحة الملف المهني منفصلتان، ولا توجد مطابقة مباشرة بينهما." },
    limitation: { en: "No live job board, employer feed, application workflow, or profile-based matching service is connected.", ar: "لا توجد منصة وظائف مباشرة أو تغذية من أصحاب العمل أو مسار تقديم أو خدمة مطابقة بالملف الشخصي." },
  },
  {
    id: "exam-preparation", number: "06",
    title: { en: "AI Exam Preparation Agent", ar: "وكيل الاستعداد للامتحانات الذكي" },
    shortTitle: { en: "Exam Preparation", ar: "الاستعداد للامتحانات" },
    tagline: { en: "Manage exam reminders and preview study activities.", ar: "أدر تذكيرات الامتحانات وعاين أنشطة المذاكرة." },
    subtitle: { en: "Exam-date reminders are preferences only, and the Study Assistant can preview a practice activity. Neither generates a quiz from course material yet.", ar: "تذكيرات الامتحانات تفضيلات فقط، ويمكن لمساعد الدراسة معاينة نشاط تدريبي. ولا ينشئ أي منهما اختبارًا من محتوى المقرر بعد." },
    category: "academic_ai", status: "prototype",
    statusLabel: { en: "Reminder and activity previews", ar: "معاينة التذكيرات والأنشطة" },
    route: { en: "Exam reminders", ar: "تذكيرات الامتحانات" }, workspacePath: "/exams-deadlines", relatedPaths: [{ label: { en: "Study activity preview", ar: "معاينة نشاط مذاكرة" }, path: "/study-assistant" }], promptAction: "copy_only", icon: CalendarCheck2,
    accent: { soft: "bg-rose-500/10", text: "text-rose-600 dark:text-rose-300", border: "border-rose-500/25", gradient: "from-rose-500 via-red-500 to-orange-400", glow: "shadow-[0_0_36px_rgba(244,63,94,.22)]" },
    capabilities: [
      { title: { en: "Reminder preferences", ar: "تفضيلات التذكير" }, description: { en: "Toggle exam, assignment, and university-update preferences in this browser.", ar: "تفعيل أو إيقاف تفضيلات الامتحانات والواجبات وتحديثات الجامعة في هذا المتصفح." } },
      { title: { en: "Study activity preview", ar: "معاينة نشاط المذاكرة" }, description: { en: "Select a practice activity and enter a topic on the Study Assistant page.", ar: "اختيار نشاط تدريبي وإدخال موضوع في صفحة مساعد الدراسة." } },
      { title: { en: "Schedule boundary", ar: "حدود الجدول" }, description: { en: "The schedule area states when no official exam dates have been loaded.", ar: "توضح مساحة الجدول عندما لا تكون هناك مواعيد امتحانات رسمية محملة." } },
    ],
    dataSources: [{ en: "Student-selected reminder preferences", ar: "تفضيلات التذكير التي يحددها الطالب" }, { en: "No official exam schedule is loaded", ar: "لا يوجد جدول امتحانات رسمي محمل" }],
    examplePrompts: { en: ["Create a 10-question quiz on databases.", "Generate flashcards for operating systems."], ar: ["أنشئ اختبارًا من ١٠ أسئلة في قواعد البيانات.", "أنشئ بطاقات مذاكرة لنظم التشغيل." ] },
    collaboration: { en: "The reminder page and study preview are separate interfaces; neither sends reminders or generates course-based questions.", ar: "صفحة التذكير ومعاينة الدراسة واجهتان منفصلتان؛ ولا ترسل أي منهما تذكيرات أو تنشئ أسئلة مبنية على محتوى المقرر." },
    limitation: { en: "There are no loaded official exam dates, timed quiz engine, flashcard generator, or performance analysis for mock exams.", ar: "لا توجد مواعيد امتحانات رسمية محملة أو محرك اختبارات مؤقتة أو منشئ بطاقات أو تحليل لأداء الامتحان التجريبي." },
  },
  {
    id: "research-assistant", number: "07",
    title: { en: "AI Research Assistant Agent", ar: "وكيل البحث العلمي الذكي" },
    shortTitle: { en: "Research Assistant", ar: "مساعد البحث" },
    tagline: { en: "Explore research questions and graduation-project directions.", ar: "استكشف أسئلة بحثية واتجاهات لمشروعات التخرج." },
    subtitle: { en: "SEMSTER has no paper-search integration, research library, or paper-upload workspace at present.", ar: "لا يتضمن سمستر حاليًا تكاملًا للبحث عن الأوراق أو مكتبة أبحاث أو مساحة لرفع الأوراق." },
    category: "academic_ai", status: "integration_required",
    statusLabel: { en: "Paper search or upload integration required", ar: "يتطلب تكامل البحث عن الأوراق أو رفعها" },
    route: { en: "Not connected", ar: "غير متصل" }, workspacePath: null, relatedPaths: [], promptAction: "copy_only", icon: FileSearch,
    accent: { soft: "bg-indigo-500/10", text: "text-indigo-600 dark:text-indigo-300", border: "border-indigo-500/25", gradient: "from-indigo-500 via-violet-500 to-fuchsia-500", glow: "shadow-[0_0_36px_rgba(99,102,241,.22)]" },
    capabilities: [
      { title: { en: "Research source connection", ar: "ربط مصادر البحث" }, description: { en: "A paper index or approved research API is needed before paper discovery can work.", ar: "يلزم فهرس أوراق أو واجهة بحث معتمدة قبل تفعيل اكتشاف الأبحاث." } },
      { title: { en: "Paper upload workflow", ar: "مسار رفع الأوراق" }, description: { en: "No research-paper upload or summarisation pipeline is currently present.", ar: "لا يوجد حاليًا مسار لرفع الأوراق البحثية أو تلخيصها." } },
      { title: { en: "Project-idea workspace", ar: "مساحة أفكار المشروعات" }, description: { en: "A dedicated project-idea exploration interface has not been added yet.", ar: "لم تتم إضافة واجهة مخصصة لاستكشاف أفكار المشروعات بعد." } },
    ],
    dataSources: [{ en: "No research-paper source connected", ar: "لا يوجد مصدر متصل للأوراق البحثية" }, { en: "No paper uploads stored in SEMSTER", ar: "لا توجد أوراق مرفوعة محفوظة في سمستر" }],
    examplePrompts: { en: ["Suggest graduation project ideas in AI for healthcare.", "Compare two research ideas for feasibility."], ar: ["اقترح أفكار مشاريع تخرج في الذكاء الاصطناعي للرعاية الصحية.", "قارن بين فكرتين بحثيتين من حيث قابلية التنفيذ." ] },
    collaboration: { en: "No research-agent route is connected to the chat orchestrator yet.", ar: "لا يوجد مسار لوكيل الأبحاث متصل بمنسق المحادثة حتى الآن." },
    limitation: { en: "Do not use this card to assume SEMSTER can find or verify academic papers; a source such as Crossref, arXiv, or a private upload pipeline must be integrated first.", ar: "لا تفترض من هذه البطاقة أن سمستر يستطيع العثور على الأوراق الأكاديمية أو التحقق منها؛ يجب أولًا ربط مصدر مثل Crossref أو arXiv أو مسار رفع خاص." },
  },
  {
    id: "notification-agent", number: "08",
    title: { en: "University Notification Agent", ar: "وكيل تنبيهات الجامعة" },
    shortTitle: { en: "University Notifications", ar: "تنبيهات الجامعة" },
    tagline: { en: "Review notice and reminder settings in the prototype.", ar: "راجع إعدادات الإعلانات والتذكيرات في النموذج." },
    subtitle: { en: "Announcement, deadline, and Telegram screens exist, but no official feed or message delivery is connected.", ar: "توجد صفحات للإعلانات والمواعيد وتيليجرام، لكن لا يوجد مصدر رسمي أو خدمة لإرسال الرسائل." },
    category: "university_updates", status: "integration_required",
    statusLabel: { en: "Official feed and delivery integration required", ar: "يتطلب تكامل المصدر الرسمي وإرسال التنبيهات" },
    route: { en: "Notifications preview", ar: "معاينة التنبيهات" }, workspacePath: "/announcements", relatedPaths: [{ label: { en: "Exam reminders", ar: "تذكيرات الامتحانات" }, path: "/exams-deadlines" }, { label: { en: "Telegram preview", ar: "معاينة تيليجرام" }, path: "/telegram" }], promptAction: "copy_only", icon: BellRing,
    accent: { soft: "bg-sky-500/10", text: "text-sky-600 dark:text-sky-300", border: "border-sky-500/25", gradient: "from-sky-400 via-blue-500 to-cyan-300", glow: "shadow-[0_0_36px_rgba(14,165,233,.22)]" },
    capabilities: [
      { title: { en: "Announcement screen", ar: "صفحة الإعلانات" }, description: { en: "The page reserves a place for announcements when a verified feed is connected.", ar: "تخصص الصفحة مكانًا للإعلانات عند ربط مصدر موثوق." } },
      { title: { en: "Reminder preferences", ar: "تفضيلات التذكير" }, description: { en: "Exam and update preferences can be toggled locally in the browser.", ar: "يمكن تغيير تفضيلات الامتحانات والتحديثات محليًا في المتصفح." } },
      { title: { en: "Telegram preview control", ar: "إعداد معاينة تيليجرام" }, description: { en: "The Telegram page has a demo connection toggle; it does not connect to a bot.", ar: "تحتوي صفحة تيليجرام على مفتاح اتصال تجريبي؛ ولا تتصل ببوت فعلي." } },
    ],
    dataSources: [{ en: "No official university announcement feed", ar: "لا يوجد مصدر رسمي لإعلانات الجامعة" }, { en: "Browser-local reminder preferences", ar: "تفضيلات تذكير محلية في المتصفح" }],
    examplePrompts: { en: ["Show recent university announcements.", "Notify me before exams and deadlines."], ar: ["اعرض أحدث إعلانات الجامعة.", "نبهني قبل الامتحانات والمواعيد النهائية." ] },
    collaboration: { en: "Announcements, exam preferences, and Telegram are separate prototype pages; no notification service connects them.", ar: "الإعلانات وتفضيلات الامتحانات وتيليجرام صفحات نموذجية منفصلة؛ ولا تربط بينها خدمة تنبيهات." },
    limitation: { en: "No official announcements or exam feed, Telegram bot, or notification delivery API is configured.", ar: "لا يوجد مصدر رسمي للإعلانات أو الامتحانات أو بوت تيليجرام أو واجهة لإرسال التنبيهات." },
  },
  {
    id: "performance-analytics", number: "09",
    title: { en: "AI Performance Analytics Agent", ar: "وكيل تحليل الأداء الذكي" },
    shortTitle: { en: "Performance Analytics", ar: "تحليل الأداء" },
    tagline: { en: "Inspect GPA, credit progress, and course outcomes.", ar: "استعرض المعدل وتقدم الساعات ونتائج المقررات." },
    subtitle: { en: "The Progress page visualizes a synthetic sample transcript. The authenticated dashboard reads the real prototype student's stored academic record.", ar: "تعرض صفحة التقدم سجلًا تجريبيًا اصطناعيًا. وتقرأ لوحة الطالب السجل الأكاديمي المخزن للطالب المسجل في النموذج." },
    category: "my_academics", status: "prototype",
    statusLabel: { en: "Progress charts use synthetic sample data", ar: "رسوم التقدم تستخدم بيانات تجريبية اصطناعية" },
    route: { en: "Progress dashboard", ar: "لوحة التقدم" }, workspacePath: "/progress", relatedPaths: [{ label: { en: "Authenticated academic record", ar: "السجل الأكاديمي للطالب المسجل" }, path: "/dashboard" }], promptAction: "chat", icon: LineChart,
    accent: { soft: "bg-violet-500/10", text: "text-violet-600 dark:text-violet-300", border: "border-violet-500/25", gradient: "from-violet-500 via-purple-500 to-indigo-500", glow: "shadow-[0_0_36px_rgba(124,58,237,.22)]" },
    capabilities: [
      { title: { en: "GPA and credit display", ar: "عرض المعدل والساعات" }, description: { en: "The progress page shows GPA and credit figures from its synthetic sample data.", ar: "تعرض صفحة التقدم المعدل والساعات من بياناتها التجريبية الاصطناعية." } },
      { title: { en: "Term performance view", ar: "عرض الأداء الفصلي" }, description: { en: "Displays sample term-level GPA history and a transcript table.", ar: "تعرض سجلًا تجريبيًا لمعدلات الفصول وجدولًا للسجل الدراسي." } },
      { title: { en: "Student-specific lookup", ar: "بحث خاص بالطالب" }, description: { en: "For personal record questions, the authenticated dashboard and chat use the signed-in student's record.", ar: "تستخدم لوحة الطالب والمحادثة سجل الطالب المسجل عند السؤال عن بياناته الشخصية." } },
    ],
    dataSources: [{ en: "Synthetic sample transcript on the Progress page", ar: "سجل دراسي تجريبي اصطناعي في صفحة التقدم" }, { en: "Authenticated academic record on the dashboard", ar: "السجل الأكاديمي للطالب المسجل في اللوحة" }],
    examplePrompts: { en: ["Analyze my academic performance.", "Show my credit progress and course outcomes."], ar: ["حلل أدائي الأكاديمي.", "اعرض تقدم الساعات ونتائج المقررات." ] },
    collaboration: { en: "Open Progress for the sample charts or Dashboard for the signed-in student's stored academic record; these are separate data views.", ar: "افتح صفحة التقدم للرسوم التجريبية أو لوحة الطالب لسجله الأكاديمي المخزن؛ فهما عرضان منفصلان للبيانات." },
    limitation: { en: "The Progress page's GPA charts are not calculated from the authenticated database record and must not be presented as official results.", ar: "لا تُحسب رسوم المعدل في صفحة التقدم من سجل قاعدة البيانات للطالب المسجل، ولا ينبغي عرضها كنتائج رسمية." },
  },
  {
    id: "voice-tutor", number: "10",
    title: { en: "AI Voice Tutor Agent", ar: "وكيل المعلم الصوتي الذكي" },
    shortTitle: { en: "Voice Tutor", ar: "المعلم الصوتي" },
    tagline: { en: "Speak to SEMSTER and hear spoken answers.", ar: "تحدث مع سمستر واستمع إلى الإجابات." },
    subtitle: { en: "The project has no voice-tutor interface, speech recognition, or spoken-answer controls yet.", ar: "لا تتضمن المنظومة حتى الآن واجهة معلم صوتي أو تعرفًا على الكلام أو عناصر للتحكم في الإجابات المسموعة." },
    category: "academic_ai", status: "integration_required",
    statusLabel: { en: "Voice interface not implemented", ar: "واجهة الصوت غير منفذة" },
    route: { en: "Not connected", ar: "غير متصل" }, workspacePath: null, relatedPaths: [{ label: { en: "Text chat", ar: "المحادثة النصية" }, path: "/chat" }], promptAction: "copy_only", icon: Mic2,
    accent: { soft: "bg-fuchsia-500/10", text: "text-fuchsia-600 dark:text-fuchsia-300", border: "border-fuchsia-500/25", gradient: "from-fuchsia-500 via-pink-500 to-rose-400", glow: "shadow-[0_0_36px_rgba(217,70,239,.22)]" },
    capabilities: [
      { title: { en: "Speech input integration", ar: "تكامل الإدخال الصوتي" }, description: { en: "Browser or hosted speech recognition would be needed for voice questions.", ar: "يلزم التعرف على الكلام عبر المتصفح أو خدمة مستضافة لاستقبال الأسئلة الصوتية." } },
      { title: { en: "Spoken answer integration", ar: "تكامل الإجابة المسموعة" }, description: { en: "No text-to-speech playback control is currently connected to chat answers.", ar: "لا يوجد حاليًا تحكم في تحويل إجابات المحادثة إلى صوت." } },
      { title: { en: "Arabic and English voice", ar: "صوت بالعربية والإنجليزية" }, description: { en: "Language-specific voice selection depends on a future speech interface.", ar: "يعتمد اختيار صوت حسب اللغة على واجهة صوتية مستقبلية." } },
    ],
    dataSources: [{ en: "No speech recognition service connected", ar: "لا توجد خدمة متصلة للتعرف على الكلام" }, { en: "No text-to-speech service connected", ar: "لا توجد خدمة متصلة لتحويل النص إلى كلام" }],
    examplePrompts: { en: ["Explain this course concept out loud.", "Read the answer in Arabic."], ar: ["اشرح مفهوم المقرر بصوت مسموع.", "اقرأ الإجابة بالعربية." ] },
    collaboration: { en: "The existing text chat is available at /chat; it has no voice input/output path yet.", ar: "المحادثة النصية موجودة في /chat، لكنها لا تملك مسارًا للإدخال أو الإخراج الصوتي بعد." },
    limitation: { en: "No voice UI or speech service is implemented. Browser microphone access alone would not create a working voice tutor.", ar: "لم تُنفذ واجهة صوت أو خدمة كلام. إتاحة الميكروفون في المتصفح وحدها لا تنشئ معلمًا صوتيًا عاملًا." },
  },
];

export const centralOrchestrator = {
  id: "semster-orchestrator",
  title: { en: "SEMSTER AI Central Orchestrator", ar: "المنسق المركزي لسمستر AI" },
  tagline: {
    en: "SEMSTER AI routes academic chat through the retrieval workflows that are actually connected. These ten cards describe the wider assistant areas and their current readiness; they are not ten independent backend agents.",
    ar: "يوجه سمستر AI المحادثة الأكاديمية عبر مسارات الاسترجاع المتصلة فعليًا. وتعرض هذه البطاقات العشر مجالات المساعد الأوسع وحالتها الحالية؛ وليست عشرة وكلاء مستقلين في الخادم.",
  },
  icon: Bot,
  flow: [
    { icon: Sparkles, title: { en: "Understand the request", ar: "فهم الطلب" }, description: { en: "Read the question and relevant context to identify whether it asks for exact facts, course content, student data, or multiple sources.", ar: "قراءة السؤال وسياقه لتحديد ما إذا كان يطلب حقائق دقيقة أو محتوى مقرر أو بيانات طالب أو أكثر من مصدر." } },
    { icon: SearchCheck, title: { en: "Choose a connected retrieval path", ar: "اختيار مسار استرجاع متصل" }, description: { en: "Use structured lookup for exact records, hybrid search for descriptive questions, and Agentic RAG when coordinated searches are needed.", ar: "استخدام البحث المنظم للسجلات الدقيقة، والهجين للأسئلة الوصفية، وRAG الوكيل عند الحاجة إلى تنسيق عدة عمليات بحث." } },
    { icon: ShieldCheck, title: { en: "Return a grounded answer", ar: "إرجاع إجابة مستندة للمصادر" }, description: { en: "Keep answers tied to university records and the signed-in student's own data, with source details when available.", ar: "ربط الإجابات بالسجلات الجامعية وبيانات الطالب المسجل نفسه، مع تفاصيل المصادر عند توفرها." } },
  ],
};

export function getAgentById(id: string): SemsterAgent | undefined {
  return semsterAgents.find((agent) => agent.id === id);
}

export function getAgentsByCategory(category: AgentCategory): SemsterAgent[] {
  return semsterAgents.filter((agent) => agent.category === category);
}

export function getAgentsByStatus(status: AgentStatus): SemsterAgent[] {
  return semsterAgents.filter((agent) => agent.status === status);
}

export function getAgentPrompt(agentId: string, lang: Lang, index = 0): string {
  const agent = getAgentById(agentId);
  return agent?.examplePrompts[lang][index] ?? agent?.examplePrompts[lang][0] ?? "";
}
