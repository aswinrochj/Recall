"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useAuth } from "@/components/auth";
import { IconAlert, IconChevronRight, IconSearch } from "@/components/icons";
import { ChancePill, EmptyState, ErrorBox, LikelyNote, Page, Skeleton, btnPrimary, cx } from "@/components/ui";
import { useApi } from "@/lib/api";
import { pct } from "@/lib/format";
import type { Subject, TopPrediction } from "@/lib/types";

export function Dashboard() {
  const { user } = useAuth();
  const router = useRouter();
  const [q, setQ] = useState("");
  const subjects = useApi<Subject[]>("/subjects");
  const top = useApi<TopPrediction[]>("/predictions/top?limit=5");

  return (
    <Page wide>
      <h1 className="text-3xl font-semibold md:text-4xl">
        Hello{user?.name ? `, ${user.name.split(" ")[0]}` : ""}
      </h1>
      <p className="mt-1 text-muted">Pick a subject to see what is likely in its next exam.</p>

      <form
        role="search"
        className="mt-6 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (q.trim().length >= 2) router.push(`/search?q=${encodeURIComponent(q.trim())}`);
        }}
      >
        <label htmlFor="dash-search" className="sr-only">
          Search past questions
        </label>
        <div className="relative flex-1">
          <IconSearch className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <input
            id="dash-search"
            className="min-h-12 w-full rounded-xl border border-line bg-card pl-10 pr-3"
            placeholder="Search past questions, e.g. RSA algorithm"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </div>
        <button className={btnPrimary}>Search</button>
      </form>

      <div className="mt-8 grid gap-8 lg:grid-cols-[1.4fr_1fr]">
        <section aria-labelledby="subjects-h">
          <h2 id="subjects-h" className="text-2xl font-semibold">
            Your subjects
          </h2>
          <div className="mt-4">
            {subjects.error && <ErrorBox message={subjects.error.message} onRetry={subjects.reload} />}
            {subjects.loading && !subjects.data && <Skeleton lines={2} />}
            {subjects.data?.length === 0 && (
              <EmptyState title="No subjects yet">
                An admin adds subjects and their syllabus units. They will show up here.
              </EmptyState>
            )}
            <ul className="grid gap-4 sm:grid-cols-2">
              {subjects.data?.map((s) => (
                <li key={s.id}>
                  <Link
                    href={`/subjects/${s.id}`}
                    className="card flex h-full flex-col p-5 hover:border-blue"
                  >
                    <span className="font-mono text-lg text-blue">{s.code}</span>
                    <span className="mt-1 font-serif text-xl font-semibold">{s.name}</span>
                    <span className="mt-3 flex flex-wrap gap-2">
                      <span className="chip font-mono">Sem {s.semester}</span>
                      <span className="chip font-mono">R{s.regulation}</span>
                      <span className="chip">
                        <span className="font-mono">{s.papers_done}</span>
                        {s.papers_done === 1 ? "paper" : "papers"}
                      </span>
                    </span>
                    <span className="mt-auto flex items-center gap-1 pt-4 text-blue">
                      {s.papers_done ? "See predictions" : "No papers yet"}
                      <IconChevronRight size={18} />
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section aria-labelledby="top-h" className="card h-fit p-5">
          <h2 id="top-h" className="text-2xl font-semibold">
            Top predicted topics
          </h2>
          <p className="text-sm text-muted">Highest chance across all your subjects</p>
          {top.error && <ErrorBox message={top.error.message} />}
          {top.data?.length === 0 && (
            <p className="mt-4 text-muted">
              Predictions appear once reviewed papers are added and the model has run.
            </p>
          )}
          {top.data?.some((t) => !t.reliable) && (
            <div className="mt-4 flex items-start gap-3 rounded-xl bg-high-wash p-3 text-sm" role="note">
              <IconAlert size={18} className="mt-0.5 shrink-0 text-high-text" />
              <p>
                <strong className="font-semibold">Rough guesses for now.</strong> There are too few
                past papers to test these odds yet, so the percentages can be far off.
              </p>
            </div>
          )}
          <ol className="mt-4 divide-y divide-[var(--border)]">
            {top.data?.map((t, i) => (
              <li key={t.topic_id}>
                <Link
                  href={`/topics/${t.topic_id}`}
                  className="flex min-h-14 items-center gap-3 py-3 hover:text-blue"
                >
                  <span className="font-mono text-muted">#{i + 1}</span>
                  <span className="flex-1">
                    <span className={cx("font-serif text-lg", t.chance === "high" && "swipe")}>
                      {t.label}
                    </span>
                    <span className="block font-mono text-sm text-muted">{t.code}</span>
                  </span>
                  <span className="text-right">
                    <span className="block font-mono">{pct(t.probability)}</span>
                    <ChancePill chance={t.chance} />
                  </span>
                </Link>
              </li>
            ))}
          </ol>
          {!!top.data?.length && <LikelyNote className="mt-3" />}
        </section>
      </div>
    </Page>
  );
}
