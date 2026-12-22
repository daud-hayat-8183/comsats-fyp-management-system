"use client";

import React, { useState } from "react";
import Link from "next/link";
import { ApiError, apiRequest } from "@/lib/api";
import { AlertBanner } from "@/components/ui/Primitives";

export default function ResetPasswordPage() {
  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setDone(null);
    try {
      const res = await apiRequest<{ message: string }>("/api/v1/auth/reset-password", {
        method: "POST",
        body: { token: token.trim(), new_password: newPassword },
      });
      setDone(res.message);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Password reset failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F5F7FB] p-4 dark:bg-[#0B1120]">
      <div className="portal-card w-full max-w-md p-7">
        <h1 className="text-lg font-semibold text-navy-900 dark:text-white">Reset Password</h1>
        <p className="mt-1 text-xs text-slate-500">
          Passwords require at least 12 characters with mixed case, digits, and symbols.
        </p>
        <div className="mt-4">
          {done && <AlertBanner tone="success" message={done} />}
          {error && <AlertBanner tone="error" message={error} />}
        </div>
        <form onSubmit={onSubmit} className="mt-4 space-y-4">
          <div>
            <label htmlFor="token" className="form-label">
              Reset Token
            </label>
            <input
              id="token"
              type="text"
              required
              className="form-input"
              value={token}
              onChange={(e) => setToken(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="pw" className="form-label">
              New Password
            </label>
            <input
              id="pw"
              type="password"
              required
              minLength={12}
              className="form-input"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
            />
          </div>
          <button type="submit" disabled={submitting} className="btn-primary w-full">
            {submitting ? "Updating..." : "Set New Password"}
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
