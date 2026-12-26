"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, FileSearch, ShieldAlert, Sliders } from "lucide-react";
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

interface ProposalOverviewRow {
  proposal_id: string;
  group_id: string;
  group_code: string;
  group_name: string;
  group_members: string[];
  batch_code: string;
  project_title: string;
  summary: string;
  submitted_at: string;
  similarity_pct: number;
  status: string;
}

interface GroupLite {
  group_id: string;
  group_code: string;
  group_title: string;
}

interface IrsResult {
  proposal_id: string;
  decision: "accepted" | "rejected";
  passed: boolean;
  similarity_pct: number;
  threshold_pct: number;
  message: string;
  top_matches: Array<{
    rank: number;
    matched_title: string;
    historical_batch: string;
    similarity_pct: number;
    flagged: boolean;
  }>;
}

export default function ProposalsPage() {
  const { user, hasPermission } = useAuth();
  const isCoordinator = hasPermission("similarity:manage");
  const canSubmitIrs = hasPermission("proposals:write");

  const [proposals, setProposals] = useState<ProposalOverviewRow[]>([]);
  const [thresholdPct, setThresholdPct] = useState<number>(70);
  const [newThreshold, setNewThreshold] = useState<string>("70");
  const [myGroups, setMyGroups] = useState<GroupLite[]>([]);

  // Student IRS submission form
  const [groupId, setGroupId] = useState("");
  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [irsResult, setIrsResult] = useState<IrsResult | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, grps] = await Promise.all([
        apiRequest<{ threshold_pct: number; items: ProposalOverviewRow[] }>(
          "/api/v1/proposals/overview"
        ),
        canSubmitIrs
          ? apiRequest<{ items: GroupLite[] }>("/api/v1/groups").then(unwrapList).catch(() => [])
          : Promise.resolve([]),
      ]);
      setProposals(ov.items || []);
      setThresholdPct(ov.threshold_pct ?? 70);
      setNewThreshold(String(ov.threshold_pct ?? 70));
      setMyGroups(grps);
      if (grps.length > 0 && !groupId) setGroupId(grps[0].group_id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load IRS / proposals.");
    } finally {
      setLoading(false);
    }
  }, [canSubmitIrs, groupId]);

  useEffect(() => {
    if (user) void load();
  }, [user, load]);

  const submitIrs = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!groupId) return;
    setError(null);
    setIrsResult(null);
    setSubmitting(true);
    try {
      const res = await apiRequest<IrsResult>("/api/v1/proposals/submit-irs", {
        method: "POST",
        body: {
          group_id: groupId,
          title: title.trim(),
          summary: summary.trim(),
        },
      });
      setIrsResult(res);
      if (res.passed) {
        setTitle("");
        setSummary("");
      }
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "IRS submission failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const updateThreshold = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const res = await apiRequest<{ threshold_pct: number }>("/api/v1/proposals/threshold", {
        method: "PATCH",
        body: {
          threshold_pct: Number(newThreshold),
          reason: "Coordinator updated departmental IRS similarity threshold",
        },
      });
      setThresholdPct(res.threshold_pct);
      setNotice(`Similarity rejection threshold updated to ${res.threshold_pct}%.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update threshold.");
    }
  };

  return (
    <PortalShell>
      <PageHeader
        title="IRS / Proposal Management & Similarity Check"
        subtitle={`Automated similarity screening against previously stored proposals. Active departmental policy rejects submissions at or above ${thresholdPct}% similarity.`}
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-8">
          {/* Student IRS Submission & Instant 70% Similarity Check */}
          {canSubmitIrs && (
            <section id="submit" className="portal-card p-6">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <FileSearch className="h-4 w-4 text-[#4F46E5]" />
                  <h2 className="text-[15.5px] font-semibold text-[#172033] dark:text-white">
                    Submit Initial Research Synopsis (IRS)
                  </h2>
                </div>
                <span className="rounded-full bg-[#EDE9FE] px-3 py-0.5 text-xs font-semibold text-[#4F46E5] dark:bg-indigo-950 dark:text-indigo-300">
                  Policy Limit: &lt; {thresholdPct}% Similarity Required
                </span>
              </div>

              {myGroups.length === 0 ? (
                <p className="text-xs text-[#718096]">
                  Create or join an FYP group first under <strong>Group Management</strong> before submitting an IRS.
                </p>
              ) : (
                <form onSubmit={submitIrs} className="space-y-3.5">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                      <label className="form-label">Your FYP Group</label>
                      <select
                        className="form-input"
                        value={groupId}
                        onChange={(e) => setGroupId(e.target.value)}
                      >
                        {myGroups.map((g) => (
                          <option key={g.group_id} value={g.group_id}>
                            {g.group_code}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="sm:col-span-2">
                      <label className="form-label">Project Title</label>
                      <input
                        required
                        minLength={5}
                        className="form-input"
                        value={title}
                        onChange={(e) => setTitle(e.target.value)}
                        placeholder="Enter your proposed FYP project title"
                      />
                    </div>
                  </div>
                  <div>
                    <label className="form-label">
                      IRS Abstract, Problem Statement &amp; Methodology
                    </label>
                    <textarea
                      required
                      minLength={20}
                      rows={4}
                      className="form-input"
                      value={summary}
                      onChange={(e) => setSummary(e.target.value)}
                      placeholder="Describe the business problem, dataset, analytical methodology, and expected deliverables..."
                    />
                  </div>
                  <button type="submit" disabled={submitting} className="btn-primary">
                    {submitting ? "Checking Similarity & Submitting..." : "Run Similarity Check & Submit IRS"}
                  </button>
                </form>
              )}

              {irsResult && (
                <div
                  className={`mt-5 rounded-xl border p-4 text-xs ${
                    irsResult.passed
                      ? "border-emerald-200 bg-[#DDF7EE]/60 text-emerald-950 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200"
                      : "border-rose-200 bg-rose-50/90 text-rose-950 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 font-semibold">
                      {irsResult.passed ? (
                        <CheckCircle2 className="h-4 w-4 text-[#047857]" />
                      ) : (
                        <ShieldAlert className="h-4 w-4 text-rose-600" />
                      )}
                      <span>
                        Decision: {irsResult.decision.toUpperCase()} — Similarity Score:{" "}
                        {irsResult.similarity_pct.toFixed(1)}% (Limit: {irsResult.threshold_pct}%)
                      </span>
                    </div>
                    <StatusBadge status={irsResult.decision} />
                  </div>
                  <p className="mt-1.5 leading-relaxed">{irsResult.message}</p>
                  {irsResult.top_matches.length > 0 && (
                    <div className="mt-3 space-y-1 border-t border-black/10 pt-2">
                      <p className="font-semibold">Top Matched Stored Proposals:</p>
                      {irsResult.top_matches.map((m) => (
                        <p key={m.rank}>
                          #{m.rank}: <strong>{m.matched_title}</strong> ({m.historical_batch}) —{" "}
                          <strong>{m.similarity_pct.toFixed(1)}%</strong>
                        </p>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </section>
          )}

          {/* Coordinator Configurable Similarity Threshold */}
          {isCoordinator && (
            <section id="threshold" className="portal-card p-6">
              <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
                <div>
                  <div className="flex items-center gap-2">
                    <Sliders className="h-4 w-4 text-[#4F46E5]" />
                    <h2 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                      Configurable Similarity Rejection Threshold
                    </h2>
                  </div>
                  <p className="mt-0.5 text-xs text-[#718096]">
                    Proposals matching ≥ {thresholdPct}% against prior records are automatically rejected; below {thresholdPct}% proceed to acceptance.
                  </p>
                </div>
                <form onSubmit={updateThreshold} className="flex items-end gap-2">
                  <div>
                    <label className="form-label">Threshold (%)</label>
                    <input
                      type="number"
                      min={10}
                      max={99}
                      step="1"
                      className="form-input w-28"
                      value={newThreshold}
                      onChange={(e) => setNewThreshold(e.target.value)}
                    />
                  </div>
                  <button type="submit" className="btn-primary">
                    Update Policy
                  </button>
                </form>
              </div>
            </section>
          )}

          {/* Structured Proposals List */}
          <section className="space-y-3">
            <h2 className="text-base font-semibold text-[#172033] dark:text-white">
              Submitted IRS / Proposals ({proposals.length})
            </h2>
            <DataTable
              rows={proposals}
              rowKey={(p) => p.proposal_id}
              emptyTitle="No proposals submitted yet"
              emptyDescription="Submitted IRS records and their similarity scores will appear here."
              columns={[
                {
                  header: "Group ID & Name",
                  render: (p) => (
                    <div>
                      <p className="font-semibold text-[#4F46E5] dark:text-indigo-300">{p.group_code}</p>
                      <p className="text-xs text-[#718096]">{p.batch_code}</p>
                    </div>
                  ),
                },
                {
                  header: "Project Title & Members",
                  render: (p) => (
                    <div>
                      <p className="font-semibold text-[#172033] dark:text-white">{p.project_title}</p>
                      <p className="mt-0.5 text-xs text-[#718096]">
                        {p.group_members.join(", ") || "—"}
                      </p>
                    </div>
                  ),
                },
                {
                  header: "Submission Date",
                  render: (p) => new Date(p.submitted_at).toLocaleDateString(),
                },
                {
                  header: "Similarity %",
                  render: (p) => (
                    <span
                      className={`font-semibold ${
                        p.similarity_pct >= thresholdPct
                          ? "text-rose-600 dark:text-rose-400"
                          : "text-[#047857] dark:text-emerald-400"
                      }`}
                    >
                      {p.similarity_pct.toFixed(1)}%
                    </span>
                  ),
                },
                { header: "Status", render: (p) => <StatusBadge status={p.status} /> },
              ]}
            />
          </section>
        </div>
      )}
    </PortalShell>
  );
}
