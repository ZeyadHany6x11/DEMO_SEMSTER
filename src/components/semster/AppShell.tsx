import { Link, useNavigate, useRouterState } from "@tanstack/react-router";
import { useEffect, useState, type ReactNode } from "react";
import {
  BookOpen,
  BriefcaseBusiness,
  CalendarDays,
  BrainCircuit,
  ChevronDown,
  CircleHelp,
  ClipboardList,
  FileText,
  FolderOpen,
  GraduationCap,
  LayoutDashboard,
  LibraryBig,
  LineChart,
  ListChecks,
  Menu,
  MessageSquarePlus,
  MessagesSquare,
  Send,
  Settings,
  Sparkle,
  UserRound,
  Video,
  Wrench,
  X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { Logo } from "./Logo";
import { signOut, useIsGuest, useSession } from "@/lib/semster-store";
import { LogIn } from "lucide-react";
import { useT } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { Skeleton } from "@/components/ui/skeleton";
import {
  STUDY_NAV_ITEMS,
  activeStudyNavView,
  normalizeStudyView,
  studyViewSearch,
} from "@/lib/study-agent/navigation";
import type { StudyView } from "@/lib/study-agent/types";

const NAV_GROUPS = [
  {
    label: ["Academic AI", "الذكاء الأكاديمي"],
    items: [
      { to: "/chat", label: ["Chat with assistant", "محادثة المساعد"], icon: Sparkle, guest: true },
      {
        to: "/agents",
        label: ["Academic Agents", "الوكلاء الأكاديميون"],
        icon: BrainCircuit,
        guest: true,
      },
      {
        to: "/study-assistant",
        label: ["Study Assistant", "مساعد الدراسة"],
        icon: GraduationCap,
        guest: true,
      },
      {
        to: "/professor-faq",
        label: ["Professor FAQs", "أسئلة أعضاء هيئة التدريس"],
        icon: MessagesSquare,
        guest: true,
      },
    ],
  },
  {
    label: ["My Academics", "دراستي"],
    items: [
      { to: "/dashboard", label: ["Dashboard", "لوحة التحكم"], icon: LayoutDashboard },
      { to: "/study-plans", label: ["Study Plan", "الخطة الدراسية"], icon: GraduationCap },
      { to: "/progress", label: ["My Progress", "تقدمي الدراسي"], icon: LineChart },
      { to: "/courses", label: ["My Courses", "مقرراتي"], icon: BookOpen, guest: true },
    ],
  },
  {
    label: ["Career & Development", "المسار المهني والتطوير"],
    items: [
      {
        to: "/career-profile",
        label: ["CV & Profile", "السيرة الذاتية والملف المهني"],
        icon: UserRound,
      },
      { to: "/skills-projects", label: ["Skills & Projects", "المهارات والمشروعات"], icon: Wrench },
      {
        to: "/internships-jobs",
        label: ["Internships & Jobs", "التدريب والوظائف"],
        icon: BriefcaseBusiness,
      },
    ],
  },
  {
    label: ["University Updates", "تحديثات الجامعة"],
    items: [
      { to: "/announcements", label: ["Announcements", "الإعلانات"], icon: MessagesSquare },
      {
        to: "/exams-deadlines",
        label: ["Exams & Deadlines", "الاختبارات والمواعيد"],
        icon: CalendarDays,
      },
      { to: "/telegram", label: ["Telegram Notifications", "إشعارات تيليجرام"], icon: Send },
    ],
  },
] as const;

const STUDY_CHILD_ICONS: Record<StudyView, LucideIcon> = {
  agent: Sparkle,
  library: LibraryBig,
  summaries: FileText,
  quizzes: CircleHelp,
  exams: ClipboardList,
  materials: FolderOpen,
  generated: ListChecks,
  videos: Video,
  home: LayoutDashboard,
  work: ListChecks,
  collections: FolderOpen,
  progress: LineChart,
  calendar: CalendarDays,
  settings: Settings,
};

export function initials(name: string) {
  return name
    .split(" ")
    .slice(0, 2)
    .map((x) => x[0])
    .join("");
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const t = useT();
  const ar = t("settings") === "الإعدادات";
  const session = useSession();
  const guest = useIsGuest();
  const navigate = useNavigate();
  const path = useRouterState({ select: (s) => s.location.pathname });
  const searchStr = useRouterState({ select: (s) => s.location.searchStr });
  const studyView = normalizeStudyView(new URLSearchParams(searchStr).get("view"));
  const studyPathActive =
    path === "/study-assistant" ||
    path.startsWith("/study-assistant/") ||
    path === "/study-agent" ||
    path.startsWith("/study-agent/");
  const [studyOpen, setStudyOpen] = useState(studyPathActive);
  useEffect(() => {
    if (studyPathActive) setStudyOpen(true);
  }, [studyPathActive]);
  const startNewConversation = () => {
    void navigate({ to: "/chat", search: { new: String(Date.now()) } });
    onNavigate?.();
  };

  return (
    <div className="flex h-full flex-col bg-sidebar text-sidebar-foreground">
      <div className="px-5 pt-5 pb-4">
        <Logo light />
      </div>
      <div className="px-3">
        <button
          type="button"
          onClick={startNewConversation}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-navy shadow-glow transition hover:brightness-110"
        >
          <MessageSquarePlus className="h-4 w-4" /> {t("newChat")}
        </button>
      </div>
      <nav
        aria-label={ar ? "التنقل الرئيسي" : "Main navigation"}
        className="mt-4 min-h-0 flex-1 space-y-2 overflow-y-auto px-3 pb-3"
      >
        {NAV_GROUPS.map((group) => {
          const items = group.items.filter(
            (item) => !guest || ("guest" in item && item.guest === true),
          );
          if (!items.length) return null;
          const groupActive = items.some(
            (item) => path === item.to || path.startsWith(`${item.to}/`),
          );
          return (
            <details key={group.label[0]} open={groupActive} className="group rounded-xl">
              <summary className="flex cursor-pointer list-none items-center justify-between rounded-lg px-3 py-2 text-[11px] font-bold uppercase tracking-wider text-sidebar-foreground/50 hover:bg-sidebar-accent/50">
                <span>{group.label[ar ? 1 : 0]}</span>
                <ChevronDown className="h-3.5 w-3.5 transition-transform group-open:rotate-180" />
              </summary>
              <div className="space-y-0.5 pb-1">
                {items.map(({ to, label, icon: Icon }) => {
                  const active = path === to || path.startsWith(`${to}/`);
                  if (to === "/study-assistant") {
                    const currentNavView = activeStudyNavView(studyView);
                    return (
                      <div key={to}>
                        <button
                          type="button"
                          onClick={() => setStudyOpen((open) => !open)}
                          aria-expanded={studyOpen}
                          aria-controls="study-assistant-submenu"
                          className={cn(
                            "flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm transition",
                            active
                              ? "bg-sidebar-accent text-sidebar-accent-foreground"
                              : "text-sidebar-foreground/70 hover:bg-sidebar-accent/60 hover:text-sidebar-accent-foreground",
                          )}
                        >
                          <Icon className={cn("h-4 w-4 shrink-0", active && "text-cyan")} />
                          <span className="min-w-0 flex-1 truncate text-start">
                            {label[ar ? 1 : 0]}
                          </span>
                          <ChevronDown
                            className={cn(
                              "h-3.5 w-3.5 shrink-0 transition-transform",
                              studyOpen && "rotate-180",
                            )}
                          />
                        </button>
                        {studyOpen ? (
                          <div
                            id="study-assistant-submenu"
                            className="relative ms-4 mt-0.5 space-y-0.5 border-s border-sidebar-border/70 ps-2"
                          >
                            {STUDY_NAV_ITEMS.map((child) => {
                              const ChildIcon = STUDY_CHILD_ICONS[child.view];
                              const childActive = active && currentNavView === child.view;
                              return (
                                <Link
                                  key={child.view}
                                  to="/study-assistant"
                                  search={studyViewSearch(child.view)}
                                  onClick={onNavigate}
                                  aria-current={childActive ? "page" : undefined}
                                  className={cn(
                                    "flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-[13px] transition",
                                    childActive
                                      ? "bg-sidebar-accent text-sidebar-accent-foreground"
                                      : "text-sidebar-foreground/65 hover:bg-sidebar-accent/60 hover:text-sidebar-accent-foreground",
                                  )}
                                >
                                  <ChildIcon
                                    className={cn(
                                      "h-3.5 w-3.5 shrink-0",
                                      childActive ? "text-cyan" : "text-sidebar-foreground/45",
                                    )}
                                  />
                                  <span className="truncate">{child.label[ar ? 1 : 0]}</span>
                                </Link>
                              );
                            })}
                          </div>
                        ) : null}
                      </div>
                    );
                  }
                  return (
                    <Link
                      key={to}
                      to={to}
                      onClick={onNavigate}
                      className={cn(
                        "flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition",
                        active
                          ? "bg-sidebar-accent text-sidebar-accent-foreground"
                          : "text-sidebar-foreground/70 hover:bg-sidebar-accent/60 hover:text-sidebar-accent-foreground",
                      )}
                    >
                      <Icon className={cn("h-4 w-4", active && "text-cyan")} /> {label[ar ? 1 : 0]}
                    </Link>
                  );
                })}
              </div>
            </details>
          );
        })}
        {!guest && (
          <Link
            to="/settings"
            onClick={onNavigate}
            className={cn(
              "flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition",
              path.startsWith("/settings")
                ? "bg-sidebar-accent text-sidebar-accent-foreground"
                : "text-sidebar-foreground/70 hover:bg-sidebar-accent/60 hover:text-sidebar-accent-foreground",
            )}
          >
            <Settings className="h-4 w-4" />
            {t("settings")}
          </Link>
        )}
      </nav>
      {guest ? (
        <button
          onClick={() => {
            signOut();
            onNavigate?.();
          }}
          className="m-3 flex items-center gap-3 rounded-xl border border-sidebar-border p-3 text-start transition hover:bg-sidebar-accent"
        >
          <div className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-sidebar-accent">
            <UserRound className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold text-sidebar-accent-foreground">Guest</p>
            <p className="flex items-center gap-1 truncate text-xs text-cyan">
              <LogIn className="h-3 w-3" /> Sign in with Student ID
            </p>
          </div>
        </button>
      ) : (
        <div className="m-3 flex items-center gap-3 rounded-xl border border-sidebar-border p-3">
          <div className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-brand text-sm font-bold text-navy">
            {initials(
              ar
                ? session?.displayNameAr || session?.displayName || "Student"
                : session?.displayName || "Student",
            )}
          </div>
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold text-sidebar-accent-foreground">
              {ar ? session?.displayNameAr || session?.displayName : session?.displayName}
            </p>
            <p className="truncate text-xs text-sidebar-foreground/55">
              {session?.id} ·{" "}
              {ar ? session?.programNameAr || session?.programName : session?.programName}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}

export function AppShell({ children, flush }: { children: ReactNode; flush?: boolean }) {
  const session = useSession();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const path = useRouterState({ select: (s) => s.location.pathname });
  useEffect(() => {
    if (session === null) navigate({ to: "/" });
    else if (
      session?.guest &&
      !path.startsWith("/chat") &&
      !path.startsWith("/courses") &&
      !path.startsWith("/study-assistant") &&
      !path.startsWith("/study-agent") &&
      !path.startsWith("/professor-faq") &&
      !path.startsWith("/agents")
    )
      navigate({ to: "/chat" });
  }, [session, navigate, path]);

  return (
    <div className="flex h-screen overflow-hidden bg-background">
      <aside className="hidden w-72 shrink-0 lg:block">
        <Sidebar />
      </aside>
      {open && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div
            className="absolute inset-0 bg-navy/60 backdrop-blur-sm animate-in fade-in"
            onClick={() => setOpen(false)}
          />
          <div className="absolute inset-y-0 start-0 w-72 animate-in slide-in-from-left duration-300">
            <Sidebar onNavigate={() => setOpen(false)} />
            <button
              onClick={() => setOpen(false)}
              className="absolute end-3 top-5 text-sidebar-foreground"
              aria-label="Close menu"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b px-4 py-3 lg:hidden">
          <button onClick={() => setOpen(true)} aria-label="Open menu">
            <Menu className="h-5 w-5" />
          </button>
          <Logo />
        </header>
        <main className={cn("min-h-0 flex-1", flush ? "flex flex-col" : "overflow-y-auto")}>
          {session ? (
            <div
              key={path}
              className={cn("animate-fade-up", flush && "flex min-h-0 flex-1 flex-col")}
            >
              {children}
            </div>
          ) : (
            <div className="space-y-4 p-8">
              <Skeleton className="h-10 w-72" />
              <div className="grid grid-cols-4 gap-4">
                {[0, 1, 2, 3].map((i) => (
                  <Skeleton key={i} className="h-28" />
                ))}
              </div>
              <Skeleton className="h-64" />
            </div>
          )}
        </main>
      </div>
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-bold sm:text-3xl">{title}</h1>
        {subtitle && <p className="mt-1 text-muted-foreground">{subtitle}</p>}
      </div>
      {children}
    </div>
  );
}

export function PrototypeBadge() {
  const ar = useT()("settings") === "الإعدادات";
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-warning/40 bg-warning/10 px-2.5 py-1 text-[11px] font-semibold text-foreground">
      <span className="h-1.5 w-1.5 rounded-full bg-warning" />
      {ar ? "بيانات تجريبية" : "Prototype sample data"}
    </span>
  );
}
