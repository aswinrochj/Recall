"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useAuth } from "@/components/auth";
import { IconInfo } from "@/components/icons";
import { btnPrimary, btnSecondary, ErrorBox, inputClass, LikelyNote, cx } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { pct } from "@/lib/format";
import type { AuthConfig, Stats } from "@/lib/types";

// Illustration only (clearly labelled on the page): shows what the product looks like.
const PREVIEW = [
  { label: "RSA algorithm", w: 0.84, high: true },
  { label: "TCP congestion control", w: 0.78, high: true },
  { label: "Firewalls and their types", w: 0.6, high: false },
  { label: "OSI vs TCP/IP model", w: 0.52, high: false },
];

function GoogleMark() {
  return (
    <svg width="20" height="20" viewBox="0 0 48 48" aria-hidden="true">
      <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3A12 12 0 1 1 24 12c3 0 5.8 1.1 7.9 3l5.7-5.7A20 20 0 1 0 44 24c0-1.2-.1-2.3-.4-3.5z" />
      <path fill="#FF3D00" d="m6.3 14.7 6.6 4.8A12 12 0 0 1 24 12c3 0 5.8 1.1 7.9 3l5.7-5.7A20 20 0 0 0 6.3 14.7z" />
      <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2A12 12 0 0 1 12.7 28l-6.5 5A20 20 0 0 0 24 44z" />
      <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3a12 12 0 0 1-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.2-.1-2.3-.4-3.5z" />
    </svg>
  );
}

function SignIn() {
  const { data: config } = useApi<AuthConfig>("/auth/config");
  const { refresh } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  async function devLogin(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(undefined);
    try {
      await api("/auth/dev-login", { method: "POST", body: JSON.stringify({ email }) });
      await refresh();
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed");
    } finally {
      setBusy(false);
    }
  }

  if (!config) return <div className="h-12" />;
  return (
    <div className="space-y-4">
      {config.google_enabled ? (
        <a href="/api/auth/login" className={cx(btnPrimary, "w-full sm:w-auto")}>
          <span className="rounded-full bg-white p-0.5">
            <GoogleMark />
          </span>
          Sign in with college Google account
        </a>
      ) : (
        !config.dev_login_enabled && (
          <p className="text-muted">Sign-in is not set up yet. Ask your admin to configure Google sign-in.</p>
        )
      )}
      {config.email_domain && (
        <p className="text-sm text-muted">
          Only <span className="font-mono">@{config.email_domain}</span> accounts can sign in.
        </p>
      )}
      {config.dev_login_enabled && (
        <form onSubmit={devLogin} className="card max-w-md space-y-3 p-4">
          <p className="text-sm text-muted">
            <strong className="text-ink">Developer sign-in</strong> (local only, switched off in
            production)
          </p>
          <label htmlFor="dev-email" className="block font-medium">
            College email
          </label>
          <input
            id="dev-email"
            type="email"
            required
            autoComplete="email"
            className={inputClass}
            placeholder={`you@${config.email_domain || "college.edu"}`}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          {error && <ErrorBox message={error} />}
          <button className={btnSecondary} disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>
      )}
    </div>
  );
}

export function Landing() {
  const params = useSearchParams();
  const { user } = useAuth();
  const { data: stats } = useApi<Stats>("/stats");

  return (
    <main id="main" className="mx-auto w-full max-w-[1280px] px-4 pb-16 pt-10 md:px-8 md:pt-16">
      {params.get("error") === "domain" && (
        <div className="mb-6">
          <ErrorBox message="That Google account isn't from your college. Please use your college email." />
        </div>
      )}
      <div className="grid items-center gap-10 lg:grid-cols-[1.1fr_1fr]">
        <section>
          <h1 className="text-4xl font-semibold leading-tight md:text-6xl">
            Know what&apos;s <span className="swipe">likely</span> to come.
            <br />
            Study what matters.
          </h1>
          <p className="mt-5 max-w-xl text-lg text-muted">
            Upload past exam papers. We read the questions, group them into topics, and rank
            what is most likely in your next exam — with plain reasons and an honest record of
            how well this worked on past exams.
          </p>
          <div className="mt-8">
            {user ? (
              <Link href="/dashboard" className={btnPrimary}>
                Go to your dashboard
              </Link>
            ) : (
              <SignIn />
            )}
          </div>
        </section>

        <section aria-label="Example of the prediction view" className="card p-5 md:p-6">
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-semibold">Predicted topics</h2>
            <span className="rounded-full bg-inset px-2.5 py-0.5 text-sm text-muted">Example</span>
          </div>
          <ul className="mt-4 space-y-4">
            {PREVIEW.map((t, i) => (
              <li key={t.label}>
                <div className="flex items-baseline justify-between gap-3">
                  <span className="font-serif text-lg">
                    <span className="mr-2 font-mono text-sm text-muted">#{i + 1}</span>
                    <span className={t.high ? "swipe" : undefined}>{t.label}</span>
                  </span>
                </div>
                <div className="mt-2 h-2 overflow-hidden rounded-full bg-track" aria-hidden="true">
                  <div
                    className={cx("bar-fill h-full rounded-full", t.high ? "bg-high-bar" : "bg-blue")}
                    style={{ width: `${t.w * 100}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>
          <p className="mt-4 flex items-center gap-1.5 text-sm text-muted">
            <IconInfo size={16} /> Illustration only. Real predictions appear after you sign in.
          </p>
          <LikelyNote className="mt-1" />
        </section>
      </div>

      <section aria-label="In numbers" className="mt-14 grid gap-4 sm:grid-cols-3">
        {[
          { value: stats?.papers, label: "Papers analysed", hint: "Reviewed by students" },
          { value: stats?.questions, label: "Questions indexed", hint: "Searchable by topic" },
          {
            value: stats ? pct(stats.backtest_hit_rate) : undefined,
            label: "Backtest hit rate",
            hint:
              stats && stats.backtest_hit_rate === null
                ? "Shown once there are enough past papers to test"
                : "Share of past exams' marks on our top 10 topics",
          },
        ].map((s) => (
          <div key={s.label} className="card p-5">
            <p className="font-mono text-3xl">{s.value ?? "—"}</p>
            <p className="mt-1 font-medium">{s.label}</p>
            <p className="text-sm text-muted">{s.hint}</p>
          </div>
        ))}
      </section>
    </main>
  );
}
