/**
 * PROTOTYPE DATA — sample records for visual prototyping only.
 * In production these come from the FastAPI backend (student DB + ChromaDB knowledge base).
 */

export type ProgramId = "ds" | "iot" | "mi";
export type Course = {
  code: string;
  en: string;
  ar: string;
  credits: number;
  level: number;
  semester: number;
  programs: ProgramId[];
  description: string;
  prerequisites: string[];
};

export const PROGRAMS: Record<ProgramId, { en: string; ar: string; short: string }> = {
  ds: { en: "Data Science", ar: "علم البيانات", short: "DS" },
  iot: { en: "Internet of Things & Big Data Analytics", ar: "إنترنت الأشياء وتحليل البيانات الضخمة", short: "IoT" },
  mi: { en: "Machine Intelligence", ar: "ذكاء الآلة", short: "MI" },
};

const ALL: ProgramId[] = ["ds", "iot", "mi"];
const c = (code: string, en: string, ar: string, credits: number, level: number, semester: number, programs: ProgramId[], description: string, prerequisites: string[] = []): Course =>
  ({ code, en, ar, credits, level, semester, programs, description, prerequisites });

export const COURSES: Course[] = [
  c("BCS101", "Introduction to Computer Science", "مقدمة في علوم الحاسب", 3, 1, 1, ALL, "Foundations of computing, problem solving, algorithms and basic programming concepts."),
  c("BMA101", "Calculus I", "التفاضل والتكامل 1", 3, 1, 1, ALL, "Limits, derivatives, and integrals of single-variable functions with applications."),
  c("BHU101", "Technical English", "اللغة الإنجليزية التقنية", 2, 1, 1, ALL, "Academic and technical writing, reading and presentation skills."),
  c("BCS102", "Structured Programming", "البرمجة الهيكلية", 3, 1, 2, ALL, "Programming in Python: control flow, functions, data structures and file I/O.", ["BCS101"]),
  c("BMA102", "Linear Algebra", "الجبر الخطي", 3, 1, 2, ALL, "Vectors, matrices, linear transformations, eigenvalues and decompositions.", ["BMA101"]),
  c("BMA103", "Discrete Mathematics", "الرياضيات المتقطعة", 3, 1, 2, ALL, "Logic, sets, combinatorics, graphs and proof techniques."),
  c("BCS201", "Data Structures", "هياكل البيانات", 3, 2, 1, ALL, "Lists, stacks, queues, trees, heaps, hashing and complexity analysis.", ["BCS102"]),
  c("BST201", "Probability & Statistics", "الاحتمالات والإحصاء", 3, 2, 1, ALL, "Probability theory, random variables, distributions, estimation and hypothesis testing.", ["BMA101"]),
  c("BCS202", "Object-Oriented Programming", "البرمجة الشيئية", 3, 2, 1, ALL, "Classes, inheritance, polymorphism and design principles.", ["BCS102"]),
  c("BCS203", "Database Systems", "نظم قواعد البيانات", 3, 2, 2, ALL, "Relational model, SQL, normalization and transaction processing.", ["BCS201"]),
  c("BCS204", "Algorithms", "الخوارزميات", 3, 2, 2, ALL, "Algorithm design paradigms: divide & conquer, greedy, dynamic programming, graphs.", ["BCS201", "BMA103"]),
  c("BCS205", "Computer Networks", "شبكات الحاسب", 3, 2, 2, ALL, "Network layers, protocols, TCP/IP, routing and network security basics."),
  // Data Science
  c("BCS301", "Machine Learning", "تعلم الآلة", 3, 3, 1, ["ds", "mi"], "Supervised and unsupervised learning, model evaluation, regularization and ensembles.", ["BST201", "BMA102"]),
  c("BDS301", "Data Wrangling & Visualization", "معالجة البيانات وتصويرها", 3, 3, 1, ["ds"], "Cleaning, transforming and visualizing data with pandas and modern plotting tools.", ["BCS203"]),
  c("BDS302", "Statistical Inference", "الاستدلال الإحصائي", 3, 3, 1, ["ds"], "Bayesian and frequentist inference, resampling and experimental design.", ["BST201"]),
  c("BDS303", "Big Data Platforms", "منصات البيانات الضخمة", 3, 3, 2, ["ds", "iot"], "Distributed storage and processing with Hadoop, Spark and cloud data lakes.", ["BCS203"]),
  c("BDS304", "Data Mining", "التنقيب في البيانات", 3, 3, 2, ["ds"], "Association rules, clustering, classification and anomaly detection.", ["BCS301"]),
  c("BCS302", "Deep Learning", "التعلم العميق", 3, 3, 2, ["ds", "mi"], "Neural networks, CNNs, RNNs, transformers and training at scale.", ["BCS301"]),
  c("BDS401", "Natural Language Processing", "معالجة اللغات الطبيعية", 3, 4, 1, ["ds", "mi"], "Text representation, language models, and modern NLP pipelines including Arabic NLP.", ["BCS302"]),
  c("BDS402", "Data Ethics & Governance", "أخلاقيات البيانات وحوكمتها", 2, 4, 1, ["ds"], "Privacy, fairness, regulation and responsible data practice."),
  c("BDS403", "Graduation Project I", "مشروع التخرج 1", 3, 4, 1, ["ds"], "Problem definition, literature review and system design for the capstone.", ["BCS301"]),
  c("BDS404", "Time Series Analysis", "تحليل السلاسل الزمنية", 3, 4, 2, ["ds", "iot"], "Forecasting, ARIMA, state-space and deep sequence models.", ["BDS302"]),
  c("BDS405", "Graduation Project II", "مشروع التخرج 2", 3, 4, 2, ["ds"], "Implementation, evaluation and defense of the capstone project.", ["BDS403"]),
  // IoT
  c("BIO301", "Embedded Systems", "النظم المدمجة", 3, 3, 1, ["iot"], "Microcontrollers, sensors, actuators and real-time programming.", ["BCS205"]),
  c("BIO302", "IoT Architectures", "معماريات إنترنت الأشياء", 3, 3, 1, ["iot"], "Edge, fog and cloud architectures; MQTT, CoAP and device management.", ["BCS205"]),
  c("BIO303", "Stream Processing", "معالجة البيانات المتدفقة", 3, 3, 2, ["iot"], "Real-time analytics with Kafka, Flink and windowed computation.", ["BDS303"]),
  c("BIO401", "IoT Security", "أمن إنترنت الأشياء", 3, 4, 1, ["iot"], "Threat models, secure boot, lightweight cryptography and device hardening.", ["BIO302"]),
  c("BIO402", "Graduation Project", "مشروع التخرج", 6, 4, 2, ["iot"], "End-to-end IoT and big-data capstone.", ["BIO302"]),
  // MI
  c("BMI301", "Artificial Intelligence", "الذكاء الاصطناعي", 3, 3, 1, ["mi"], "Search, knowledge representation, planning and reasoning under uncertainty.", ["BCS204"]),
  c("BMI302", "Computer Vision", "الرؤية بالحاسب", 3, 3, 2, ["mi"], "Image formation, features, detection, segmentation and deep vision models.", ["BCS301"]),
  c("BMI401", "Reinforcement Learning", "التعلم المعزز", 3, 4, 1, ["mi"], "MDPs, dynamic programming, Q-learning and policy-gradient methods.", ["BCS302"]),
  c("BMI402", "Robotics & Autonomous Systems", "الروبوتات والأنظمة الذاتية", 3, 4, 2, ["mi"], "Kinematics, perception, localization and motion planning.", ["BMI301"]),
];

