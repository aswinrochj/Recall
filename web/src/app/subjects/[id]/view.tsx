"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { IconChevronRight, IconHistory, IconX } from "@/components/icons";
import {
  AskedDots,
  Breadcrumb,
  EmptyState,
  ErrorBox,
  Page,
  ProbabilityBar,
  ReasonList,
  ReliabilityNotice,
  Skeleton,
  btnPrimary,
  cx,
  selectClass,
} from "@/components/ui";
import { useApi } from "@/lib/api";
import { CHANCE_LABEL, examLabel, roman } from "@/lib/format";
import type { Chance, Subject, SubjectPredictions, TopicPrediction } from "@/lib/types";
import { UnitHeatmap } from "./heatmap";

const MARKS = [null, 2, 13, 15] as const;
const GROUPS: Chance[] = ["high", "medium", "low"];

function Segmented<T extends string | number | null>({
  options,
  value,
  onChange,
  label,
}: {
  options: { value: T; label: string }[];
  value: T;
  onChange: (v: T) => void;
  label: string;
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-xl border border-line bg-card p-1">
      {options.map((o) => (
        <button
          key={String(o.value)}
          type="button"
          aria-pressed={value === o.value}
          onClick={() => onChange(o.value)}
          className={cx(
            "min-h-11 rounded-lg px-4",
            value === o.value ? "bg-blue font-medium text-white" : "text-ink hover:bg-inset",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

function TopicChips({ t }: { t: TopicPrediction }) {
  return (
    <span className="flex flex-wrap items-center gap-2">
      {t.typical_marks !== null && <span className="chip font-mono">{t.typical_marks} marks</span>}
      {t.unit_number !== null && (
        <span className="chip">
          Unit {roman(t.unit_number)}
          {t.unit_name ? ` · ${t.unit_name}` : ""}
        </span>
      )}
      <span className="flex items-center gap-1 font-mono text-sm text-muted">
        <IconHistory size={15} />
        {t.asked_count}/{t.exams_count} exams
      </span>
    </span>
  );
}

function TopicRow({
  t,
  rank,
  selected,
  onSelect,
}: {
  t: TopicPrediction;
  rank: number;
  selected: boolean;
  onSelect: (el: HTMLButtonElement) => void;
}) {
  return (
    <li>
      <button
        type="button"
        onClick={(e) => onSelect(e.currentTarget)}
        aria-expanded={selected}
        aria-controls="topic-inspector"
        className={cx(
          "card flex w-full items-center gap-4 p-4 text-left md:p-5",
          selected ? "border-[1.5px] !border-blue" : "hover:border-[var(--low)]",
        )}
      >
        <span className={cx("font-mono", selected ? "text-blue" : "text-muted")}>#{rank}</span>
        <span className="min-w-0 flex-1">
          <span className="block font-serif text-lg font-semibold md:text-xl">
            <span className={t.chance === "high" ? "swipe" : undefined}>{t.label}</span>
          </span>
          <span className="mt-2 block">
            <TopicChips t={t} />
          </span>
          <span className="mt-3 block md:hidden">
            <ProbabilityBar probability={t.probability} chance={t.chance} />
          </span>
        </span>
        <span className="hidden w-56 shrink-0 md:block">
          <ProbabilityBar probability={t.probability} chance={t.chance} />
        </span>
        <IconChevronRight className="shrink-0 text-blue" />
      </button>
    </li>
  );
}

function Inspector({
  t,
  rank,
  onClose,
  sheet,
}: {
  t: TopicPrediction;
  rank: number;
  onClose: () => void;
  sheet: boolean;
}) {
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (sheet) closeRef.current?.focus();
  }, [sheet, t.topic_id]);

  return (
    <div className="space-y-5">
      <div className="flex items-start justify-between gap-3">
        <p className="font-mono text-sm tracking-wider text-muted">TOPIC INSPECTOR</p>
        <span className="rounded-lg border border-blue px-2.5 py-0.5 font-mono text-sm text-blue">
          Rank #{rank}
        </span>
        {sheet && (
          <button
            ref={closeRef}
            type="button"
            onClick={onClose}
            className="-mr-2 -mt-2 flex h-11 w-11 items-center justify-center rounded-full hover:bg-inset"
            aria-label="Close topic details"
          >
            <IconX />
          </button>
        )}
      </div>
      <h2 className="text-2xl font-semibold">{t.label}</h2>
      <TopicChips t={t} />
      <div className="rounded-xl border border-line bg-inset/40 p-4">
        <ProbabilityBar probability={t.probability} chance={t.chance} large />
      </div>
      <div>
        <div className="mb-3 flex items-baseline justify-between gap-2">
          <h3 className="text-lg font-semibold">
            Past paper appearances ({t.asked_count}/{t.exams_count})
          </h3>
          {t.last_asked && (
            <span className="font-mono text-sm text-muted">Last asked {examLabel(t.last_asked)}</span>
          )}
        </div>
        <AskedDots history={t.history} />
      </div>
      <div>
        <h3 className="mb-3 text-lg font-semibold">Why this rank?</h3>
        <ReasonList reasons={t.reasons} />
      </div>
      <Link href={`/topics/${t.topic_id}`} className={cx(btnPrimary, "w-full")}>
        See past questions on this topic
      </Link>
      <p className="border-t border-line pt-4 text-sm text-muted">
        Based on patterns in past papers. Likely, not guaranteed.
      </p>
    </div>
  );
}

export function SubjectView() {
  const { id } = useParams<{ id: string }>();
  const pred = useApi<SubjectPredictions>(`/subjects/${id}/predictions`);
  const subject = useApi<Subject>(`/subjects/${id}`);
  const [view, setView] = useState<"topic" | "unit" | null>(null);
  const [marks, setMarks] = useState<number | null>(null);
  const [unit, setUnit] = useState<string>("");
  const [chance, setChance] = useState<string>("");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);
  const lastRow = useRef<HTMLButtonElement | null>(null);

  const data = pred.data;
  const reliable = data?.model?.topic_level_reliable ?? true;
  const activeView = view ?? (data && data.model && !reliable ? "unit" : "topic");

  const ranks = useMemo(
    () => new Map(data?.topics.map((t, i) => [t.topic_id, i + 1]) ?? []),
    [data],
  );
  const filtered = useMemo(
    () =>
      (data?.topics ?? []).filter(
        (t) =>
          (marks === null || t.typical_marks === marks) &&
          (!unit || String(t.unit_number) === unit) &&
          (!chance || t.chance === chance),
      ),
    [data, marks, unit, chance],
  );
  const selected =
    data?.topics.find((t) => t.topic_id === selectedId) ?? filtered[0] ?? null;

  // Bottom sheet: Esc closes, focus returns to the row that opened it.
  const closeSheet = useCallback(() => {
    setSheetOpen(false);
    lastRow.current?.focus();
  }, []);
  useEffect(() => {
    if (!sheetOpen) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && closeSheet();
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [sheetOpen, closeSheet]);

  function select(t: TopicPrediction, el: HTMLButtonElement) {
    setSelectedId(t.topic_id);
    lastRow.current = el;
    if (window.matchMedia("(max-width: 1023px)").matches) setSheetOpen(true);
  }

  if (pred.error || subject.error)
    return (
      <Page>
        <ErrorBox message={(pred.error ?? subject.error)!.message} onRetry={pred.reload} />
      </Page>
    );
  if (!data || !subject.data)
    return (
      <Page wide>
        <Skeleton lines={4} />
      </Page>
    );

  const s = subject.data;
  const years = data.exams.map((e) => e.year);
  const [first, last] = [Math.min(...years), Math.max(...years)];
  const span = !years.length ? "" : first === last ? `${first}` : `${first}–${last}`;

  return (
    <Page wide>
      <Breadcrumb items={[{ href: "/dashboard", label: "Dashboard" }, { label: s.code }]} />
      <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div>
          <h1 className="text-3xl font-semibold md:text-4xl">
            <span className="font-mono text-blue">{s.code}</span> · {s.name}
          </h1>
          <p className="mt-2 text-muted">
            Regulation <span className="font-mono">{s.regulation}</span> · Semester{" "}
            <span className="font-mono">{s.semester}</span> · Based on{" "}
            <span className="font-mono">{data.exams.length}</span> past{" "}
            {data.exams.length === 1 ? "paper" : "papers"}
            {span && (
              <>
                {" "}
                (<span className="font-mono">{span}</span>)
              </>
            )}
            {data.target && (
              <>
                {" "}
                · Predicting <span className="font-mono">{examLabel(data.target)}</span>
              </>
            )}
          </p>
        </div>
        {data.topics.length > 0 && (
          <Segmented
            label="View"
            value={activeView}
            onChange={(v) => setView(v)}
            options={[
              { value: "topic", label: "Topic view" },
              { value: "unit", label: "Unit view" },
            ]}
          />
        )}
      </div>

      {data.topics.length === 0 ? (
        <div className="mt-8">
          <EmptyState
            title="No predictions for this subject yet"
            action={
              <Link href="/upload" className={btnPrimary}>
                Upload a past paper
              </Link>
            }
          >
            Predictions appear after past papers are uploaded and reviewed. Each reviewed paper
            makes them better.
          </EmptyState>
        </div>
      ) : (
        <>
          {data.model && !reliable && (
            <div className="mt-6">
              <ReliabilityNotice reason={data.model.reason} />
            </div>
          )}

          {activeView === "unit" ? (
            <UnitHeatmap data={data} />
          ) : (
            <>
              <section aria-labelledby="focus-h" className="card mt-6 p-5">
                <div className="flex flex-col gap-1 md:flex-row md:items-baseline md:justify-between">
                  <h2 id="focus-h" className="text-xl font-semibold">
                    Focus on these {Math.min(5, data.topics.length)} topics first
                  </h2>
                  <p className="text-muted">Start with these, then work down the list.</p>
                </div>
                <ul className="mt-3 flex flex-wrap gap-2">
                  {data.topics.slice(0, 5).map((t) => (
                    <li key={t.topic_id}>
                      <button
                        type="button"
                        onClick={(e) => select(t, e.currentTarget)}
                        className="flex min-h-11 items-center gap-2 rounded-xl bg-inset px-4 hover:bg-blue-soft"
                      >
                        <span
                          className={cx(
                            "h-2 w-2 rounded-full",
                            t.chance === "high" ? "bg-high-bar" : t.chance === "medium" ? "bg-blue" : "bg-low",
                          )}
                          aria-hidden="true"
                        />
                        {t.label}
                        <span className="sr-only">, {CHANCE_LABEL[t.chance]}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </section>

              <div className="mt-6 flex flex-wrap items-center gap-3">
                <Segmented
                  label="Marks"
                  value={marks}
                  onChange={setMarks}
                  options={MARKS.map((m) => ({ value: m, label: m === null ? "All" : `${m}-mark` }))}
                />
                <label className="sr-only" htmlFor="unit-filter">
                  Unit
                </label>
                <select
                  id="unit-filter"
                  className={selectClass}
                  value={unit}
                  onChange={(e) => setUnit(e.target.value)}
                >
                  <option value="">All units</option>
                  {s.units.map((u) => (
                    <option key={u.id} value={u.number}>
                      Unit {roman(u.number)} · {u.name}
                    </option>
                  ))}
                </select>
                <label className="sr-only" htmlFor="chance-filter">
                  Chance
                </label>
                <select
                  id="chance-filter"
                  className={selectClass}
                  value={chance}
                  onChange={(e) => setChance(e.target.value)}
                >
                  <option value="">Any chance</option>
                  {GROUPS.map((g) => (
                    <option key={g} value={g}>
                      {CHANCE_LABEL[g]}
                    </option>
                  ))}
                </select>
                <span className="ml-auto font-mono text-muted" aria-live="polite">
                  {filtered.length} {filtered.length === 1 ? "topic" : "topics"}
                </span>
              </div>

              <div className="mt-6 grid gap-6 lg:grid-cols-[1.25fr_1fr]">
                <div className="space-y-6">
                  {filtered.length === 0 && (
                    <EmptyState title="No topics match these filters">
                      Try &quot;All&quot; marks or another unit.
                    </EmptyState>
                  )}
                  {GROUPS.map((g) => {
                    const items = filtered.filter((t) => t.chance === g);
                    if (!items.length) return null;
                    return (
                      <section key={g} aria-label={`${CHANCE_LABEL[g]} topics`}>
                        <h2 className="mb-3 flex items-center gap-3 font-mono text-sm tracking-wider text-muted">
                          {CHANCE_LABEL[g].toUpperCase()} · {items.length}
                          <span className="h-px flex-1 bg-[var(--border)]" />
                        </h2>
                        <ul className="space-y-3">
                          {items.map((t) => (
                            <TopicRow
                              key={t.topic_id}
                              t={t}
                              rank={ranks.get(t.topic_id) ?? 0}
                              selected={selected?.topic_id === t.topic_id}
                              onSelect={(el) => select(t, el)}
                            />
                          ))}
                        </ul>
                      </section>
                    );
                  })}
                </div>
                <aside
                  id="topic-inspector"
                  aria-label="Topic details"
                  className="card sticky top-24 hidden h-fit p-6 lg:block"
                >
                  {selected && (
                    <Inspector
                      t={selected}
                      rank={ranks.get(selected.topic_id) ?? 0}
                      onClose={() => undefined}
                      sheet={false}
                    />
                  )}
                </aside>
              </div>
            </>
          )}

          <p className="mt-10 text-center text-muted">
            Predictions come from patterns in past papers
            {data.model ? ` (method: ${data.model.method_label})` : ""}. They help you prioritise
            — they are likely, not guaranteed.
          </p>
        </>
      )}

      {sheetOpen && selected && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button
            type="button"
            className="absolute inset-0 bg-black/40"
            aria-label="Close topic details"
            tabIndex={-1}
            onClick={closeSheet}
          />
          <div
            role="dialog"
            aria-modal="true"
            aria-label={selected.label}
            className="absolute inset-x-0 bottom-0 max-h-[88vh] overflow-y-auto rounded-t-2xl border-t border-line bg-card p-5 pb-8"
          >
            <div className="mx-auto mb-4 h-1.5 w-12 rounded-full bg-[var(--border)]" aria-hidden="true" />
            <Inspector
              t={selected}
              rank={ranks.get(selected.topic_id) ?? 0}
              onClose={closeSheet}
              sheet
            />
          </div>
        </div>
      )}
    </Page>
  );
}
