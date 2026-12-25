"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ApiError, apiRequest, unwrapList } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { PortalShell } from "@/components/layout/PortalShell";
import {
  AlertBanner,
  DataTable,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "@/components/ui/Primitives";

interface AcademicOverview {
  policies: Array<{
    policy_id: string;
    version: string;
    status: string;
    min_earned_credits: number | null;
    turnitin_limit_pct: number;
    min_group_size: number;
    max_group_size: number;
    supervisor_capacity: number;
  }>;
  batches: Array<{
    batch_id: string;
    batch_code: string;
    batch_name: string;
    status: string;
    start_date: string;
  }>;
  schemes: Array<{
    scheme_id: string;
    scheme_name: string;
    version: string;
    status: string;
    phases: Array<{
      scheme_phase_id: string;
      phase: string;
      evaluation_share_pct: number;
      supervisor_share_pct: number;
      has_unconfirmed_raw_max: boolean;
    }>;
  }>;
  rubrics: Array<{
    rubric_id: string;
    rubric_name: string;
    version: string;
    status: string;
    is_credit_bearing: boolean;
    total_max_marks: number;
  }>;
}

interface WindowItem {
  window_id: string;
  batch_code?: string;
  phase: string;
  opens_at: string;
  closes_at: string;
  is_open?: boolean;
}

interface RegistrationItem {
  registration_id: string;
  student_id: string;
  student_name?: string;
  registration_no?: string;
  phase: string;
  status: string;
  comsis_confirmed?: boolean;
  comsis_confirmed_at?: string | null;
  submitted_at?: string | null;
  eligibility?: {
    status: string;
    earned_credits: number;
    required_credits: number | null;
    failed_or_missing: Array<{ course_id?: string; outcome?: string }>;
  } | null;
}

export default function AcademicPage() {
  const { user, hasPermission } = useAuth();
  const [overview, setOverview] = useState<AcademicOverview | null>(null);
  const [windows, setWindows] = useState<WindowItem[]>([]);
  const [registrations, setRegistrations] = useState<RegistrationItem[]>([]);
  const [selectedWindow, setSelectedWindow] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [newPolicyVer, setNewPolicyVer] = useState("");
  const [minCredits, setMinCredits] = useState("90");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, regs, wins] = await Promise.all([
        apiRequest<AcademicOverview>("/api/v1/academic/overview"),
        apiRequest<{ items: RegistrationItem[] } | RegistrationItem[]>(
          "/api/v1/academic/registrations"
        )
          .then(unwrapList)
          .catch(() => []),
        apiRequest<{ items: WindowItem[] } | WindowItem[]>("/api/v1/academic/registration-windows")
          .then(unwrapList)
          .catch(() => []),
      ]);
      setOverview(ov);
      setRegistrations(regs);
      setWindows(wins);
      if (wins.length > 0 && !selectedWindow) {
        setSelectedWindow(wins[0].window_id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load academic configuration.");
    } finally {
      setLoading(false);
    }
  }, [selectedWindow]);

  useEffect(() => {
    void load();
  }, [load]);

  const submitRegistration = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedWindow) return;
    setError(null);
    try {
      const res = await apiRequest<{
        phase: string;
        eligibility_status: string;
        earned_credits: number;
      }>("/api/v1/academic/registrations", {
        method: "POST",
        body: { window_id: selectedWindow },
      });
      setNotice(
        `FYP (${res.phase}) registration submitted · Derived Eligibility: ${res.eligibility_status} (${res.earned_credits} verified credits).`
      );
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Registration submission failed.");
    }
  };

  const approvePolicy = async (policyId: string) => {
    setError(null);
    try {
      await apiRequest(`/api/v1/academic/policies/${policyId}/approve`, { method: "POST" });
      setNotice("Academic policy approved and activated.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not approve policy.");
    }
  };

  const decideRegistration = async (regId: string, statusVal: "approved" | "rejected") => {
    setError(null);
    try {
      await apiRequest(`/api/v1/academic/registrations/${regId}/decide`, {
        method: "POST",
        body: {
          decision: statusVal,
          comsis_confirmed: statusVal === "approved",
          reason: `Coordinator ${statusVal} via portal`,
        },
      });
      setNotice(`Registration ${statusVal}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update registration.");
    }
  };

  const createPolicy = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await apiRequest("/api/v1/academic/policies", {
        method: "POST",
        body: {
          version: newPolicyVer.trim(),
          min_earned_credits: minCredits ? Number(minCredits) : null,
          turnitin_limit_pct: 17.0,
          scope_word_limit: 500,
          min_group_size: 2,
          max_group_size: 4,
          supervisor_capacity: 4,
          scope_max_attempts: 2,
          resubmission_days: 10,
          meeting_logs_min: 2,
          fyp1_expected_pct: 45.0,
          fyp1_recommended_iterations: 2,
          job_fair_expected_pct: 80.0,
          job_fair_penalty_cap_pct: 35.0,
        },
      });
      setNewPolicyVer("");
      setNotice("Draft academic policy created. Approve it below to activate.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create policy.");
    }
  };

  const myLatestReg = user?.student_id ? registrations[0] || null : null;

  return (
    <PortalShell>
      <PageHeader
        title="Academic Policies, Rubrics & FYP Registration"
        subtitle="Versioned Handbook V2.1 policies (preserving unresolved TBC blockers without inventing defaults), official rubrics, derived credit eligibility snapshots, and phase registrations."
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-8">
          {/* Student Derived Eligibility Snapshot + Phase Registration */}
          {user?.student_id && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <section className="portal-card p-6">
                <div className="flex items-center justify-between">
                  <h2 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                    My Derived Eligibility Snapshot
                  </h2>
                  <StatusBadge
                    status={myLatestReg?.eligibility?.status || "pending"}
                    label={myLatestReg?.eligibility?.status || "Awaiting Registration"}
                  />
                </div>
                {myLatestReg?.eligibility ? (
                  <div className="mt-3 space-y-1.5 text-xs text-[#475569] dark:text-slate-300">
                    <p>
                      Verified Earned Credits:{" "}
                      <strong className="text-[#172033] dark:text-white">
                        {myLatestReg.eligibility.earned_credits} cr
                      </strong>{" "}
                      (Policy requirement:{" "}
                      {myLatestReg.eligibility.required_credits !== null
                        ? `${myLatestReg.eligibility.required_credits} cr`
                        : "TBC"}
                      )
                    </p>
                    <p>
                      COMSIS Enrollment:{" "}
                      <strong>
                        {myLatestReg.comsis_confirmed_at
                          ? `Confirmed (${new Date(myLatestReg.comsis_confirmed_at).toLocaleDateString()})`
                          : "Pending Confirmation"}
                      </strong>
                    </p>
                  </div>
                ) : (
                  <p className="mt-2 text-xs text-[#718096]">
                    Submit a phase registration in an open registration window to automatically
                    compute your verified course-credit and prerequisite eligibility snapshot.
                  </p>
                )}
              </section>

              {hasPermission("registration:self:submit") && windows.length > 0 && (
                <section className="portal-card p-6">
                  <h2 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                    Submit FYP Phase Registration
                  </h2>
                  <form
                    onSubmit={submitRegistration}
                    className="mt-3 flex flex-col gap-3 sm:flex-row sm:items-end"
                  >
                    <div className="flex-1">
                      <label className="form-label">Open Registration Window</label>
                      <select
                        className="form-input"
                        value={selectedWindow}
                        onChange={(e) => setSelectedWindow(e.target.value)}
                      >
                        {windows.map((w) => (
                          <option key={w.window_id} value={w.window_id}>
                            {w.phase} ({new Date(w.opens_at).toLocaleDateString()} –{" "}
                            {new Date(w.closes_at).toLocaleDateString()})
                          </option>
                        ))}
                      </select>
                    </div>
                    <button type="submit" className="btn-primary">
                      Submit Registration
                    </button>
                  </form>
                </section>
              )}
            </div>
          )}

          {/* FYP Registrations Queue */}
          <section className="space-y-3">
            <h2 className="text-base font-semibold text-[#172033] dark:text-white">
              FYP Registrations ({registrations.length})
            </h2>
            <DataTable
              rows={registrations}
              rowKey={(r) => r.registration_id}
              columns={[
                {
                  header: "Student",
                  render: (r) => (
                    <div>
                      <p className="font-medium text-[#172033] dark:text-white">
                        {r.student_name || r.registration_id.slice(0, 8)}
                      </p>
                      {r.registration_no && (
                        <p className="text-xs text-[#718096]">{r.registration_no}</p>
                      )}
                    </div>
                  ),
                },
                { header: "Phase", render: (r) => <span className="font-semibold">{r.phase}</span> },
                {
                  header: "Derived Eligibility",
                  render: (r) =>
                    r.eligibility ? (
                      <div className="flex items-center gap-2">
                        <StatusBadge status={r.eligibility.status} />
                        <span className="text-xs text-[#718096]">
                          {r.eligibility.earned_credits} cr
                        </span>
                      </div>
                    ) : (
                      <span className="text-xs text-[#94A3B8]">—</span>
                    ),
                },
                {
                  header: "COMSIS",
                  render: (r) =>
                    r.comsis_confirmed_at || r.comsis_confirmed ? (
                      <StatusBadge status="approved" label="Confirmed" />
                    ) : (
                      <StatusBadge status="pending" label="Pending" />
                    ),
                },
                { header: "Status", render: (r) => <StatusBadge status={r.status} /> },
                {
                  header: "Actions",
                  render: (r) =>
                    hasPermission("registration:decide") && r.status !== "approved" ? (
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => void decideRegistration(r.registration_id, "approved")}
                          className="btn-primary px-2.5 py-1 text-xs"
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          onClick={() => void decideRegistration(r.registration_id, "rejected")}
                          className="btn-secondary px-2.5 py-1 text-xs"
                        >
                          Reject
                        </button>
                      </div>
                    ) : (
                      <span className="text-xs text-slate-400">—</span>
                    ),
                },
              ]}
            />
          </section>

          {/* Versioned Academic Policies */}
          <section className="space-y-3">
            <h2 className="text-base font-semibold text-[#172033] dark:text-white">
              Versioned Academic Policies
            </h2>
            <DataTable
              rows={overview?.policies || []}
              rowKey={(r) => r.policy_id}
              columns={[
                { header: "Version", render: (r) => <span className="font-medium">{r.version}</span> },
                { header: "Status", render: (r) => <StatusBadge status={r.status} /> },
                {
                  header: "Min Credits (DEC-04)",
                  render: (r) =>
                    r.min_earned_credits !== null ? (
                      `${r.min_earned_credits} cr`
                    ) : (
                      <span className="text-xs font-semibold text-amber-700">
                        TBC (Blocks Finalization)
                      </span>
                    ),
                },
                { header: "Turnitin Cap", render: (r) => `≤ ${r.turnitin_limit_pct}%` },
                {
                  header: "Group / Sup Cap",
                  render: (r) => `${r.min_group_size}-${r.max_group_size} / ≤${r.supervisor_capacity}`,
                },
                {
                  header: "Action",
                  render: (r) =>
                    hasPermission("config:approve") && r.status === "draft" ? (
                      <button
                        type="button"
                        onClick={() => void approvePolicy(r.policy_id)}
                        className="btn-primary px-2.5 py-1 text-xs"
                      >
                        Approve &amp; Activate
                      </button>
                    ) : (
                      <span className="text-xs text-slate-400">—</span>
                    ),
                },
              ]}
            />
          </section>

          {hasPermission("config:write") && (
            <section className="portal-card p-6">
              <h3 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                Create New Versioned Policy (Draft)
              </h3>
              <form onSubmit={createPolicy} className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div>
                  <label className="form-label">Policy Version Code</label>
                  <input
                    required
                    placeholder="e.g. v2026.2-draft"
                    className="form-input"
                    value={newPolicyVer}
                    onChange={(e) => setNewPolicyVer(e.target.value)}
                  />
                </div>
                <div>
                  <label className="form-label">Min Earned Credits (blank = TBC)</label>
                  <input
                    type="number"
                    min={0}
                    max={160}
                    className="form-input"
                    value={minCredits}
                    onChange={(e) => setMinCredits(e.target.value)}
                  />
                </div>
                <div className="flex items-end">
                  <button type="submit" className="btn-primary w-full">
                    Create Draft Policy
                  </button>
                </div>
              </form>
            </section>
          )}

          {/* Active Batches & Official Rubrics */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <section className="space-y-3">
              <h2 className="text-base font-semibold text-[#172033] dark:text-white">
                Batches &amp; Schemes
              </h2>
              <DataTable
                rows={overview?.batches || []}
                rowKey={(b) => b.batch_id}
                columns={[
                  { header: "Code", render: (b) => <span className="font-medium">{b.batch_code}</span> },
                  { header: "Name", render: (b) => b.batch_name },
                  { header: "Status", render: (b) => <StatusBadge status={b.status} /> },
                ]}
              />
            </section>

            <section className="space-y-3">
              <h2 className="text-base font-semibold text-[#172033] dark:text-white">
                Official Versioned Rubrics
              </h2>
              <DataTable
                rows={overview?.rubrics || []}
                rowKey={(r) => r.rubric_id}
                columns={[
                  { header: "Rubric", render: (r) => <span className="font-medium">{r.rubric_name}</span> },
                  { header: "Max", render: (r) => `/${r.total_max_marks}` },
                  { header: "Credit", render: (r) => (r.is_credit_bearing ? "Graded" : "Non-Credit") },
                  { header: "Status", render: (r) => <StatusBadge status={r.status} /> },
                ]}
              />
            </section>
          </div>
        </div>
      )}
    </PortalShell>
  );
}
