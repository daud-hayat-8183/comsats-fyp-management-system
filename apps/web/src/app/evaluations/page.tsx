"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Lock, Unlock } from "lucide-react";
import { ApiError, apiRequest, unwrapList } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { PortalShell } from "@/components/layout/PortalShell";
import {
  AlertBanner,
  DataTable,
  LoadingState,
  Modal,
  PageHeader,
  StatusBadge,
} from "@/components/ui/Primitives";

interface MilestoneItem {
  batch_milestone_id: string;
  milestone_code?: string;
  title: string;
  phase?: string;
  due_at: string;
  late_policy: string;
}

interface EvalSheetItem {
  evaluation_id: string;
  status: string;
  total_marks: number;
  overall_comment: string | null;
}

interface SessionItem {
  session_id: string;
  group_id?: string;
  group_code: string;
  rubric_id?: string;
  rubric_name: string;
  scheduled_at: string;
  status: string;
  evaluations?: EvalSheetItem[];
  stage_decision?: { decision: string; reason: string | null } | null;
}

interface RubricDef {
  rubric_id: string;
  rubric_name: string;
  total_max_marks: number;
  criteria: Array<{
    criterion_id: string;
    criterion_name: string;
    max_marks: number;
    min_acceptance_marks: number | null;
  }>;
}

