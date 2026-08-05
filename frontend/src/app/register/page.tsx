"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { ApiError, authApi, clearTokens, setTokens } from "@/lib/api";

export default function RegisterPage() {
  const router = useRouter();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError("");
    clearTokens();
    try {
      const tokens = await authApi.register(email, password, fullName || undefined);
      setTokens(tokens);
      router.replace("/onboarding");
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setError("This email is already registered — sign in instead.");
      } else {
        setError(err instanceof Error ? err.message : "Registration failed");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-horizon px-6">
      <form
        onSubmit={onSubmit}
        className="w-full max-w-md space-y-5 rounded-2xl border border-white/5 bg-ink-800/60 p-8 backdrop-blur"
      >
        <div>
          <Link href="/" className="font-display text-lg text-mist-50">
            CareerPilot<span className="text-sea-400"> AI</span>
          </Link>
          <h1 className="mt-4 font-display text-3xl text-mist-50">Create account</h1>
          <p className="mt-2 text-sm text-mist-400">
            Upload resumes once. We only use verified evidence.
          </p>
        </div>
        {error && (
          <p className="rounded-md bg-red-500/10 px-3 py-2 text-sm text-red-300">
            {error}
          </p>
        )}
        <label className="block space-y-1.5 text-sm text-mist-300">
          Full name
          <input
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="w-full rounded-md border border-white/10 bg-ink-900 px-3 py-2.5 text-mist-50 outline-none focus:border-sea-500"
          />
        </label>
        <label className="block space-y-1.5 text-sm text-mist-300">
          Email
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full rounded-md border border-white/10 bg-ink-900 px-3 py-2.5 text-mist-50 outline-none focus:border-sea-500"
          />
        </label>
        <label className="block space-y-1.5 text-sm text-mist-300">
          Password
          <input
            type="password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full rounded-md border border-white/10 bg-ink-900 px-3 py-2.5 text-mist-50 outline-none focus:border-sea-500"
          />
        </label>
        <button
          type="submit"
          disabled={loading}
          className="w-full rounded-md bg-signal-500 py-2.5 font-medium text-ink-950 hover:bg-signal-400 disabled:opacity-60"
        >
          {loading ? "Creating…" : "Continue to onboarding"}
        </button>
        <p className="text-center text-sm text-mist-400">
          Already registered?{" "}
          <Link href="/login" className="text-sea-400 hover:underline">
            Sign in
          </Link>
        </p>
      </form>
    </main>
  );
}
