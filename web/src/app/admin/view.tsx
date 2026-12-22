"use client";

import Link from "next/link";
import { useState } from "react";
import { RetrainButton } from "@/components/retrain";
import { ErrorBox, Page, StatusChip, btnPrimary, btnSecondary, cx, inputClass } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { SEASON_LABEL } from "@/lib/format";
import type { Paper, Report, Subject, Unit } from "@/lib/types";

type Metrics = {
  papers_by_status: Record<string, number>;
  ocr: { timed_papers: number; avg_seconds: number | null; p95_seconds: number | null; failed: number };
  queue: { jobs_waiting: number | null };
  api: { count: number; p50_ms: number | null; p95_ms: number | null; errors_5xx: number };
  model: { version: string; method: string } | null;
};

function Section({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section aria-labelledby={id} className="card p-5">
      <h2 id={id} className="text-xl font-semibold">
        {title}
      </h2>
      <div className="mt-3">{children}</div>
    </section>
  );
}

function PendingUploads() {
  const { data, error } = useApi<Paper[]>("/papers?status_filter=needs_review");
  if (error) return <ErrorBox message={error.message} />;
  if (data?.length === 0) return <p className="text-muted">No papers waiting for review.</p>;
  return (
    <ul className="divide-y divide-[var(--border)]">
      {data?.map((p) => (
        <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
          <span>
            <span className="font-mono text-blue">{p.subject_code}</span>{" "}
            <span className="font-mono">
              {SEASON_LABEL[p.exam_season]} {p.exam_year}
            </span>
            <span className="block text-sm text-muted">{p.original_filename}</span>
          </span>
          <span className="flex items-center gap-2">
            <StatusChip status={p.status} />
            <Link href={`/papers/${p.id}`} className={btnSecondary}>
              Review
            </Link>
          </span>
        </li>
      ))}
    </ul>
  );
}

function Reports() {
  const { data, error, reload } = useApi<Report[]>("/admin/reports");
  const [err, setErr] = useState<string>();
  async function setStatus(id: number, status: Report["status"]) {
    try {
      await api(`/admin/reports/${id}`, { method: "PATCH", body: JSON.stringify({ status }) });
      reload();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed");
    }
  }
  if (error) return <ErrorBox message={error.message} />;
  if (data?.length === 0) return <p className="text-muted">No open reports. Nice.</p>;
  return (
    <ul className="space-y-3">
      {err && <ErrorBox message={err} />}
      {data?.map((r) => (
        <li key={r.id} className="rounded-xl border border-line p-4">
          <p className="font-medium">{r.reason}</p>
          {r.question_text && <p className="mt-1 text-muted">On: “{r.question_text}”</p>}
          <p className="mt-1 text-sm text-muted">
            {r.reporter_email ?? "unknown"} · <span className="font-mono">{r.created_at.slice(0, 10)}</span>
          </p>
          <div className="mt-2 flex gap-2">
            <button type="button" className={btnSecondary} onClick={() => setStatus(r.id, "resolved")}>
              Mark fixed
            </button>
            <button type="button" className="min-h-11 px-3 text-muted" onClick={() => setStatus(r.id, "dismissed")}>
              Dismiss
            </button>
          </div>
        </li>
      ))}
    </ul>
  );
}

function UnitEditor() {
  const subjects = useApi<Subject[]>("/subjects");
  const [subjectId, setSubjectId] = useState<number>();
  const [units, setUnits] = useState<Pick<Unit, "number" | "name">[]>([]);
  const [msg, setMsg] = useState<string>();
  const [err, setErr] = useState<string>();
  const subject = subjects.data?.find((s) => s.id === subjectId);

  const [syncedFrom, setSyncedFrom] = useState<Subject>();
  if (subject && subject !== syncedFrom) {
    setSyncedFrom(subject);
    setUnits(subject.units.map(({ number, name }) => ({ number, name })));
  }

  async function save() {
    setErr(undefined);
    try {
      await api(`/subjects/${subjectId}/units`, { method: "PUT", body: JSON.stringify(units) });
      setMsg("Saved.");
      subjects.reload();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed");
    }
  }

  async function recluster() {
    setErr(undefined);
    try {
      await api(`/subjects/${subjectId}/recluster`, { method: "POST" });
      setMsg("Re-grouping topics and refreshing predictions in the background.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed");
    }
  }

  return (
    <div className="space-y-4">
      <label htmlFor="unit-subject" className="block font-medium">
        Subject
      </label>
      <select
        id="unit-subject"
        className={inputClass}
        value={subjectId ?? ""}
        onChange={(e) => {
          setSubjectId(Number(e.target.value) || undefined);
          setMsg(undefined);
        }}
      >
        <option value="">Choose a subject</option>
        {subjects.data?.map((s) => (
          <option key={s.id} value={s.id}>
            {s.code} · {s.name}
          </option>
        ))}
      </select>
      {subject && (
        <>
          <ol className="space-y-2">
            {units.map((u, i) => (
              <li key={i} className="flex items-center gap-2">
                <span className="w-8 font-mono text-muted">{u.number}</span>
                <label className="sr-only" htmlFor={`unit-${i}`}>
                  Unit {u.number} name
                </label>
                <input
                  id={`unit-${i}`}
                  className={inputClass}
                  value={u.name}
                  onChange={(e) => setUnits(units.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))}
                />
                <button
                  type="button"
                  className="min-h-11 px-2 text-sm text-danger"
                  aria-label={`Remove unit ${u.number}`}
                  onClick={() => setUnits(units.filter((_, j) => j !== i))}
                >
                  Remove
                </button>
              </li>
            ))}
          </ol>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className={btnSecondary}
              disabled={units.length >= 10}
              onClick={() =>
                setUnits([...units, { number: Math.max(0, ...units.map((u) => u.number)) + 1, name: "" }])
              }
            >
              Add unit
            </button>
            <button type="button" className={btnPrimary} onClick={save}>
              Save units
            </button>
            <button type="button" className={btnSecondary} onClick={recluster}>
              Re-group topics &amp; refresh predictions
            </button>
          </div>
        </>
      )}
      {msg && <p role="status" className="text-success">{msg}</p>}
      {err && <ErrorBox message={err} />}
    </div>
  );
}

