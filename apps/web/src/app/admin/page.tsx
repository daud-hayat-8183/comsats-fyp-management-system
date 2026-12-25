"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Check, Copy, ExternalLink, Play, Search, Upload, UserPlus } from "lucide-react";
import { ApiError, apiRequest, ROLE_LABELS, unwrapList } from "@/lib/api";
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
  student_id?: string | null;
  registration_no?: string | null;
  full_name: string;
  email: string;
  mobile?: string | null;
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

interface CsvImportResponse {
  import_id: string;
  mode: "preview" | "committed";
  row_count?: number;
  valid?: boolean;
  created_groups?: number;
  created_students?: number;
  errors?: Array<{ row: number; error: string }>;
  warnings?: Array<{ row?: number; warning?: string }>;
}

const DEFAULT_SAMPLE_CSV = [
  "group_code,group_title,registration_no,full_name,email,mobile",
  "DEMO-FA23-09,Smart Retail Shelf Out-of-Stock Analytics,DEMO-FA23-BBD-021,Bilal Student 21 (Demo),student21@demo.comsats.local,+92-300-1000021",
  "DEMO-FA23-09,Smart Retail Shelf Out-of-Stock Analytics,DEMO-FA23-BBD-022,Hina Student 22 (Demo),student22@demo.comsats.local,+92-300-1000022",
].join("\n");

