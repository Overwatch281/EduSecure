import type { Progress } from "@/lib/courses";

/** Barre de progression accessible : « 3 activités sur 5 terminées (60 %) ». */
export function ProgressBar({
  progress,
  label = "Progression",
  caption,
}: {
  progress: Progress;
  label?: string;
  caption?: string;
}) {
  if (progress.total === 0) return <p className="muted progress-empty">Aucun contenu pour l&apos;instant.</p>;
  return (
    <div className="progress">
      <div
        className="progress-track"
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={progress.percent}
        aria-valuetext={`${progress.done} sur ${progress.total} terminées`}
      >
        <span style={{ width: `${progress.percent}%` }} />
      </div>
      <span className="progress-text">
        {caption && `${caption} : `}
        {progress.percent} % · {progress.done}/{progress.total}
      </span>
    </div>
  );
}
