"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Award, CheckCircle2 } from "lucide-react";
import { ApiError, apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { PortalShell } from "@/components/layout/PortalShell";
import {
  AlertBanner,
  EmptyState,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "@/components/ui/Primitives";

interface MarksheetStage {
  stage_title: string;
  phase: string;
  rubric_name: string;
  marks_obtained: number;
  max_marks: number;
  criteria: Array<{ criterion_name: string; max_marks: number; marks_awarded: number }>;
  feedback: string[];
  status: string;
}

interface MarksheetItem {
  student_id: string;
  student_name: string;
  registration_no: string;
  batch_code: string;
  group_code: string;
  project_title: string;
  is_released: boolean;
  evaluation_stages: MarksheetStage[];
  supervisor_marks: number | null;
  supervisor_max: number;
  evaluation_weighted_marks: number | null;
  supervisor_weighted_marks: number | null;
  total_marks: number | null;
  letter_grade: string;
  final_result: string;
}

interface PublishMeta {
  batches: Array<{ batch_id: string; batch_code: string }>;
  schemes: Array<{
    scheme_name: string;
    phases: Array<{ scheme_phase_id: string; phase: string; has_unconfirmed_raw_max: boolean }>;
  }>;
}

export default function ResultsPage() {
  const { user, hasPermission } = useAuth();
  const canPublish = hasPermission("results:publish");

  const [marksheets, setMarksheets] = useState<MarksheetItem[]>([]);
  const [meta, setMeta] = useState<PublishMeta>({ batches: [], schemes: [] });
  const [pubBatchId, setPubBatchId] = useState("");
  const [pubPhaseId, setPubPhaseId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [msRes, ovRes] = await Promise.all([
        apiRequest<{ items: MarksheetItem[] }>("/api/v1/marksheet"),
        canPublish
          ? apiRequest<PublishMeta>("/api/v1/academic/overview").catch(() => ({
              batches: [],
              schemes: [],
            }))
          : Promise.resolve({ batches: [], schemes: [] }),
      ]);
      setMarksheets(msRes.items || []);
      setMeta(ovRes);
      if (ovRes.batches?.length && !pubBatchId) setPubBatchId(ovRes.batches[0].batch_id);
      const phases = (ovRes.schemes || []).flatMap((s) => s.phases || []);
      if (phases.length && !pubPhaseId) setPubPhaseId(phases[0].scheme_phase_id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load marksheet.");
    } finally {
      setLoading(false);
    }
  }, [canPublish, pubBatchId, pubPhaseId]);

  useEffect(() => {
    if (user) void load();
  }, [user, load]);

  const releaseResults = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pubBatchId || !pubPhaseId) return;
    setError(null);
    try {
      const res = await apiRequest<{ students_calculated: number; status: string }>(
        "/api/v1/results/publications",
        {
          method: "POST",
          body: {
            batch_id: pubBatchId,
            scheme_phase_id: pubPhaseId,
            close_missing_as_zero: true,
            release_immediately: true,
          },
        }
      );
      setNotice(
        `Official marksheets calculated and released for ${res.students_calculated} student(s) (${res.status}).`
      );
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Result release blocked.");
    }
  };

  const flatPhases = meta.schemes.flatMap((s) =>
    s.phases.map((p) => ({
      id: p.scheme_phase_id,
      label: `${s.scheme_name} — ${p.phase}`,
    }))
  );

  return (
    <PortalShell>
      <PageHeader
        title="Student Marksheet & Evaluation Results"
        subtitle="Complete rubric-based marksheet showing stage scores, criterion breakdown, supervisor marks, weighted totals, and official final grade."
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      {/* Coordinator Official Result Release Control */}
      {canPublish && meta.batches.length > 0 && flatPhases.length > 0 && (
        <section className="portal-card mb-6 p-6">
          <div className="mb-3 flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 text-[#4F46E5]" />
            <h2 className="text-[15px] font-semibold text-[#172033] dark:text-white">
              Calculate &amp; Release Cohort Marksheets
            </h2>
          </div>
          <form onSubmit={releaseResults} className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <label className="form-label">Batch</label>
              <select
                className="form-input"
                value={pubBatchId}
                onChange={(e) => setPubBatchId(e.target.value)}
              >
                {meta.batches.map((b) => (
                  <option key={b.batch_id} value={b.batch_id}>
                    {b.batch_code}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="form-label">Grading Scheme Phase</label>
              <select
                className="form-input"
                value={pubPhaseId}
                onChange={(e) => setPubPhaseId(e.target.value)}
              >
                {flatPhases.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end">
              <button type="submit" className="btn-primary w-full">
                Calculate &amp; Release Marks
              </button>
            </div>
          </form>
        </section>
      )}

      {loading ? (
        <LoadingState />
      ) : marksheets.length === 0 ? (
        <EmptyState
          title="No marksheet records available yet"
          description="Your evaluation results and complete marksheet will appear here once evaluations are submitted and released."
        />
      ) : (
        <div className="space-y-6">
          {marksheets.map((m) => (
            <section key={m.student_id} className="portal-card p-6">
              {/* Student Marksheet Header */}
              <div className="flex flex-col justify-between gap-3 border-b border-[#E8ECF3] pb-4 sm:flex-row sm:items-center dark:border-slate-800">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Award className="h-4 w-4 text-[#4F46E5]" />
                    <h2 className="text-[16px] font-semibold text-[#172033] dark:text-white">
                      {m.student_name}
                    </h2>
                    <span className="rounded-full bg-[#EDE9FE] px-2.5 py-0.5 text-xs font-semibold text-[#4F46E5] dark:bg-indigo-950 dark:text-indigo-300">
                      {m.registration_no}
                    </span>
                    <StatusBadge
                      status={m.is_released ? "released" : "pending"}
                      label={m.final_result}
                    />
                  </div>
                  <p className="mt-1 text-xs text-[#718096]">
                    Batch: <strong>{m.batch_code}</strong> · Group: <strong>{m.group_code}</strong> ·
                    Project: <strong>{m.project_title}</strong>
                  </p>
                </div>

                <div className="flex shrink-0 gap-3 text-right">
                  <div className="rounded-xl bg-[#F5F7FB] px-3.5 py-2 dark:bg-slate-800">
                    <p className="text-[10.5px] text-[#718096]">Total Weighted</p>
                    <p className="text-base font-bold text-[#172033] dark:text-white">
                      {m.total_marks !== null ? `${m.total_marks.toFixed(2)}%` : "Pending"}
                    </p>
                  </div>
                  <div className="rounded-xl bg-[#EDE9FE]/70 px-3.5 py-2 dark:bg-indigo-950/60">
                    <p className="text-[10.5px] text-[#4F46E5] dark:text-indigo-300">Grade</p>
                    <p className="text-base font-bold text-[#4F46E5] dark:text-indigo-300">
                      {m.letter_grade}
                    </p>
                  </div>
                </div>
              </div>

              {/* Evaluation Stage Breakdown */}
              <div className="mt-4 space-y-4">
                {m.evaluation_stages.length === 0 ? (
                  <p className="text-xs text-[#718096]">
                    No panel evaluation scores recorded for this group yet.
                  </p>
                ) : (
                  m.evaluation_stages.map((st, idx) => (
                    <div
                      key={idx}
                      className="rounded-xl border border-[#E8ECF3] bg-[#F5F7FB]/50 p-4 dark:border-slate-800 dark:bg-slate-900/50"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <p className="text-xs font-semibold text-[#172033] dark:text-white">
                          {st.phase} · {st.stage_title}{" "}
                          <span className="font-normal text-[#718096]">({st.rubric_name})</span>
                        </p>
                        <span className="text-xs font-bold text-[#4F46E5] dark:text-indigo-300">
                          {st.marks_obtained} / {st.max_marks}
                        </span>
                      </div>

                      <div className="mt-2.5 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                        {st.criteria.map((c, cIdx) => (
                          <div
                            key={cIdx}
                            className="flex items-center justify-between rounded-lg bg-white px-3 py-1.5 text-xs dark:bg-slate-800"
                          >
                            <span className="truncate pr-2 text-[#475569] dark:text-slate-300">
                              {c.criterion_name}
                            </span>
                            <span className="shrink-0 font-semibold text-[#172033] dark:text-white">
                              {c.marks_awarded} / {c.max_marks}
                            </span>
                          </div>
                        ))}
                      </div>

                      {st.feedback.length > 0 && (
                        <p className="mt-2.5 text-xs text-[#475569] dark:text-slate-300">
                          <strong>Evaluation Feedback:</strong> {st.feedback.join(" · ")}
                        </p>
                      )}
                    </div>
                  ))
                )}

                {/* Scheme Summary Row */}
                <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
                  <div className="rounded-xl border border-[#E8ECF3] p-3 dark:border-slate-800">
                    <span className="text-[#718096]">Panel Evaluation Weighted (60%)</span>
                    <p className="mt-1 font-semibold text-[#172033] dark:text-white">
                      {m.evaluation_weighted_marks !== null
                        ? `${m.evaluation_weighted_marks.toFixed(2)}`
                        : "Pending"}
                    </p>
                  </div>
                  <div className="rounded-xl border border-[#E8ECF3] p-3 dark:border-slate-800">
                    <span className="text-[#718096]">Supervisor Marks (/{m.supervisor_max})</span>
                    <p className="mt-1 font-semibold text-[#172033] dark:text-white">
                      {m.supervisor_marks !== null
                        ? `${m.supervisor_marks} / ${m.supervisor_max}`
                        : "Pending"}
                    </p>
                  </div>
                  <div className="rounded-xl border border-[#E8ECF3] p-3 dark:border-slate-800">
                    <span className="text-[#718096]">Final Status</span>
                    <p className="mt-1 font-semibold text-[#4F46E5] dark:text-indigo-300">
                      {m.final_result}
                    </p>
                  </div>
                </div>
              </div>
            </section>
          ))}
        </div>
      )}
    </PortalShell>
  );
}
