"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { IconFlag } from "./icons";
import { ErrorBox, btnSecondary, inputClass } from "./ui";

/** "Report a mistake" for a question (wrong OCR text, wrong topic, ...). */
export function ReportButton({ questionId }: { questionId: number }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle");
  const [error, setError] = useState<string>();

  if (state === "sent") return <p className="text-sm text-success">Thanks — an admin will check it.</p>;
  if (!open)
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="inline-flex min-h-11 items-center gap-1.5 text-sm text-muted hover:text-ink"
      >
        <IconFlag size={16} /> Report a mistake
      </button>
    );
  return (
    <form
      className="mt-2 space-y-2"
      onSubmit={async (e) => {
        e.preventDefault();
        setState("sending");
        setError(undefined);
        try {
          await api("/reports", {
            method: "POST",
            body: JSON.stringify({ question_id: questionId, reason }),
          });
          setState("sent");
        } catch (err) {
          setError(err instanceof Error ? err.message : "Could not send");
          setState("idle");
        }
      }}
    >
      <label htmlFor={`report-${questionId}`} className="block text-sm font-medium">
        What is wrong?
      </label>
      <textarea
        id={`report-${questionId}`}
        className={`${inputClass} min-h-20 py-2`}
        minLength={5}
        maxLength={1000}
        required
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        placeholder="e.g. The text says IPvé6, it should be IPv6"
      />
      {error && <ErrorBox message={error} />}
      <div className="flex gap-2">
        <button className={btnSecondary} disabled={state === "sending"}>
          Send report
        </button>
        <button type="button" className="min-h-11 px-3 text-muted" onClick={() => setOpen(false)}>
          Cancel
        </button>
      </div>
    </form>
  );
}
