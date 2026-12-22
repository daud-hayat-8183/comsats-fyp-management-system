"use client";

import React, { useState } from "react";
import Link from "next/link";
import { ApiError, apiRequest } from "@/lib/api";
import { AlertBanner } from "@/components/ui/Primitives";

export default function AcceptInvitePage() {
  const [token, setToken] = useState("");
  const [fullName, setFullName] = useState("");
  const [mobile, setMobile] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setDone(null);
    try {
      const res = await apiRequest<{ message: string }>("/api/v1/auth/accept-invite", {
        method: "POST",
        body: {
          token: token.trim(),
          full_name: fullName.trim(),
          mobile: mobile.trim() || null,
          password,
        },
      });
      setDone(res.message);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not activate invitation.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F5F7FB] p-4 dark:bg-[#0B1120]">
      <div className="portal-card w-full max-w-md p-7">
        <h1 className="text-lg font-semibold text-navy-900 dark:text-white">Accept Invitation</h1>
        <p className="mt-1 text-xs text-slate-500">
          Activate your invited COMSATS FYP account. Roles are assigned strictly by authorized administrators.
        </p>
        <div className="mt-4">
          {done && <AlertBanner tone="success" message={done} />}
          {error && <AlertBanner tone="error" message={error} />}
        </div>
        <form onSubmit={onSubmit} className="mt-4 space-y-3">
          <div>
            <label htmlFor="tok" className="form-label">
              Invitation Token
            </label>
            <input id="tok" required className="form-input" value={token} onChange={(e) => setToken(e.target.value)} />
          </div>
          <div>
            <label htmlFor="fn" className="form-label">
              Full Name
            </label>
            <input id="fn" required className="form-input" value={fullName} onChange={(e) => setFullName(e.target.value)} />
          </div>
          <div>
            <label htmlFor="mob" className="form-label">
              Mobile (Optional)
            </label>
            <input id="mob" className="form-input" value={mobile} onChange={(e) => setMobile(e.target.value)} />
          </div>
          <div>
            <label htmlFor="pw" className="form-label">
              Set Password (min 12 chars)
            </label>
            <input id="pw" type="password" required minLength={12} className="form-input" value={password} onChange={(e) => setPassword(e.target.value)} />
          </div>
          <button type="submit" disabled={submitting} className="btn-primary w-full">
            {submitting ? "Activating..." : "Activate Account"}
          </button>
        </form>
        <div className="mt-4 text-xs">
          <Link href="/login" className="font-medium text-[#4F46E5] hover:underline dark:text-indigo-400">
            Return to sign in
          </Link>
        </div>
      </div>
    </div>
  );
}
