"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download } from "lucide-react";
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

interface StudentResultRow {
  result_id: string;
  student_name?: string;
  registration_no?: string;
  phase?: string;
  evaluation_score: number | null;
  supervisor_score: number | null;
  final_score: number | null;
  letter_grade: string | null;
  is_pass: boolean | null;
}

interface FeedbackRow {
  feedback_id: string;
  group_code: string;
  version_no: number;
  status: string;
  hold: boolean;
  released_at: string | null;
  word_file_id: string | null;
  pdf_file_id: string | null;
}

interface OutboxRow {
  delivery_id: string;
  subject: string;
  delivery_status: string;
  attempt_no: number;
  sent_at: string | null;
  error_summary: string | null;
}

interface BatchPhaseMeta {
  batches: Array<{ batch_id: string; batch_code: string }>;
  schemes: Array<{
    scheme_name: string;
    phases: Array<{ scheme_phase_id: string; phase: string; has_unconfirmed_raw_max: boolean }>;
  }>;
}

export default function ResultsPage() {
  const { user, hasPermission } = useAuth();
  const [results, setResults] = useState<StudentResultRow[]>([]);
  const [feedback, setFeedback] = useState<FeedbackRow[]>([]);
  const [outbox, setOutbox] = useState<OutboxRow[]>([]);
  const [meta, setMeta] = useState<BatchPhaseMeta>({ batches: [], schemes: [] });

  const [pubBatchId, setPubBatchId] = useState("");
  const [pubPhaseId, setPubPhaseId] = useState("");
  const [releaseNow, setReleaseNow] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [r, f, o, ov] = await Promise.all([
        apiRequest<{ items: StudentResultRow[] } | StudentResultRow[]>("/api/v1/results")
          .then(unwrapList)
          .catch(() => []),
        apiRequest<{ items: FeedbackRow[] } | FeedbackRow[]>("/api/v1/feedback")
          .then(unwrapList)
          .catch(() => []),
        hasPermission("feedback:manage")
          ? apiRequest<{ items: OutboxRow[] } | OutboxRow[]>("/api/v1/feedback/outbox")
              .then(unwrapList)
              .catch(() => [])
          : Promise.resolve([]),
        hasPermission("results:publish")
          ? apiRequest<BatchPhaseMeta>("/api/v1/academic/overview").catch(() => ({ batches: [], schemes: [] }))
          : Promise.resolve({ batches: [], schemes: [] }),
      ]);
      setResults(r);
      setFeedback(f);
      setOutbox(o);
      setMeta(ov);
      if (ov.batches?.length && !pubBatchId) setPubBatchId(ov.batches[0].batch_id);
      const allPhases = (ov.schemes || []).flatMap((s) => s.phases || []);
      if (allPhases.length && !pubPhaseId) setPubPhaseId(allPhases[0].scheme_phase_id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load results and feedback.");
    } finally {
      setLoading(false);
    }
  }, [hasPermission, pubBatchId, pubPhaseId]);

  useEffect(() => {
    if (!user) return;
    void load();
  }, [user, load]);

  const publishResults = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pubBatchId || !pubPhaseId) return;
    setError(null);
    try {
      const res = await apiRequest<{ publication_id: string; students_calculated: number; status: string }>(
        "/api/v1/results/publications",
        {
          method: "POST",
          body: {
            batch_id: pubBatchId,
            scheme_phase_id: pubPhaseId,
            close_missing_as_zero: true,
            release_immediately: releaseNow,
          },
        }
      );
      setNotice(
        `Cohort result publication ${res.publication_id.slice(0, 8)} created (${res.status}; ${res.students_calculated} student snapshot(s)).`
      );
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Result publication blocked.");
    }
  };

  const downloadFile = async (fileId: string) => {
    try {
      const res = await apiRequest<{ download_url: string }>(
        `/api/v1/files/${fileId}/download-link`,
        { method: "POST" }
      );
      window.open(res.download_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Download failed.");
    }
  };

  const approveReleaseFeedback = async (fid: string) => {
    setError(null);
    try {
      await apiRequest(`/api/v1/feedback/${fid}`, {
        method: "PATCH",
        body: { hold: false, approve: true, release: true },
      });
      setNotice("Stage feedback approved and released to group.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not release feedback.");
    }
  };

  const flatPhases = meta.schemes.flatMap((s) =>
    s.phases.map((p) => ({
      id: p.scheme_phase_id,
      label: `${s.scheme_name} — ${p.phase}${p.has_unconfirmed_raw_max ? " [TBC BLOCKED]" : ""}`,
    }))
  );

  return (
    <PortalShell>
      <PageHeader
        title="Results, Anonymized Feedback & Institutional Exports"
        subtitle="Controlled grade publication (blocking unapproved TBC grading schemes), anonymized DOCX/PDF stage feedback, email outbox, and formula-safe CSV/PDF exports."
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-8">
          {/* Controlled Cohort Result Publication (Coordinator / HoD) */}
          {hasPermission("results:publish") && meta.batches.length > 0 && flatPhases.length > 0 && (
            <section className="portal-card p-5">
              <h2 className="text-sm font-semibold text-navy-900 dark:text-white">
                Calculate &amp; Publish Cohort Results (Deterministic numeric(12,6) Engine)
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                Schemes with unconfirmed raw maxima ([TBC BLOCKED]) are rejected by PostgreSQL triggers to prevent unapproved grading formulas.
              </p>
              <form onSubmit={publishResults} className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div>
                  <label className="form-label">Batch</label>
                  <select className="form-input" value={pubBatchId} onChange={(e) => setPubBatchId(e.target.value)}>
                    {meta.batches.map((b) => (
                      <option key={b.batch_id} value={b.batch_id}>{b.batch_code}</option>
                    ))}
                  </select>
                </div>
                <div className="sm:col-span-2">
                  <label className="form-label">Grading Scheme &amp; Phase</label>
                  <select className="form-input" value={pubPhaseId} onChange={(e) => setPubPhaseId(e.target.value)}>
                    {flatPhases.map((p) => (
                      <option key={p.id} value={p.id}>{p.label}</option>
                    ))}
                  </select>
                </div>
                <div className="flex items-center gap-2 sm:col-span-2">
                  <input
                    id="releaseNow"
                    type="checkbox"
                    checked={releaseNow}
                    onChange={(e) => setReleaseNow(e.target.checked)}
                  />
                  <label htmlFor="releaseNow" className="text-xs text-slate-700 dark:text-slate-300">
                    Release results immediately to authorized students
                  </label>
                </div>
                <div className="flex justify-end">
                  <button type="submit" className="btn-primary">
                    Calculate &amp; Publish
                  </button>
                </div>
              </form>
            </section>
          )}

          {hasPermission("reports:export") && (
            <section className="portal-card p-5">
              <h2 className="text-sm font-semibold text-navy-900 dark:text-white">
                Authorized Institutional Report Exports (OWASP CSV Formula-Safe &amp; PDF)
              </h2>
              <div className="mt-3 flex flex-wrap gap-2">
                {[
                  { type: "groups", label: "Groups Summary (CSV)", fmt: "csv" },
                  { type: "groups", label: "Groups Summary (PDF)", fmt: "pdf" },
                  { type: "supervisor_workload", label: "Supervisor Workload (CSV)", fmt: "csv" },
                  { type: "similarity", label: "Similarity Checks (CSV)", fmt: "csv" },
                  { type: "mail_merge", label: "Feedback Mail Merge (CSV)", fmt: "csv" },
                  { type: "results", label: "Published Results (CSV)", fmt: "csv" },
                ].map((exp) => (
                  <a
                    key={`${exp.type}-${exp.fmt}`}
                    href={`/api/v1/reports/export?report_type=${exp.type}&export_format=${exp.fmt}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn-secondary text-xs"
                  >
                    <Download className="h-3.5 w-3.5" />
                    {exp.label}
                  </a>
                ))}
              </div>
            </section>
          )}

          <section className="space-y-3">
            <h2 className="text-base font-semibold text-navy-900 dark:text-white">
              Released Student Results ({results.length})
            </h2>
            <DataTable
              rows={results}
              rowKey={(r) => r.result_id}
              emptyTitle="No published results yet"
              emptyDescription="Grades remain hidden until an approved grading scheme is closed and released by the FYP Coordinator / HoD."
              columns={[
                { header: "Student", render: (r) => r.student_name || r.registration_no || "Self" },
                { header: "Eval (60%)", render: (r) => r.evaluation_score ?? "—" },
                { header: "Supervisor (40%)", render: (r) => r.supervisor_score ?? "—" },
                { header: "Final Score", render: (r) => <span className="font-semibold">{r.final_score ?? "—"}</span> },
                { header: "Grade", render: (r) => <StatusBadge status={r.is_pass ? "pass" : "draft"} label={r.letter_grade || "Pending"} /> },
              ]}
            />
          </section>

          <section className="space-y-3">
            <h2 className="text-base font-semibold text-navy-900 dark:text-white">
              Anonymized Stage Feedback ({feedback.length})
            </h2>
            <DataTable
              rows={feedback}
              rowKey={(f) => f.feedback_id}
              columns={[
                { header: "Group", render: (f) => <span className="font-medium">{f.group_code}</span> },
                { header: "Version", render: (f) => `v${f.version_no}` },
                { header: "Hold", render: (f) => (f.hold ? <StatusBadge status="pending" label="Held" /> : "Clear") },
                { header: "Status", render: (f) => <StatusBadge status={f.status} /> },
                {
                  header: "Artifacts / Action",
                  render: (f) => (
                    <div className="flex flex-wrap gap-2">
                      {f.pdf_file_id && (
                        <button type="button" onClick={() => void downloadFile(f.pdf_file_id!)} className="btn-secondary px-2 py-1 text-xs">
                          PDF
                        </button>
                      )}
                      {f.word_file_id && (
                        <button type="button" onClick={() => void downloadFile(f.word_file_id!)} className="btn-secondary px-2 py-1 text-xs">
                          DOCX
                        </button>
                      )}
                      {hasPermission("feedback:manage") && !f.released_at && (
                        <button type="button" onClick={() => void approveReleaseFeedback(f.feedback_id)} className="btn-primary px-2 py-1 text-xs">
                          Approve &amp; Release
                        </button>
                      )}
                    </div>
                  ),
                },
              ]}
            />
          </section>

          {outbox.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-base font-semibold text-navy-900 dark:text-white">
                Email Delivery Outbox ({outbox.length})
              </h2>
              <DataTable
                rows={outbox}
                rowKey={(o) => o.delivery_id}
                columns={[
                  { header: "Subject", render: (o) => o.subject },
                  { header: "Attempt", render: (o) => `#${o.attempt_no}` },
                  { header: "Status", render: (o) => <StatusBadge status={o.delivery_status} /> },
                  { header: "Detail", render: (o) => o.error_summary || (o.sent_at ? new Date(o.sent_at).toLocaleString() : "Queued") },
                ]}
              />
            </section>
          )}
        </div>
      )}
    </PortalShell>
  );
}
