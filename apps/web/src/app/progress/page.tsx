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

interface GroupItem {
  group_id: string;
  group_code: string;
  group_title: string | null;
  members?: Array<{ membership_id: string; full_name: string }>;
  supervisors?: Array<{ supervisor_assignment_id: string; full_name: string }>;
}

interface MeetingItem {
  meeting_id: string;
  scheduled_at?: string;
  discussion_notes?: string | null;
  status: string;
}

interface ReportItem {
  report_id: string;
  period_start?: string;
  period_end?: string;
  implementation_pct?: number;
  iterations_completed?: number;
  work_done?: string;
}

export default function ProgressPage() {
  const { hasPermission } = useAuth();
  const [groups, setGroups] = useState<GroupItem[]>([]);
  const [selectedGroup, setSelectedGroup] = useState("");
  const [meetings, setMeetings] = useState<MeetingItem[]>([]);
  const [reports, setReports] = useState<ReportItem[]>([]);

  // Meeting form
  const [notes, setNotes] = useState("");

  // Progress report form
  const [workDone, setWorkDone] = useState("");
  const [implPct, setImplPct] = useState("50");
  const [iterations, setIterations] = useState("2");

  // Warning form
  const [warnMembershipId, setWarnMembershipId] = useState("");
  const [warnReason, setWarnReason] = useState("");

  // Student monthly review form
  const [stuProgress, setStuProgress] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadGroupProgress = useCallback(async (gid: string) => {
    if (!gid) return;
    try {
      const ov = await apiRequest<{ meetings?: MeetingItem[]; progress_reports?: ReportItem[] }>(
        `/api/v1/groups/${gid}/progress`
      );
      setMeetings(ov.meetings || []);
      setReports(ov.progress_reports || []);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load group progress.");
    }
  }, []);

  useEffect(() => {
    setLoading(true);
    apiRequest<{ items: GroupItem[] } | GroupItem[]>("/api/v1/groups")
      .then(unwrapList)
      .then((g) => {
        setGroups(g);
        if (g.length > 0) {
          setSelectedGroup(g[0].group_id);
          if (g[0].members?.length) setWarnMembershipId(g[0].members[0].membership_id);
          return loadGroupProgress(g[0].group_id);
        }
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load groups."))
      .finally(() => setLoading(false));
  }, [loadGroupProgress]);

  const currentGroup = groups.find((g) => g.group_id === selectedGroup);
  const activeSupId = currentGroup?.supervisors?.[0]?.supervisor_assignment_id;
  const firstMemberId = currentGroup?.members?.[0]?.membership_id;

  const logMeeting = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedGroup || !activeSupId) {
      setError("Group must have an active supervisor assignment to record a meeting.");
      return;
    }
    setError(null);
    try {
      await apiRequest(`/api/v1/groups/${selectedGroup}/meetings`, {
        method: "POST",
        body: {
          supervisor_assignment_id: activeSupId,
          scheduled_at: new Date().toISOString(),
          discussion_notes: notes.trim(),
        },
      });
      setNotes("");
      setNotice("Supervisor meeting logged cleanly.");
      await loadGroupProgress(selectedGroup);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not log meeting.");
    }
  };

  const logProgressReport = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedGroup || !activeSupId) {
      setError("Group must have an active supervisor assignment.");
      return;
    }
    setError(null);
    const today = new Date().toISOString().slice(0, 10);
    const start = new Date(Date.now() - 30 * 86400_000).toISOString().slice(0, 10);
    try {
      await apiRequest(`/api/v1/groups/${selectedGroup}/progress-reports`, {
        method: "POST",
        body: {
          supervisor_assignment_id: activeSupId,
          period_start: start,
          period_end: today,
          work_done: workDone.trim(),
          implementation_pct: Number(implPct),
          iterations_completed: Number(iterations),
        },
      });
      setWorkDone("");
      setNotice("Group progress report recorded (evaluated against FYP-I 45% / 2-iteration targets).");
      await loadGroupProgress(selectedGroup);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save progress report.");
    }
  };

  const issueWarning = async (e: React.FormEvent) => {
    e.preventDefault();
    const mid = warnMembershipId || firstMemberId;
    if (!mid) return;
    setError(null);
    try {
      await apiRequest("/api/v1/warnings", {
        method: "POST",
        body: { membership_id: mid, warning_reason: warnReason.trim() },
      });
      setWarnReason("");
      setNotice("Formal supervisor warning issued and audited.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not issue warning.");
    }
  };

  const submitStudentReview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!firstMemberId || !activeSupId) {
      setError("Active group membership and supervisor assignment are required.");
      return;
    }
    setError(null);
    const today = new Date().toISOString().slice(0, 10);
    const start = new Date(Date.now() - 30 * 86400_000).toISOString().slice(0, 10);
    try {
      await apiRequest("/api/v1/student-progress-reviews", {
        method: "POST",
        body: {
          membership_id: firstMemberId,
          supervisor_assignment_id: activeSupId,
          period_start: start,
          period_end: today,
          student_progress: stuProgress.trim(),
        },
      });
      setStuProgress("");
      setNotice("Monthly individual progress review submitted.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not submit monthly review.");
    }
  };

  return (
    <PortalShell>
      <PageHeader
        title="Progress Monitoring & Supervision Logs"
        subtitle="Minimum 2 signed supervisor meetings per milestone, FYP-I ≥45% / ≥2-iteration progress tracking, monthly student reviews, and formal warnings."
        actions={
          groups.length > 1 ? (
            <select
              className="form-input w-56"
              value={selectedGroup}
              onChange={(e) => {
                setSelectedGroup(e.target.value);
                const g = groups.find((x) => x.group_id === e.target.value);
                if (g?.members?.length) setWarnMembershipId(g.members[0].membership_id);
                void loadGroupProgress(e.target.value);
              }}
            >
              {groups.map((g) => (
                <option key={g.group_id} value={g.group_id}>
                  {g.group_code}
                </option>
              ))}
            </select>
          ) : undefined
        }
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-8">
          {hasPermission("progress:write") && selectedGroup && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <section className="portal-card p-5">
                <h2 className="text-sm font-semibold text-navy-900 dark:text-white">
                  Record Supervision Meeting
                </h2>
                <form onSubmit={logMeeting} className="mt-3 space-y-3">
                  <div>
                    <label className="form-label">Discussion Notes &amp; Action Items</label>
                    <textarea
                      required
                      minLength={5}
                      rows={3}
                      className="form-input"
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                      placeholder="e.g. Iteration 2 model evaluation and SRS compliance check"
                    />
                  </div>
                  <button type="submit" className="btn-primary">
                    Save Meeting Record
                  </button>
                </form>
              </section>

              <section className="portal-card p-5">
                <h2 className="text-sm font-semibold text-navy-900 dark:text-white">
                  Record Group Progress Report (FYP-I Target: ≥45%, ≥2 Iterations)
                </h2>
                <form onSubmit={logProgressReport} className="mt-3 space-y-3">
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="form-label">Implementation %</label>
                      <input type="number" min={0} max={100} required className="form-input" value={implPct} onChange={(e) => setImplPct(e.target.value)} />
                    </div>
                    <div>
                      <label className="form-label">Iterations Completed</label>
                      <input type="number" min={0} max={20} required className="form-input" value={iterations} onChange={(e) => setIterations(e.target.value)} />
                    </div>
                  </div>
                  <div>
                    <label className="form-label">Work Completed Summary</label>
                    <textarea required minLength={10} rows={2} className="form-input" value={workDone} onChange={(e) => setWorkDone(e.target.value)} />
                  </div>
                  <button type="submit" className="btn-primary">
                    Save Progress Report
                  </button>
                </form>
              </section>

              {currentGroup?.members && currentGroup.members.length > 0 && (
                <section className="portal-card p-5 lg:col-span-2">
                  <h2 className="text-sm font-semibold text-navy-900 dark:text-white">
                    Issue Formal Student Progress Warning
                  </h2>
                  <form onSubmit={issueWarning} className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                      <label className="form-label">Group Member</label>
                      <select className="form-input" value={warnMembershipId} onChange={(e) => setWarnMembershipId(e.target.value)}>
                        {currentGroup.members.map((m) => (
                          <option key={m.membership_id} value={m.membership_id}>{m.full_name}</option>
                        ))}
                      </select>
                    </div>
                    <div className="sm:col-span-2">
                      <label className="form-label">Formal Warning Reason</label>
                      <input required minLength={5} className="form-input" value={warnReason} onChange={(e) => setWarnReason(e.target.value)} />
                    </div>
                    <div>
                      <button type="submit" className="btn-danger">Issue Warning</button>
                    </div>
                  </form>
                </section>
              )}
            </div>
          )}

          {hasPermission("progress:student_review") && selectedGroup && (
            <section className="portal-card p-5">
              <h2 className="text-sm font-semibold text-navy-900 dark:text-white">
                Submit Monthly Individual Progress Review
              </h2>
              <form onSubmit={submitStudentReview} className="mt-3 space-y-3">
                <div>
                  <label className="form-label">Individual Contributions This Month</label>
                  <textarea
                    required
                    minLength={5}
                    rows={2}
                    className="form-input"
                    value={stuProgress}
                    onChange={(e) => setStuProgress(e.target.value)}
                    placeholder="Summarize data pipelines, models, or documentation sections you completed..."
                  />
                </div>
                <button type="submit" className="btn-primary">Submit Monthly Review</button>
              </form>
            </section>
          )}

          <section className="space-y-3">
            <h2 className="text-base font-semibold text-navy-900 dark:text-white">
              Supervision Meetings ({meetings.length})
            </h2>
            <DataTable
              rows={meetings}
              rowKey={(m) => m.meeting_id}
              columns={[
                { header: "Date", render: (m) => new Date(m.scheduled_at || Date.now()).toLocaleDateString() },
                { header: "Discussion Notes", render: (m) => <span className="font-medium">{m.discussion_notes || "Scheduled Session"}</span> },
                { header: "Status", render: (m) => <StatusBadge status={m.status} /> },
              ]}
            />
          </section>

          <section className="space-y-3">
            <h2 className="text-base font-semibold text-navy-900 dark:text-white">
              Group Progress Reports ({reports.length})
            </h2>
            <DataTable
              rows={reports}
              rowKey={(r) => r.report_id}
              columns={[
                { header: "Period", render: (r) => `${r.period_start || "—"} to ${r.period_end || "—"}` },
                { header: "Implementation %", render: (r) => `${r.implementation_pct ?? 0}%` },
                { header: "Iterations", render: (r) => r.iterations_completed ?? 0 },
                { header: "Work Completed", render: (r) => r.work_done || "—" },
              ]}
            />
          </section>
        </div>
      )}
    </PortalShell>
  );
}
