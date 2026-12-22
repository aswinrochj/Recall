"use client";

import { useCallback, useEffect, useState } from "react";

/** Error from the API, with the server's plain-English `detail` when there is one. */
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

function detailText(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{loc, msg}, ...]
    return detail
      .map((d) => (d && typeof d === "object" && "msg" in d ? String(d.msg) : String(d)))
      .join(". ");
  }
  return "Something went wrong. Please try again.";
}

/** Call the API through the same-origin /api proxy (the session cookie goes along). */
export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData) && !headers.has("content-type")) {
    headers.set("content-type", "application/json");
  }
  const res = await fetch(`/api${path}`, { ...init, headers, credentials: "same-origin" });
  if (!res.ok) {
    let message = res.status === 429 ? "Too many requests. Please wait a moment." : "";
    try {
      message = detailText((await res.json()).detail) || message;
    } catch {
      message = message || `Request failed (${res.status})`;
    }
    throw new ApiError(res.status, message);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export type ApiState<T> = {
  data: T | undefined;
  error: ApiError | undefined;
  loading: boolean;
  reload: () => void;
};

/** Load `path` when the component mounts (and when the path changes). null = don't load.
 *  While reloading, the previous data stays on screen. */
export function useApi<T>(path: string | null): ApiState<T> {
  const [tick, setTick] = useState(0);
  const key = path === null ? null : `${path}#${tick}`;
  const [result, setResult] = useState<{
    key: string | null;
    path?: string;
    data?: T;
    error?: ApiError;
  }>({ key: null });

  useEffect(() => {
    if (path === null || key === null) return;
    let cancelled = false;
    api<T>(path)
      .then((data) => {
        if (!cancelled) setResult({ key, path, data });
      })
      .catch((e: unknown) => {
        if (cancelled) return;
        const error = e instanceof ApiError ? e : new ApiError(0, String(e));
        setResult((prev) => ({ key, path, data: prev.path === path ? prev.data : undefined, error }));
      });
    return () => {
      cancelled = true;
    };
  }, [path, key]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  const current = result.key === key;
  return {
    data: result.path === path ? result.data : undefined, // never another page's data
    error: current ? result.error : undefined,
    loading: key !== null && !current,
    reload,
  };
}
