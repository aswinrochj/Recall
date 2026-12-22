// Design-system building blocks (design/DESIGN.md §4).
import Link from "next/link";
import { CHANCE_LABEL, examTick, pct, examLabel } from "@/lib/format";
import type { Chance, HistoryDot, PaperStatus, Reason } from "@/lib/types";
import { IconAlert, IconArrowDown, IconArrowUp, IconHistory, IconInfo } from "./icons";

export function cx(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}

export const btnPrimary =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-blue px-5 font-medium text-white hover:opacity-90 disabled:opacity-50";
export const btnSecondary =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-line bg-card px-4 font-medium text-ink hover:bg-inset disabled:opacity-50";
export const btnDanger =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-line bg-card px-4 font-medium text-danger hover:bg-danger-bg disabled:opacity-50";
export const inputClass =
  "min-h-12 w-full rounded-xl border border-line bg-inset px-3 text-ink placeholder:text-muted";
/** Compact dropdown for filter rows (sizes to its content). */
export const selectClass = "min-h-11 rounded-xl border border-line bg-card px-3 text-ink";

/** "Likely, not guaranteed" — shown with every prediction. Unboxed, muted, info icon. */
export function LikelyNote({ className }: { className?: string }) {
  return (
    <p className={cx("flex items-center gap-1.5 text-sm text-muted", className)}>
      <IconInfo size={16} />
      Likely, not guaranteed
    </p>
  );
}

const chanceText: Record<Chance, string> = {
  high: "text-high-text",
  medium: "text-blue",
  low: "text-muted",
};
const chanceBar: Record<Chance, string> = {
  high: "bg-high-bar",
  medium: "bg-blue",
  low: "bg-low",
};

export function ChancePill({ chance }: { chance: Chance }) {
  return (
    <span
      className={cx(
        "rounded-full px-2.5 py-0.5 text-sm font-medium",
        chance === "high" ? "bg-high-swipe text-high-text" : chanceText[chance],
      )}
    >
      {CHANCE_LABEL[chance]}
    </span>
  );
}

/** Mono % + chance label + 8px bar (+ the LikelyNote unless the parent shows it). */
export function ProbabilityBar({
  probability,
  chance,
  note = true,
  large = false,
}: {
  probability: number;
  chance: Chance;
  note?: boolean;
  large?: boolean;
}) {
  return (
    <div className="w-full">
      <div className="flex items-center justify-between gap-3">
        <span className={cx("font-mono font-medium", large ? "text-3xl" : "text-xl", chanceText[chance])}>
          {pct(probability)}
        </span>
        <ChancePill chance={chance} />
      </div>
      <div
        className="mt-2 h-2 w-full overflow-hidden rounded-full bg-track"
        role="img"
        aria-label={`${pct(probability)} chance, ${CHANCE_LABEL[chance]}`}
      >
        <div
          className={cx("bar-fill h-full rounded-full", chanceBar[chance])}
          style={{ width: `${Math.max(2, probability * 100)}%` }}
        />
      </div>
      {note && <LikelyNote className="mt-2" />}
    </div>
  );
}

/** One dot per past exam: filled blue = asked, hollow = not asked. Always with a legend. */
export function AskedDots({ history, legend = true }: { history: HistoryDot[]; legend?: boolean }) {
  return (
    <div>
      <ol className="flex flex-wrap gap-x-3 gap-y-2" aria-label="Past exams">
        {history.map((h) => (
          <li key={`${h.year}-${h.season}`} className="flex w-8 flex-col items-center gap-1">
            <span
              className={cx(
                "block h-3 w-3 rounded-full",
                h.asked ? "bg-blue" : "border-[1.5px] border-[var(--hollow)]",
              )}
            />
            <span className="font-mono text-xs text-muted">{examTick(h)}</span>
            <span className="sr-only">
              {examLabel(h)}: {h.asked ? `asked (${h.marks} marks)` : "not asked"}
            </span>
          </li>
        ))}
      </ol>
      {legend && (
        <p className="mt-2 flex items-center gap-4 font-mono text-xs text-muted">
          <span className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-blue" /> asked
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full border-[1.5px] border-[var(--hollow)]" /> not
            asked
          </span>
          <span>A = Apr/May · N = Nov/Dec</span>
        </p>
      )}
    </div>
  );
}