export const courseByCode = (code: string) => COURSES.find((x) => x.code.toLowerCase() === code.toLowerCase());
export const planFor = (p: ProgramId) => COURSES.filter((x) => x.programs.includes(p));

/** Sample authenticated student record (prototype). */
export type CourseRecord = { code: string; grade?: string; points?: number; term: string };
export const STUDENT = {
  id: "20210001",
  firstName: "Ahmed",
  fullName: "Ahmed Hassan Mostafa",
  fullNameAr: "أحمد حسن مصطفى",
  program: "ds" as ProgramId,
  faculty: "Faculty of Computers & Artificial Intelligence",
  level: 3,
  currentSemester: 1,
  academicYear: "2026 / 2027",
  status: "Active — Regular",
  standing: "Good Standing",
  totalRequiredCredits: 136,
  completed: [
    { code: "BCS101", grade: "A", points: 4.0, term: "L1 · S1" },
    { code: "BMA101", grade: "B+", points: 3.3, term: "L1 · S1" },
    { code: "BHU101", grade: "A-", points: 3.7, term: "L1 · S1" },
    { code: "BCS102", grade: "A", points: 4.0, term: "L1 · S2" },
    { code: "BMA102", grade: "B", points: 3.0, term: "L1 · S2" },
    { code: "BMA103", grade: "B+", points: 3.3, term: "L1 · S2" },
    { code: "BCS201", grade: "A-", points: 3.7, term: "L2 · S1" },
    { code: "BST201", grade: "A", points: 4.0, term: "L2 · S1" },
    { code: "BCS202", grade: "B+", points: 3.3, term: "L2 · S1" },
    { code: "BCS203", grade: "A", points: 4.0, term: "L2 · S2" },
    { code: "BCS204", grade: "A-", points: 3.7, term: "L2 · S2" },
    { code: "BCS205", grade: "B+", points: 3.3, term: "L2 · S2" },
  ] as CourseRecord[],
  current: ["BCS301", "BDS301", "BDS302"],
};

