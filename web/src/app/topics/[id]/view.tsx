"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ReportButton } from "@/components/report";
import {
  AskedDots,
  Breadcrumb,
  ChancePill,
  ErrorBox,
  LikelyNote,
  Page,
  ProbabilityBar,
  ReasonList,
  Skeleton,
} from "@/components/ui";
import { useApi } from "@/lib/api";
import { chanceOf, examLabel, examTick, pct, SEASON_LABEL } from "@/lib/format";
import type { HistoryDot, Subject, TopicDetail, TopicInsight } from "@/lib/types";

function Timeline({ history }: { history: HistoryDot[] }) {
  const rows = history.map((h) => ({ exam: examTick(h), label: examLabel(h), marks: h.marks }));
  return (
    <div>
      <div className="h-48 w-full" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
            <CartesianGrid vertical={false} stroke="var(--border)" />
            <XAxis
              dataKey="exam"
              tickLine={false}
              axisLine={{ stroke: "var(--border)" }}
              tick={{ fill: "var(--muted)", fontFamily: "var(--font-mono)", fontSize: 12 }}
            />
            <YAxis
              allowDecimals={false}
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
              labelFormatter={(_, p) => (p?.[0]?.payload as { label?: string })?.label ?? ""}
              formatter={(v) => [`${v} marks`, "Asked for"]}
            />
            <Bar dataKey="marks" fill="var(--blue)" radius={[4, 4, 0, 0]} maxBarSize={28} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      {/* Table view of the same data for screen readers. */}
      <table className="sr-only">
        <caption>Marks asked on this topic in each past exam</caption>
        <tbody>
          {rows.map((r) => (
            <tr key={r.label}>
              <th scope="row">{r.label}</th>
              <td>{r.marks ? `${r.marks} marks` : "not asked"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function TopicView() {
  const { id } = useParams<{ id: string }>();
  const detail = useApi<TopicDetail>(`/topics/${id}`);
  const insight = useApi<TopicInsight>(`/topics/${id}/prediction`);
  const subject = useApi<Subject>(detail.data ? `/subjects/${detail.data.subject_id}` : null);

  if (detail.error || insight.error)
    return (
      <Page>
        <ErrorBox message={(detail.error ?? insight.error)!.message} />
      </Page>
    );
  if (!detail.data || !insight.data)
    return (
      <Page wide>
        <Skeleton lines={4} />
      </Page>
    );

  const t = detail.data;
  const ins = insight.data;
  const units = new Map(subject.data?.units.map((u) => [u.id, u]) ?? []);

  return (
    <Page wide>
      <Breadcrumb
        items={[
          { href: "/dashboard", label: "Dashboard" },
          ...(subject.data
            ? [{ href: `/subjects/${subject.data.id}`, label: subject.data.code }]
            : []),
          { label: "Topic" },
        ]}
      />
      <h1 className="text-3xl font-semibold md:text-4xl">
        <span className={ins.chance === "high" ? "swipe" : undefined}>{t.label}</span>
      </h1>
      <p className="mt-2 text-muted">
        <span className="font-mono">{t.question_count}</span> past{" "}
        {t.question_count === 1 ? "question" : "questions"} on this topic
      </p>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <div className="space-y-6">
          <section aria-labelledby="timeline-h" className="card p-5">
            <h2 id="timeline-h" className="text-xl font-semibold">
              When it was asked
            </h2>
            <p className="mb-4 text-muted">Marks asked on this topic in each past exam.</p>
            <Timeline history={ins.history} />
            <div className="mt-4">
              <AskedDots history={ins.history} />
            </div>
          </section>

          <section aria-labelledby="variants-h">
            <h2 id="variants-h" className="mb-3 text-xl font-semibold">
              How it was asked
            </h2>
            <ul className="space-y-3">
              {t.questions.map((q) => (
                <li key={q.id} className="card p-4">
                  <p className="text-[17px]">{q.text}</p>
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <span className="chip font-mono">
                      {SEASON_LABEL[q.exam_season]} {q.exam_year}
                    </span>
                    <span className="chip font-mono">{q.marks} marks</span>
                    <span className="chip">
                      Part {q.part} · Q<span className="font-mono">{q.label}</span>
                    </span>
                    {q.unit_id && units.get(q.unit_id) && (
                      <span className="chip">Unit {units.get(q.unit_id)!.number}</span>
                    )}
                  </div>
                  <ReportButton questionId={q.id} />
                </li>
              ))}
            </ul>
          </section>
        </div>

        <aside className="space-y-6">
          <section aria-labelledby="chance-h" className="card p-5">
            <h2 id="chance-h" className="text-xl font-semibold">
              Chance in the next exam
              {ins.target && (
                <span className="block font-mono text-sm font-normal text-muted">
                  {examLabel(ins.target)}
                </span>
              )}
            </h2>
            {ins.probability !== null && ins.chance ? (
              <div className="mt-4 space-y-5">
                <ProbabilityBar probability={ins.probability} chance={ins.chance} large />
                <div>
                  <h3 className="mb-2 font-semibold">Why?</h3>
                  <ReasonList reasons={ins.reasons} />
                </div>
              </div>
            ) : (
              <p className="mt-3 text-muted">
                No prediction for this topic yet. It appears after the model runs on reviewed
                papers.
              </p>
            )}
          </section>

          <section aria-labelledby="related-h" className="card p-5">
            <h2 id="related-h" className="text-xl font-semibold">
              Related topics
            </h2>
            {ins.related.length === 0 ? (
              <p className="mt-2 text-muted">Related topics appear when there are more questions.</p>
            ) : (
              <ul className="mt-3 divide-y divide-[var(--border)]">
                {ins.related.map((r) => (
                  <li key={r.topic_id}>
                    <Link
                      href={`/topics/${r.topic_id}`}
                      className="flex min-h-12 items-center justify-between gap-3 py-2 hover:text-blue"
                    >
                      <span className="font-serif text-lg">{r.label}</span>
                      {r.probability !== null && (
                        <span className="flex items-center gap-2">
                          <span className="font-mono">{pct(r.probability)}</span>
                          <ChancePill chance={chanceOf(r.probability)} />
                        </span>
                      )}
                    </Link>
                  </li>
                ))}
              </ul>
            )}
            {ins.related.some((r) => r.probability !== null) && <LikelyNote className="mt-3" />}
          </section>
        </aside>
      </div>
    </Page>
  );
}