/** Student-language reasons: why a topic is ranked where it is. */
export function ReasonList({ reasons }: { reasons: Reason[] }) {
  if (!reasons.length) return <p className="text-muted">No reasons yet.</p>;
  return (
    <ul className="space-y-2">
      {reasons.map((r) => (
        <li key={r.text} className="flex items-start gap-2.5">
          <span className="mt-0.5 shrink-0 text-muted">
            {r.direction === "up" ? (
              <IconArrowUp size={18} aria-label="raises the chance" />
            ) : r.direction === "down" ? (
              <IconArrowDown size={18} aria-label="lowers the chance" />
            ) : (
              <IconHistory size={18} />
            )}
          </span>
          <span>{r.text}</span>
        </li>
      ))}
      {reasons.some((r) => r.direction === "up" || r.direction === "down") && (
        <li className="pt-1 text-sm text-muted">↑ raises the chance · ↓ lowers it</li>
      )}
    </ul>
  );
}

const statusStyle: Record<PaperStatus, [string, string]> = {
  queued: ["bg-inset text-muted", "Queued"],
  processing: ["bg-blue-soft text-blue", "Reading (OCR)"],
  needs_review: ["bg-high-swipe text-high-text", "Needs review"],
  done: ["bg-success-bg text-success", "Done"],
  failed: ["bg-danger-bg text-danger", "Failed"],
};

export function StatusChip({ status }: { status: PaperStatus }) {
  const [cls, label] = statusStyle[status];
  return <span className={cx("rounded-full px-2.5 py-0.5 text-sm font-medium", cls)}>{label}</span>;
}

/** Friendly empty state: what will appear, and when. Never fake numbers. */
export function EmptyState({
  title,
  children,
  action,
}: {
  title: string;
  children?: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <div className="card flex flex-col items-start gap-3 p-6">
      <div className="w-full space-y-2" aria-hidden="true">
        {[70, 50, 30].map((w) => (
          <div key={w} className="h-2 rounded-full border border-dashed border-line" style={{ width: `${w}%` }} />
        ))}
      </div>
      <h3 className="text-xl font-semibold">{title}</h3>
      {children && <div className="text-muted">{children}</div>}
      {action}
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex items-start gap-3 rounded-xl bg-danger-bg p-4 text-danger">
      <IconAlert size={20} className="mt-0.5 shrink-0" />
      <div className="flex-1">
        <p>{message}</p>
        {onRetry && (
          <button className="mt-1 font-medium underline" onClick={onRetry}>
            Try again
          </button>
        )}
      </div>
    </div>
  );
}

export function Skeleton({ lines = 3 }: { lines?: number }) {
  return (
    <div className="space-y-3" aria-busy="true" aria-label="Loading">
      {Array.from({ length: lines }, (_, i) => (
        <div key={i} className="card h-20 animate-pulse motion-reduce:animate-none" />
      ))}
    </div>
  );
}

export function Page({ children, wide = false }: { children: React.ReactNode; wide?: boolean }) {
  return (
    <main
      id="main"
      className={cx(
        "mx-auto w-full px-4 pb-28 pt-6 md:px-8 md:pb-16 md:pt-10",
        wide ? "max-w-[1280px]" : "max-w-5xl",
      )}
    >
      {children}
    </main>
  );
}

export function Breadcrumb({ items }: { items: { href?: string; label: string }[] }) {
  return (
    <nav aria-label="Breadcrumb" className="mb-3 text-muted">
      {items.map((it, i) => (
        <span key={it.label}>
          {i > 0 && <span className="mx-2">/</span>}
          {it.href ? (
            <Link href={it.href} className="hover:text-ink hover:underline">
              {it.label}
            </Link>
          ) : (
            <span className="font-mono text-ink">{it.label}</span>
          )}
        </span>
      ))}
    </nav>
  );
}

/** Warning when the backtest says topic-level predictions are not reliable yet. */
export function ReliabilityNotice({ reason }: { reason: string }) {
  return (
    <div className="flex items-start gap-3 rounded-xl bg-high-wash p-4" role="note">
      <IconAlert size={20} className="mt-0.5 shrink-0 text-high-text" />
      <p>
        <strong className="font-semibold">Too few past papers for reliable topic odds yet.</strong>{" "}
        {reason} Treat the percentages as rough, and lean on the unit view.
      </p>
    </div>
  );
}
