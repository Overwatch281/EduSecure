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
  in_grades: boolean;
  is_visible: boolean;
  is_open: boolean;
  my_submission: Submission | null;
  stats: { submitted: number; graded: number; students: number } | null;
};

export type Section = {
  id: number;
  title: string;
  summary: string;
  is_visible: boolean;
  resources: Resource[];
  assignments: Assignment[];
};

export type Course = {
  id: number;
  school_class: number;
  class_name: string;
  subject: number;
  subject_name: string;
  teacher: number | null;
  teacher_name: string | null;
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
