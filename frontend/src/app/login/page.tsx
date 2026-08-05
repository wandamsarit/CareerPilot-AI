"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { ApiError, authApi, clearTokens, setTokens } from "@/lib/api";

function EyeIcon({ visible }: { visible: boolean }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      className="h-5 w-5"
    >
      <path d="M2.5 12s3.5-6 9.5-6 9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6Z" />
      <circle cx="12" cy="12" r="2.75" />
      {!visible && <path d="m4 4 16 16" />}
    </svg>
  );
}

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "forgot" | "reset">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showNewPassword, setShowNewPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      if (mode === "login") {
        clearTokens();
        const tokens = await authApi.login(email, password);
        setTokens(tokens);
        router.replace("/dashboard");
        return;
      }
      if (mode === "forgot") {
        const result = await authApi.forgotPassword(email);
        if (!result.reset_token) {
          throw new Error(
            "Reset instructions could not be delivered. Contact support."
          );
        }
        setResetToken(result.reset_token);
        setMode("reset");
        return;
      }
      if (newPassword !== confirmPassword) {
        throw new Error("Passwords do not match");
      }
      clearTokens();
      const tokens = await authApi.resetPassword(resetToken, newPassword);
      setTokens(tokens);
      router.replace("/dashboard");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setError("Invalid email or password.");
      } else if (err instanceof ApiError && err.status === 0) {
        setError(err.message);
      } else {
        setError(err instanceof Error ? err.message : "Request failed");
      }
    } finally {
      setLoading(false);
    }
  }

  const inputClass =
    "w-full rounded-md border border-white/10 bg-ink-900 px-3 py-2.5 text-mist-50 outline-none focus:border-sea-500";

  return (
    <main className="flex min-h-screen items-center justify-center bg-horizon px-6">
      <form
        onSubmit={submit}
        className="w-full max-w-md space-y-5 rounded-2xl border border-white/5 bg-ink-800/60 p-8 backdrop-blur"
      >
        <div>
          <Link href="/" className="font-display text-lg text-mist-50">
            CareerPilot<span className="text-sea-400"> AI</span>
          </Link>
          <h1 className="mt-4 font-display text-3xl text-mist-50">
            {mode === "login"
              ? "Sign in"
              : mode === "forgot"
                ? "Reset password"
                : "Choose a new password"}
          </h1>
          {mode !== "login" && (
            <p className="mt-2 text-sm text-mist-400">
              {mode === "forgot"
                ? "Enter your account email to continue."
                : "Use at least 8 characters."}
            </p>
          )}
        </div>

        {error && (
          <p className="rounded-md bg-red-500/10 px-3 py-2 text-sm text-red-300">
            {error}
          </p>
        )}

        {mode !== "reset" && (
          <label className="block space-y-1.5 text-sm text-mist-300">
            Email
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className={inputClass}
            />
          </label>
        )}

        {mode === "login" && (
          <label className="block space-y-1.5 text-sm text-mist-300">
            Password
            <div className="relative">
              <input
                type={showPassword ? "text" : "password"}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className={`${inputClass} pr-12`}
              />
              <button
                type="button"
                aria-label={showPassword ? "Hide password" : "Show password"}
                aria-pressed={showPassword}
                onClick={() => setShowPassword((value) => !value)}
                className="absolute inset-y-0 right-0 flex w-12 items-center justify-center text-mist-400 hover:text-sea-400"
              >
                <EyeIcon visible={showPassword} />
              </button>
            </div>
          </label>
        )}

        {mode === "reset" && (
          <>
            <label className="block space-y-1.5 text-sm text-mist-300">
              New password
              <div className="relative">
                <input
                  type={showNewPassword ? "text" : "password"}
                  required
                  minLength={8}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className={`${inputClass} pr-12`}
                />
                <button
                  type="button"
                  aria-label={
                    showNewPassword ? "Hide new password" : "Show new password"
                  }
                  aria-pressed={showNewPassword}
                  onClick={() => setShowNewPassword((value) => !value)}
                  className="absolute inset-y-0 right-0 flex w-12 items-center justify-center text-mist-400 hover:text-sea-400"
                >
                  <EyeIcon visible={showNewPassword} />
                </button>
              </div>
            </label>
            <label className="block space-y-1.5 text-sm text-mist-300">
              Confirm new password
              <div className="relative">
                <input
                  type={showConfirmPassword ? "text" : "password"}
                  required
                  minLength={8}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className={`${inputClass} pr-12`}
                />
                <button
                  type="button"
                  aria-label={
                    showConfirmPassword
                      ? "Hide confirmation password"
                      : "Show confirmation password"
                  }
                  aria-pressed={showConfirmPassword}
                  onClick={() => setShowConfirmPassword((value) => !value)}
                  className="absolute inset-y-0 right-0 flex w-12 items-center justify-center text-mist-400 hover:text-sea-400"
                >
                  <EyeIcon visible={showConfirmPassword} />
                </button>
              </div>
            </label>
          </>
        )}

        {mode === "login" && (
          <button
            type="button"
            onClick={() => {
              setMode("forgot");
              setError("");
            }}
            className="text-sm text-sea-400 hover:underline"
          >
            Forgot password?
          </button>
        )}

        <button
          type="submit"
          disabled={loading}
          className="w-full rounded-md bg-sea-500 py-2.5 font-medium text-white hover:bg-sea-400 disabled:opacity-60"
        >
          {loading
            ? "Please wait…"
            : mode === "login"
              ? "Sign in"
              : mode === "forgot"
                ? "Continue"
                : "Reset password"}
        </button>

        {mode === "login" ? (
          <p className="text-center text-sm text-mist-400">
            New here?{" "}
            <Link href="/register" className="text-sea-400 hover:underline">
              Create an account
            </Link>
          </p>
        ) : (
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setError("");
            }}
            className="w-full text-center text-sm text-mist-400 hover:text-white"
          >
            Back to sign in
          </button>
        )}
      </form>
    </main>
  );
}
