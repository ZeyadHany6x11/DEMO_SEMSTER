import { usePrefs } from "./semster-store";

const dict = {
  dashboard: ["Dashboard", "لوحة التحكم"],
  assistant: ["SEMSTER AI", "مساعد سمستر"],
  plans: ["Study Plans", "الخطط الدراسية"],
  progress: ["My Progress", "تقدمي الأكاديمي"],
  courses: ["Courses", "المقررات"],
  professorFaq: ["Professor FAQs", "أسئلة المقررات للأساتذة"],
  settings: ["Settings", "الإعدادات"],
  newChat: ["New conversation", "محادثة جديدة"],
  search: ["Search conversations", "ابحث في المحادثات"],
  saved: ["Saved", "المحفوظة"],
  recent: ["Recent", "الأخيرة"],
  welcome: ["Welcome back", "مرحبًا بعودتك"],
  logout: ["Log out", "تسجيل الخروج"],
} as const;

export type TKey = keyof typeof dict;
export function useT() {
  const { lang } = usePrefs();
  return (k: TKey) => dict[k][lang === "ar" ? 1 : 0];
}
export function useIsArabic() { return usePrefs().lang === "ar"; }
