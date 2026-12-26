"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { ApiError, apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { PortalShell } from "@/components/layout/PortalShell";
import {
  AlertBanner,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "@/components/ui/Primitives";

interface CriterionRow {
  criterion_id?: string;
  criterion_name: string;
  description: string;
  max_marks: number;
  min_acceptance_marks?: number | null;
}

interface RubricRow {
  rubric_id: string;
  rubric_name: string;
  version: string;
  milestone_type_id: string;
  stage_code: string;
  stage_title: string;
  phase: string;
  is_credit_bearing: boolean;
  total_max_marks: number;
  status: string;
  criteria: CriterionRow[];
}

interface StageOption {
  milestone_type_id: string;
  milestone_code: string;
  phase: string;
  title: string;
}

export default function RubricsPage() {
  const { user, hasPermission } = useAuth();
  const isCoordinator = hasPermission("config:write");

  const [rubrics, setRubrics] = useState<RubricRow[]>([]);
  const [stages, setStages] = useState<StageOption[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Create / Edit Rubric builder state (Coordinator only)
  const [editId, setEditId] = useState<string | null>(null);
  const [rubricName, setRubricName] = useState("");
  const [stageId, setStageId] = useState("");
  const [criteria, setCriteria] = useState<CriterionRow[]>([
    { criterion_name: "Problem Clarity & Methodology", description: "Clear business relevance and methodology", max_marks: 10 },
    { criterion_name: "Implementation & Live Demo", description: "Working system & validation results", max_marks: 15 },
  ]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiRequest<{ items: RubricRow[]; stages: StageOption[] }>("/api/v1/rubrics");
      setRubrics(res.items || []);
      setStages(res.stages || []);
      if (res.stages?.length && !stageId) setStageId(res.stages[0].milestone_type_id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load rubrics.");
    } finally {
      setLoading(false);
    }
  }, [stageId]);

  useEffect(() => {
    if (user) void load();
  }, [user, load]);

  const startEdit = (r: RubricRow) => {
    setEditId(r.rubric_id);
    setRubricName(r.rubric_name);
    setStageId(r.milestone_type_id);
    setCriteria(
      r.criteria.map((c) => ({
        criterion_name: c.criterion_name,
        description: c.description,
        max_marks: c.max_marks,
      }))
    );
    window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
  };

  const resetForm = () => {
    setEditId(null);
    setRubricName("");
    setCriteria([
      { criterion_name: "Problem Clarity & Methodology", description: "Clear business relevance and methodology", max_marks: 10 },
      { criterion_name: "Implementation & Live Demo", description: "Working system & validation results", max_marks: 15 },
    ]);
  };

  const saveRubric = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const payload = {
        rubric_name: rubricName.trim(),
        milestone_type_id: stageId,
        is_credit_bearing: true,
        criteria: criteria.map((c) => ({
          criterion_name: c.criterion_name.trim(),
          description: c.description.trim() || "Evaluation criterion guideline",
          max_marks: Number(c.max_marks),
        })),
      };
      if (editId) {
        await apiRequest(`/api/v1/rubrics/${editId}`, { method: "PUT", body: payload });
        setNotice("Rubric updated cleanly (version history preserved).");
      } else {
        await apiRequest("/api/v1/rubrics", { method: "POST", body: payload });
        setNotice("New evaluation rubric created and linked to stage.");
      }
      resetForm();
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save rubric.");
    }
  };

  const deleteRubric = async (r: RubricRow) => {
    setError(null);
    try {
      const res = await apiRequest<{ status: string }>(`/api/v1/rubrics/${r.rubric_id}`, {
        method: "DELETE",
      });
      setNotice(`Rubric '${r.rubric_name}' ${res.status}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not delete rubric.");
    }
  };

  return (
    <PortalShell>
      <PageHeader
        title="Rubric Management"
        subtitle={
          isCoordinator
            ? "Create, update, and manage evaluation rubrics, criteria, maximum marks, and evaluation stage associations."
            : "Read-only official evaluation rubrics, criteria, mark distribution, and guidelines."
        }
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-6">
          {rubrics.map((r) => (
            <section key={r.rubric_id} className="portal-card p-6">
              <div className="flex flex-col justify-between gap-3 border-b border-[#E8ECF3] pb-4 sm:flex-row sm:items-center dark:border-slate-800">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-[16px] font-semibold text-[#172033] dark:text-white">
                      {r.rubric_name}
                    </h2>
                    <StatusBadge status={r.status} label={r.version} />
                    <span className="rounded-full bg-[#EDE9FE] px-2.5 py-0.5 text-[11px] font-semibold text-[#4F46E5] dark:bg-indigo-950 dark:text-indigo-300">
                      {r.phase} · {r.stage_title}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-[#718096]">
                    Total Maximum Marks: <strong>{r.total_max_marks}</strong> · Criteria:{" "}
                    <strong>{r.criteria.length}</strong>
                  </p>
                </div>

                {isCoordinator && (
                  <div className="flex shrink-0 gap-2">
                    <button
                      type="button"
                      onClick={() => startEdit(r)}
                      className="btn-secondary px-3 py-1.5 text-xs"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                      Edit
                    </button>
                    <button
                      type="button"
                      onClick={() => void deleteRubric(r)}
                      className="btn-secondary px-3 py-1.5 text-xs text-rose-700 hover:border-rose-300 dark:text-rose-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Delete
                    </button>
                  </div>
                )}
              </div>

              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E8ECF3] text-[#718096] dark:border-slate-800">
                      <th className="py-2 pr-4 font-semibold">#</th>
                      <th className="py-2 pr-4 font-semibold">Criterion</th>
                      <th className="py-2 pr-4 font-semibold">Evaluation Guidelines</th>
                      <th className="py-2 text-right font-semibold">Max Marks</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F1F5F9] dark:divide-slate-800/70">
                    {r.criteria.map((c, idx) => (
                      <tr key={c.criterion_id || idx}>
                        <td className="py-2.5 pr-4 text-[#94A3B8]">{idx + 1}</td>
                        <td className="py-2.5 pr-4 font-semibold text-[#172033] dark:text-slate-100">
                          {c.criterion_name}
                        </td>
                        <td className="py-2.5 pr-4 text-[#475569] dark:text-slate-400">
                          {c.description}
                        </td>
                        <td className="py-2.5 text-right font-semibold text-[#4F46E5] dark:text-indigo-300">
                          {c.max_marks}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          ))}

          {/* Coordinator-Only Create / Edit Rubric Form */}
          {isCoordinator && (
            <section id="create" className="portal-card p-6">
              <div className="mb-4 flex items-center justify-between">
                <h2 className="text-[15.5px] font-semibold text-[#172033] dark:text-white">
                  {editId ? "Update Rubric & Criteria" : "Create New Evaluation Rubric"}
                </h2>
                {editId && (
                  <button type="button" onClick={resetForm} className="btn-secondary text-xs">
                    Cancel Edit
                  </button>
                )}
              </div>

              <form onSubmit={saveRubric} className="space-y-4">
                <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
                  <div>
                    <label className="form-label">Rubric Name</label>
                    <input
                      required
                      minLength={3}
                      className="form-input"
                      value={rubricName}
                      onChange={(e) => setRubricName(e.target.value)}
                      placeholder="e.g. FYP-II Final Defense Rubric"
                    />
                  </div>
                  <div>
                    <label className="form-label">Associated Evaluation Stage</label>
                    <select
                      className="form-input"
                      value={stageId}
                      onChange={(e) => setStageId(e.target.value)}
                    >
                      {stages.map((s) => (
                        <option key={s.milestone_type_id} value={s.milestone_type_id}>
                          {s.phase} — {s.title}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="form-label mb-0">
                      Rubric Criteria (Total Marks:{" "}
                      {criteria.reduce((sum, c) => sum + Number(c.max_marks || 0), 0)})
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        setCriteria([
                          ...criteria,
                          { criterion_name: "", description: "", max_marks: 5 },
                        ])
                      }
                      className="btn-secondary px-2.5 py-1 text-xs"
                    >
                      <Plus className="h-3.5 w-3.5" />
                      Add Criterion
                    </button>
                  </div>

                  {criteria.map((c, idx) => (
                    <div
                      key={idx}
                      className="grid grid-cols-1 gap-2 rounded-xl border border-[#E8ECF3] bg-[#F5F7FB]/50 p-3 sm:grid-cols-12 dark:border-slate-800 dark:bg-slate-900/50"
                    >
                      <input
                        required
                        className="form-input text-xs sm:col-span-4"
                        placeholder="Criterion Name"
                        value={c.criterion_name}
                        onChange={(e) =>
                          setCriteria(
                            criteria.map((item, i) =>
                              i === idx ? { ...item, criterion_name: e.target.value } : item
                            )
                          )
                        }
                      />
                      <input
                        required
                        className="form-input text-xs sm:col-span-5"
                        placeholder="Guidelines / Descriptor"
                        value={c.description}
                        onChange={(e) =>
                          setCriteria(
                            criteria.map((item, i) =>
                              i === idx ? { ...item, description: e.target.value } : item
                            )
                          )
                        }
                      />
                      <input
                        type="number"
                        required
                        min={1}
                        max={200}
                        className="form-input text-xs sm:col-span-2"
                        placeholder="Max"
                        value={c.max_marks}
                        onChange={(e) =>
                          setCriteria(
                            criteria.map((item, i) =>
                              i === idx ? { ...item, max_marks: Number(e.target.value) } : item
                            )
                          )
                        }
                      />
                      <button
                        type="button"
                        disabled={criteria.length <= 1}
                        onClick={() => setCriteria(criteria.filter((_, i) => i !== idx))}
                        className="btn-secondary justify-center px-2 text-xs text-rose-700 disabled:opacity-40 sm:col-span-1"
                      >
                        ×
                      </button>
                    </div>
                  ))}
                </div>

                <button type="submit" className="btn-primary">
                  {editId ? "Save Updated Rubric Version" : "Create Rubric"}
                </button>
              </form>
            </section>
          )}
        </div>
      )}
    </PortalShell>
  );
}
