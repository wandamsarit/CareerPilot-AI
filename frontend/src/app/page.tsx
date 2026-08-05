import Link from "next/link";

export default function HomePage() {
  return (
    <main className="relative min-h-screen overflow-hidden bg-horizon">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-24 h-px bg-gradient-to-r from-transparent via-sea-500/25 to-transparent animate-drift"
      />
      <div
        aria-hidden
        className="pointer-events-none absolute -left-32 top-1/3 h-72 w-72 rounded-full bg-sea-500/15 blur-3xl animate-pulse-glow"
      />

      <header className="relative z-10 mx-auto flex max-w-6xl items-center justify-between px-6 py-6">
        <p className="font-display text-xl font-semibold tracking-tight text-mist-50">
          CareerPilot<span className="text-sea-400"> AI</span>
        </p>
        <nav className="flex items-center gap-4 text-sm text-mist-300">
          <Link href="/login" className="transition hover:text-mist-50">
            Sign in
          </Link>
          <Link
            href="/register"
            className="rounded-md bg-signal-500 px-4 py-2 font-medium text-ink-950 transition hover:bg-signal-400"
          >
            Get started
          </Link>
        </nav>
      </header>

      <section className="relative z-10 mx-auto flex max-w-6xl flex-col px-6 pb-24 pt-16 md:pt-28">
        <h1 className="font-display max-w-3xl text-5xl font-semibold leading-[1.05] tracking-tight text-mist-50 opacity-0 animate-fade-up md:text-7xl">
          CareerPilot AI
        </h1>
        <p className="mt-6 max-w-xl text-lg font-light leading-relaxed text-mist-300 opacity-0 animate-fade-up-delay md:text-xl">
          Your evidence-grounded co-pilot through every stage of the job search —
          never inventing experience you don&apos;t have.
        </p>
        <div className="mt-10 flex flex-wrap gap-4 opacity-0 animate-fade-up-delay-2">
          <Link
            href="/register"
            className="rounded-md bg-sea-500 px-6 py-3 font-medium text-white transition hover:bg-sea-400"
          >
            Start onboarding
          </Link>
          <Link
            href="/login"
            className="rounded-md border border-mist-400/30 px-6 py-3 font-medium text-mist-100 transition hover:border-sea-400/50 hover:text-sea-400"
          >
            I already have an account
          </Link>
        </div>
      </section>

      {/* Atmospheric visual plane — navigation horizon */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 bottom-0 h-[42vh] bg-[linear-gradient(180deg,transparent,rgba(210,137,160,0.08)_40%,rgba(247,231,224,0.92)),repeating-linear-gradient(90deg,transparent,transparent_48px,rgba(185,87,124,0.035)_49px,transparent_50px)]"
      />
    </main>
  );
}
