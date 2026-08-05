"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { clearTokens } from "@/lib/api";

const links = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/profile", label: "Profile" },
  { href: "/dashboard/resume-versions", label: "Resume versions" },
  { href: "/applications", label: "Applications" },
];

export function AppHeader({ email }: { email?: string | null }) {
  const pathname = usePathname();
  const router = useRouter();

  return (
    <header className="sticky top-0 z-50 border-b border-rose-900/10 bg-[#fffaf7]/90 shadow-[0_8px_35px_rgba(111,75,86,0.07)] backdrop-blur-xl">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <Link
          href="/dashboard"
          className="font-display text-xl font-semibold tracking-tight text-mist-50"
        >
          CareerPilot<span className="text-sea-500"> AI</span>
        </Link>

        <nav
          aria-label="Main navigation"
          className="order-3 flex w-full gap-1 overflow-x-auto rounded-full bg-[#f8ece8] p-1 sm:order-none sm:w-auto"
        >
          {links.map((link) => {
            const active =
              pathname === link.href ||
              (link.href !== "/dashboard" && pathname.startsWith(`${link.href}/`));
            return (
              <Link
                key={link.href}
                href={link.href}
                className={`shrink-0 rounded-full px-3.5 py-2 text-sm font-medium transition ${
                  active
                    ? "bg-white text-sea-600 shadow-sm"
                    : "text-mist-300 hover:bg-white/70 hover:text-sea-600"
                }`}
              >
                {link.label}
              </Link>
            );
          })}
        </nav>

        <div className="flex items-center gap-3">
          {email && (
            <span
              className="hidden max-w-40 truncate text-xs text-mist-400 lg:block"
              title={email}
            >
              {email}
            </span>
          )}
          <button
            type="button"
            onClick={() => {
              clearTokens();
              router.replace("/login");
            }}
            className="rounded-full border border-sea-500/20 bg-white px-4 py-2 text-sm font-medium text-sea-600 shadow-sm transition hover:border-sea-500/40 hover:bg-[#fdf1f4]"
          >
            Sign out
          </button>
        </div>
      </div>
    </header>
  );
}
