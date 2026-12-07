import { useNavigate } from "@tanstack/react-router";
import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowUp, Bookmark, BookmarkCheck, Check, ChevronDown, Copy, Database, FileText, MoreHorizontal, Paperclip, Pencil, RefreshCw, ShieldAlert, ThumbsDown, ThumbsUp, Trash2, GraduationCap } from "lucide-react";
import { toast } from "sonner";
import { LogoMark } from "./Logo";
import { answer, guestAnswer, guestSuggestions, suggestions } from "@/lib/semster-assistant";
import { useIsGuest } from "@/lib/semster-store";
import { STUDENT, PROGRAMS } from "@/lib/semster-data";
import { deleteThread, patchThread, uid, upsertThread, useThreads, type ChatMessage, type Source, type Thread } from "@/lib/semster-store";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetDescription } from "@/components/ui/sheet";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";
import { trackCourseQuestion } from "@/lib/professor-faq";
import { useIsArabic } from "@/lib/i18n";

/* ---------- tiny markdown (bold, bullets, paragraphs) ---------- */
function inline(s: string) {
  return s.split(/(\*\*[^*]+\*\*)/g).map((p, i) => (p.startsWith("**") ? <strong key={i} className="font-semibold text-foreground">{p.slice(2, -2)}</strong> : <Fragment key={i}>{p}</Fragment>));
}
function Markdown({ text }: { text: string }) {
  const blocks = text.split(/\n\n+/);
  return (
    <div className="space-y-3 leading-relaxed">
      {blocks.map((b, i) => {
        const lines = b.split("\n");
        if (lines.every((l) => l.startsWith("- "))) return <ul key={i} className="space-y-1.5">{lines.map((l, j) => <li key={j} className="flex gap-2"><span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-primary" /><span>{inline(l.slice(2))}</span></li>)}</ul>;
        return <p key={i}>{lines.map((l, j) => <Fragment key={j}>{j > 0 && <br />}{inline(l)}</Fragment>)}</p>;
      })}
    </div>
  );
}

/* ---------- source UI ---------- */
function BasisTag({ m }: { m: ChatMessage }) {
  const ar = useIsArabic();
  const n = m.sources?.length ?? 0;
  const map: Record<string, { icon: ReactNode; label: string; cls: string }> = {
    record: { icon: <Database className="h-3 w-3" />, label: ar ? "استنادًا إلى سجلك الأكاديمي" : "Based on your academic record", cls: "bg-success-soft text-success" },
    documents: { icon: <FileText className="h-3 w-3" />, label: ar ? `استنادًا إلى ${n} من مستندات الجامعة` : `Based on ${n} university document${n === 1 ? "" : "s"}`, cls: "bg-info-soft text-info" },
    both: { icon: <FileText className="h-3 w-3" />, label: ar ? `سجلك الأكاديمي و${n} من مستندات الجامعة` : `Your academic record + ${n} university document${n === 1 ? "" : "s"}`, cls: "bg-info-soft text-info" },
    none: { icon: <ShieldAlert className="h-3 w-3" />, label: ar ? "لم يتم العثور على مصدر موثوق" : "No verified source found", cls: "bg-muted text-muted-foreground" },
  };
  const b = map[m.basis ?? "none"]!;
  return <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold", b.cls)}>{b.icon}{b.label}</span>;
}

function Sources({ sources, onOpen }: { sources: Source[]; onOpen: (s: Source) => void }) {
  const ar = useIsArabic();
  const [open, setOpen] = useState(true);
  if (!sources.length) return null;
  return (
    <div className="mt-4 rounded-2xl border bg-muted/40 p-3">
      <button onClick={() => setOpen(!open)} className="flex w-full items-center justify-between px-1 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
        {ar ? "المصادر والمراجع" : "Sources & references"} <ChevronDown className={cn("h-4 w-4 transition", open && "rotate-180")} />
      </button>
      {open && (
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          {sources.map((s, i) => (
            <button key={s.id} onClick={() => onOpen(s)} className="group animate-fade-up rounded-xl border bg-card p-3 text-start transition hover:-translate-y-0.5 hover:border-primary/50 hover:shadow-soft" style={{ animationDelay: `${i * 80}ms` }}>
              <div className="flex items-center gap-2">
                <span className="grid h-5 w-5 place-items-center rounded-md bg-brand text-[10px] font-bold text-navy">{i + 1}</span>
                <span className="truncate text-sm font-semibold">{s.title}</span>
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5 text-[11px] text-muted-foreground">
                <span className="rounded bg-muted px-1.5 py-0.5">{s.type}</span>
                {s.courseCode && <span className="rounded bg-muted px-1.5 py-0.5 font-mono">{s.courseCode}</span>}
                {s.level && <span className="rounded bg-muted px-1.5 py-0.5">Level {s.level}{s.semester ? ` · Sem ${s.semester}` : ""}</span>}
                {s.section && !s.level && <span className="rounded bg-muted px-1.5 py-0.5">{s.section}</span>}
              </div>
              <p className="mt-2 line-clamp-2 text-xs text-muted-foreground">“{s.passage}”</p>
              <p className="mt-1.5 text-[11px] font-medium text-primary opacity-0 transition group-hover:opacity-100">View passage →</p>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/* ---------- main ---------- */
export function ChatView({ threadId, initialQ, courseCode }: { threadId?: string; initialQ?: string; courseCode?: string }) {
  const ar = useIsArabic();
  const navigate = useNavigate();
  const threads = useThreads();
  const thread = threadId ? threads.find((t) => t.id === threadId) : undefined;
  const [input, setInput] = useState(initialQ ?? "");
  const [stream, setStream] = useState<{ phase: "typing" | "streaming"; text: string } | null>(null);
  const [source, setSource] = useState<Source | null>(null);
  const [renaming, setRenaming] = useState(false);
  const [copied, setCopied] = useState<string | null>(null);
  const guest = useIsGuest();
  const handled = useRef<string | null>(null);
  const taRef = useRef<HTMLTextAreaElement>(null);
  const endRef = useRef<HTMLDivElement>(null);

  const messages = thread?.messages ?? [];
  const activeCourse = thread?.courseCode ?? courseCode;
  const last = messages[messages.length - 1];

  // Respond to a pending user message (idempotent per message id)
  useEffect(() => {
    if (!thread || !last || last.role !== "user" || handled.current === last.id) return;
    handled.current = last.id;
    const res = guest ? guestAnswer(last.text) : answer(last.text);
    const words = res.text.split(/(\s+)/);
    setStream({ phase: "typing", text: "" });
    let i = 0;
    let iv: ReturnType<typeof setInterval> | undefined;
    const to = setTimeout(() => {
      setStream({ phase: "streaming", text: "" });
      iv = setInterval(() => {
        i += 3;
        setStream({ phase: "streaming", text: words.slice(0, i).join("") });
        if (i >= words.length) {
          clearInterval(iv);
          const msg: ChatMessage = { id: uid(), role: "assistant", text: res.text, sources: res.sources, basis: res.basis };
          patchThread(thread.id, { messages: [...thread.messages, msg], updatedAt: Date.now() });
          setStream(null);
          taRef.current?.focus();
        }
      }, 35);
    }, 750);
    return () => { clearTimeout(to); if (iv) clearInterval(iv); handled.current = null; setStream(null); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [thread?.id, last?.id]);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [messages.length, stream?.text]);
  useEffect(() => { taRef.current?.focus(); }, [threadId]);

  const send = (text: string) => {
    const q = text.trim();
    if (!q || stream) return;
    const result = guest ? guestAnswer(q) : answer(q);
    const askedCourse = activeCourse ?? courseCode ?? result.sources.find((item) => item.courseCode)?.courseCode;
    if (askedCourse) trackCourseQuestion(askedCourse, q, result.text);
    setInput("");
    const um: ChatMessage = { id: uid(), role: "user", text: q };
    if (thread) {
      patchThread(thread.id, { messages: [...thread.messages, um], updatedAt: Date.now() });
    } else {
      const t: Thread = { id: uid(), title: q.length > 48 ? q.slice(0, 46) + "…" : q, updatedAt: Date.now(), ...(courseCode && { courseCode }), messages: [um] };
      upsertThread(t);
      navigate({ to: "/chat/$threadId", params: { threadId: t.id } });
    }
  };

  const regenerate = () => {
    if (!thread || stream) return;
    const msgs = [...thread.messages];
    if (msgs[msgs.length - 1]?.role === "assistant") msgs.pop();
    const lastUser = msgs.pop();
    if (!lastUser) return;
    patchThread(thread.id, { messages: [...msgs, { ...lastUser, id: uid() }] });
  };
  const patchMsg = (id: string, p: Partial<ChatMessage>) => thread && patchThread(thread.id, { messages: thread.messages.map((m) => (m.id === id ? { ...m, ...p } : m)) });

  if (threadId && !thread) {
    return <div className="grid flex-1 place-items-center p-10 text-center text-muted-foreground">This conversation doesn't exist or was deleted.</div>;
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {thread && (
        <div className="flex items-center justify-between gap-3 border-b px-5 py-3">
          {renaming ? (
            <input autoFocus defaultValue={thread.title} onBlur={(e) => { patchThread(thread.id, { title: e.target.value.trim() || thread.title }); setRenaming(false); }} onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()} className="flex-1 rounded-lg border bg-card px-3 py-1.5 text-sm outline-none focus:border-primary" />
          ) : <h2 className="truncate font-sans text-sm font-semibold">{thread.title}</h2>}
          <div className="flex items-center gap-1">
            <button onClick={() => { patchThread(thread.id, { saved: !thread.saved }); toast.success(thread.saved ? "Removed from saved" : "Conversation saved"); }} className="rounded-lg p-2 text-muted-foreground transition hover:bg-muted hover:text-foreground" aria-label="Save conversation">
              {thread.saved ? <BookmarkCheck className="h-4 w-4 text-primary" /> : <Bookmark className="h-4 w-4" />}
            </button>
            <DropdownMenu>
              <DropdownMenuTrigger className="rounded-lg p-2 text-muted-foreground transition hover:bg-muted hover:text-foreground" aria-label="Conversation options"><MoreHorizontal className="h-4 w-4" /></DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem onClick={() => setRenaming(true)}><Pencil className="h-4 w-4" /> Rename</DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem className="text-destructive focus:text-destructive" onClick={() => { deleteThread(thread.id); toast("Conversation deleted"); navigate({ to: "/chat" }); }}><Trash2 className="h-4 w-4" /> Delete</DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>
      )}

      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-3xl px-5 py-8">
          {!thread && (
            <div className="animate-fade-up pt-6 text-center sm:pt-14">
              <div className="relative mx-auto w-fit"><div className="absolute inset-0 rounded-2xl bg-brand blur-xl opacity-60 animate-pulse" /><LogoMark className="relative h-16 w-16" /></div>
              <h1 className="mt-6 text-3xl font-bold sm:text-4xl">{ar ? (guest ? "مرحبًا، اسألني عن الجامعة" : `مرحبًا ${STUDENT.fullNameAr.split(" ")[0]}، كيف أساعدك؟`) : (guest ? "Hi there, ask me about the university" : `Hi ${STUDENT.firstName}, how can I help?`)}</h1>
              <p className="mx-auto mt-2 max-w-lg text-muted-foreground">{ar ? (guest ? "تتصفح كزائر. أجيب عن البرامج والمقررات واللوائح من مستندات الجامعة. سجّل الدخول للسؤال عن سجلك الأكاديمي." : `أطّلع على سجلك في ${PROGRAMS[STUDENT.program].ar} — المستوى ${STUDENT.level}، الفصل ${STUDENT.currentSemester} — وأجيب من مستندات الجامعة مع ذكر المصادر.`) : (guest ? "You're browsing as a guest. I answer general questions about programs, courses and regulations from official university documents. Sign in to ask about your own record." : `I know your ${PROGRAMS[STUDENT.program].en} record — Level ${STUDENT.level}, Semester ${STUDENT.currentSemester} — and I answer from official university documents, with sources.`)}</p>
              <div className="mt-10 grid gap-2.5 text-start sm:grid-cols-2">
                {(guest ? guestSuggestions() : suggestions()).map((q, i) => (
                  <button key={q} onClick={() => send(q)} style={{ animationDelay: `${i * 40}ms` }} className="group animate-fade-up rounded-2xl border bg-card p-4 text-sm shadow-soft transition hover:-translate-y-0.5 hover:border-primary/50">
                    <GraduationCap className="mb-2 h-4 w-4 text-primary transition group-hover:scale-110" />{q}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="space-y-8">
            {messages.map((m) => m.role === "user" ? (
              <div key={m.id} className="flex animate-fade-up justify-end">
                <div className="max-w-[85%] whitespace-pre-wrap rounded-3xl rounded-ee-md bg-navy px-5 py-3 text-navy-foreground shadow-soft">{m.text}</div>
              </div>
            ) : (
              <div key={m.id} className="flex animate-fade-up gap-3">
                <LogoMark className="h-8 w-8 shrink-0" />
                <div className="min-w-0 flex-1">
                  <BasisTag m={m} />
                  <div className="mt-3 text-[15px] text-foreground/90"><Markdown text={m.text} /></div>
                  <Sources sources={m.sources ?? []} onOpen={setSource} />
                  <div className="mt-3 flex items-center gap-0.5 text-muted-foreground">
                    <IconBtn label="Copy" onClick={() => { navigator.clipboard.writeText(m.text.replace(/\*\*/g, "")); setCopied(m.id); setTimeout(() => setCopied(null), 1500); }}>{copied === m.id ? <Check className="h-4 w-4 text-success" /> : <Copy className="h-4 w-4" />}</IconBtn>
                    {m.id === last?.id && <IconBtn label="Regenerate" onClick={regenerate}><RefreshCw className="h-4 w-4" /></IconBtn>}
                    <IconBtn label="Helpful" onClick={() => { patchMsg(m.id, { feedback: "up" }); toast.success("Thanks for the feedback"); }}><ThumbsUp className={cn("h-4 w-4", m.feedback === "up" && "fill-primary text-primary")} /></IconBtn>
                    <IconBtn label="Not helpful" onClick={() => { patchMsg(m.id, { feedback: "down" }); toast("Thanks — we'll use this to improve"); }}><ThumbsDown className={cn("h-4 w-4", m.feedback === "down" && "fill-destructive text-destructive")} /></IconBtn>
                    <IconBtn label="Save answer" onClick={() => { patchMsg(m.id, { saved: !m.saved }); thread && !thread.saved && patchThread(thread.id, { saved: true }); toast.success(m.saved ? "Answer unsaved" : "Answer saved"); }}>{m.saved ? <BookmarkCheck className="h-4 w-4 text-primary" /> : <Bookmark className="h-4 w-4" />}</IconBtn>
                  </div>
                </div>
              </div>
            ))}

            {stream && (
              <div className="flex animate-fade-up gap-3">
                <LogoMark className="h-8 w-8 shrink-0 animate-pulse" />
                <div className="min-w-0 flex-1 pt-1">
                  {stream.phase === "typing" ? (
                    <div className="flex items-center gap-3 text-sm text-muted-foreground">
                      <span className="flex gap-1">{[0, 1, 2].map((i) => <span key={i} className="h-2 w-2 rounded-full bg-primary animate-blink" style={{ animationDelay: `${i * 0.2}s` }} />)}</span>
                      Checking your record and university sources…
                    </div>
                  ) : (
                    <div className="text-[15px] text-foreground/90"><Markdown text={stream.text} /><span className="ms-0.5 inline-block h-4 w-1.5 translate-y-0.5 animate-pulse rounded-sm bg-primary" /></div>
                  )}
                </div>
              </div>
            )}
          </div>
          <div ref={endRef} />
        </div>
      </div>

      {/* Composer */}
      <div className="px-4 pb-4 sm:px-5">
        <form onSubmit={(e) => { e.preventDefault(); send(input); }} className="mx-auto max-w-3xl rounded-3xl border bg-card p-2 shadow-soft transition focus-within:border-primary/60 focus-within:shadow-glow">
          <textarea ref={taRef} value={input} onChange={(e) => setInput(e.target.value)} rows={1}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input); } }}
            placeholder={ar ? "اسأل عن مقرراتك أو خطتك الدراسية أو لوائح الجامعة…" : "Ask about your courses, study plan, or university regulations…"}
            className="max-h-48 min-h-12 w-full resize-none bg-transparent px-3 py-2.5 text-[15px] outline-none field-sizing-content placeholder:text-muted-foreground" />
          <div className="flex items-center justify-between px-1">
            <button type="button" onClick={() => toast.info("Attachments will be available once the backend is connected.")} className="rounded-full p-2 text-muted-foreground transition hover:bg-muted hover:text-foreground" aria-label="Attach file"><Paperclip className="h-4 w-4" /></button>
            <div className="flex items-center gap-3">
              <span className="hidden text-[11px] text-muted-foreground sm:block">{ar ? "Enter للإرسال · Shift + Enter لسطر جديد" : "Enter to send · Shift + Enter for new line"}</span>
              <button disabled={!input.trim() || !!stream} className="grid h-9 w-9 place-items-center rounded-full bg-brand text-navy shadow-glow transition hover:brightness-110 disabled:opacity-40 disabled:shadow-none" aria-label="Send"><ArrowUp className="h-4 w-4" /></button>
            </div>
          </div>
        </form>
        <p className="mx-auto mt-2 max-w-3xl text-center text-[11px] text-muted-foreground">{ar ? "إجابات تجريبية مستندة إلى سجلات وقاعدة معرفة نموذجية. تحقّق دائمًا من القرارات الرسمية مع مرشدك الأكاديمي." : "Prototype: answers come from sample records and a sample knowledge base. Always confirm official decisions with your academic advisor."}</p>
      </div>

      <Sheet open={!!source} onOpenChange={(o) => !o && setSource(null)}>
        <SheetContent className="w-full sm:max-w-md">
          {source && (
            <>
              <SheetHeader>
                <p className="text-xs font-semibold uppercase tracking-wider text-primary">{source.type}</p>
                <SheetTitle className="font-display text-xl">{source.title}</SheetTitle>
                <SheetDescription>{source.reference}</SheetDescription>
              </SheetHeader>
              <dl className="mt-2 grid grid-cols-2 gap-2 px-4 text-sm">
                {[["Program", source.program], ["Course code", source.courseCode], ["Level", source.level], ["Semester", source.semester], ["Section", source.section]].filter(([, v]) => v).map(([k, v]) => (
                  <div key={k as string} className="rounded-lg bg-muted px-3 py-2"><dt className="text-[11px] text-muted-foreground">{k}</dt><dd className="font-medium">{v}</dd></div>
                ))}
              </dl>
              <div className="mx-4 mt-4 rounded-xl border-s-4 border-s-primary bg-accent/50 p-4 text-sm leading-relaxed">“{source.passage}”</div>
              <p className="mx-4 mt-3 text-xs text-muted-foreground">Page numbers appear here when the original document provides them.</p>
            </>
          )}
        </SheetContent>
      </Sheet>
    </div>
  );
}

function IconBtn({ label, onClick, children }: { label: string; onClick: () => void; children: ReactNode }) {
  return <button onClick={onClick} title={label} aria-label={label} className="rounded-lg p-2 transition hover:bg-muted hover:text-foreground">{children}</button>;
}
