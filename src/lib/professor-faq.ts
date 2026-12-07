/** Anonymous sample questions only; replace with a faculty-scoped service later. */
export type CourseFaq = { id: string; course: string; topic: string; question: string; answer: string; asked: number; reviewed: boolean; status?: "pending" | "reviewed" | "declined"; instructorNote?: string };
export const PROFESSORS = [
  { id: "p1", name: "Dr. Sara Ahmed", courses: ["BCS301", "BCS302"] },
  { id: "p2", name: "Dr. Omar Hassan", courses: ["BCS203", "BCS201"] },
  { id: "p3", name: "Dr. Mariam Ali", courses: ["BDS301", "BDS302"] },
];
export const SAMPLE_FAQS: CourseFaq[] = [
  { id: "ml1", course: "BCS301", topic: "Concepts", question: "What is the difference between overfitting and underfitting?", answer: "Overfitting happens when a model learns training-set noise and performs poorly on unseen data. Underfitting happens when it is too simple to capture the underlying pattern. Compare training and validation performance, then adjust model complexity or regularization.", asked: 32, reviewed: true },
  { id: "ml2", course: "BCS301", topic: "Practical work", question: "Should I scale my data before training a model?", answer: "Scale features for distance-based models such as k-nearest neighbors and for gradient-based models. Fit the scaler only on the training set, then use it to transform validation and test data. Tree-based models generally do not require scaling.", asked: 24, reviewed: true },
  { id: "ml3", course: "BCS301", topic: "Concepts", question: "Why do we use cross-validation?", answer: "Cross-validation evaluates a model across several train-validation splits to give a more reliable estimate of performance. Use it on the training data for model selection, while keeping the final test set untouched.", asked: 19, reviewed: false },
  { id: "ml4", course: "BCS301", topic: "Assessment", question: "What should I include in my model evaluation report?", answer: "Include the dataset description, preprocessing steps, baseline model, validation strategy and appropriate evaluation metrics. Discuss errors and limitations. Confirm the specific submission requirements with your professor.", asked: 15, reviewed: false },
  { id: "dl1", course: "BCS302", topic: "Concepts", question: "How does backpropagation update neural network weights?", answer: "Backpropagation applies the chain rule to compute the loss gradient for each weight. An optimizer then uses these gradients to update the weights, aiming to reduce the loss.", asked: 21, reviewed: true },
  { id: "db1", course: "BCS203", topic: "Concepts", question: "What is the difference between INNER JOIN and LEFT JOIN?", answer: "INNER JOIN returns rows with a match in both tables. LEFT JOIN returns all rows from the left table, with NULL values on the right where no matching row exists.", asked: 28, reviewed: true },
  { id: "db2", course: "BCS203", topic: "Practical work", question: "How do I decide whether a table is in third normal form?", answer: "Identify candidate keys and functional dependencies. A table in third normal form has no non-key attribute transitively dependent on a candidate key through another non-key attribute.", asked: 17, reviewed: false },
  { id: "ds1", course: "BCS201", topic: "Concepts", question: "When should I use a stack instead of a queue?", answer: "Use a stack for last-in-first-out tasks such as undo operations and depth-first search. Use a queue for first-in-first-out tasks such as scheduling and breadth-first search.", asked: 18, reviewed: true },
  { id: "dv1", course: "BDS301", topic: "Practical work", question: "How should I handle missing values in my dataset?", answer: "Inspect the amount and pattern of missingness first. Depending on context, remove affected records or impute values. Avoid using test-set information when fitting an imputation strategy and document your choice.", asked: 25, reviewed: true },
  { id: "dv2", course: "BDS301", topic: "Concepts", question: "Which chart should I use to compare distributions?", answer: "Histograms show the shape of a distribution, while box plots are useful for comparing spread and outliers across groups. Choose consistent scales and clearly label the variables.", asked: 13, reviewed: false },
  { id: "si1", course: "BDS302", topic: "Concepts", question: "What does a confidence interval actually mean?", answer: "A confidence interval comes from a procedure that captures the true population parameter at the stated rate over repeated samples. It is not a probability statement about a fixed parameter after observing a particular interval.", asked: 22, reviewed: true },
];

type QuestionActivity = { course: string; question: string; answer: string; asked: number; topic: string };
type Review = { status: "pending" | "reviewed" | "declined"; answer?: string; instructorNote?: string };
const ACTIVITY_KEY = "semster.faq.activity";
const REVIEW_KEY = "semster.faq.reviews";
const normalizeQuestion = (question: string) => question.trim().replace(/\s+/g, " ").toLocaleLowerCase();
function readJson<T>(key: string, fallback: T): T {
  if (typeof window === "undefined") return fallback;
  try { return JSON.parse(localStorage.getItem(key) ?? "null") ?? fallback; } catch { return fallback; }
}

/** Track repeated student questions in this browser, scoped to a single course. */
export function trackCourseQuestion(course: string, question: string, answer: string) {
  if (typeof window === "undefined") return;
  const rows = readJson<QuestionActivity[]>(ACTIVITY_KEY, []);
  const normalized = normalizeQuestion(question);
  if (!normalized) return;
  const row = rows.find((item) => item.course === course && normalizeQuestion(item.question) === normalized);
  if (row) { row.asked += 1; if (answer.trim()) row.answer = answer; }
  else rows.push({ course, question: question.trim(), answer, asked: 1, topic: "Student questions" });
  localStorage.setItem(ACTIVITY_KEY, JSON.stringify(rows));
}

/** Returns course sample FAQs plus repeated questions and their instructor review state. */
export function getCourseFaqs(course: string): CourseFaq[] {
  const reviews = readJson<Record<string, Review>>(REVIEW_KEY, {});
  const samples = SAMPLE_FAQS.filter((faq) => faq.course === course).map((faq) => {
    const review = reviews[faq.id];
    return review ? { ...faq, answer: review.answer ?? faq.answer, reviewed: review.status === "reviewed", status: review.status, ...(typeof review.instructorNote === "string" ? { instructorNote: review.instructorNote } : {}) } : faq;
  });
  const activity = readJson<QuestionActivity[]>(ACTIVITY_KEY, [])
    .filter((item) => item.course === course && item.asked > 1)
    .map((item) => {
      const id = `student-${course}-${encodeURIComponent(normalizeQuestion(item.question))}`;
      const review = reviews[id];
      return { id, course, topic: item.topic, question: item.question, answer: review?.answer ?? item.answer, asked: item.asked, reviewed: review?.status === "reviewed", status: review?.status ?? "pending", ...(typeof review?.instructorNote === "string" ? { instructorNote: review.instructorNote } : {}) } satisfies CourseFaq;
    });
  return [...samples, ...activity];
}

export function reviewCourseFaq(id: string, review: Review) {
  if (typeof window === "undefined") return;
  const reviews = readJson<Record<string, Review>>(REVIEW_KEY, {});
  reviews[id] = review;
  localStorage.setItem(REVIEW_KEY, JSON.stringify(reviews));
}
export function filterFaqs(rows: CourseFaq[], course: string, query = "", topic = "All topics", status = "all") {
  const term = query.trim().toLowerCase();
  return rows.filter((row) => row.course === course && (topic === "All topics" || row.topic === topic) && (status === "all" || (status === "reviewed" ? row.reviewed : !row.reviewed)) && `${row.question} ${row.answer}`.toLowerCase().includes(term)).sort((a, b) => b.asked - a.asked);
}
