import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useEffect, useState, type FormEvent } from "react";
import {
  AlertCircle,
  BookOpenCheck,
  Eye,
  EyeOff,
  IdCard,
  Loader2,
  Lock,
  Quote,
  ShieldCheck,
  UserRound,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Logo, LogoMark } from "@/components/semster/Logo";
import { signIn, signInGuest, useSession, usePrefs } from "@/lib/semster-store";
import { changeStudentPassword, loginStudent, type StudentAuthResponse } from "@/lib/academic-api";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "Sign in — SEMSTER" },
      { name: "description", content: "Sign in to your SEMSTER academic dashboard." },
    ],
  }),
  component: Login,
});

function Login() {
  const navigate = useNavigate();
  const session = useSession();
  const ar = usePrefs().lang === "ar";
  const tx = (en: string, arabic: string) => (ar ? arabic : en);
  const [id, setId] = useState("");
  const [password, setPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showNewPassword, setShowNewPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [step, setStep] = useState<"login" | "change">("login");
  const [pendingLogin, setPendingLogin] = useState<StudentAuthResponse | null>(null);

  useEffect(() => {
    if (session?.guest) navigate({ to: "/chat" });
    else if (session) navigate({ to: "/dashboard" });
  }, [session, navigate]);

  const finishSignIn = (result: StudentAuthResponse) => {
    signIn({
      id: result.student.student_id,
      displayName: result.student.display_name,
      displayNameAr: result.student.display_name_ar,
      programId: result.student.program_id,
      programName: result.student.program_name,
      programNameAr: result.student.program_name_ar,
      academicStatus: result.student.academic_status,
      currentLevel: result.student.current_level,
      currentSemester: result.student.current_semester,
      gpa: result.student.gpa,
    });
    toast.success(
      tx(`Welcome, ${result.student.display_name}`, `أهلًا ${result.student.display_name_ar}`),
    );
    navigate({ to: "/dashboard" });
  };

  const submitLogin = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");
    if (!id.trim() || !password) {
      setError(tx("Enter your student ID and password.", "أدخل الرقم الجامعي وكلمة المرور."));
      return;
    }
    setLoading(true);
    try {
      const result = await loginStudent(id.trim(), password);
      if (result.must_change_password) {
        setPendingLogin(result);
        setStep("change");
      } else {
        finishSignIn(result);
      }
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : tx("Sign-in failed. Try again.", "تعذر تسجيل الدخول. حاول مرة أخرى."),
      );
    } finally {
      setLoading(false);
    }
  };

  const submitPasswordChange = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");
    if (!pendingLogin)
      return setError(tx("Sign in again to continue.", "سجّل الدخول مرة أخرى للمتابعة."));
    if (newPassword.length < 8)
      return setError(tx("Use at least 8 characters.", "استخدم ٨ أحرف على الأقل."));
    if (newPassword === id.trim())
      return setError(
        tx(
          "Choose a password different from your student ID.",
          "اختر كلمة مرور مختلفة عن رقمك الجامعي.",
        ),
      );
    if (newPassword !== confirmPassword)
      return setError(tx("The passwords do not match.", "كلمتا المرور غير متطابقتين."));
    setLoading(true);
    try {
      const result = await changeStudentPassword(password, newPassword);
      finishSignIn(result);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : tx("Could not update the password.", "تعذر تحديث كلمة المرور."),
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div dir={ar ? "rtl" : "ltr"} className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <section className="relative flex flex-col overflow-hidden bg-navy px-6 py-8 text-navy-foreground sm:px-10 lg:py-10 xl:px-12">
        <Logo light />
        <div className="my-10 grid flex-1 grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] items-center gap-4 xl:gap-6">
          <div className="min-w-0">
            <p className="mb-4 flex items-center gap-2 text-xs font-medium text-cyan">
              <span className="h-1.5 w-1.5 rounded-full bg-cyan animate-pulse" />
              {tx("Your academic companion", "مساعدك الأكاديمي")}
            </p>
            <h1 className="text-2xl font-bold leading-[1.3] sm:text-4xl">
              {tx("Your University. Your Progress.", "جامعتك. تقدمك.")}
              <br />
              <span className="text-brand">{tx("Your SEMSTER.", "سمستر معك.")}</span>
            </h1>
            <p className="mt-5 max-w-md text-sm leading-7 text-navy-foreground/80">
              {tx(
                "Sign in to see your program, academic standing, courses and study-plan progress.",
                "سجّل الدخول لمتابعة برنامجك وحالتك الأكاديمية ومقرراتك وتقدمك في الخطة الدراسية.",
              )}
            </p>
          </div>
          <div className="mx-auto aspect-square w-full max-w-[230px] overflow-hidden rounded-[2rem] border border-white/10 bg-white/5 shadow-glow">
            <img
              src="/semster-logo.png"
              alt="SEMSTER AI Academic Assistant — مساعدك الأكاديمي الذكي"
              className="h-full w-full object-contain"
            />
          </div>
        </div>
        <div className="border-t border-navy-foreground/15 pt-5">
          <div className="flex items-center gap-2 text-xs text-cyan">
            <BookOpenCheck className="h-3.5 w-3.5" />
            {tx("Connected to your academic record", "مرتبط بسجلك الأكاديمي")}
          </div>
          <p className="mt-2 text-sm text-navy-foreground/75">
            {tx(
              "Your first sign-in uses your student ID as both username and password.",
              "في أول تسجيل دخول، استخدم رقمك الجامعي اسمًا للمستخدم وكلمة مرور.",
            )}
          </p>
        </div>
      </section>

      <section className="flex items-center justify-center px-5 py-10 sm:px-10">
        <div className="w-full max-w-md animate-fade-up">
          <div className="mb-8 flex items-center gap-3 rounded-2xl border bg-card p-3 shadow-soft">
            <div className="grid h-11 w-11 place-items-center rounded-xl bg-navy">
              <LogoMark className="h-7 w-7" />
            </div>
            <div>
              <p className="text-sm font-semibold">Menoufia National University</p>
              <p className="text-xs text-muted-foreground">
                {tx("Student Portal", "بوابة الطالب")}
              </p>
            </div>
          </div>

          {step === "login" ? (
            <>
              <h2 className="text-3xl font-bold">{tx("Sign in", "تسجيل الدخول")}</h2>
              <p className="mt-1.5 text-muted-foreground">
                {tx("Use your university student ID.", "استخدم رقمك الجامعي للدخول.")}
              </p>
              <form onSubmit={submitLogin} className="mt-8 space-y-4">
                <Field icon={IdCard} label={tx("Student ID", "الرقم الجامعي")}>
                  <input
                    value={id}
                    onChange={(event) => setId(event.target.value)}
                    autoCapitalize="characters"
                    autoComplete="username"
                    placeholder="SYN-DS-001"
                    className="w-full bg-transparent outline-none"
                  />
                </Field>
                <Field icon={Lock} label={tx("Password", "كلمة المرور")}>
                  <input
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    type={showPassword ? "text" : "password"}
                    autoComplete="current-password"
                    placeholder={tx("Enter your password", "أدخل كلمة المرور")}
                    className="w-full bg-transparent outline-none"
                  />
                  <Button
                    size="icon"
                    variant="ghost"
                    type="button"
                    onClick={() => setShowPassword((value) => !value)}
                    aria-label={
                      showPassword
                        ? tx("Hide password", "إخفاء كلمة المرور")
                        : tx("Show password", "إظهار كلمة المرور")
                    }
                  >
                    {showPassword ? <EyeOff /> : <Eye />}
                  </Button>
                </Field>
                {error && <ErrorBox msg={error} />}
                <SubmitBtn loading={loading} label={tx("Sign in", "تسجيل الدخول")} />
              </form>

              <div className="mt-6 rounded-xl border border-info/25 bg-info-soft/40 p-4 text-sm">
                <p className="font-semibold">{tx("First time here?", "أول مرة تستخدم البوابة؟")}</p>
                <p className="mt-1 text-muted-foreground">
                  {tx(
                    "Enter your student ID in both fields. You will set a new password before your dashboard opens.",
                    "أدخل رقمك الجامعي في الحقلين. ستختار كلمة مرور جديدة قبل فتح لوحة التحكم.",
                  )}
                </p>
                <p className="mt-3 text-xs text-muted-foreground">
                  {tx("Sample IDs:", "أرقام تجريبية:")} <code>SYN-DS-001</code>,{" "}
                  <code>SYN-DS-004</code>, <code>SYN-MI-007</code>, <code>SYN-IOT-003</code>
                </p>
              </div>
              <div className="my-5 flex items-center gap-3 text-xs text-muted-foreground">
                <span className="h-px flex-1 bg-border" />
                {tx("or", "أو")}
                <span className="h-px flex-1 bg-border" />
              </div>
              <Button
                type="button"
                variant="outline"
                onClick={() => {
                  signInGuest();
                  toast.success(tx("Guest access is ready.", "تم تفعيل دخول الزائر."));
                  navigate({ to: "/chat" });
                }}
                className="flex h-12 w-full items-center justify-center gap-2 rounded-xl font-semibold"
              >
                <UserRound className="h-4 w-4" />
                {tx("Continue as guest", "المتابعة كزائر")}
              </Button>
            </>
          ) : (
            <>
              <div className="mb-3 grid h-12 w-12 place-items-center rounded-2xl bg-info-soft text-info">
                <ShieldCheck className="h-6 w-6" />
              </div>
              <h2 className="text-3xl font-bold">
                {tx("Choose a new password", "اختر كلمة مرور جديدة")}
              </h2>
              <p className="mt-2 text-muted-foreground">
                {tx("Welcome", "أهلًا")} {pendingLogin?.student.display_name}.{" "}
                {tx(
                  "Change the temporary password to continue.",
                  "غيّر كلمة المرور المؤقتة للمتابعة.",
                )}
              </p>
              <form onSubmit={submitPasswordChange} className="mt-8 space-y-4">
                <Field icon={Lock} label={tx("New password", "كلمة المرور الجديدة")}>
                  <input
                    value={newPassword}
                    onChange={(event) => setNewPassword(event.target.value)}
                    type={showNewPassword ? "text" : "password"}
                    autoComplete="new-password"
                    className="w-full bg-transparent outline-none"
                  />
                  <Button
                    size="icon"
                    variant="ghost"
                    type="button"
                    onClick={() => setShowNewPassword((value) => !value)}
                    aria-label={
                      showNewPassword
                        ? tx("Hide new password", "إخفاء كلمة المرور الجديدة")
                        : tx("Show new password", "إظهار كلمة المرور الجديدة")
                    }
                  >
                    {showNewPassword ? <EyeOff /> : <Eye />}
                  </Button>
                </Field>
                <Field icon={Lock} label={tx("Confirm new password", "تأكيد كلمة المرور الجديدة")}>
                  <input
                    value={confirmPassword}
                    onChange={(event) => setConfirmPassword(event.target.value)}
                    type={showConfirmPassword ? "text" : "password"}
                    autoComplete="new-password"
                    className="w-full bg-transparent outline-none"
                  />
                  <Button
                    size="icon"
                    variant="ghost"
                    type="button"
                    onClick={() => setShowConfirmPassword((value) => !value)}
                    aria-label={
                      showConfirmPassword
                        ? tx("Hide password", "إخفاء كلمة المرور")
                        : tx("Show password", "إظهار كلمة المرور")
                    }
                  >
                    {showConfirmPassword ? <EyeOff /> : <Eye />}
                  </Button>
                </Field>
                <p className="text-xs text-muted-foreground">
                  {tx(
                    "Use at least 8 characters and do not reuse your student ID.",
                    "استخدم ٨ أحرف على الأقل ولا تستخدم رقمك الجامعي ككلمة مرور.",
                  )}
                </p>
                {error && <ErrorBox msg={error} />}
                <SubmitBtn
                  loading={loading}
                  label={tx("Save password and continue", "حفظ كلمة المرور والمتابعة")}
                />
              </form>
            </>
          )}
          <p className="mt-10 flex items-center gap-2 text-xs text-muted-foreground">
            <Quote className="h-3 w-3" />
            {tx(
              "Synthetic student accounts for project testing.",
              "حسابات طلاب تجريبية لاختبار المشروع.",
            )}
          </p>
        </div>
      </section>
    </div>
  );
}

