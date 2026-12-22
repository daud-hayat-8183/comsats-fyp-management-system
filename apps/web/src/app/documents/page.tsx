"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download, Upload } from "lucide-react";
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

interface StoredFileItem {
  file_id: string;
  original_name: string;
  media_type: string;
  size_bytes: number;
  scan_status: string;
  scanner_engine: string | null;
  quarantine_reason: string | null;
  created_at: string;
}

interface GroupRef {
  group_id: string;
  group_code: string;
}

interface SubmissionRow {
  submission_version_id: string;
  document_type: string;
  requirement_title: string;
  version_no: number;
  status: string;
  is_late: boolean;
  submitted_at: string;
  file: { file_id: string; original_name: string; scan_status: string };
  compliance_checks: Array<{
    compliance_id: string;
    check_type: string;
    result_status: string;
    similarity_pct: number | null;
    limit_pct: number | null;
  }>;
}

export default function DocumentsPage() {
  const { user, hasPermission } = useAuth();
  const [files, setFiles] = useState<StoredFileItem[]>([]);
  const [groups, setGroups] = useState<GroupRef[]>([]);
  const [selectedGroup, setSelectedGroup] = useState("");
  const [submissions, setSubmissions] = useState<SubmissionRow[]>([]);
  const [turnitinPct, setTurnitinPct] = useState<Record<string, string>>({});

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadGroupSubmissions = useCallback(async (gid: string) => {
    if (!gid) return;
    try {
      const subs = await apiRequest<SubmissionRow[]>(`/api/v1/groups/${gid}/submissions`);
      setSubmissions(Array.isArray(subs) ? subs : []);
    } catch {
      setSubmissions([]);
    }
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [list, grpList] = await Promise.all([
        apiRequest<StoredFileItem[]>("/api/v1/files"),
        hasPermission("groups:read")
          ? apiRequest<{ items: GroupRef[] } | GroupRef[]>("/api/v1/groups").then(unwrapList).catch(() => [])
          : Promise.resolve([]),
      ]);
      setFiles(Array.isArray(list) ? list : []);
      setGroups(grpList);
      const gid = selectedGroup || grpList[0]?.group_id || "";
      if (gid && !selectedGroup) setSelectedGroup(gid);
      if (gid) await loadGroupSubmissions(gid);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load private files.");
    } finally {
      setLoading(false);
    }
  }, [hasPermission, loadGroupSubmissions, selectedGroup]);

  useEffect(() => {
    if (!user) return;
    void load();
  }, [user, load]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) return;
    setUploading(true);
    setError(null);
    setNotice(null);
    try {
      const fd = new FormData();
      fd.append("file", selectedFile);
      const res = await apiRequest<{ file_id: string; scan_status: string; original_name: string }>(
        "/api/v1/files/upload",
        { method: "POST", body: fd, isFormData: true }
      );
      setSelectedFile(null);
      setNotice(
        `Uploaded "${res.original_name}" into private quarantine (scan_status: ${res.scan_status}). Drain the background worker or run ClamAV before downloading.`
      );
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "File upload rejected.");
    } finally {
      setUploading(false);
    }
  };

  const requestDownload = async (fileId: string) => {
    setError(null);
    try {
      const res = await apiRequest<{ download_url: string }>(
        `/api/v1/files/${fileId}/download-link`,
        { method: "POST" }
      );
      window.open(res.download_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Download blocked.");
    }
  };

  const recordTurnitin = async (svId: string) => {
    const val = turnitinPct[svId];
    if (!val) return;
    setError(null);
    try {
      const res = await apiRequest<{ result_status: string; similarity_pct: number; limit_pct: number }>(
        `/api/v1/submissions/${svId}/compliance`,
        {
          method: "POST",
          body: {
            check_type: "turnitin",
            check_code: `TII-${Date.now().toString().slice(-5)}`,
            similarity_pct: Number(val),
          },
        }
      );
      setNotice(`Turnitin check recorded: ${res.similarity_pct}% vs limit ${res.limit_pct}% → ${res.result_status.toUpperCase()}`);
      if (selectedGroup) await loadGroupSubmissions(selectedGroup);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not record Turnitin result.");
    }
  };

  const reviewSubmission = async (svId: string, reviewStatus: "approved" | "changes_requested") => {
    setError(null);
    try {
      await apiRequest(`/api/v1/submissions/${svId}/reviews`, {
        method: "POST",
        body: {
          review_capacity: "coordinator",
          review_status: reviewStatus,
          comments: `Reviewed via portal (${reviewStatus})`,
        },
      });
      setNotice(`Submission version marked ${reviewStatus}.`);
      if (selectedGroup) await loadGroupSubmissions(selectedGroup);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Document review failed.");
    }
  };

  return (
    <PortalShell>
      <PageHeader
        title="Private Documents, Quarantine & Turnitin Compliance"
        subtitle="Magic-byte signature verification, SHA-256 checksums, mandatory malware quarantine (never releasing unscanned files), short-lived downloads, and official Turnitin ≤17% gate."
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="info" message={notice} onDismiss={() => setNotice(null)} />}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-8">
          {hasPermission("files:upload") && (
            <section className="portal-card p-5">
              <h2 className="text-sm font-semibold text-navy-900 dark:text-white">
                Upload Private Document to Quarantine Pipeline
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                Permitted formats: PDF, DOCX, PPTX, XLSX, PNG, JPG, TXT, CSV (max 25 MB). Executables and
                spoofed extensions are rejected server-side.
              </p>
              <form onSubmit={handleUpload} className="mt-3 flex flex-col gap-3 sm:flex-row sm:items-center">
                <input
                  type="file"
                  onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                  className="form-input max-w-md"
                  required
                />
                <button type="submit" disabled={uploading || !selectedFile} className="btn-primary">
                  <Upload className="h-4 w-4" />
                  {uploading ? "Uploading..." : "Upload & Queue Scan"}
                </button>
              </form>
            </section>
          )}

          {/* Group Submissions & Turnitin Compliance */}
          {groups.length > 0 && (
            <section className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-navy-900 dark:text-white">
                  Milestone Document Submissions &amp; Official Turnitin Gate ({submissions.length})
                </h2>
                {groups.length > 1 && (
                  <select
                    className="form-input w-48"
                    value={selectedGroup}
                    onChange={(e) => {
                      setSelectedGroup(e.target.value);
                      void loadGroupSubmissions(e.target.value);
                    }}
                  >
                    {groups.map((g) => (
                      <option key={g.group_id} value={g.group_id}>{g.group_code}</option>
                    ))}
                  </select>
                )}
              </div>
              <DataTable
                rows={submissions}
                rowKey={(s) => s.submission_version_id}
                emptyTitle="No milestone submissions for this group yet"
                emptyDescription="Once uploaded and attached to a milestone checklist, submission versions and Turnitin checks appear here."
                columns={[
                  {
                    header: "Artifact",
                    render: (s) => (
                      <div>
                        <p className="font-medium">{s.requirement_title} (v{s.version_no})</p>
                        <p className="text-xs text-slate-500">{s.file.original_name} {s.is_late ? "· LATE" : ""}</p>
                      </div>
                    ),
                  },
                  { header: "Status", render: (s) => <StatusBadge status={s.status} /> },
                  {
                    header: "Turnitin / Compliance",
                    render: (s) => (
                      <div className="space-y-1 text-xs">
                        {s.compliance_checks.map((c) => (
                          <div key={c.compliance_id} className="flex items-center gap-1.5">
                            <StatusBadge
                              status={c.result_status}
                              label={`${c.check_type} ${c.similarity_pct ?? ""}% (${c.result_status})`}
                            />
                          </div>
                        ))}
                        {hasPermission("compliance:manage") && (
                          <div className="flex items-center gap-1.5 pt-1">
                            <input
                              type="number"
                              step="0.01"
                              min={0}
                              max={100}
                              placeholder="Turnitin %"
                              className="form-input w-24 py-1 text-xs"
                              value={turnitinPct[s.submission_version_id] || ""}
                              onChange={(e) =>
                                setTurnitinPct((prev) => ({ ...prev, [s.submission_version_id]: e.target.value }))
                              }
                            />
                            <button
                              type="button"
                              onClick={() => void recordTurnitin(s.submission_version_id)}
                              className="btn-secondary px-2 py-1 text-xs"
                            >
                              Record ≤17%
                            </button>
                          </div>
                        )}
                      </div>
                    ),
                  },
                  {
                    header: "Review",
                    render: (s) =>
                      hasPermission("documents:review") ? (
                        <div className="flex gap-1.5">
                          <button
                            type="button"
                            onClick={() => void reviewSubmission(s.submission_version_id, "approved")}
                            className="btn-primary px-2 py-1 text-xs"
                          >
                            Accept
                          </button>
                          <button
                            type="button"
                            onClick={() => void reviewSubmission(s.submission_version_id, "changes_requested")}
                            className="btn-secondary px-2 py-1 text-xs"
                          >
                            Revise
                          </button>
                        </div>
                      ) : (
                        <span className="text-xs text-slate-400">—</span>
                      ),
                  },
                ]}
              />
            </section>
          )}

          <section className="space-y-3">
            <h2 className="text-base font-semibold text-navy-900 dark:text-white">
              Authorized Private Files ({files.length})
            </h2>
            <DataTable
              rows={files}
              rowKey={(f) => f.file_id}
              columns={[
                {
                  header: "Filename",
                  render: (f) => (
                    <div>
                      <p className="font-medium">{f.original_name}</p>
                      <p className="text-[11px] text-slate-500">
                        {f.media_type} · {(f.size_bytes / 1024).toFixed(1)} KB
                      </p>
                    </div>
                  ),
                },
                {
                  header: "Malware Scan Status",
                  render: (f) => (
                    <div>
                      <StatusBadge status={f.scan_status} />
                      {f.quarantine_reason && (
                        <p className="mt-1 max-w-xs text-[11px] text-rose-700 dark:text-rose-400">
                          {f.quarantine_reason}
                        </p>
                      )}
                    </div>
                  ),
                },
                { header: "Uploaded", render: (f) => new Date(f.created_at).toLocaleString() },
                {
                  header: "Authorized Access",
                  render: (f) => (
                    <button
                      type="button"
                      onClick={() => void requestDownload(f.file_id)}
                      disabled={f.scan_status !== "clean"}
                      className="btn-secondary px-2.5 py-1 text-xs"
                    >
                      <Download className="h-3.5 w-3.5" />
                      {f.scan_status === "clean" ? "Download" : "Quarantined"}
                    </button>
                  ),
                },
              ]}
            />
          </section>
        </div>
      )}
    </PortalShell>
  );
}
