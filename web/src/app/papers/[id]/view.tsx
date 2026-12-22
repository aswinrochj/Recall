"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuth } from "@/components/auth";
import { IconAlert } from "@/components/icons";
import { Stepper } from "@/components/stepper";
import {
  Breadcrumb,
  ErrorBox,
  Page,
  Skeleton,
  StatusChip,
  btnDanger,
  btnPrimary,
  btnSecondary,
  cx,
  inputClass,
} from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { SEASON_LABEL } from "@/lib/format";
import type { PaperDetail, PaperQuestion, Subject } from "@/lib/types";

const DEFAULT_MARKS = { A: 2, B: 13, C: 15 } as const;
const small = "min-h-11 rounded-lg border border-line bg-inset px-2";

export function ReviewView() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { user } = useAuth();
  const [deleteError, setDeleteError] = useState<string>();
  const paper = useApi<PaperDetail>(`/papers/${id}`);
  const subject = useApi<Subject>(
    paper.data ? `/subjects/${paper.data.subject_id}` : null,
  );
  const [questions, setQuestions] = useState<PaperQuestion[]>([]);
  const [page, setPage] = useState(1);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string>();
  const [error, setError] = useState<string>();
  const { reload } = paper;

  const status = paper.data?.status;
  // When fresh data arrives from the server, show its questions (adjust state during render).
  const [syncedFrom, setSyncedFrom] = useState<PaperDetail>();
  if (paper.data && paper.data !== syncedFrom) {
    setSyncedFrom(paper.data);
    setQuestions(paper.data.questions);
  }
  useEffect(() => {
    if (status !== "queued" && status !== "processing") return;
    const t = setInterval(reload, 4000);
    return () => clearInterval(t);
  }, [status, reload]);

  if (paper.error)
    return (
      <Page>
        <ErrorBox message={paper.error.message} />
      </Page>
    );
  if (!paper.data)
    return (
      <Page wide>
        <Skeleton lines={4} />
      </Page>
    );

  const p = paper.data;
  const editable = p.status === "needs_review";
  const units = subject.data?.units ?? [];

  function update(i: number, patch: Partial<PaperQuestion>) {
    setQuestions((qs) => qs.map((q, j) => (j === i ? { ...q, ...patch } : q)));
    setMessage(undefined);
  }

  async function save(): Promise<boolean> {
    setSaving(true);
    setError(undefined);
    try {
      const body = questions.map(({ part, label, marks, unit_id, text }) => ({
        part,
        label,
        marks,
        unit_id,
        text,
      }));
      const fresh = await api<PaperDetail>(`/papers/${p.id}/questions`, {
        method: "PUT",
        body: JSON.stringify(body),
      });
      setQuestions(fresh.questions);
      setMessage("Saved.");
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
      return false;
    } finally {
      setSaving(false);
    }
  }

  async function approve() {
    if (!(await save())) return;
    try {
      await api(`/papers/${p.id}/approve`, { method: "POST" });
      router.push("/upload");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not approve");
    }
  }

  const flagged = questions.filter((q) => q.needs_check).length;

  return (
    <Page wide>
      <Breadcrumb
        items={[
          { href: "/upload", label: "Uploads" },
          { label: `Paper ${p.id}` },
        ]}
      />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-3xl font-semibold">
          Review: <span className="font-mono text-blue">{p.subject_code}</span>{" "}
          <span className="font-mono">
            {SEASON_LABEL[p.exam_season]} {p.exam_year}
          </span>
        </h1>
        <div className="flex items-center gap-3">
          <StatusChip status={p.status} />
          {user?.role === "admin" && (
            <button
              type="button"
              className={btnDanger}
              onClick={async () => {
                const used =
                  p.status === "done"
                    ? " Its questions will be removed and the model retrained."
                    : "";
                if (
                  !window.confirm(
                    `Delete paper ${p.id} (${p.subject_code} ${SEASON_LABEL[p.exam_season]} ${p.exam_year})?${used}`,
                  )
                )
                  return;
                try {
                  await api(`/papers/${p.id}`, { method: "DELETE" });
                  router.push("/upload");
                } catch (err) {
                  setDeleteError(
                    err instanceof Error ? err.message : "Could not delete",
                  );
                }
              }}
            >
              Delete this paper
            </button>
          )}
        </div>
      </div>
      {deleteError && (
        <div className="mt-3">
          <ErrorBox message={deleteError} />
        </div>
      )}
      <div className="mt-3">
        <Stepper status={p.status} />
      </div>

      {(p.status === "queued" || p.status === "processing") && (
        <p className="mt-6 text-muted" role="status">
          Reading the paper… this page updates by itself.
        </p>
      )}
      {p.status === "failed" && (
        <div className="mt-6">
          <ErrorBox message={p.error ?? "Reading failed."} />
        </div>
      )}

      {(editable || p.status === "done") && (
        <div className="mt-6 grid gap-6 lg:grid-cols-2">
          <section
            aria-label="Scanned page"
            className="lg:sticky lg:top-24 lg:h-fit"
          >
            {p.pages.length > 1 && (
              <div
                className="mb-3 flex flex-wrap gap-2"
                role="group"
                aria-label="Page"
              >
                {p.pages.map((pg) => (
                  <button
                    key={pg.page_number}
                    type="button"
                    aria-pressed={page === pg.page_number}
                    onClick={() => setPage(pg.page_number)}
                    className={cx(
                      "min-h-11 min-w-11 rounded-lg border font-mono",
                      page === pg.page_number
                        ? "border-blue bg-blue text-white"
                        : "border-line bg-card",
                    )}
                  >
                    {pg.page_number}
                  </button>
                ))}
              </div>
            )}
            {p.pages
              .filter((pg) => pg.page_number === page)
              .map((pg) => (
                <figure key={pg.page_number} className="card overflow-hidden">
                  {/* eslint-disable-next-line @next/next/no-img-element -- private, cookie-protected image */}
                  <img
                    src={`/api${pg.image_url}`}
                    alt={`Page ${pg.page_number} of the uploaded paper`}
                    className="max-h-[75vh] w-full object-contain bg-white"
                  />
                  <figcaption className="px-4 py-2 font-mono text-sm text-muted">
                    Page {pg.page_number}
                    {pg.ocr_confidence !== null &&
                      ` · reading confidence ${Math.round(pg.ocr_confidence)}%`}
                  </figcaption>
                </figure>
              ))}
          </section>

          <section aria-labelledby="q-h">
            <h2 id="q-h" className="text-2xl font-semibold">
              Questions found ({questions.length})
            </h2>
            {editable && (
              <p className="mt-1 text-muted">
                Compare with the scan and fix any mistakes.{" "}
                {flagged > 0 && (
                  <strong className="text-high-text">
                    {flagged} need a closer look.
                  </strong>
                )}
              </p>
            )}
            <ol className="mt-4 space-y-3">
              {questions.map((q, i) => (
                <li
                  key={q.id ?? `new-${i}`}
                  className={cx(
                    "card space-y-3 p-4",
                    q.needs_check && "border-high-bar",
                  )}
                >
                  {q.needs_check && (
                    <p className="flex items-center gap-2 text-sm text-high-text">
                      <IconAlert size={16} /> Low reading confidence — please
                      check this one.
                    </p>
                  )}
                  <div className="flex flex-wrap gap-2">
                    <label className="text-sm">
                      <span className="block text-muted">Part</span>
                      <select
                        disabled={!editable}
                        className={small}
                        value={q.part}
                        onChange={(e) => {
                          const part = e.target.value as PaperQuestion["part"];
                          update(i, { part, marks: DEFAULT_MARKS[part] });
                        }}
                      >
                        <option value="A">A</option>
                        <option value="B">B</option>
                        <option value="C">C</option>
                      </select>
                    </label>
                    <label className="text-sm">
                      <span className="block text-muted">Question no.</span>
                      <input
                        disabled={!editable}
                        className={cx(small, "w-24 font-mono")}
                        value={q.label}
                        onChange={(e) => update(i, { label: e.target.value })}
                      />
                    </label>
                    <label className="text-sm">
                      <span className="block text-muted">Marks</span>
                      <input
                        disabled={!editable}
                        type="number"
                        min={1}
                        max={20}
                        className={cx(small, "w-20 font-mono")}
                        value={q.marks}
                        onChange={(e) =>
                          update(i, { marks: Number(e.target.value) })
                        }
                      />
                    </label>
                    <label className="text-sm">
                      <span className="block text-muted">Unit</span>
                      <select
                        disabled={!editable}
                        className={small}
                        value={q.unit_id ?? ""}
                        onChange={(e) =>
                          update(i, {
                            unit_id: e.target.value
                              ? Number(e.target.value)
                              : null,
                          })
                        }
                      >
                        <option value="">Not sure</option>
                        {units.map((u) => (
                          <option key={u.id} value={u.id}>
                            {u.number}. {u.name}
                          </option>
                        ))}
                      </select>
                    </label>
                  </div>
                  <label className="block text-sm">
                    <span className="sr-only">Question text</span>
                    <textarea
                      disabled={!editable}
                      className={cx(inputClass, "min-h-24 py-2 text-base")}
                      value={q.text}
                      onChange={(e) => update(i, { text: e.target.value })}
                    />
                  </label>
                  {editable && (
                    <button
                      type="button"
                      className="min-h-11 text-sm text-danger"
                      onClick={() =>
                        setQuestions(questions.filter((_, j) => j !== i))
                      }
                    >
                      Remove this question
                    </button>
                  )}
                </li>
              ))}
            </ol>
            {editable && (
              <div className="sticky bottom-20 mt-4 space-y-3 rounded-2xl border border-line bg-card p-4 md:bottom-4">
                {error && <ErrorBox message={error} />}
                {message && (
                  <p role="status" className="text-success">
                    {message}
                  </p>
                )}
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    className={btnSecondary}
                    onClick={() =>
                      setQuestions([
                        ...questions,
                        {
                          part: "A",
                          label: "",
                          marks: 2,
                          unit_id: null,
                          text: "",
                        },
                      ])
                    }
                  >
                    Add a question
                  </button>
                  <button
                    type="button"
                    className={btnSecondary}
                    onClick={save}
                    disabled={saving}
                  >
                    Save
                  </button>
                  <button
                    type="button"
                    className={btnPrimary}
                    onClick={approve}
                    disabled={saving || !questions.length}
                  >
                    Looks right — approve
                  </button>
                </div>
              </div>
            )}
          </section>
        </div>
      )}
    </Page>
  );
}
