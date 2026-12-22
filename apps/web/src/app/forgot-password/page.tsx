"use client";

import React, { useState } from "react";
import Link from "next/link";
import { ApiError, apiRequest } from "@/lib/api";
import { AlertBanner } from "@/components/ui/Primitives";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setMessage(null);
    try {
      const res = await apiRequest<{ message: string }>("/api/v1/auth/forgot-password", {
        method: "POST",
        body: { email: email.trim() },
      });
      setMessage(res.message);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to submit recovery request.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F5F7FB] p-4 dark:bg-[#0B1120]">
      <div className="portal-card w-full max-w-md p-7">
        <h1 className="text-lg font-semibold text-navy-900 dark:text-white">Account Recovery</h1>
        <p className="mt-1 text-xs text-slate-500">
          Enter your institutional email to receive a time-limited password reset token.
        </p>
        <div className="mt-4">
          {message && <AlertBanner tone="success" message={message} />}
          {error && <AlertBanner tone="error" message={error} />}
        </div>
        <form onSubmit={onSubmit} className="mt-4 space-y-4">
          <div>
            <label htmlFor="email" className="form-label">
              Email Address
            </label>
            <input
              id="email"
              type="email"
              required
              className="form-input"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <button type="submit" disabled={submitting} className="btn-primary w-full">
            {submitting ? "Submitting..." : "Request Reset Link"}
          </button>
        </form>
        <div className="mt-4 flex justify-between text-xs">
          <Link href="/login" className="font-medium text-[#4F46E5] hover:underline dark:text-indigo-400">
            Back to sign in
          </Link>
          <Link href="/reset-password" className="font-medium text-[#4F46E5] hover:underline dark:text-indigo-400">
            Have a reset token?
          </Link>
        </div>
      </div>
    </div>
  );
}
