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

export type Section = {
  id: number;
  title: string;
  summary: string;
  is_visible: boolean;
  resources: Resource[];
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
