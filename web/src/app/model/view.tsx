"use client";

import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useAuth } from "@/components/auth";
import { RetrainButton } from "@/components/retrain";
import {
  EmptyState,
  ErrorBox,
  LikelyNote,
  Page,
  ReliabilityNotice,
  Skeleton,
  btnSecondary,
  cx,
} from "@/components/ui";
import { useApi } from "@/lib/api";
import { examTick, pct, SEASON_LABEL } from "@/lib/format";
import type { MetricBlock, ModelPerformance } from "@/lib/types";

const ORDER = ["random", "frequency", "recency", "logreg", "lightgbm"];
const BASELINE = "frequency";

const METRICS: { key: keyof MetricBlock; label: string; help: string; percent: boolean; lowerBetter?: boolean }[] = [
  {
    key: "precision_at_10",
    label: "Precision@10",
    help: "Of our top 10 topics, how many were really asked.",
    percent: true,
  },
  {
    key: "recall_at_10",
    label: "Topics caught in top 10",
    help: "Of the topics really asked, how many were in our top 10 (Recall@10).",
    percent: true,
  },
  {
    key: "hit_rate",
    label: "Hit rate",
    help: "Share of the exam's marks that were on our top 10 topics.",
    percent: true,
  },
  {
    key: "roc_auc",
    label: "ROC-AUC",
    help: "How well scores separate asked from not-asked topics. 0.5 = random, 1 = perfect.",
    percent: false,
  },
  {
    key: "brier",
    label: "Brier score",
    help: "How close the % chances were to what happened. Lower is better.",
    percent: false,
    lowerBetter: true,
  },
];

function fmt(v: number | null | undefined, percent: boolean) {
  if (v === null || v === undefined) return "—";
  return percent ? pct(v, 1) : v.toFixed(3);
}

