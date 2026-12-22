import type { PaperStatus } from "@/lib/types";
import { IconCheck } from "./icons";
import { cx } from "./ui";

const STEPS = ["Uploaded", "Reading (OCR)", "Questions found", "Your review", "Done"];

/** Index of the step in progress (steps before it are finished). */
function activeStep(status: PaperStatus): number {
  return { queued: 1, processing: 1, needs_review: 3, done: 5, failed: 1 }[status];
}

export function Stepper({ status }: { status: PaperStatus }) {
  const active = activeStep(status);
  return (
    <ol className="flex flex-wrap items-center gap-x-2 gap-y-2 text-sm" aria-label="Progress">
      {STEPS.map((label, i) => {
        const done = i < active;
        const current = i === active;
        const failed = status === "failed" && current;
        return (
          <li key={label} className="flex items-center gap-2" aria-current={current ? "step" : undefined}>
            <span
              className={cx(
                "flex h-6 w-6 items-center justify-center rounded-full font-mono text-xs",
                done && "bg-blue text-white",
                current && !failed && "border-2 border-blue text-blue",
                failed && "bg-danger-bg text-danger",
                !done && !current && "border border-line text-muted",
              )}
            >
              {done ? <IconCheck size={14} /> : i + 1}
            </span>
            <span className={cx(done || current ? "text-ink" : "text-muted", failed && "text-danger")}>
              {label}
              {failed && " — failed"}
              {done && <span className="sr-only"> (finished)</span>}
            </span>
            {i < STEPS.length - 1 && <span className="h-px w-4 bg-[var(--border)]" aria-hidden="true" />}
          </li>
        );
      })}
    </ol>
  );
}
