"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { IconFile, IconUpload } from "@/components/icons";
import { Stepper } from "@/components/stepper";
import { EmptyState, ErrorBox, Page, StatusChip, btnPrimary, btnSecondary, cx, inputClass } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { SEASON_LABEL } from "@/lib/format";
import type { Paper, Subject } from "@/lib/types";

const ACCEPT = ".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png";
const MAX_MB = 20;

export function UploadView() {
  const subjects = useApi<Subject[]>("/subjects");
  const papers = useApi<Paper[]>("/papers");
  const [subjectId, setSubjectId] = useState("");
  const [year, setYear] = useState(String(new Date().getFullYear()));
  const [season, setSeason] = useState("apr_may");
  const [rights, setRights] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [created, setCreated] = useState<Paper>();
  const inputRef = useRef<HTMLInputElement>(null);
  const { reload } = papers;

  // Refresh statuses while something is still being read.
  const pending = papers.data?.some((p) => p.status === "queued" || p.status === "processing");
  useEffect(() => {
    if (!pending) return;
    const t = setInterval(reload, 4000);
    return () => clearInterval(t);
  }, [pending, reload]);

  function addFiles(list: FileList | null) {
    if (!list) return;
    const next = [...files, ...Array.from(list)];
    const tooBig = next.find((f) => f.size > MAX_MB * 1024 * 1024);
    setError(tooBig ? `${tooBig.name} is larger than ${MAX_MB} MB.` : undefined);
    setFiles(next.filter((f) => f.size <= MAX_MB * 1024 * 1024));
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(undefined);
    if (!files.length) return setError("Choose a PDF or photos of the paper first.");
    const form = new FormData();
    form.set("subject_id", subjectId);
    form.set("exam_year", year);
    form.set("exam_season", season);
    form.set("rights_confirmed", String(rights));
    files.forEach((f) => form.append("files", f));
    setBusy(true);
    try {
      const paper = await api<Paper>("/papers", { method: "POST", body: form });
      setCreated(paper);
      setFiles([]);
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Page wide>
      <h1 className="text-3xl font-semibold md:text-4xl">Upload a past paper</h1>
      <p className="mt-2 text-muted">
        A PDF, or clear photos of each page. We read the questions; you check them before they
        count.
      </p>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1.2fr_1fr]">
        <form onSubmit={submit} className="card space-y-5 p-5 md:p-6" noValidate>
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              addFiles(e.dataTransfer.files);
            }}
            className={cx(
              "flex flex-col items-center gap-3 rounded-xl border-2 border-dashed p-8 text-center",
              dragging ? "border-blue bg-blue-soft" : "border-line bg-inset/40",
            )}
          >
            <IconUpload size={32} className="text-blue" />
            <p className="font-medium">Drag and drop the paper here</p>
            <p className="text-sm text-muted">
              PDF (up to 10 pages) or JPG/PNG photos · up to {MAX_MB} MB each
            </p>
            <button type="button" className={btnSecondary} onClick={() => inputRef.current?.click()}>
              Choose files
            </button>
            <input
              ref={inputRef}
              type="file"
              multiple
              accept={ACCEPT}
              className="sr-only"
              aria-label="Choose paper files"
              onChange={(e) => {
                addFiles(e.target.files);
                e.target.value = "";
              }}
            />
          </div>
          {files.length > 0 && (
            <ul className="space-y-2">
              {files.map((f, i) => (
                <li key={`${f.name}-${i}`} className="flex items-center gap-3 rounded-lg bg-inset px-3 py-2">
                  <IconFile size={18} className="text-muted" />
                  <span className="flex-1 truncate">{f.name}</span>
                  <span className="font-mono text-sm text-muted">{(f.size / 1024 / 1024).toFixed(1)} MB</span>
                  <button
                    type="button"
                    className="min-h-11 px-2 text-sm text-danger"
                    onClick={() => setFiles(files.filter((_, j) => j !== i))}
                    aria-label={`Remove ${f.name}`}
                  >
                    Remove
                  </button>
                </li>
              ))}
            </ul>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label htmlFor="subject" className="mb-1 block font-medium">
                Subject
              </label>
              <select
                id="subject"
                required
                className={inputClass}
                value={subjectId}
                onChange={(e) => setSubjectId(e.target.value)}
              >
                <option value="">Choose a subject</option>
                {subjects.data?.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.code} · {s.name} (R{s.regulation})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="season" className="mb-1 block font-medium">
                Exam session
              </label>
              <select id="season" className={inputClass} value={season} onChange={(e) => setSeason(e.target.value)}>
                <option value="apr_may">Apr/May</option>
                <option value="nov_dec">Nov/Dec</option>
              </select>
            </div>
            <div>
              <label htmlFor="year" className="mb-1 block font-medium">
                Year
              </label>
              <input
                id="year"
                type="number"
                min={2000}
                max={2100}
                inputMode="numeric"
                className={cx(inputClass, "font-mono")}
                value={year}
                onChange={(e) => setYear(e.target.value)}
              />
            </div>
          </div>

          <label className="flex min-h-11 items-start gap-3">
            <input
              type="checkbox"
              className="mt-1 h-5 w-5 accent-[var(--blue)]"
              checked={rights}
              onChange={(e) => setRights(e.target.checked)}
            />
            <span>I can share this paper (it is a university question paper, not someone&apos;s answer script).</span>
          </label>

          {error && <ErrorBox message={error} />}
          <button className={cx(btnPrimary, "w-full sm:w-auto")} disabled={busy || !subjectId || !rights}>
            {busy ? "Uploading…" : "Upload paper"}
          </button>

          {created && (
            <div role="status" className="rounded-xl bg-blue-soft p-4">
              <p className="font-medium">Uploaded! We are reading the questions now.</p>
              <p className="text-sm text-muted">
                This usually takes under a minute. You will review them next — see &quot;Your
                uploads&quot;.
              </p>
            </div>
          )}
        </form>

        <section aria-labelledby="mine-h">
          <h2 id="mine-h" className="text-2xl font-semibold">
            Your uploads
          </h2>
          <div className="mt-3 space-y-3">
            {papers.error && <ErrorBox message={papers.error.message} onRetry={reload} />}
            {papers.data?.length === 0 && (
              <EmptyState title="Nothing uploaded yet">Your papers and their progress will show up here.</EmptyState>
            )}
            {papers.data?.map((p) => (
              <article key={p.id} className="card space-y-3 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p>
                    <span className="font-mono text-blue">{p.subject_code}</span> ·{" "}
                    <span className="font-mono">
                      {SEASON_LABEL[p.exam_season]} {p.exam_year}
                    </span>
                  </p>
                  <StatusChip status={p.status} />
                </div>
                <Stepper status={p.status} />
                {p.status === "failed" && p.error && <p className="text-sm text-danger">{p.error}</p>}
                <div className="flex flex-wrap gap-2">
                  {(p.status === "needs_review" || p.status === "done") && (
                    <Link href={`/papers/${p.id}`} className={p.status === "needs_review" ? btnPrimary : btnSecondary}>
                      {p.status === "needs_review" ? "Review questions" : "View questions"}
                    </Link>
                  )}
                  {p.status === "failed" && (
                    <button
                      type="button"
                      className={btnSecondary}
                      onClick={async () => {
                        try {
                          await api(`/papers/${p.id}/retry`, { method: "POST" });
                          reload();
                        } catch (err) {
                          setError(err instanceof Error ? err.message : "Retry failed");
                        }
                      }}
                    >
                      Try again
                    </button>
                  )}
                </div>
              </article>
            ))}
          </div>
        </section>
      </div>
    </Page>
  );
}
