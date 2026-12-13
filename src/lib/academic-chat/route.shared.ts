export type EvalRoute = "structured" | "hybrid" | "agentic" | "student_record" | "none";

const ARABIC = /[\u0600-\u06ff]/u;
const PRIVATE_REQUEST =
  /\b(other|another)\s+student(?:'s|s)?\b|(?:بيانات|درجات|معدل)\s+(?:طالب|طالبة)\s+آخر|رقم\s+طالب\s+آخر/iu;
const MISSING =
  /\b(tuition|fees?|costs?|exam date|final exam .*scheduled|timetable date|exam timetable)\b|مصروفات|رسوم|موعد الامتحان|جدول الامتحانات/iu;
const MULTISTEP =
  /\b(can i take|should i take|next term|next semester|based on (?:my|the courses)|eligible|recommend|plan my courses)\b|هل يمكنني|ماذا أسجل|ماذا اسجل|الفصل القادم|الترم القادم|بناءً? على (?:موادي|سجلي)|ارشح|رشح لي/iu;
const RECORD =
  /\b(my|mine|i have|i passed|i failed|for me|remaining for me|am i|am i enrolled|my gpa|my grades|my current academic status|my record)\b|لي\b|عندي|رسبت|نجحت|مقرراتي|موادي|المواد المتبقية|المقررات المتبقية|حالتي الأكاديمية|حالتي الاكاديمية|سجلي الأكاديمي|سجلي الاكاديمي|معدلي/iu;
const DESCRIBE =
  /\b(describe|what does .* teach|what is covered|explain|overview|focus on|about the|course content|topics covered)\b|اشرح|وصف|ما محتوى|ماذا يدرس|نبذة|عن مقرر|بنتعلم|نتعلم|بيتدرس/iu;

export function detectLanguage(text: string): "en" | "ar" {
  return ARABIC.test(text) ? "ar" : "en";
}

export function classifyRoute(text: string): EvalRoute {
  if (PRIVATE_REQUEST.test(text) || MISSING.test(text)) return "none";
  if (MULTISTEP.test(text)) return "agentic";
  if (RECORD.test(text)) return "student_record";
  if (DESCRIBE.test(text)) return "hybrid";
  return "structured";
}
