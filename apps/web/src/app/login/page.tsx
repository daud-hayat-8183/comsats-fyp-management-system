"use client";

import React, { useEffect, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { KeyRound, Lock, Mail, ShieldCheck } from "lucide-react";
import { ApiError, apiRequest, getDefaultRouteForRoles } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { AlertBanner } from "@/components/ui/Primitives";

const DEMO_ACCOUNTS = [
  { label: "FYP Coordinator", email: "coordinator@demo.comsats.local" },
  { label: "Supervisor (3 Groups)", email: "supervisor1@demo.comsats.local" },
  { label: "Student (Active Group)", email: "student1@demo.comsats.local" },
  { label: "Student (Unassigned)", email: "student6@demo.comsats.local" },
  { label: "Panel Evaluator", email: "evaluator1@demo.comsats.local" },
  { label: "Industry Partner", email: "industry1@demo.comsats.local" },
  { label: "Industry Evaluator", email: "industry.eval@demo.comsats.local" },
  { label: "HoD / Committee", email: "hod@demo.comsats.local" },
  { label: "Technical Admin", email: "admin@demo.comsats.local" },
];

export default function LoginPage() {
  const { user, refreshUser } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [showMfa, setShowMfa] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (user) {
      router.replace(getDefaultRouteForRoles(user.roles));
    }
  }, [user, router]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await apiRequest("/api/v1/auth/login", {
        method: "POST",
        body: {
          email: email.trim(),
          password,
          ...(totpCode.trim() ? { totp_code: totpCode.trim() } : {}),
        },
        skipRefresh: true,
      });
      const profile = await refreshUser();
      router.replace(getDefaultRouteForRoles(profile?.roles));
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.code === "mfa_required") {
          setShowMfa(true);
        }
        setError(err.message);
      } else {
        setError("Unable to reach the authentication service. Ensure the backend API is running.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[#F5F7FB] px-4 py-12 dark:bg-[#0B1120]">
      <div className="w-full max-w-[430px]">
        <div className="mb-7 flex flex-col items-center text-center">
          <div className="mb-3.5 flex h-16 w-16 items-center justify-center overflow-hidden rounded-full border border-[#E8ECF3] bg-white p-1 shadow-card dark:border-slate-700">
            <Image
              src="/cui-logo.jpg"
              alt="COMSATS University Islamabad logo"
              width={56}
              height={56}
              className="h-full w-full rounded-full object-contain"
              priority
            />
          </div>
          <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-[#172033] dark:text-white">
            COMSATS University Islamabad
          </h1>
          <p className="mt-1 text-[12px] font-medium text-[#718096] dark:text-slate-400">
            BS Business Data Analytics · FYP Management System
          </p>
        </div>

        <div className="portal-card p-7">
          <h2 className="text-[16px] font-semibold text-[#172033] dark:text-white">
            Sign in to your account
          </h2>
          <p className="mt-1 text-[12.5px] text-[#718096] dark:text-slate-400">
            Protected with Argon2id credentials &amp; HttpOnly session cookies.
          </p>

          <div className="mt-4">
            {error && (
              <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />
            )}
          </div>

          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            <div>
              <label htmlFor="email" className="form-label">
                Institutional Email
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3.5 top-3 h-4 w-4 text-[#94A3B8]" />
                <input
                  id="email"
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@comsats.edu.pk"
                  className="form-input pl-10"
                />
              </div>
            </div>

            <div>
              <label htmlFor="password" className="form-label">
                Password
              </label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3.5 top-3 h-4 w-4 text-[#94A3B8]" />
                <input
                  id="password"
                  type="password"
                  required
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  className="form-input pl-10"
                />
              </div>
            </div>

            {showMfa && (
              <div>
                <label htmlFor="totp" className="form-label">
                  Authenticator 6-Digit Code (MFA)
                </label>
                <div className="relative">
                  <KeyRound className="pointer-events-none absolute left-3.5 top-3 h-4 w-4 text-[#94A3B8]" />
                  <input
                    id="totp"
                    type="text"
                    inputMode="numeric"
                    maxLength={6}
                    value={totpCode}
                    onChange={(e) => setTotpCode(e.target.value)}
                    placeholder="123456"
                    className="form-input pl-10"
                  />
                </div>
              </div>
            )}

            <button type="submit" disabled={submitting} className="btn-primary w-full py-2.5">
              {submitting ? "Signing in..." : "Sign In"}
            </button>
          </form>

          <div className="mt-5 flex items-center justify-between border-t border-[#E8ECF3] pt-4 text-[12.5px] dark:border-slate-800">
            <Link
              href="/forgot-password"
              className="font-medium text-[#4F46E5] hover:text-[#4338CA] hover:underline dark:text-indigo-400"
            >
              Forgot password?
            </Link>
            <Link
              href="/accept-invite"
              className="font-medium text-[#4F46E5] hover:text-[#4338CA] hover:underline dark:text-indigo-400"
            >
              Accept invitation
            </Link>
          </div>
        </div>

        {/* Local Synthetic Demonstration Helper */}
        <div className="mt-5 portal-card p-4 text-xs">
          <div className="mb-1.5 flex items-center gap-1.5 font-semibold text-[#172033] dark:text-slate-200">
            <ShieldCheck className="h-4 w-4 text-[#4F46E5]" />
            <span>Local Synthetic Demo Accounts</span>
          </div>
          <p className="mb-3 text-[11.5px] leading-relaxed text-[#718096] dark:text-slate-400">
            100% synthetic test records seeded via <code>seeds/seed_dev_data.py</code>. Use the local
            synthetic password documented in <code>docs/LOCAL_SETUP.md</code>.
          </p>
          <div className="flex flex-wrap gap-1.5">
            {DEMO_ACCOUNTS.map((acc) => (
              <button
                key={acc.email}
                type="button"
                onClick={() => setEmail(acc.email)}
                className="rounded-lg border border-[#E8ECF3] bg-[#F5F7FB] px-2.5 py-1 text-[11.5px] font-medium text-[#475569] transition duration-180 hover:border-[#4F46E5]/40 hover:bg-[#EDE9FE]/60 hover:text-[#4F46E5] dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-300 dark:hover:text-indigo-300"
              >
                {acc.label}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