function Field({
  icon: Icon,
  label,
  children,
}: {
  icon: typeof Lock;
  label: string;
  children: React.ReactNode;
}) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm font-medium">{label}</span>
      <span className="flex items-center gap-3 rounded-xl border bg-card px-4 py-3 shadow-soft transition focus-within:border-primary focus-within:ring-4 focus-within:ring-primary/15">
        <Icon className="h-4 w-4 shrink-0 text-muted-foreground" />
        {children}
      </span>
    </label>
  );
}

function ErrorBox({ msg }: { msg: string }) {
  return (
    <div
      role="alert"
      className="flex items-center gap-2 rounded-xl border border-destructive/30 bg-destructive/10 px-3 py-2.5 text-sm text-destructive"
    >
      <AlertCircle className="h-4 w-4 shrink-0" />
      {msg}
    </div>
  );
}

function SubmitBtn({ loading, label }: { loading: boolean; label: string }) {
  return (
    <Button
      type="submit"
      disabled={loading}
      className="flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-navy py-3.5 font-semibold text-navy-foreground shadow-glow transition hover:bg-navy/90 disabled:opacity-80"
    >
      {loading ? (
        <>
          <Loader2 className="h-4 w-4 animate-spin" />
          Authenticating…
        </>
      ) : (
        label
      )}
    </Button>
  );
}
