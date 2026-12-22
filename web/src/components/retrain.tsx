"use client";

import { useEffect, useRef, useState } from "react";
import { btnSecondary, cx } from "@/components/ui";
import { api } from "@/lib/api";

type JobResult = {
  model_version: string;
  method_label: string;
  topic_level_reliable: boolean;
  reason: string;
};
type JobStatus = { status: string; result?: JobResult };

const POLL_MS = 2000;
const GIVE_UP_MS = 30 * 60 * 1000; // same as the job's timeout in the worker

/** Admin button: queue a retrain in the worker and follow it until it finishes.
 *  Training also runs by itself after every approved paper; this is for "do it now". */
export function RetrainButton({ onDone }: { onDone?: () => void }) {
  const [phase, setPhase] = useState<"idle" | "running" | "done" | "failed">("idle");
  const [message, setMessage] = useState("");
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  async function start() {
    setPhase("running");
    setMessage("Queued: waiting for the worker…");
    try {
      const { job_id } = await api<{ job_id: string }>("/admin/retrain", { method: "POST" });
      const started = Date.now();
      while (alive.current && Date.now() - started < GIVE_UP_MS) {
        await new Promise((r) => setTimeout(r, POLL_MS));
        const job = await api<JobStatus>(`/admin/jobs/${job_id}`);
        if (!alive.current) return;
        if (job.status === "started") setMessage("Training: testing every method on past exams…");
        if (job.status === "finished" && job.result) {
          const r = job.result;
          setPhase("done");
          setMessage(
            `Done. Now using “${r.method_label}” (version ${r.model_version}). ` +
              (r.topic_level_reliable ? "Topic predictions passed the test." : r.reason),
          );
          onDone?.();
          return;
        }
        if (job.status === "failed" || job.status === "stopped" || job.status === "canceled") {
          setPhase("failed");
          setMessage("Training failed. Check the worker logs (docker compose logs worker).");
          return;
        }
      }
      if (alive.current) {
        setPhase("failed");
        setMessage("Still not finished. Check the worker logs.");
      }
    } catch (e) {
      if (!alive.current) return;
      setPhase("failed");
      setMessage(e instanceof Error ? e.message : "Could not start training.");
    }
  }

  return (
    <div>
      <button
        type="button"
        className={btnSecondary}
        onClick={start}
        disabled={phase === "running"}
        aria-describedby="retrain-help"
      >
        {phase === "running" ? "Retraining…" : "Retrain now"}
      </button>
      <p id="retrain-help" className="mt-2 text-sm text-muted">
        Runs the past-exam test for every method, keeps the best one and refreshes all
        predictions. This also happens by itself after each approved paper.
      </p>
      <p
        role="status"
        aria-live="polite"
        className={cx(
          "mt-2 text-sm",
          phase === "failed" ? "text-danger" : phase === "done" ? "text-success" : "text-ink",
        )}
      >
        {message}
      </p>
    </div>
  );
}