function MetricsPanel() {
  const { data, error, reload } = useApi<Metrics>("/metrics");
  if (error) return <ErrorBox message={error.message} />;
  if (!data) return null;
  const tiles = [
    { label: "Papers done", value: data.papers_by_status.done },
    { label: "Waiting for review", value: data.papers_by_status.needs_review },
    { label: "Failed OCR", value: data.ocr.failed },
    { label: "Avg OCR time", value: data.ocr.avg_seconds !== null ? `${data.ocr.avg_seconds}s` : "—" },
    { label: "Jobs in queue", value: data.queue.jobs_waiting ?? "—" },
    { label: "API p95 latency", value: data.api.p95_ms !== null ? `${data.api.p95_ms} ms` : "—" },
  ];
  return (
    <>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {tiles.map((t) => (
          <div key={t.label} className="rounded-xl bg-inset p-3">
            <dt className="text-sm text-muted">{t.label}</dt>
            <dd className="font-mono text-2xl">{t.value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-3 text-sm text-muted">
        Model:{" "}
        {data.model ? (
          <span className="font-mono">
            {data.model.method} · {data.model.version}
          </span>
        ) : (
          "not trained yet"
        )}
      </p>
      <div className="mt-4 border-t border-line pt-4">
        <RetrainButton onDone={reload} />
      </div>
    </>
  );
}

function AddSubject() {
  const [form, setForm] = useState({ code: "", name: "", regulation: "2021", semester: "4" });
  const [msg, setMsg] = useState<string>();
  const [err, setErr] = useState<string>();
  const field = (key: keyof typeof form, label: string, mono = false, type = "text") => (
    <div>
      <label htmlFor={`new-${key}`} className="mb-1 block font-medium">
        {label}
      </label>
      <input
        id={`new-${key}`}
        type={type}
        required
        className={cx(inputClass, mono && "font-mono")}
        value={form[key]}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })}
      />
    </div>
  );
  return (
    <form
      className="space-y-3"
      onSubmit={async (e) => {
        e.preventDefault();
        setErr(undefined);
        try {
          const s = await api<Subject>("/subjects", {
            method: "POST",
            body: JSON.stringify({
              code: form.code.trim().toUpperCase(),
              name: form.name.trim(),
              regulation: Number(form.regulation),
              semester: Number(form.semester),
            }),
          });
          setMsg(`Added ${s.code}. Now add its units under "Syllabus units" (reload to see it).`);
          setForm({ ...form, code: "", name: "" });
        } catch (ex) {
          setErr(ex instanceof Error ? ex.message : "Failed");
        }
      }}
    >
      <div className="grid gap-3 sm:grid-cols-2">
        {field("code", "Subject code", true)}
        {field("name", "Subject name")}
        {field("regulation", "Regulation (year)", true, "number")}
        {field("semester", "Semester", true, "number")}
      </div>
      <button className={btnPrimary}>Add subject</button>
      {msg && <p role="status" className="text-success">{msg}</p>}
      {err && <ErrorBox message={err} />}
    </form>
  );
}

export function AdminView() {
  return (
    <Page wide>
      <h1 className="text-3xl font-semibold md:text-4xl">Admin</h1>
      <div className={cx("mt-6 grid gap-6 lg:grid-cols-2")}>
        <Section id="pending-h" title="Papers waiting for review">
          <PendingUploads />
        </Section>
        <Section id="reports-h" title="Reported mistakes">
          <Reports />
        </Section>
        <Section id="units-h" title="Syllabus units">
          <UnitEditor />
        </Section>
        <Section id="health-h" title="System health">
          <MetricsPanel />
        </Section>
        <Section id="add-h" title="Add a subject">
          <AddSubject />
        </Section>
      </div>
    </Page>
  );
}