export const TERMS = [
  { key: "L1 · S1", label: "Level 1 · Semester 1" },
  { key: "L1 · S2", label: "Level 1 · Semester 2" },
  { key: "L2 · S1", label: "Level 2 · Semester 1" },
  { key: "L2 · S2", label: "Level 2 · Semester 2" },
];

export function studentStats() {
  const done = STUDENT.completed.map((r) => ({ ...r, course: courseByCode(r.code)! }));
  const completedCredits = done.reduce((s, r) => s + r.course.credits, 0);
  const qp = done.reduce((s, r) => s + (r.points ?? 0) * r.course.credits, 0);
  const gpa = completedCredits ? qp / completedCredits : 0;
  const plan = planFor(STUDENT.program);
  const remainingCourses = plan.filter((x) => !STUDENT.completed.some((r) => r.code === x.code));
  const terms = TERMS.map((t) => {
    const rs = done.filter((r) => r.term === t.key);
    const cr = rs.reduce((s, r) => s + r.course.credits, 0);
    const p = rs.reduce((s, r) => s + (r.points ?? 0) * r.course.credits, 0);
    return { ...t, short: t.key, credits: cr, gpa: cr ? +(p / cr).toFixed(2) : 0, courses: rs };
  });
  let cum = 0, cumQ = 0;
  const cumulative = terms.map((t) => { cum += t.credits; cumQ += t.gpa * t.credits; return { term: t.short, gpa: t.gpa, cgpa: +(cumQ / cum).toFixed(2), credits: cum }; });
  return {
    gpa: +gpa.toFixed(2),
    completedCredits,
    remainingCredits: STUDENT.totalRequiredCredits - completedCredits,
    completedCourses: done.length,
    currentCourses: STUDENT.current.map((code) => courseByCode(code)!),
    registeredTotal: done.length + STUDENT.current.length,
    remainingCourses,
    progress: Math.round((completedCredits / STUDENT.totalRequiredCredits) * 100),
    done,
    terms,
    cumulative,
  };
}

export type CourseState = "completed" | "current" | "upcoming";
export const courseState = (code: string): CourseState =>
  STUDENT.completed.some((r) => r.code === code) ? "completed" : STUDENT.current.includes(code) ? "current" : "upcoming";

/** Prototype regulation passages (to be replaced by ChromaDB retrieval). */
export const REGULATIONS = [
  { id: "reg-gpa", title: "Academic Regulations — Article 14", section: "Academic Standing", text: "A student is placed on academic probation if their cumulative GPA falls below 2.0. Graduation requires a minimum cumulative GPA of 2.0 out of 4.0." },
  { id: "reg-load", title: "Academic Regulations — Article 9", section: "Course Registration", text: "The regular load is 18 credit hours per semester. Students in good standing with a CGPA of 3.0 or higher may register up to 21 credit hours." },
  { id: "reg-grad", title: "Academic Regulations — Article 20", section: "Graduation Requirements", text: "The bachelor's degree is awarded upon successful completion of 136 credit hours including university, faculty and program requirements, and a graduation project." },
];
