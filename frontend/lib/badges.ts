import { Award, BookOpen, Lightbulb, Medal, Rocket, Star, Trophy, type LucideIcon } from "lucide-react";

export type Badge = {
  id: number;
  course: number;
  name: string;
  description: string;
  icon: string;
  criterion: "COMPLETION" | "AVERAGE" | "MANUAL";
  criterion_label: string;
  threshold: string | null;
  is_certificate: boolean;
  earned: boolean | string[] | null;
  award_count: number;
};

export type BadgeAwardItem = {
  id: number;
  badge: Badge;
  student: number;
  student_name: string;
  course_title: string;
  class_name: string;
  teacher_name: string | null;
  awarded_at: string;
  awarded_by_name: string | null;
  code: string;
};

export const BADGE_ICONS: Record<string, LucideIcon> = {
  star: Star,
  medal: Medal,
  trophy: Trophy,
  rocket: Rocket,
  book: BookOpen,
  lightbulb: Lightbulb,
};

export function badgeIcon(name: string): LucideIcon {
  return BADGE_ICONS[name] ?? Award;
}

export function criterionText(b: Badge): string {
  if (b.criterion === "AVERAGE" && b.threshold) {
    return `Moyenne du cours d'au moins ${Number(b.threshold).toLocaleString("fr-FR")}/20`;
  }
  return b.criterion_label;
}
