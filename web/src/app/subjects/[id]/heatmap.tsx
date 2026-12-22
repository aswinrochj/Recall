"use client";

import { LikelyNote, cx } from "@/components/ui";
import { examLabel, examTick, pct, roman } from "@/lib/format";
import type { SubjectPredictions } from "@/lib/types";

// Sequential one-hue (ink-blue) scale for "share of the exam's marks".
const BINS = [
  { max: 0.1, cls: "bg-[var(--heat-1)] text-ink", label: "< 10%" },
  { max: 0.2, cls: "bg-[var(--heat-2)] text-ink", label: "10–20%" },
  { max: 0.3, cls: "bg-[var(--heat-3)] text-ink", label: "20–30%" },
  { max: Infinity, cls: "bg-[var(--heat-4)] text-white", label: "30%+" },
];
const binFor = (share: number) => BINS.find((b) => share < b.max)!;

export function UnitHeatmap({ data }: { data: SubjectPredictions }) {
  const exams = data.exams;
  const units = data.units;
  const best = [...units]
    .filter((u) => u.expected_share !== null)
    .sort((a, b) => (b.expected_share ?? 0) - (a.expected_share ?? 0));

  return (
    <div className="mt-6 space-y-6">
      <section aria-labelledby="unit-next-h" className="card p-5">
        <h2 id="unit-next-h" className="text-xl font-semibold">
          Expected share of marks next exam
        </h2>
        <p className="text-muted">
          If you are short on time, cover units from the top of this list first.
        </p>
        {best.length === 0 ? (
          <p className="mt-3 text-muted">Unit shares appear once questions have units assigned.</p>
        ) : (
          <ul className="mt-4 space-y-3">
            {best.map((u) => (
              <li key={u.unit_id} className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-1">
                <span>
                  Unit {roman(u.number)} · {u.name}
                </span>
                <span className="font-mono">{pct(u.expected_share)}</span>
                <span className="col-span-2 h-2 overflow-hidden rounded-full bg-track" aria-hidden="true">
                  <span
                    className="bar-fill block h-full rounded-full bg-blue"
                    style={{ width: `${(u.expected_share ?? 0) * 100}%` }}
                  />
                </span>
              </li>
            ))}
          </ul>
        )}
        <LikelyNote className="mt-4" />
      </section>

      <section aria-labelledby="heat-h" className="card p-5">
        <h2 id="heat-h" className="text-xl font-semibold">
          Marks share by unit and exam
        </h2>
        <p className="text-muted">
          Each cell is the share of that exam&apos;s marks that came from the unit. Darker = more
          marks.
        </p>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full border-separate border-spacing-[3px] text-center">
            <caption className="sr-only">
              Share of marks per unit for each past exam, and the predicted share for the next exam
            </caption>
            <thead>
              <tr>
                <th scope="col" className="sticky left-0 bg-card p-2 text-left font-medium">
                  Unit
                </th>
                {exams.map((e) => (
                  <th
                    key={`${e.year}${e.season}`}
                    scope="col"
                    className="p-2 font-mono text-sm font-normal text-muted"
                    title={examLabel(e)}
                  >
                    {examTick(e)}
                  </th>
                ))}
                <th scope="col" className="rounded-t-lg bg-high-wash p-2 text-sm font-semibold text-high-text">
                  Predicted
                  <span className="block font-mono font-normal">
                    {data.target ? examTick(data.target) : "next"}
                  </span>
                </th>
              </tr>
            </thead>
            <tbody>
              {units.map((u) => {
                const byExam = new Map(u.history.map((h) => [`${h.year}${h.season}`, h.share]));
                return (
                  <tr key={u.unit_id}>
                    <th
                      scope="row"
                      className="sticky left-0 min-w-36 bg-card p-2 text-left font-normal"
                    >
                      <span className="font-mono">{roman(u.number)}</span>{" "}
                      <span className="text-sm text-muted">{u.name}</span>
                    </th>
                    {exams.map((e) => {
                      const share = byExam.get(`${e.year}${e.season}`);
                      return (
                        <td
                          key={`${e.year}${e.season}`}
                          className={cx(
                            "h-11 min-w-12 rounded-md font-mono text-sm",
                            share === undefined ? "text-muted" : binFor(share).cls,
                          )}
                          title={`Unit ${roman(u.number)}, ${examLabel(e)}: ${share === undefined ? "no data" : pct(share)}`}
                        >
                          {share === undefined ? "—" : pct(share)}
                        </td>
                      );
                    })}
                    <td className="h-11 min-w-16 rounded-md bg-high-wash font-mono text-sm font-semibold text-high-text">
                      {pct(u.expected_share)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3 text-sm text-muted">
          <span>Marks share:</span>
          {BINS.map((b) => (
            <span key={b.label} className="flex items-center gap-1.5">
              <span className={cx("h-4 w-6 rounded", b.cls)} aria-hidden="true" />
              <span className="font-mono">{b.label}</span>
            </span>
          ))}
          <span className="flex items-center gap-1.5">
            <span className="h-4 w-6 rounded bg-high-wash" aria-hidden="true" /> predicted next exam
          </span>
          <span className="font-mono">A = Apr/May · N = Nov/Dec</span>
        </div>
      </section>
    </div>
  );
}
