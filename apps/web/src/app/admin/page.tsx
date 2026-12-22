"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Play, UserPlus } from "lucide-react";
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

interface UserRow {
  user_id: string;
  full_name: string;
  email: string;
  account_status: string;
  roles: string[];
}

interface AuditRow {
  audit_id: string;
  action: string;
  entity_type: string;
  entity_key: string;
  reason: string | null;
  created_at: string;
}

interface JobRow {
  job_id: string;
  job_type: string;
  status: string;
  attempt_count: number;
  max_attempts: number;
  error_summary: string | null;
  created_at: string;
}

interface BatchRef {
  batch_id: string;
  batch_code: string;
}

export default function AdminPage() {
  const { user, hasPermission } = useAuth();
  const [users, setUsers] = useState<UserRow[]>([]);
  const [audits, setAudits] = useState<AuditRow[]>([]);
  const [jobs, setJobs] = useState<JobRow[]>([]);
  const [batches, setBatches] = useState<BatchRef[]>([]);

  // Invite user form
  const [invName, setInvName] = useState("");
  const [invEmail, setInvEmail] = useState("");
  const [invRole, setInvRole] = useState("student");

  // CSV bulk import form
  const [csvBatchId, setCsvBatchId] = useState("");
  const [csvContent, setCsvContent] = useState(
    "full_name,email,registration_no,group_code\nDemo Import Student,import.stu@demo.comsats.local,FA23-BBD-999,DEMO-FA23-99"
  );
  const [importPreview, setImportPreview] = useState<string | null>(null);

  const [loading, setLoading] = useState(true);
  const [draining, setDraining] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [u, a, j, ov] = await Promise.all([
        hasPermission("users:read")
          ? apiRequest<{ items: UserRow[] } | UserRow[]>("/api/v1/admin/users").then(unwrapList).catch(() => [])
          : Promise.resolve([]),
        hasPermission("audit:read")
          ? apiRequest<{ items: AuditRow[] } | AuditRow[]>("/api/v1/admin/audit-logs").then(unwrapList).catch(() => [])
          : Promise.resolve([]),
        hasPermission("jobs:manage")
          ? apiRequest<{ items: JobRow[] } | JobRow[]>("/api/v1/admin/jobs").then(unwrapList).catch(() => [])
          : Promise.resolve([]),
        hasPermission("imports:manage")
          ? apiRequest<{ batches: BatchRef[] }>("/api/v1/academic/overview").catch(() => ({ batches: [] }))
          : Promise.resolve({ batches: [] }),
      ]);
      setUsers(u);
      setAudits(a);
      setJobs(j);
      setBatches(ov.batches || []);
      if (ov.batches?.length && !csvBatchId) setCsvBatchId(ov.batches[0].batch_id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load administration console.");
    } finally {
      setLoading(false);
    }
  }, [hasPermission, csvBatchId]);

  useEffect(() => {
    if (!user) return;
    void load();
  }, [user, load]);

  const drainJobs = async () => {
    setDraining(true);
    setError(null);
    try {
      const res = await apiRequest<{ claimed: number; completed: number; failed: number }>(
        "/api/v1/admin/jobs/drain",
        { method: "POST" }
      );
      setNotice(`Bounded job batch drained: claimed=${res.claimed}, completed=${res.completed}, failed=${res.failed}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Job drain failed.");
    } finally {
      setDraining(false);
    }
  };

  const inviteUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const res = await apiRequest<{ user_id: string; invite_token_preview?: string }>(
        "/api/v1/admin/users/invite",
        {
          method: "POST",
          body: {
            full_name: invName.trim(),
            email: invEmail.trim(),
            role_code: invRole,
          },
        }
      );
      setInvName("");
      setInvEmail("");
      setNotice(`Invitation created for user ${res.user_id.slice(0, 8)} (role boundary enforced server-side).`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Invitation rejected.");
    }
  };

  const toggleStatus = async (userId: string, nextStatus: "active" | "suspended") => {
    setError(null);
    try {
      await apiRequest(`/api/v1/admin/users/${userId}/status`, {
        method: "PATCH",
        body: { account_status: nextStatus, reason: `Admin status change to ${nextStatus}` },
      });
      setNotice(`User account updated to ${nextStatus}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Status update denied.");
    }
  };

  const runCsvImport = async (commit: boolean) => {
    if (!csvBatchId) return;
    setError(null);
    setImportPreview(null);
    try {
      const res = await apiRequest<{ status: string; rows_parsed?: number; errors?: unknown[] }>(
        "/api/v1/admin/imports/students-groups",
        {
          method: "POST",
          body: { batch_id: csvBatchId, csv_content: csvContent, commit },
        }
      );
      setImportPreview(
        `CSV import ${commit ? "committed" : "previewed"}: status=${res.status}, rows=${res.rows_parsed ?? 0}, errors=${res.errors?.length ?? 0}.`
      );
      if (commit) await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "CSV import failed.");
    }
  };

  const canInvite = hasPermission("users:academic_manage") || hasPermission("users:tech_manage");

  return (
    <PortalShell>
      <PageHeader
        title="Administration, Background Jobs & Audit Trail"
        subtitle="Strict separation between Technical Administration and Academic Governance. Append-only audit logs protected by PostgreSQL triggers and non-owner DB roles."
        actions={
          hasPermission("jobs:manage") ? (
            <button type="button" onClick={drainJobs} disabled={draining} className="btn-primary">
              <Play className="h-4 w-4" />
              {draining ? "Draining..." : "Drain Bounded Job Batch"}
            </button>
          ) : undefined
        }
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}
      {importPreview && <AlertBanner tone="info" message={importPreview} onDismiss={() => setImportPreview(null)} />}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-8">
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {canInvite && (
              <section className="portal-card p-5">
                <div className="mb-3 flex items-center gap-2">
                  <UserPlus className="h-4 w-4 text-blue-700" />
                  <h2 className="text-sm font-semibold text-navy-900 dark:text-white">
                    Invite Institutional User (Role-Boundary Enforced)
                  </h2>
                </div>
                <form onSubmit={inviteUser} className="space-y-3">
                  <div>
                    <label className="form-label">Full Name</label>
                    <input required minLength={2} className="form-input" value={invName} onChange={(e) => setInvName(e.target.value)} />
                  </div>
                  <div>
                    <label className="form-label">Email</label>
                    <input required type="email" className="form-input" value={invEmail} onChange={(e) => setInvEmail(e.target.value)} />
                  </div>
                  <div>
                    <label className="form-label">Assigned Role</label>
                    <select className="form-input" value={invRole} onChange={(e) => setInvRole(e.target.value)}>
                      {hasPermission("users:academic_manage") && (
                        <>
                          <option value="student">Student</option>
                          <option value="supervisor">Faculty Supervisor</option>
                          <option value="faculty_evaluator">Faculty Evaluator</option>
                          <option value="industry_partner">Industry Partner</option>
                          <option value="industry_evaluator">Industry Evaluator</option>
                          <option value="fyp_coordinator">FYP Coordinator</option>
                          <option value="hod_committee_approver">HoD / Committee</option>
                        </>
                      )}
                      {hasPermission("users:tech_manage") && (
                        <option value="technical_admin">Technical Administrator</option>
                      )}
                    </select>
                  </div>
                  <button type="submit" className="btn-primary">Create Account Invitation</button>
                </form>
              </section>
            )}

            {hasPermission("imports:manage") && batches.length > 0 && (
              <section className="portal-card p-5">
                <h2 className="text-sm font-semibold text-navy-900 dark:text-white">
                  Bulk CSV Student / Group Import (Preview &amp; Atomic Commit)
                </h2>
                <div className="mt-3 space-y-3">
                  <div>
                    <label className="form-label">Target Batch</label>
                    <select className="form-input" value={csvBatchId} onChange={(e) => setCsvBatchId(e.target.value)}>
                      {batches.map((b) => (
                        <option key={b.batch_id} value={b.batch_id}>{b.batch_code}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="form-label">CSV Content</label>
                    <textarea rows={3} className="form-input font-mono text-xs" value={csvContent} onChange={(e) => setCsvContent(e.target.value)} />
                  </div>
                  <div className="flex gap-2">
                    <button type="button" onClick={() => void runCsvImport(false)} className="btn-secondary">
                      Validate Preview
                    </button>
                    <button type="button" onClick={() => void runCsvImport(true)} className="btn-primary">
                      Atomic Commit
                    </button>
                  </div>
                </div>
              </section>
            )}
          </div>

          <section className="space-y-3">
            <h2 className="text-base font-semibold text-navy-900 dark:text-white">
              Registered Users ({users.length})
            </h2>
            <DataTable
              rows={users}
              rowKey={(u) => u.user_id}
              columns={[
                { header: "Name", render: (u) => <span className="font-medium">{u.full_name}</span> },
                { header: "Email", render: (u) => u.email },
                { header: "Roles", render: (u) => u.roles.join(", ") || "None" },
                { header: "Status", render: (u) => <StatusBadge status={u.account_status} /> },
                {
                  header: "Governance",
                  render: (u) =>
                    hasPermission("users:tech_manage") ? (
                      u.account_status === "active" ? (
                        <button
                          type="button"
                          onClick={() => void toggleStatus(u.user_id, "suspended")}
                          className="btn-secondary px-2 py-1 text-xs"
                        >
                          Suspend
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() => void toggleStatus(u.user_id, "active")}
                          className="btn-primary px-2 py-1 text-xs"
                        >
                          Activate
                        </button>
                      )
                    ) : (
                      <span className="text-xs text-slate-400">—</span>
                    ),
                },
              ]}
            />
          </section>

          {hasPermission("jobs:manage") && (
            <section className="space-y-3">
              <h2 className="text-base font-semibold text-navy-900 dark:text-white">
                Durable PostgreSQL Background Jobs ({jobs.length})
              </h2>
              <DataTable
                rows={jobs}
                rowKey={(j) => j.job_id}
                columns={[
                  { header: "Job Type", render: (j) => <span className="font-medium">{j.job_type}</span> },
                  { header: "Status", render: (j) => <StatusBadge status={j.status} /> },
                  { header: "Attempts", render: (j) => `${j.attempt_count} / ${j.max_attempts}` },
                  { header: "Error Summary", render: (j) => j.error_summary || "—" },
                  { header: "Created", render: (j) => new Date(j.created_at).toLocaleString() },
                ]}
              />
            </section>
          )}

          {hasPermission("audit:read") && (
            <section className="space-y-3">
              <h2 className="text-base font-semibold text-navy-900 dark:text-white">
                Append-Only Security &amp; Academic Audit Logs (Latest {audits.length})
              </h2>
              <DataTable
                rows={audits}
                rowKey={(a) => a.audit_id}
                columns={[
                  { header: "Timestamp", render: (a) => new Date(a.created_at).toLocaleString() },
                  { header: "Action", render: (a) => <span className="font-mono text-xs">{a.action}</span> },
                  { header: "Entity", render: (a) => `${a.entity_type} (${a.entity_key.slice(0, 8)})` },
                  { header: "Reason", render: (a) => a.reason || "—" },
                ]}
              />
            </section>
          )}
        </div>
      )}
    </PortalShell>
  );
}
