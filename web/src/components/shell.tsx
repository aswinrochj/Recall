"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { useAuth } from "./auth";
import {
  IconChart,
  IconHome,
  IconMoon,
  IconSearch,
  IconSun,
  IconUpload,
  IconUser,
  Logo,
} from "./icons";
import { cx } from "./ui";

type Theme = "light" | "dark";

function currentTheme(): Theme {
  const set = document.documentElement.dataset.theme;
  if (set === "light" || set === "dark") return set;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function subscribeTheme(onChange: () => void) {
  const mq = window.matchMedia("(prefers-color-scheme: dark)");
  mq.addEventListener("change", onChange);
  window.addEventListener("themechange", onChange);
  return () => {
    mq.removeEventListener("change", onChange);
    window.removeEventListener("themechange", onChange);
  };
}

export function ThemeToggle() {
  const theme = useSyncExternalStore(subscribeTheme, currentTheme, () => null);

  function toggle() {
    const next: Theme = currentTheme() === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("theme", next);
    window.dispatchEvent(new Event("themechange"));
  }

  return (
    <button
      type="button"
      onClick={toggle}
      className="flex h-11 w-11 items-center justify-center rounded-full text-ink hover:bg-inset"
      aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
    >
      {theme === "dark" ? <IconMoon /> : <IconSun />}
    </button>
  );
}

const NAV = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/search", label: "Search" },
  { href: "/model", label: "Model performance" },
  { href: "/upload", label: "Upload" },
];

function ProfileMenu() {
  const { user, logout } = useAuth();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !ref.current?.contains(e.target as Node))
        setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  if (!user) return null;
  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="flex h-11 w-11 items-center justify-center rounded-full bg-blue-soft text-blue"
        aria-label="Your account"
        aria-expanded={open}
      >
        <IconUser />
      </button>
      {open && (
        <div className="card absolute right-0 top-12 z-50 w-64 p-3">
          <p className="truncate px-2 text-sm text-muted">{user.email}</p>
          <p className="px-2 pb-2 text-sm text-muted">{user.role === "admin" ? "Admin" : "Student"}</p>
          <button
            type="button"
            className="min-h-11 w-full rounded-lg px-2 text-left hover:bg-inset"
            onClick={async () => {
              await logout();
              setOpen(false);
              router.push("/");
            }}
          >
            Sign out
          </button>
        </div>
      )}
    </div>
  );
}

export function TopNav() {
  const pathname = usePathname();
  const { user } = useAuth();
  const links = user?.role === "admin" ? [...NAV, { href: "/admin", label: "Admin" }] : NAV;

  return (
    <header className="sticky top-0 z-40 border-b border-line bg-[color-mix(in_srgb,var(--page)_85%,transparent)] backdrop-blur">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-2 focus:rounded-lg focus:bg-card focus:px-3 focus:py-2"
      >
        Skip to content
      </a>
      <div className="mx-auto flex h-16 max-w-[1280px] items-center gap-6 px-4 md:px-8">
        <Link href={user ? "/dashboard" : "/"} className="flex items-center gap-2.5">
          <Logo />
          <span className="font-serif text-xl font-semibold">Recall</span>
        </Link>
        {user && (
          <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
            {links.map((l) => {
              const active = pathname.startsWith(l.href);
              return (
                <Link
                  key={l.href}
                  href={l.href}
                  aria-current={active ? "page" : undefined}
                  className={cx(
                    "flex min-h-11 items-center border-b-2 px-3 text-[17px]",
                    active ? "border-blue text-ink" : "border-transparent text-muted hover:text-ink",
                  )}
                >
                  {l.label}
                </Link>
              );
            })}
          </nav>
        )}
        <div className="ml-auto flex items-center gap-1">
          {user && (
            <Link
              href="/search"
              className="hidden h-11 w-11 items-center justify-center rounded-full hover:bg-inset md:flex"
              aria-label="Search questions"
            >
              <IconSearch />
            </Link>
          )}
          <ThemeToggle />
          <ProfileMenu />
        </div>
      </div>
    </header>
  );
}

/** Mobile bottom tab bar: Home · Search · Upload (raised) · Model. */
export function BottomTabs() {
  const pathname = usePathname();
  const { user } = useAuth();
  if (!user) return null;
  const tab = (href: string, label: string, icon: React.ReactNode) => {
    const active = pathname.startsWith(href);
    return (
      <Link
        href={href}
        aria-current={active ? "page" : undefined}
        className={cx(
          "flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 text-xs",
          active ? "text-blue" : "text-muted",
        )}
      >
        {icon}
        {label}
      </Link>
    );
  };
  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-40 flex items-end border-t border-line bg-card px-2 pb-[env(safe-area-inset-bottom)] md:hidden"
    >
      {tab("/dashboard", "Home", <IconHome />)}
      {tab("/search", "Search", <IconSearch />)}
      <Link
        href="/upload"
        className="-mt-5 flex flex-1 flex-col items-center gap-0.5 pb-1 text-xs text-ink"
        aria-current={pathname.startsWith("/upload") ? "page" : undefined}
      >
        <span className="flex h-14 w-14 items-center justify-center rounded-full bg-blue text-white shadow-md">
          <IconUpload />
        </span>
        Upload
      </Link>
      {tab("/model", "Model", <IconChart />)}
      {user.role === "admin" ? tab("/admin", "Admin", <IconUser />) : null}
    </nav>
  );
}
