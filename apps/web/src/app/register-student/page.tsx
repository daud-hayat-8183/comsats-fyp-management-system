"use client";

import React, { Suspense, useEffect, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { CheckCircle2, ShieldAlert, UserCheck } from "lucide-react";
import { ApiError, apiRequest } from "@/lib/api";
import { AlertBanner } from "@/components/ui/Primitives";

interface BatchMeta {
  batch_id: string;
  batch_code: string;
  batch_name: string;
}

interface MetaResponse {
  required_credit_hours: number;
  supervisor_name: string | null;
  batches: BatchMeta[];
}

function StudentRegistrationFlow() {
  const searchParams = useSearchParams();
  const supervisorRef = searchParams.get("ref") || "";

  const [meta, setMeta] = useState<MetaResponse | null>(null);
  const [step, setStep] = useState<"eligibility" | "ineligible" | "password" | "done">("eligibility");

  // Step 1 fields
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [regNo, setRegNo] = useState("");
  const [credits, setCredits] = useState("");
  const [batchId, setBatchId] = useState("");

  // Eligibility response / Step 2 fields
  const [intakeId, setIntakeId] = useState("");
  const [setupToken, setSetupToken] = useState("");
  const [statusMessage, setStatusMessage] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const q = supervisorRef ? `?ref=${encodeURIComponent(supervisorRef)}` : "";
    apiRequest<MetaResponse>(`/api/v1/auth/student-registration/meta${q}`, { skipRefresh: true })
      .then((m) => {
        setMeta(m);
        if (m.batches.length > 0) setBatchId(m.batches[0].batch_id);
      })
      .catch(() => setError("Unable to load registration metadata."));
  }, [supervisorRef]);

  const checkEligibility = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await apiRequest<{
        eligible: boolean;
        status: string;
        intake_id?: string;
        setup_token?: string;
        message: string;
      }>("/api/v1/auth/student-registration/check", {
        method: "POST",
        skipRefresh: true,
        body: {
          full_name: fullName.trim(),
          email: email.trim(),
          registration_no: regNo.trim(),
          completed_credit_hours: Number(credits),
          batch_id: batchId,
          supervisor_ref: supervisorRef || null,
        },
      });
      setStatusMessage(res.message);
      if (!res.eligible) {
        setStep("ineligible");
      } else {
        setIntakeId(res.intake_id || "");
        setSetupToken(res.setup_token || "");
        setStep("password");
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not validate registration.");
    } finally {
      setSubmitting(false);
    }
  };

  const completeAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await apiRequest<{ message: string }>("/api/v1/auth/student-registration/complete", {
        method: "POST",
        skipRefresh: true,
        body: {
          intake_id: intakeId,
          setup_token: setupToken,
          password,
        },
      });
      setStatusMessage(res.message);
      setStep("done");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Account creation failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="w-full max-w-[480px]">
      <div className="mb-6 flex flex-col items-center text-center">
        <div className="mb-3 flex h-14 w-14 items-center justify-center overflow-hidden rounded-full border border-[#E8ECF3] bg-white p-1 shadow-card">
          <Image
            src="/cui-logo.jpg"
            alt="COMSATS University Islamabad logo"
            width={48}
            height={48}
            className="h-full w-full rounded-full object-contain"
          />
        </div>
        <h1 className="text-[20px] font-semibold text-[#172033] dark:text-white">
          Student FYP Registration
        </h1>
        <p className="mt-1 text-xs text-[#718096] dark:text-slate-400">
          {meta?.supervisor_name
            ? `Shared by Supervisor: ${meta.supervisor_name} · Minimum 19 credit hours required`
            : "Minimum 19 completed credit hours required for eligibility"}
        </p>
      </div>

      <div className="portal-card p-7">
        {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}

        {step === "eligibility" && (
          <form onSubmit={checkEligibility} className="space-y-4">
            <div>
              <h2 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                Step 1: Student Details &amp; Credit-Hour Eligibility
              </h2>
              <p className="mt-0.5 text-xs text-[#718096]">
                Students must have completed at least <strong>19 credit hours</strong> to proceed.
              </p>
            </div>
            <div>
              <label htmlFor="s_name" className="form-label">Full Name</label>
              <input
                id="s_name"
                required
                minLength={2}
                className="form-input"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="e.g. Ayesha Khan"
              />
            </div>
            <div>
              <label htmlFor="s_email" className="form-label">University Email Address</label>
              <input
                id="s_email"
                type="email"
                required
                className="form-input"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="student@comsats.edu.pk"
              />
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="s_reg" className="form-label">Registration Number</label>
                <input
                  id="s_reg"
                  required
                  className="form-input"
                  value={regNo}
                  onChange={(e) => setRegNo(e.target.value)}
                  placeholder="FA23-BBD-042"
                />
              </div>
              <div>
                <label htmlFor="s_cr" className="form-label">Completed Credit Hours</label>
                <input
                  id="s_cr"
                  type="number"
                  step="0.5"
                  min={0}
                  max={200}
                  required
                  className="form-input"
                  value={credits}
                  onChange={(e) => setCredits(e.target.value)}
                  placeholder="e.g. 90"
                />
              </div>
            </div>
            {meta && meta.batches.length > 0 && (
              <div>
                <label htmlFor="s_batch" className="form-label">Academic Batch</label>
                <select
                  id="s_batch"
                  className="form-input"
                  value={batchId}
                  onChange={(e) => setBatchId(e.target.value)}
                >
                  {meta.batches.map((b) => (
                    <option key={b.batch_id} value={b.batch_id}>
                      {b.batch_code} — {b.batch_name}
                    </option>
                  ))}
                </select>
              </div>
            )}
            <button type="submit" disabled={submitting} className="btn-primary w-full">
              <UserCheck className="h-4 w-4" />
              {submitting ? "Checking Eligibility..." : "Verify Eligibility (≥ 19 Credits)"}
            </button>
          </form>
        )}

        {step === "ineligible" && (
          <div className="space-y-4 text-center">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-rose-100 text-rose-600">
              <ShieldAlert className="h-6 w-6" />
            </div>
            <h2 className="text-base font-semibold text-rose-700 dark:text-rose-300">
              Registration Blocked — Ineligible
            </h2>
            <p className="text-xs leading-relaxed text-[#475569] dark:text-slate-300">
              {statusMessage}
            </p>
            <p className="text-[11.5px] text-[#718096]">
              Ineligible students cannot proceed to password/account creation and are not added to
              Coordinator enrolled student records.
            </p>
            <Link href="/login" className="btn-secondary inline-flex w-full justify-center">
              Return to Sign In
            </Link>
          </div>
        )}

        {step === "password" && (
          <form onSubmit={completeAccount} className="space-y-4">
            <AlertBanner tone="success" title="Eligibility Approved" message={statusMessage} />
            <div>
              <h2 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                Step 2: Create Account Password
              </h2>
              <p className="mt-0.5 text-xs text-[#718096]">
                Set a strong password (minimum 12 characters with uppercase, lowercase, number, and symbol).
              </p>
            </div>
            <div>
              <label htmlFor="s_pw" className="form-label">Password</label>
              <input
                id="s_pw"
                type="password"
                required
                minLength={12}
                className="form-input"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 12 characters"
              />
            </div>
            <div>
              <label htmlFor="s_pw2" className="form-label">Confirm Password</label>
              <input
                id="s_pw2"
                type="password"
                required
                minLength={12}
                className="form-input"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
              />
            </div>
            <button type="submit" disabled={submitting} className="btn-primary w-full">
              {submitting ? "Creating Student Account..." : "Complete Registration & Create Account"}
            </button>
          </form>
        )}

        {step === "done" && (
          <div className="space-y-4 text-center">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-[#DDF7EE] text-[#047857]">
              <CheckCircle2 className="h-6 w-6" />
            </div>
            <h2 className="text-base font-semibold text-[#172033] dark:text-white">
              Student Account Created
            </h2>
            <p className="text-xs leading-relaxed text-[#475569] dark:text-slate-300">
              {statusMessage}
            </p>
            <Link href="/login" className="btn-primary inline-flex w-full justify-center">
              Sign In to Student Dashboard →
            </Link>
          </div>
        )}

        <div className="mt-5 border-t border-[#E8ECF3] pt-4 text-center text-xs dark:border-slate-800">
          <Link href="/login" className="font-medium text-[#4F46E5] hover:underline dark:text-indigo-400">
            Already registered? Sign in here
          </Link>
        </div>
      </div>
    </div>
  );
}

export default function RegisterStudentPage() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F5F7FB] px-4 py-10 dark:bg-[#0B1120]">
      <Suspense fallback={<div className="portal-card p-6 text-sm">Loading registration form...</div>}>
        <StudentRegistrationFlow />
      </Suspense>
    </div>
  );
}