export function ModelView() {
  const { data, error, reload } = useApi<ModelPerformance>("/model/performance");
  const { user } = useAuth();

  if (error)
    return (
      <Page>
        <ErrorBox message={error.message} onRetry={reload} />
      </Page>
    );
  if (!data)
    return (
      <Page>
        <Skeleton lines={4} />
      </Page>
    );

  const model = data.model;
  const overall = data.overall ?? {};
  const labels = data.labels ?? {};
  const served = model?.method ?? "";
  const tested = (data.n_exams ?? 0) > 0;

  return (
    <Page wide>
      <h1 className="text-3xl font-semibold md:text-4xl">How well does this work?</h1>
      <p className="mt-2 max-w-3xl text-lg text-muted">
        We test the predictions on past exams we already know the answers to. Every number on
        this page comes from that test — none are typed in by hand.
      </p>

      {(model || user?.role === "admin") && (
        <div className="mt-5 flex flex-col gap-4 sm:flex-row sm:items-start">
          {model && (
            <a href="/api/model/report" download className={cx(btnSecondary, "shrink-0")}>
              Download full report (.md)
            </a>
          )}
          {user?.role === "admin" && (
            <div className="max-w-xl">
              <RetrainButton onDone={reload} />
            </div>
          )}
        </div>
      )}

      {!model || !tested ? (
        <div className="mt-8">
          <EmptyState title="Not enough past papers to test yet">
            The test needs at least three reviewed papers of a subject (two to learn from, one
            to check). Upload and review more papers, and the results will appear here
            automatically.
          </EmptyState>
        </div>
      ) : (
        <>
          <p className="mt-4 text-muted">
            Serving <strong className="text-ink">{model.method_label}</strong> · version{" "}
            <span className="font-mono">{model.version}</span> · tested on{" "}
            <span className="font-mono">{data.n_exams}</span> past{" "}
            {data.n_exams === 1 ? "exam" : "exams"}
            {data.data && (
              <>
                {" "}
                · <span className="font-mono">{data.data.n_questions}</span> questions in{" "}
                <span className="font-mono">{data.data.n_topics}</span> topics
              </>
            )}
          </p>
          {!model.topic_level_reliable && (
            <div className="mt-4">
              <ReliabilityNotice reason={model.reason} />
            </div>
          )}

          <section aria-label="Headline results" className="mt-6 grid gap-4 sm:grid-cols-3">
            {METRICS.slice(0, 3).map((m) => {
              const mine = overall[served]?.[m.key] as number | null | undefined;
              const base = overall[BASELINE]?.[m.key] as number | null | undefined;
              return (
                <div key={m.key} className="card p-5">
                  <p className="font-medium">{m.label}</p>
                  <p className="mt-1 font-mono text-4xl">{fmt(mine, true)}</p>
                  {served !== BASELINE && base !== null && base !== undefined && (
                    <p className="mt-1 font-mono text-sm text-muted">
                      vs {fmt(base, true)} for &quot;{labels[BASELINE]}&quot;
                    </p>
                  )}
                  <p className="mt-2 text-sm text-muted">{m.help}</p>
                </div>
              );
            })}
          </section>

          <HitRateChart data={data} />

          <section aria-labelledby="compare-h" className="card mt-6 p-5">
            <h2 id="compare-h" className="text-xl font-semibold">
              Our method vs simple rules
            </h2>
            <p className="text-muted">
              A model is only worth using if it beats simple rules. If it doesn&apos;t, we serve
              the simple rule — that is the honest choice.
            </p>
            {/* Desktop: table. Mobile: stacked list. */}
            <div className="mt-4 hidden overflow-x-auto md:block">
              <table className="w-full text-left">
                <thead>
                  <tr className="border-b border-line text-muted">
                    <th scope="col" className="py-2 pr-4 font-medium">
                      Method
                    </th>
                    {METRICS.map((m) => (
                      <th key={m.key} scope="col" className="px-3 py-2 text-right font-medium" title={m.help}>
                        {m.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {ORDER.filter((n) => overall[n]).map((n) => (
                    <tr key={n} className={cx("border-b border-line", n === served && "bg-blue-soft")}>
                      <th scope="row" className="py-3 pr-4 font-normal">
                        {labels[n] ?? n}
                        {n === served && <span className="ml-2 text-sm font-medium text-blue">served</span>}
                      </th>
                      {METRICS.map((m) => (
                        <td key={m.key} className="px-3 py-3 text-right font-mono">
                          {fmt(overall[n][m.key] as number | null, m.percent)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <ul className="mt-4 space-y-3 md:hidden">
              {ORDER.filter((n) => overall[n]).map((n) => (
                <li key={n} className={cx("rounded-xl border border-line p-4", n === served && "border-blue")}>
                  <p className="font-medium">
                    {labels[n] ?? n}
                    {n === served && <span className="ml-2 text-sm text-blue">served</span>}
                  </p>
                  <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
                    {METRICS.map((m) => (
                      <div key={m.key} className="contents">
                        <dt className="text-muted">{m.label}</dt>
                        <dd className="text-right font-mono">{fmt(overall[n][m.key] as number | null, m.percent)}</dd>
                      </div>
                    ))}
                  </dl>
                </li>
              ))}
            </ul>
            <ul className="mt-4 space-y-1 text-sm text-muted">
              {METRICS.map((m) => (
                <li key={m.key}>
                  <strong className="font-medium text-ink">{m.label}:</strong> {m.help}
                </li>
              ))}
            </ul>
          </section>

          {data.units && Object.keys(data.units.overall).length > 0 && (
            <section aria-labelledby="units-h" className="card mt-6 p-5">
              <h2 id="units-h" className="text-xl font-semibold">
                Unit-level forecast
              </h2>
              <p className="text-muted">
                Average gap between predicted and real share of marks per unit, in percentage
                points. Lower is better. &quot;Uniform&quot; gives every unit the same share.
              </p>
              <ul className="mt-3 divide-y divide-[var(--border)]">
                {Object.entries(data.units.overall).map(([method, m]) => (
                  <li key={method} className="flex min-h-11 items-center justify-between py-2">
                    <span>
                      {method.replace("_", " ")}
                      {method === data.units!.chosen && (
                        <span className="ml-2 text-sm font-medium text-blue">served</span>
                      )}
                    </span>
                    <span className="font-mono">
                      {(m.mae * 100).toFixed(1)} pts · {m.n_exams} exams
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}

      <section aria-labelledby="method-h" className="mt-6 max-w-3xl">
        <h2 id="method-h" className="text-2xl font-semibold">
          How we test it, in plain English
        </h2>
        <ol className="mt-3 list-decimal space-y-2 pl-6 text-[17px]">
          <li>Take a past exam, say Nov/Dec 2023, and hide it.</li>
          <li>Learn only from the exams before it — never from that exam or later ones.</li>
          <li>Rank the topics for the hidden exam, then compare with what it really asked.</li>
          <li>Repeat for every past exam, and average the results.</li>
        </ol>
        <p className="mt-3 text-muted">
          This is called a walk-forward backtest. It puts the method in exactly your position
          before an exam, so the scores are honest. Small numbers of papers make these scores
          shaky, so we show how many exams were tested.
        </p>
        <LikelyNote className="mt-4" />
      </section>
    </Page>
  );
}

function HitRateChart({ data }: { data: ModelPerformance }) {
  const served = data.model?.method ?? "";
  const codes = data.subject_codes ?? {};
  const multi = Object.keys(codes).length > 1;
  const per = data.per_exam ?? [];
  const base = new Map(
    per
      .filter((r) => r.model === BASELINE)
      .map((r) => [`${r.subject_id}-${r.year}-${r.season}`, r.hit_rate]),
  );
  const rows = per
    .filter((r) => r.model === served)
    .map((r) => ({
      exam: `${multi ? `${codes[String(r.subject_id)] ?? r.subject_id} ` : ""}${examTick(r)}`,
      full: `${codes[String(r.subject_id)] ?? ""} ${SEASON_LABEL[r.season]} ${r.year}`,
      mine: r.hit_rate === null ? null : Math.round(r.hit_rate * 1000) / 10,
      base:
        served === BASELINE
          ? undefined
          : Math.round((base.get(`${r.subject_id}-${r.year}-${r.season}`) ?? 0) * 1000) / 10,
    }));
  if (!rows.length) return null;
  const labels = data.labels ?? {};

  return (
    <section aria-labelledby="hit-h" className="card mt-6 p-5">
      <h2 id="hit-h" className="text-xl font-semibold">
        Hit rate per past exam
      </h2>
      <p className="text-muted">Share of each exam&apos;s marks that were on our top 10 topics.</p>
      <div className="mt-3 flex flex-wrap gap-4 text-sm">
        <span className="flex items-center gap-2">
          <span className="h-3 w-3 rounded-sm bg-blue" aria-hidden="true" />
          {labels[served] ?? served} (served)
        </span>
        {served !== BASELINE && (
          <span className="flex items-center gap-2">
            <span className="w-5 border-t-2 border-dashed border-[var(--context)]" aria-hidden="true" />
            {labels[BASELINE]} (simple rule)
          </span>
        )}
      </div>
      <div className="mt-3 h-64 w-full" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: -12 }}>
            <CartesianGrid vertical={false} stroke="var(--border)" />
            <XAxis
              dataKey="exam"
              tickLine={false}
              axisLine={{ stroke: "var(--border)" }}
              tick={{ fill: "var(--muted)", fontFamily: "var(--font-mono)", fontSize: 12 }}
            />
            <YAxis
              domain={[0, 100]}
              unit="%"
              tickLine={false}
              axisLine={false}
              tick={{ fill: "var(--muted)", fontFamily: "var(--font-mono)", fontSize: 12 }}
            />
            <Tooltip
              cursor={{ fill: "var(--inset)" }}
              contentStyle={{
                background: "var(--card)",
                border: "1px solid var(--border)",
                borderRadius: 12,
                color: "var(--ink)",
              }}
              labelFormatter={(_, p) => (p?.[0]?.payload as { full?: string })?.full ?? ""}
              formatter={(v, name) => [
                `${v}%`,
                name === "mine" ? (labels[served] ?? served) : labels[BASELINE],
              ]}
            />
            <Bar dataKey="mine" fill="var(--blue)" radius={[4, 4, 0, 0]} maxBarSize={32} isAnimationActive={false} />
            {served !== BASELINE && (
              <Line
                dataKey="base"
                stroke="var(--context)"
                strokeWidth={2}
                strokeDasharray="5 4"
                dot={{ r: 4, fill: "var(--card)", stroke: "var(--context)", strokeWidth: 2 }}
                isAnimationActive={false}
              />
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <details className="mt-3">
        <summary className="min-h-11 cursor-pointer py-2 text-blue">Show as a table</summary>
        <table className="mt-2 w-full text-left text-sm">
          <thead>
            <tr className="text-muted">
              <th scope="col" className="py-1">
                Exam
              </th>
              <th scope="col" className="py-1 text-right">
                {labels[served] ?? served}
              </th>
              {served !== BASELINE && (
                <th scope="col" className="py-1 text-right">
                  {labels[BASELINE]}
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.full} className="border-t border-line">
                <th scope="row" className="py-1 font-normal">
                  {r.full}
                </th>
                <td className="py-1 text-right font-mono">{r.mine ?? "—"}%</td>
                {served !== BASELINE && <td className="py-1 text-right font-mono">{r.base}%</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  );
}
