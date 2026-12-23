import type { LucideIcon } from "lucide-react";
import Link from "next/link";

export type Tone = "blue" | "teal" | "amber" | "red" | "violet";

// « absence(s) » devient « absence » ou « absences » selon le nombre affiché.
function plural(label: string, value: number | string) {
  return label.replaceAll("(s)", typeof value === "number" && value <= 1 ? "" : "s");
}

export function Stat({
  value,
  label,
  href,
  alert,
  icon: Icon,
  tone = "blue",
}: {
  value: number | string;
  label: string;
  href?: string;
  alert?: boolean;
  icon: LucideIcon;
  tone?: Tone;
}) {
  const body = (
    <>
      <span className={`stat-icon tone-${alert ? "red" : tone}`} aria-hidden="true">
        <Icon size={20} />
      </span>
      <div>
        <div className={alert ? "stat stat-alert" : "stat"}>{value}</div>
        <div className="muted stat-label">{plural(label, value)}</div>
      </div>
    </>
  );
  return href ? (
    <Link className="card stat-card" href={href}>
      {body}
    </Link>
  ) : (
    <div className="card stat-card">{body}</div>
  );
}

