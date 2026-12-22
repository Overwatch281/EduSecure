import type { Progress } from "@/lib/courses";

/** Barre de progression accessible : « 3 activités sur 5 terminées (60 %) ». */
export function ProgressBar({ progress, label = "Progression" }: { progress: Progress; label?: string }) {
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
        {progress.percent} % · {progress.done}/{progress.total}
      </span>
    </div>
  );
}