export default function EvaluationsPage() {
  const { hasPermission } = useAuth();
  const [milestones, setMilestones] = useState<MilestoneItem[]>([]);
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [rubrics, setRubrics] = useState<RubricDef[]>([]);

  // Active scoring modal state
  const [scoringSession, setScoringSession] = useState<SessionItem | null>(null);
  const [scoreValues, setScoreValues] = useState<Record<string, string>>({});
  const [overallComment, setOverallComment] = useState("");
  const [actionComment, setActionComment] = useState("");

  // Stage decision modal state
  const [decisionSession, setDecisionSession] = useState<SessionItem | null>(null);
  const [decisionVal, setDecisionVal] = useState("accepted");
  const [decisionReason, setDecisionReason] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [m, s, ov] = await Promise.all([
        apiRequest<{ items: MilestoneItem[] } | MilestoneItem[]>("/api/v1/milestones")
          .then(unwrapList)
          .catch(() => []),
        apiRequest<{ items: SessionItem[] } | SessionItem[]>("/api/v1/evaluation-sessions")
          .then(unwrapList)
          .catch(() => []),
        apiRequest<{ rubrics: RubricDef[] }>("/api/v1/academic/overview").catch(() => ({ rubrics: [] })),
      ]);
      setMilestones(m);
      setSessions(s);
      setRubrics(ov.rubrics || []);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load evaluation schedule.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const openScoringModal = (sess: SessionItem) => {
    setScoringSession(sess);
    const rub = rubrics.find((r) => r.rubric_id === sess.rubric_id || r.rubric_name === sess.rubric_name);
    const init: Record<string, string> = {};
    if (rub) {
      for (const c of rub.criteria) {
        init[c.criterion_id] = String(Math.max(1, Math.floor(c.max_marks * 0.7)));
      }
    }
    setScoreValues(init);
    setOverallComment("");
    setActionComment("");
  };

  const submitEvaluationScores = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!scoringSession) return;
    setError(null);
    try {
      const scores = Object.entries(scoreValues).map(([criterion_id, val]) => ({
        criterion_id,
        obtained_marks: Number(val),
      }));
      await apiRequest(`/api/v1/evaluation-sessions/${scoringSession.session_id}/evaluate`, {
        method: "POST",
        body: {
          scores,
          overall_comment: overallComment.trim() || null,
          submit_now: true,
          action_comments: actionComment.trim()
            ? [
                {
                  comment_type: "action_item",
                  comment_text: actionComment.trim(),
                  share_with_students: true,
                  requires_response: true,
                },
              ]
            : [],
        },
      });
      setScoringSession(null);
      setNotice("Rubric evaluation sheet submitted cleanly (COI & criterion bounds enforced server-side).");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Evaluation submission failed.");
    }
  };

  const lockEvaluation = async (evalId: string) => {
    setError(null);
    try {
      await apiRequest(`/api/v1/evaluations/${evalId}/lock`, { method: "POST" });
      setNotice("Evaluation sheet locked.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not lock evaluation.");
    }
  };

  const unlockEvaluation = async (evalId: string) => {
    setError(null);
    try {
      await apiRequest(`/api/v1/evaluations/${evalId}/unlock`, {
        method: "POST",
        body: { reason: "Coordinator audited unlock for score correction" },
      });
      setNotice("Evaluation unlocked with mandatory audit trail entry.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not unlock evaluation.");
    }
  };

  const submitStageDecision = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!decisionSession) return;
    setError(null);
    try {
      await apiRequest(`/api/v1/evaluation-sessions/${decisionSession.session_id}/decision`, {
        method: "POST",
        body: {
          decision: decisionVal,
          reason: decisionReason.trim() || null,
        },
      });
      setDecisionSession(null);
      setDecisionReason("");
      setNotice(`Official stage decision recorded (${decisionVal}).`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not record stage decision.");
    }
  };

  const activeRubric = scoringSession
    ? rubrics.find((r) => r.rubric_id === scoringSession.rubric_id || r.rubric_name === scoringSession.rubric_name)
    : undefined;
  const liveTotalMarks = Object.values(scoreValues).reduce((sum, v) => sum + (Number(v) || 0), 0);

  return (
    <PortalShell>
      <PageHeader
        title="Evaluation Management"
        subtitle="Rubric-based evaluation for Panel Members and Supervisors with automatic total calculation, criterion max-mark validation, feedback remarks, and lock controls."
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-8">
          <section className="space-y-3">
            <h2 className="text-base font-semibold text-[#172033] dark:text-white">
              Assigned Evaluation Sessions ({sessions.length})
            </h2>
            <DataTable
              rows={sessions}
              rowKey={(s) => s.session_id}
              columns={[
                { header: "Group", render: (s) => <span className="font-semibold">{s.group_code}</span> },
                { header: "Rubric", render: (s) => s.rubric_name },
                { header: "Scheduled", render: (s) => new Date(s.scheduled_at).toLocaleString() },
                {
                  header: "Sheets / Decision",
                  render: (s) => (
                    <div className="space-y-1 text-xs">
                      <StatusBadge status={s.status} />
                      {s.stage_decision && (
                        <p className="font-medium text-emerald-700 dark:text-emerald-400">
                          Decision: {s.stage_decision.decision}
                        </p>
                      )}
                      {s.evaluations?.map((ev) => (
                        <div key={ev.evaluation_id} className="flex items-center gap-1.5 pt-1">
                          <span>Score: {ev.total_marks} ({ev.status})</span>
                          {hasPermission("evaluations:lock") && ev.status !== "locked" && (
                            <button
                              type="button"
                              onClick={() => void lockEvaluation(ev.evaluation_id)}
                              className="rounded border border-slate-300 px-1.5 py-0.5 text-[10px] hover:bg-slate-100"
                              title="Lock Evaluation"
                            >
                              <Lock className="inline h-3 w-3" /> Lock
                            </button>
                          )}
                          {hasPermission("evaluations:lock") && ev.status === "locked" && (
                            <button
                              type="button"
                              onClick={() => void unlockEvaluation(ev.evaluation_id)}
                              className="rounded border border-amber-300 px-1.5 py-0.5 text-[10px] text-amber-800 hover:bg-amber-50"
                              title="Audited Unlock"
                            >
                              <Unlock className="inline h-3 w-3" /> Unlock
                            </button>
                          )}
                        </div>
                      ))}
                    </div>
                  ),
                },
                {
                  header: "Workstation",
                  render: (s) => (
                    <div className="flex flex-wrap gap-1.5">
                      {hasPermission("evaluations:score") && (
                        <button
                          type="button"
                          onClick={() => openScoringModal(s)}
                          className="btn-primary px-2.5 py-1 text-xs"
                        >
                          Enter Rubric Scores
                        </button>
                      )}
                      {hasPermission("stage_decisions:decide") && (
                        <button
                          type="button"
                          onClick={() => setDecisionSession(s)}
                          className="btn-secondary px-2.5 py-1 text-xs"
                        >
                          Stage Decision
                        </button>
                      )}
                    </div>
                  ),
                },
              ]}
            />
          </section>

          <section className="space-y-3">
            <h2 className="text-base font-semibold text-navy-900 dark:text-white">
              Batch Milestone Deadlines ({milestones.length})
            </h2>
            <DataTable
              rows={milestones}
              rowKey={(m) => m.batch_milestone_id}
              columns={[
                { header: "Milestone", render: (m) => <span className="font-medium">{m.title}</span> },
                { header: "Phase", render: (m) => m.phase || "FYP" },
                { header: "Due Date", render: (m) => new Date(m.due_at).toLocaleDateString() },
                { header: "Late Policy", render: (m) => <StatusBadge status="draft" label={m.late_policy} /> },
              ]}
            />
          </section>
        </div>
      )}

      {/* Interactive Rubric Scoring Modal */}
      <Modal
        open={Boolean(scoringSession)}
        title={`Rubric Scoring — ${scoringSession?.group_code || ""} (${scoringSession?.rubric_name || ""})`}
        onClose={() => setScoringSession(null)}
      >
        <form onSubmit={submitEvaluationScores} className="space-y-3">
          {activeRubric && (
            <div className="flex items-center justify-between rounded-xl bg-[#EDE9FE]/60 px-4 py-2.5 text-xs font-semibold text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300">
              <span>Auto-Calculated Total Marks</span>
              <span className="text-sm font-bold">
                {liveTotalMarks.toFixed(1)} / {activeRubric.total_max_marks}
              </span>
            </div>
          )}
          {activeRubric ? (
            activeRubric.criteria.map((c) => (
              <div key={c.criterion_id} className="rounded border border-slate-200 p-3 dark:border-slate-800">
                <div className="flex items-center justify-between gap-2">
                  <label className="text-xs font-semibold text-navy-900 dark:text-white">
                    {c.criterion_name}
                  </label>
                  <span className="text-[11px] text-slate-500">
                    Max {c.max_marks} {c.min_acceptance_marks ? `(Min pass: ${c.min_acceptance_marks})` : ""}
                  </span>
                </div>
                <input
                  type="number"
                  step="0.5"
                  min={0}
                  max={c.max_marks}
                  required
                  className="form-input mt-2"
                  value={scoreValues[c.criterion_id] ?? "0"}
                  onChange={(e) =>
                    setScoreValues((prev) => ({ ...prev, [c.criterion_id]: e.target.value }))
                  }
                />
              </div>
            ))
          ) : (
            <p className="text-xs text-amber-700">Rubric criteria not loaded for this session.</p>
          )}
          <div>
            <label className="form-label">Overall Panel Comment</label>
            <textarea
              rows={2}
              className="form-input"
              value={overallComment}
              onChange={(e) => setOverallComment(e.target.value)}
            />
          </div>
          <div>
            <label className="form-label">Actionable Comment for Annotated Reply (Optional)</label>
            <input
              className="form-input"
              value={actionComment}
              onChange={(e) => setActionComment(e.target.value)}
              placeholder="Specific revision item the group must address in Annotated Reply"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setScoringSession(null)} className="btn-secondary">
              Cancel
            </button>
            <button type="submit" disabled={!activeRubric} className="btn-primary">
              Submit Rubric Sheet
            </button>
          </div>
        </form>
      </Modal>

      {/* Committee Stage Decision Modal */}
      <Modal
        open={Boolean(decisionSession)}
        title={`Record Committee Decision — ${decisionSession?.group_code || ""}`}
        onClose={() => setDecisionSession(null)}
      >
        <form onSubmit={submitStageDecision} className="space-y-3">
          <div>
            <label className="form-label">Official Decision</label>
            <select className="form-input" value={decisionVal} onChange={(e) => setDecisionVal(e.target.value)}>
              <option value="accepted">Accepted</option>
              <option value="approved">Approved</option>
              <option value="re_evaluation">Re-evaluation Required</option>
              <option value="rejected">Rejected</option>
              <option value="cleared">Cleared</option>
              <option value="not_cleared">Not Cleared</option>
            </select>
          </div>
          <div>
            <label className="form-label">Committee Rationale</label>
            <textarea
              rows={3}
              required
              className="form-input"
              value={decisionReason}
              onChange={(e) => setDecisionReason(e.target.value)}
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setDecisionSession(null)} className="btn-secondary">
              Cancel
            </button>
            <button type="submit" className="btn-primary">
              Save Decision
            </button>
          </div>
        </form>
      </Modal>
    </PortalShell>
  );
}
