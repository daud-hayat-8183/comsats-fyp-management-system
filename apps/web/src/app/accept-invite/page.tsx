"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { CheckCircle2 } from "lucide-react";
import { ApiError, apiRequest } from "@/lib/api";
import { AlertBanner } from "@/components/ui/Primitives";

function AcceptInviteForm() {
  const searchParams = useSearchParams();
  const [token, setToken] = useState("");
  const [fullName, setFullName] = useState("");
  const [mobile, setMobile] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const queryToken = searchParams.get("token");
    if (queryToken) {
      setToken(queryToken);
    }
  }, [searchParams]);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setDone(null);
    try {
      const res = await apiRequest<{ status?: string; message?: string }>(
        "/api/v1/auth/accept-invite",
        {
          method: "POST",
          body: {
            token: token.trim(),
            full_name: fullName.trim(),
            mobile: mobile.trim() || null,
            password,
          },
        }
      );
      setDone(
        res.message ||
          (res.status === "account_activated"
            ? "Account activated successfully! You can now sign in with your email and new password."
            : "Invitation accepted and account activated.")
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not activate invitation.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="portal-card w-full max-w-md p-7">
      <h1 className="text-lg font-semibold text-[#172033] dark:text-white">
        Activate Institutional Account
      </h1>
      <p className="mt-1 text-xs text-[#718096] dark:text-slate-400">
        Complete your one-time COMSATS FYP invitation setup. Roles are strictly assigned by
        authorized administrators.
      </p>

      <div className="mt-4">
        {done && <AlertBanner tone="success" title="Account Ready" message={done} />}
        {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      </div>

      {done ? (
        <div className="mt-4 space-y-3">
          <Link href="/login" className="btn-primary flex w-full items-center justify-center gap-2">
            <CheckCircle2 className="h-4 w-4" />
            Proceed to Sign In
          </Link>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="mt-4 space-y-3.5">
          <div>
            <label htmlFor="tok" className="form-label">
              One-Time Setup Token
            </label>
            <input
              id="tok"
              required
              className="form-input font-mono text-xs"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="Paste token or open setup link directly"
            />
          </div>
          <div>
            <label htmlFor="fn" className="form-label">
              Confirmed Full Name
            </label>
            <input
              id="fn"
              required
              className="form-input"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="e.g. Dr. Kamran Ahmed"
            />
          </div>
          <div>
            <label htmlFor="mob" className="form-label">
              Mobile Number (Optional)
            </label>
            <input
              id="mob"
              className="form-input"
              value={mobile}
              onChange={(e) => setMobile(e.target.value)}
              placeholder="+92-300-1234567"
            />
          </div>
          <div>
            <label htmlFor="pw" className="form-label">
              Set Password (min 12 chars, Argon2id hashed)
            </label>
            <input
              id="pw"
              type="password"
              required
              minLength={12}
              className="form-input"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="At least 12 characters with upper/lower/digit/symbol"
            />
          </div>
          <button type="submit" disabled={submitting} className="btn-primary w-full">
            {submitting ? "Activating..." : "Activate Account"}
          </button>
        </form>
      )}

      <div className="mt-4 text-xs">
        <Link href="/login" className="font-medium text-[#4F46E5] hover:underline dark:text-indigo-400">
          Return to sign in
        </Link>
      </div>
    </div>
  );
}

export default function AcceptInvitePage() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F5F7FB] p-4 dark:bg-[#0B1120]">
      <Suspense fallback={<div className="portal-card w-full max-w-md p-7 text-sm">Loading setup link...</div>}>
        <AcceptInviteForm />
      </Suspense>
    </div>
  );
}