export default function AdminPage() {
  const { user, hasPermission } = useAuth();
  const [users, setUsers] = useState<UserRow[]>([]);
  const [usersTotal, setUsersTotal] = useState<number>(0);
  const [audits, setAudits] = useState<AuditRow[]>([]);
  const [jobs, setJobs] = useState<JobRow[]>([]);
  const [batches, setBatches] = useState<BatchRef[]>([]);

  // Live student & user search
  const [searchQuery, setSearchQuery] = useState("");
  const [roleFilter, setRoleFilter] = useState("");

  // Invite user form + generated one-time setup link
  const [invName, setInvName] = useState("");
  const [invEmail, setInvEmail] = useState("");
  const [invMobile, setInvMobile] = useState("");
  const [invRole, setInvRole] = useState("supervisor");
  const [invDept, setInvDept] = useState("Department of Management Sciences (DMS)");
  const [invEmpType, setInvEmpType] = useState("full_time");
  const [invRegNo, setInvRegNo] = useState("");
  const [generatedSetupLink, setGeneratedSetupLink] = useState<string | null>(null);
  const [copiedLink, setCopiedLink] = useState(false);

  // CSV bulk import form
  const [csvBatchId, setCsvBatchId] = useState("");
  const [csvContent, setCsvContent] = useState(DEFAULT_SAMPLE_CSV);
  const [importResult, setImportResult] = useState<CsvImportResponse | null>(null);

  const [loading, setLoading] = useState(true);
  const [draining, setDraining] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const fetchUsers = useCallback(
    async (q: string, role: string) => {
      if (!hasPermission("users:read")) return;
      const params = new URLSearchParams({ limit: "100" });
      if (q.trim()) params.set("search", q.trim());
      if (role) params.set("role_code", role);
      const res = await apiRequest<{ total?: number; items: UserRow[] }>(
        `/api/v1/admin/users?${params.toString()}`
      );
      const list = unwrapList(res);
      setUsers(list);
      setUsersTotal(res.total ?? list.length);
    },
    [hasPermission]
  );

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [, a, j, ov] = await Promise.all([
        fetchUsers(searchQuery, roleFilter).catch(() => undefined),
        hasPermission("audit:read")
          ? apiRequest<{ items: AuditRow[] } | AuditRow[]>("/api/v1/admin/audit-logs")
              .then(unwrapList)
              .catch(() => [])
          : Promise.resolve([]),
        hasPermission("jobs:manage")
          ? apiRequest<{ items: JobRow[] } | JobRow[]>("/api/v1/admin/jobs")
              .then(unwrapList)
              .catch(() => [])
          : Promise.resolve([]),
        hasPermission("imports:manage") || hasPermission("users:academic_manage")
          ? apiRequest<{ batches: BatchRef[] }>("/api/v1/academic/overview").catch(() => ({
              batches: [],
            }))
          : Promise.resolve({ batches: [] }),
      ]);
      setAudits(a);
      setJobs(j);
      setBatches(ov.batches || []);
      if (ov.batches?.length && !csvBatchId) setCsvBatchId(ov.batches[0].batch_id);
      if (!hasPermission("users:academic_manage") && hasPermission("users:tech_manage")) {
        setInvRole("technical_admin");
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load administration console.");
    } finally {
      setLoading(false);
    }
  }, [hasPermission, csvBatchId, fetchUsers, searchQuery, roleFilter]);

  useEffect(() => {
    if (!user) return;
    void load();
  }, [user, load]);

  const handleSearchSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await fetchUsers(searchQuery, roleFilter);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Search failed.");
    }
  };

  const drainJobs = async () => {
    setDraining(true);
    setError(null);
    try {
      const res = await apiRequest<{ claimed: number; completed: number; failed: number }>(
        "/api/v1/admin/jobs/drain",
        { method: "POST" }
      );
      setNotice(
        `Bounded job batch drained: claimed=${res.claimed}, completed=${res.completed}, failed=${res.failed}.`
      );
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
    setGeneratedSetupLink(null);
    setCopiedLink(false);
    const isFaculty = invRole === "supervisor" || invRole === "faculty_evaluator";
    const isStudent = invRole === "student";
    try {
      const res = await apiRequest<{
        user_id: string;
        email: string;
        role_code: string;
        invite_token_one_time?: string;
      }>("/api/v1/admin/users/invite", {
        method: "POST",
        body: {
          full_name: invName.trim(),
          email: invEmail.trim(),
          mobile: invMobile.trim() || null,
          role_code: invRole,
          ...(isFaculty
            ? { department: invDept.trim(), employment_type: invEmpType }
            : {}),
          ...(isStudent && invRegNo.trim() && csvBatchId
            ? { registration_no: invRegNo.trim(), batch_id: csvBatchId }
            : {}),
        },
      });
      setInvName("");
      setInvEmail("");
      setInvMobile("");
      setInvRegNo("");
      if (res.invite_token_one_time) {
        const origin =
          typeof window !== "undefined"
            ? window.location.origin
            : "https://comsats-fyp-web.vercel.app";
        setGeneratedSetupLink(
          `${origin}/accept-invite?token=${encodeURIComponent(res.invite_token_one_time)}`
        );
      }
      setNotice(
        `Account created for ${res.email} (${ROLE_LABELS[res.role_code] || res.role_code}). Copy the one-time setup link below.`
      );
      await fetchUsers(searchQuery, roleFilter);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Invitation rejected.");
    }
  };

  const copySetupLink = async () => {
    if (!generatedSetupLink || typeof navigator === "undefined") return;
    await navigator.clipboard.writeText(generatedSetupLink);
    setCopiedLink(true);
    setTimeout(() => setCopiedLink(false), 2500);
  };

  const toggleStatus = async (userId: string, nextStatus: "active" | "suspended") => {
    setError(null);
    try {
      await apiRequest(`/api/v1/admin/users/${userId}/status`, {
        method: "PATCH",
        body: { account_status: nextStatus, reason: `Admin status change to ${nextStatus}` },
      });
      setNotice(`User account updated to ${nextStatus}.`);
      await fetchUsers(searchQuery, roleFilter);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Status update denied.");
    }
  };

  const handleCsvFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    setCsvContent(text);
    setImportResult(null);
  };

  const runCsvImport = async (commit: boolean) => {
    if (!csvBatchId) return;
    setError(null);
    try {
      const res = await apiRequest<CsvImportResponse>(
        "/api/v1/admin/imports/students-groups",
        {
          method: "POST",
          body: { batch_id: csvBatchId, csv_content: csvContent, commit },
        }
      );
      setImportResult(res);
      if (commit && res.mode === "committed") {
        setNotice(
          `CSV Import Committed: ${res.created_groups ?? 0} group(s) and ${res.created_students ?? 0} student record(s) processed.`
        );
        await fetchUsers(searchQuery, roleFilter);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "CSV import failed.");
    }
  };

  const canInvite = hasPermission("users:academic_manage") || hasPermission("users:tech_manage");
  const isFacultyInvite = invRole === "supervisor" || invRole === "faculty_evaluator";

  return (
    <PortalShell>
      <PageHeader
        title="Users, Bulk CSV Student Import & Governance"
        subtitle="Create faculty, industry, or student accounts with one-time setup links, bulk-import cohort CSVs with row-level preview, and search students by Registration No, Name, Email, or Phone."
        actions={
          hasPermission("jobs:manage") ? (
            <button type="button" onClick={drainJobs} disabled={draining} className="btn-primary">
              <Play className="h-4 w-4" />
              {draining ? "Draining..." : "Drain Background Jobs"}
            </button>
          ) : undefined
        }
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-8">
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* 1. Faculty / Industry / Student Invitation + Setup Link Generator */}
            {canInvite && (
              <section className="portal-card p-6">
                <div className="mb-4 flex items-center gap-2">
                  <UserPlus className="h-4 w-4 text-[#4F46E5]" />
                  <h2 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                    Create Institutional Account &amp; Setup Link
                  </h2>
                </div>
                <form onSubmit={inviteUser} className="space-y-3">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="form-label">Full Name</label>
                      <input
                        required
                        minLength={2}
                        className="form-input"
                        value={invName}
                        onChange={(e) => setInvName(e.target.value)}
                        placeholder="e.g. Dr. Tariq Mahmood"
                      />
                    </div>
                    <div>
                      <label className="form-label">Assigned Role</label>
                      <select
                        className="form-input"
                        value={invRole}
                        onChange={(e) => setInvRole(e.target.value)}
                      >
                        {hasPermission("users:academic_manage") && (
                          <>
                            <option value="supervisor">Faculty Supervisor (DMS)</option>
                            <option value="faculty_evaluator">Faculty Evaluator (Panel)</option>
                            <option value="industry_partner">Industry Partner</option>
                            <option value="industry_evaluator">Industry Evaluator</option>
                            <option value="student">Student</option>
                            <option value="fyp_coordinator">FYP Coordinator</option>
                            <option value="hod_committee_approver">HoD / Committee</option>
                          </>
                        )}
                        {hasPermission("users:tech_manage") && (
                          <option value="technical_admin">Technical Administrator</option>
                        )}
                      </select>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="form-label">Institutional Email</label>
                      <input
                        required
                        type="email"
                        className="form-input"
                        value={invEmail}
                        onChange={(e) => setInvEmail(e.target.value)}
                        placeholder="name@comsats.edu.pk"
                      />
                    </div>
                    <div>
                      <label className="form-label">Phone / Mobile (Optional)</label>
                      <input
                        className="form-input"
                        value={invMobile}
                        onChange={(e) => setInvMobile(e.target.value)}
                        placeholder="+92-300-1234567"
                      />
                    </div>
                  </div>

                  {isFacultyInvite && (
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <div>
                        <label className="form-label">Department</label>
                        <input
                          required
                          className="form-input"
                          value={invDept}
                          onChange={(e) => setInvDept(e.target.value)}
                        />
                      </div>
                      <div>
                        <label className="form-label">Employment Type</label>
                        <select
                          className="form-input"
                          value={invEmpType}
                          onChange={(e) => setInvEmpType(e.target.value)}
                        >
                          <option value="full_time">Full-Time DMS Faculty</option>
                          <option value="visiting">Visiting Faculty</option>
                        </select>
                      </div>
                    </div>
                  )}

                  {invRole === "student" && (
                    <div>
                      <label className="form-label">Registration No (e.g. FA23-BBD-025)</label>
                      <input
                        className="form-input"
                        value={invRegNo}
                        onChange={(e) => setInvRegNo(e.target.value)}
                        placeholder="DEMO-FA23-BBD-025"
                      />
                    </div>
                  )}

                  <button type="submit" className="btn-primary">
                    Generate Account &amp; One-Time Setup Link
                  </button>
                </form>

                {generatedSetupLink && (
                  <div className="mt-4 rounded-xl border border-emerald-200 bg-[#DDF7EE]/50 p-3.5 text-xs dark:border-emerald-800 dark:bg-emerald-950/40">
                    <p className="font-semibold text-[#047857] dark:text-emerald-300">
                      One-Time 24h Account Setup Link Ready:
                    </p>
                    <p className="mt-1 break-all font-mono text-[11px] text-[#172033] dark:text-slate-200">
                      {generatedSetupLink}
                    </p>
                    <div className="mt-2.5 flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => void copySetupLink()}
                        className="btn-primary px-3 py-1 text-xs"
                      >
                        {copiedLink ? (
                          <>
                            <Check className="h-3.5 w-3.5" />
                            Copied!
                          </>
                        ) : (
                          <>
                            <Copy className="h-3.5 w-3.5" />
                            Copy Setup Link
                          </>
                        )}
                      </button>
                      <a
                        href={generatedSetupLink}
                        target="_blank"
                        rel="noreferrer"
                        className="btn-secondary px-3 py-1 text-xs"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                        Open Setup Page
                      </a>
                    </div>
                  </div>
                )}
              </section>
            )}

            {/* 2. Bulk CSV Student & Group Import */}
            {hasPermission("imports:manage") && batches.length > 0 && (
              <section className="portal-card p-6">
                <div className="mb-3 flex items-center justify-between gap-2">
                  <h2 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                    Bulk CSV Student &amp; Group Import
                  </h2>
                  <label className="btn-secondary cursor-pointer px-2.5 py-1 text-xs">
                    <Upload className="h-3.5 w-3.5" />
                    Load .CSV File
                    <input
                      type="file"
                      accept=".csv,text/csv"
                      className="hidden"
                      onChange={(e) => void handleCsvFileUpload(e)}
                    />
                  </label>
                </div>
                <p className="text-xs text-[#718096] dark:text-slate-400">
                  Required headers: <code>group_code, group_title, registration_no, full_name, email</code> (optional <code>mobile</code>).
                </p>
                <div className="mt-3 space-y-3">
                  <div>
                    <label className="form-label">Target Cohort Batch</label>
                    <select
                      className="form-input"
                      value={csvBatchId}
                      onChange={(e) => setCsvBatchId(e.target.value)}
                    >
                      {batches.map((b) => (
                        <option key={b.batch_id} value={b.batch_id}>
                          {b.batch_code}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="form-label">CSV Rows</label>
                    <textarea
                      rows={4}
                      className="form-input font-mono text-[11.5px]"
                      value={csvContent}
                      onChange={(e) => setCsvContent(e.target.value)}
                    />
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => void runCsvImport(false)}
                      className="btn-secondary"
                    >
                      1. Validate Preview
                    </button>
                    <button
                      type="button"
                      onClick={() => void runCsvImport(true)}
                      className="btn-primary"
                    >
                      2. Atomic Commit to Neon
                    </button>
                  </div>

                  {importResult && (
                    <div
                      className={`rounded-xl border p-3.5 text-xs ${
                        importResult.errors && importResult.errors.length > 0
                          ? "border-rose-200 bg-rose-50/80 text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200"
                          : "border-emerald-200 bg-[#DDF7EE]/60 text-emerald-950 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200"
                      }`}
                    >
                      {importResult.mode === "preview" ? (
                        <p className="font-semibold">
                          Preview Validation:{" "}
                          {importResult.valid ? "VALID — Ready to Commit" : "Validation Errors Found"}{" "}
                          · Rows Parsed: {importResult.row_count ?? 0} · Errors:{" "}
                          {importResult.errors?.length ?? 0}
                        </p>
                      ) : (
                        <p className="font-semibold">
                          Committed Successfully · Created Groups: {importResult.created_groups ?? 0}{" "}
                          · Created Students: {importResult.created_students ?? 0}
                        </p>
                      )}
                      {importResult.warnings && importResult.warnings.length > 0 && (
                        <p className="mt-1 text-[11px] opacity-90">
                          Warnings ({importResult.warnings.length}):{" "}
                          {importResult.warnings
                            .slice(0, 3)
                            .map((w) => `Row ${w.row ?? "?"}: ${w.warning ?? ""}`)
                            .join(" | ")}
                        </p>
                      )}
                      {importResult.errors && importResult.errors.length > 0 && (
                        <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-[11px]">
                          {importResult.errors.slice(0, 5).map((er, idx) => (
                            <li key={idx}>
                              Row {er.row}: {er.error}
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}
                </div>
              </section>
            )}
          </div>

          {/* 3. Registered Users & Student Directory with Multi-Field Search */}
          {hasPermission("users:read") && (
            <section className="space-y-3">
              <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                <h2 className="text-base font-semibold text-[#172033] dark:text-white">
                  Institutional Directory ({usersTotal} matching records)
                </h2>
                <form onSubmit={handleSearchSubmit} className="flex flex-wrap items-center gap-2">
                  <div className="relative">
                    <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[#94A3B8]" />
                    <input
                      className="form-input w-64 pl-9 text-xs sm:w-72"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      placeholder="Search Reg No, Name, Email, or Phone..."
                    />
                  </div>
                  <select
                    className="form-input w-40 text-xs"
                    value={roleFilter}
                    onChange={(e) => {
                      setRoleFilter(e.target.value);
                      void fetchUsers(searchQuery, e.target.value);
                    }}
                  >
                    <option value="">All Roles</option>
                    <option value="student">Students</option>
                    <option value="supervisor">Supervisors</option>
                    <option value="faculty_evaluator">Faculty Evaluators</option>
                    <option value="industry_partner">Industry Partners</option>
                    <option value="fyp_coordinator">Coordinators</option>
                  </select>
                  <button type="submit" className="btn-primary px-3 py-2 text-xs">
                    Search
                  </button>
                  {(searchQuery || roleFilter) && (
                    <button
                      type="button"
                      onClick={() => {
                        setSearchQuery("");
                        setRoleFilter("");
                        void fetchUsers("", "");
                      }}
                      className="btn-secondary px-3 py-2 text-xs"
                    >
                      Reset
                    </button>
                  )}
                </form>
              </div>

              <DataTable
                rows={users}
                rowKey={(u) => u.user_id}
                columns={[
                  {
                    header: "Name & Reg No",
                    render: (u) => (
                      <div>
                        <p className="font-medium text-[#172033] dark:text-white">{u.full_name}</p>
                        {u.registration_no && (
                          <p className="text-xs font-semibold text-[#4F46E5] dark:text-indigo-300">
                            {u.registration_no}
                          </p>
                        )}
                      </div>
                    ),
                  },
                  {
                    header: "Contact",
                    render: (u) => (
                      <div>
                        <p>{u.email}</p>
                        {u.mobile && <p className="text-xs text-[#718096]">{u.mobile}</p>}
                      </div>
                    ),
                  },
                  {
                    header: "Roles",
                    render: (u) =>
                      u.roles.map((r) => ROLE_LABELS[r] || r).join(", ") || "None",
                  },
                  { header: "Status", render: (u) => <StatusBadge status={u.account_status} /> },
                  {
                    header: "Governance",
                    render: (u) =>
                      hasPermission("users:tech_manage") ? (
                        u.account_status === "active" ? (
                          <button
                            type="button"
                            onClick={() => void toggleStatus(u.user_id, "suspended")}
                            className="btn-secondary px-2.5 py-1 text-xs"
                          >
                            Suspend
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() => void toggleStatus(u.user_id, "active")}
                            className="btn-primary px-2.5 py-1 text-xs"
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
          )}

          {hasPermission("jobs:manage") && (
            <section className="space-y-3">
              <h2 className="text-base font-semibold text-[#172033] dark:text-white">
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
              <h2 className="text-base font-semibold text-[#172033] dark:text-white">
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
