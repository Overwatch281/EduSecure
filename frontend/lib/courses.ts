export type Progress = { done: number; total: number; percent: number };

export type Resource = {
  id: number;
  section: number;
  kind: "FILE" | "LINK" | "PAGE";
  kind_label: string;
  title: string;
  description: string;
  body: string;
  url: string;
  original_name: string;
  content_type: string;
  size: number;
  is_visible: boolean;
  completed: boolean | null;
};

export type Submission = {
  id: number;
  assignment: number;
  student: number;
  student_name: string;
  text: string;
  has_file: boolean;
  original_name: string;
  size: number;
  submitted_at: string;
  is_late: boolean;
  score: string | null;
  max_score: string;
  feedback: string;
  graded_at: string | null;
};

export type Assignment = {
  id: number;
  section: number;
  course: number;
  title: string;
  instructions: string;
  due_at: string;
  allow_late: boolean;
  max_score: string;
  in_grades: GradesInfo | null;
  is_visible: boolean;
  is_open: boolean;
  my_submission: Submission | null;
  stats: { submitted: number; graded: number; students: number } | null;
};

export type QuizState = {
  attempts_used: number;
  attempts_left: number | null;
  best_score: string | null;
  in_progress: number | null;
  last_attempt: number | null;
};

export type Quiz = {
  id: number;
  section: number;
  course: number;
  title: string;
  description: string;
  opens_at: string | null;
  closes_at: string | null;
  time_limit_minutes: number | null;
  max_attempts: number;
  shuffle_questions: boolean;
  show_answers: boolean;
  max_score: string;
  in_grades: GradesInfo | null;
  is_visible: boolean;
  is_open: boolean;
  question_count: number;
  my_state: QuizState | null;
  stats: { students_done: number; attempts: number } | null;
};

export type AttemptQuestion = {
  id: number;
  number: number;
  kind: "SINGLE" | "MULTIPLE" | "TRUE_FALSE" | "SHORT";
  text: string;
  points: string;
  choices: { id: number; text: string }[];
  correct?: (number | string)[];
  earned?: string;
  explanation?: string;
};

export type Attempt = {
  id: number;
  quiz: number;
  quiz_title: string;
  course: number;
  student_name: string;
  started_at: string;
  deadline: string | null;
  submitted_at: string | null;
  expired: boolean;
  points: string | null;
  max_points: string | null;
  score: string | null;
  max_score: string;
  answers: Record<string, number[] | string>;
  questions: AttemptQuestion[];
};

export type Section = {
  id: number;
  title: string;
  summary: string;
  is_visible: boolean;
  resources: Resource[];
  assignments: Assignment[];
  quizzes: Quiz[];
};

export type Course = {
  id: number;
  school_class: number;
  class_name: string;
  subject: number;
  subject_name: string;
  teacher: number | null;
  teacher_name: string | null;
  teacher_user: number | null;
  discussion_count: number;
  title: string;
  summary: string;
  is_published: boolean;
  can_edit: boolean;
  progress: Progress | null;
  children_progress: (Progress & { name: string })[] | null;
  updated_at: string;
};

export type CourseDetail = Course & { sections: Section[] };

export function fileSize(bytes: number) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} Ko`;
  return `${(bytes / (1024 * 1024)).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} Mo`;
}

export function fmtDateTime(value: string) {
  return new Date(value).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" });
}

export function fmtScore(value: string | null) {
  return value === null ? "—" : Number(value).toLocaleString("fr-FR");
}

/** Statut d'un devoir vu par l'élève. */
export function submissionStatus(a: Assignment): { label: string; tone: "success" | "warning" | "danger" | "info" } {
  const s = a.my_submission;
  if (s?.graded_at)
    return {
      label: s.score !== null ? `Noté ${fmtScore(s.score)}/${fmtScore(s.max_score)}` : "Corrigé",
      tone: "success",
    };
  if (s) return { label: s.is_late ? "Rendu en retard" : "Rendu", tone: "info" };
  if (new Date(a.due_at) < new Date())
    return { label: a.allow_late ? "En retard, à rendre" : "Non rendu", tone: "danger" };
  return { label: "À rendre", tone: "warning" };
}

/** Statut d'un quiz vu par l'élève. */
export function quizStatus(q: Quiz): { label: string; tone: "success" | "warning" | "danger" | "info" } {
  const s = q.my_state;
  if (s?.in_progress) return { label: "En cours", tone: "info" };
  if (s?.best_score != null)
    return { label: `Meilleure note ${fmtScore(s.best_score)}/${fmtScore(q.max_score)}`, tone: "success" };
  if (!q.is_open) return { label: "Fermé", tone: "danger" };
  return { label: "À faire", tone: "warning" };
}

export type GradesInfo = { term: string; coefficient: string };

/** « · compte dans les notes (1er trimestre, coef. 2) », ou rien. */
export function gradesLabel(info: GradesInfo | null): string {
  return info ? ` · compte dans les notes (${info.term}, coef. ${info.coefficient.replace(".", ",")})` : "";
}

export type Post = {
  id: number;
  discussion: number;
  author_name: string;
  author_role: string;
  body: string;
  created_at: string;
  edited_at: string | null;
  can_edit: boolean;
  can_delete: boolean;
};

export type Discussion = {
  id: number;
  course: number;
  title: string;
  author_name: string;
  is_pinned: boolean;
  is_locked: boolean;
  created_at: string;
  last_post_at: string;
  reply_count: number;
};

export type DiscussionDetail = Discussion & { posts: Post[]; can_moderate: boolean; can_reply: boolean };
/** « 1 pt », « 2 pts », « 1,5 pt » : pluriel français (à partir de 2). */
export function plural(value: number, unit: string): string {
  return `${value.toLocaleString("fr-FR")} ${unit}${value >= 2 ? "s" : ""}`;
}

export type VirtualSession = {
  id: number;
  course: number;
  course_title: string;
  title: string;
  description: string;
  starts_at: string;
  duration_minutes: number;
  ends_at: string;
  starts_at_input: string;
  url: string | null;
  recording_url: string;
  is_visible: boolean;
  status: "à venir" | "en cours" | "terminée";
  joinable: boolean;
  join_count: number;
};

export type SessionAttendance = {
  session: number;
  students: { student: number; name: string; joined: boolean; first_joined_at: string | null }[];
};

/** Couleur d'une note : vert à partir de 14/20, orange à partir de 10/20, rouge en dessous. */
export function gradeTone(score: number | string | null | undefined, max: number | string = 20): string {
  if (score === null || score === undefined || score === "") return "grade-none";
  const ratio = (Number(score) / Number(max)) * 20;
  if (Number.isNaN(ratio)) return "grade-none";
  return ratio >= 14 ? "grade-good" : ratio >= 10 ? "grade-mid" : "grade-low";
}
