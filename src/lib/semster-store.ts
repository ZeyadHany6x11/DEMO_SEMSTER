import { useSyncExternalStore } from "react";

/* Browser-safe UI state. Authentication secrets remain in an HTTP-only cookie. */

export type Source = {
  id: string;
  title: string;
  type: "Course Catalog" | "Study Plan" | "Regulations" | "Student Record";
  program?: string;
  courseCode?: string;
  level?: number;
  semester?: number;
  section?: string;
  passage: string;
  reference: string;
};
export type Basis = "record" | "documents" | "both" | "none";
export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  text: string;
  sources?: Source[];
  basis?: Basis;
  saved?: boolean;
  feedback?: "up" | "down";
};
export type Thread = {
  id: string;
  title: string;
  updatedAt: number;
  saved?: boolean;
  courseCode?: string;
  messages: ChatMessage[];
};
export type Prefs = {
  lang: "en" | "ar";
  theme: "light" | "dark";
  notifications: { email: boolean; deadlines: boolean; grades: boolean };
  shareHistory: boolean;
};

const K = { session: "semster.session", threads: "semster.threads", prefs: "semster.prefs" };
export type LocalSession = {
  id: string;
  guest?: boolean;
  guestId?: string;
  displayName?: string;
  displayNameAr?: string;
  programId?: string;
  programName?: string;
  programNameAr?: string;
  academicStatus?: "active" | "academic_probation" | "graduated";
  currentLevel?: number | null;
  currentSemester?: number | null;
  gpa?: number | null;
};
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());
const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => listeners.delete(l);
};

const cache: Record<string, { raw: string | null; val: unknown }> = {};
function read<T>(key: string, fallback: T): T {
  if (typeof window === "undefined") return fallback;
  const raw = localStorage.getItem(key);
  if (cache[key] && cache[key].raw === raw) return cache[key].val as T;
  let val: T = fallback;
  try {
    if (raw) val = JSON.parse(raw);
    if (key === K.session && val && typeof val === "object" && "token" in val) {
      const safeSession = { ...(val as unknown as Record<string, unknown>) };
      delete safeSession["token"];
      val = safeSession as T;
      localStorage.setItem(key, JSON.stringify(val));
    }
  } catch {
    /* ignore malformed local state */
  }
  cache[key] = { raw, val };
  return val;
}
function write(key: string, v: unknown) {
  localStorage.setItem(key, JSON.stringify(v));
  emit();
}

const EMPTY: Thread[] = [];
const DEFAULT_PREFS: Prefs = {
  lang: "en",
  theme: "light",
  notifications: { email: true, deadlines: true, grades: true },
  shareHistory: false,
};

export const useSession = () =>
  useSyncExternalStore(
    subscribe,
    () => read<LocalSession | null>(K.session, null),
    () => undefined as LocalSession | null | undefined,
  );
export const getSession = () => read<LocalSession | null>(K.session, null);
export const useIsGuest = () => !!useSession()?.guest;
export const signInGuest = () => {
  const guestId =
    globalThis.crypto?.randomUUID?.() ??
    "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/gu, (char) => {
      const value = (Math.random() * 16) | 0;
      return (char === "x" ? value : (value & 0x3) | 0x8).toString(16);
    });
  write(K.session, { id: "guest", guest: true, guestId });
};
export const signIn = (session: LocalSession) => {
  write(K.session, session);
};
export const signOut = () => {
  const current = getSession();
  if (current && !current.guest && typeof window !== "undefined") {
    void fetch("/api/academic/auth/logout", { method: "POST", credentials: "include" }).catch(
      () => undefined,
    );
  }
  localStorage.removeItem(K.session);
  emit();
};

export const useThreads = () =>
  useSyncExternalStore(
    subscribe,
    () => read<Thread[]>(K.threads, EMPTY),
    () => EMPTY,
  );
export const getThreads = () => read<Thread[]>(K.threads, EMPTY);
export const saveThreads = (fn: (t: Thread[]) => Thread[]) => write(K.threads, fn(getThreads()));
export const upsertThread = (t: Thread) =>
  saveThreads((all) => [t, ...all.filter((x) => x.id !== t.id)]);
export const patchThread = (id: string, p: Partial<Thread>) =>
  saveThreads((all) => all.map((x) => (x.id === id ? { ...x, ...p } : x)));
export const deleteThread = (id: string) => saveThreads((all) => all.filter((x) => x.id !== id));

export const usePrefs = () =>
  useSyncExternalStore(
    subscribe,
    () => read<Prefs>(K.prefs, DEFAULT_PREFS),
    () => DEFAULT_PREFS,
  );
export const setPrefs = (p: Partial<Prefs>) =>
  write(K.prefs, { ...read<Prefs>(K.prefs, DEFAULT_PREFS), ...p });

export const uid = () =>
  Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);
