"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { IconSearch } from "@/components/icons";
import { ReportButton } from "@/components/report";
import { EmptyState, ErrorBox, Page, Skeleton, btnPrimary, selectClass } from "@/components/ui";
import { useApi } from "@/lib/api";
import { SEASON_LABEL } from "@/lib/format";
import type { SearchResult, Subject } from "@/lib/types";

/** Highlight the words the student searched for (plain text in, React nodes out: no HTML injection). */
function Highlight({ text, query }: { text: string; query: string }) {
  const words = query
    .replace(/["-]/g, " ")
    .split(/\s+/)
    .filter((w) => w.length >= 2 && w.toLowerCase() !== "or")
    .map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (!words.length) return <>{text}</>;
  const re = new RegExp(`(${words.join("|")}\\w*)`, "gi");
  return (
    <>
      {text.split(re).map((part, i) =>
        i % 2 === 1 ? (
          <mark key={i} className="swipe bg-transparent text-ink">
            {part}
          </mark>
        ) : (
          part
        ),
      )}
    </>
  );
}

export function SearchView() {
  const params = useSearchParams();
  const router = useRouter();
  const q = params.get("q") ?? "";
  const subject = params.get("subject_id") ?? "";
  const marks = params.get("marks") ?? "";
  const unit = params.get("unit") ?? "";
  const [text, setText] = useState(q);
  const subjects = useApi<Subject[]>("/subjects");

  const query = new URLSearchParams();
  if (q) query.set("q", q);
  if (subject) query.set("subject_id", subject);
  if (marks) query.set("marks", marks);
  if (unit) query.set("unit", unit);
  const results = useApi<SearchResult>(q.trim().length >= 2 ? `/search?${query}` : null);

  function go(patch: Record<string, string>) {
    const next = new URLSearchParams(params.toString());
    for (const [k, v] of Object.entries(patch)) {
      if (v) next.set(k, v);
      else next.delete(k);
    }
    router.replace(`/search?${next}`);
  }

  return (
    <Page wide>
      <h1 className="text-3xl font-semibold md:text-4xl">Search past questions</h1>
      <form
        role="search"
        className="mt-5 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          go({ q: text.trim() });
        }}
      >
        <label htmlFor="q" className="sr-only">
          Search words
        </label>
        <div className="relative flex-1">
          <IconSearch className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <input
            id="q"
            className="min-h-12 w-full rounded-xl border border-line bg-card pl-10 pr-3"
            placeholder='e.g. routing, "RSA algorithm", firewall -types'
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </div>
        <button className={btnPrimary}>Search</button>
      </form>

      <div className="mt-4 flex flex-wrap gap-3">
        <label className="sr-only" htmlFor="f-subject">
          Subject
        </label>
        <select
          id="f-subject"
          className={selectClass}
          value={subject}
          onChange={(e) => go({ subject_id: e.target.value })}
        >
          <option value="">All subjects</option>
          {subjects.data?.map((s) => (
            <option key={s.id} value={s.id}>
              {s.code} · {s.name}
            </option>
          ))}
        </select>
        <label className="sr-only" htmlFor="f-marks">
          Marks
        </label>
        <select
          id="f-marks"
          className={selectClass}
          value={marks}
          onChange={(e) => go({ marks: e.target.value })}
        >
          <option value="">Any marks</option>
          <option value="2">2 marks</option>
          <option value="13">13 marks</option>
          <option value="15">15 marks</option>
        </select>
        <label className="sr-only" htmlFor="f-unit">
          Unit
        </label>
        <select
          id="f-unit"
          className={selectClass}
          value={unit}
          onChange={(e) => go({ unit: e.target.value })}
        >
          <option value="">Any unit</option>
          {[1, 2, 3, 4, 5].map((n) => (
            <option key={n} value={n}>
              Unit {n}
            </option>
          ))}
        </select>
      </div>

      <div className="mt-6" aria-live="polite">
        {!q && (
          <EmptyState title="Type a few words to search">
            Search matches word forms too: &quot;routing&quot; also finds &quot;route&quot;. Use
            quotes for an exact phrase and a minus sign to leave a word out.
          </EmptyState>
        )}
        {results.error && <ErrorBox message={results.error.message} />}
        {results.loading && q && <Skeleton lines={3} />}
        {results.data && !results.loading && (
          <>
            <p className="mb-4 text-muted">
              <span className="font-mono">{results.data.total}</span>{" "}
              {results.data.total === 1 ? "question" : "questions"} in{" "}
              <span className="font-mono">{results.data.groups.length}</span>{" "}
              {results.data.groups.length === 1 ? "topic" : "topics"}
            </p>
            {results.data.total === 0 && (
              <EmptyState title="No questions found">
                Try fewer or different words, or clear the filters.
              </EmptyState>
            )}
            <div className="space-y-5">
              {results.data.groups.map((g) => (
                <section key={`${g.subject_id}-${g.topic_id ?? g.questions[0].id}`} className="card p-5">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <h2 className="text-xl font-semibold">
                      {g.topic_id ? (
                        <Link href={`/topics/${g.topic_id}`} className="hover:text-blue hover:underline">
                          {g.topic_label}
                        </Link>
                      ) : (
                        "Not grouped yet"
                      )}
                    </h2>
                    <span className="font-mono text-sm text-blue">{g.subject_code}</span>
                  </div>
                  <ul className="mt-3 divide-y divide-[var(--border)]">
                    {g.questions.map((qq) => (
                      <li key={qq.id} className="py-3">
                        <p className="text-[17px]">
                          <Highlight text={qq.text} query={q} />
                        </p>
                        <div className="mt-2 flex flex-wrap gap-2">
                          <span className="chip font-mono">
                            {SEASON_LABEL[qq.exam_season]} {qq.exam_year}
                          </span>
                          <span className="chip font-mono">{qq.marks} marks</span>
                          {qq.unit_number && <span className="chip">Unit {qq.unit_number}</span>}
                        </div>
                        <ReportButton questionId={qq.id} />
                      </li>
                    ))}
                  </ul>
                </section>
              ))}
            </div>
          </>
        )}
      </div>
    </Page>
  );
}
