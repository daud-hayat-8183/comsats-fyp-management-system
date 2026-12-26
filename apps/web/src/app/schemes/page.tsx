"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { ApiError, apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { PortalShell } from "@/components/layout/PortalShell";
import {
  AlertBanner,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "@/components/ui/Primitives";

interface SchemeComponentRow {
  component_id: string;
  milestone_type_id: string;
  component_name: string;
  raw_max: number | null;
  weight_pct: number;
}

interface SchemePhaseRow {
  scheme_phase_id: string;
  phase: string;
  evaluation_share_pct: number;
  supervisor_share_pct: number;
  supervisor_raw_max: number;
  total_weight_pct: number;
  total_raw_marks: number;
  components: SchemeComponentRow[];
  grade_bands: Array<{ letter_grade: string; minimum_score: number; is_pass: boolean }>;
}

interface SchemeRow {
  scheme_id: string;
  scheme_name: string;
  version: string;
  status: string;
  assigned_batches: string[];
  phases: SchemePhaseRow[];
}

interface BatchOption {
  batch_id: string;
  batch_code: string;
}

interface StageOption {
  milestone_type_id: string;
  phase: string;
  title: string;
}

export default function SchemesPage() {
  const { user, hasPermission } = useAuth();
  const isCoordinator = hasPermission("config:write");

  const [schemes, setSchemes] = useState<SchemeRow[]>([]);
  const [batches, setBatches] = useState<BatchOption[]>([]);
  const [stages, setStages] = useState<StageOption[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Create scheme state
  const [schemeName, setSchemeName] = useState("");
  const [phase, setPhase] = useState("FYP1");
  const [evalShare, setEvalShare] = useState("60");
  const [supShare, setSupShare] = useState("40");
  const [assignBatchId, setAssignBatchId] = useState("");
  const [components, setComponents] = useState<
    Array<{ milestone_type_id: string; component_name: string; raw_max: number; weight_pct: number }>
  >([]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiRequest<{
        items: SchemeRow[];
        batches: BatchOption[];
        stages: StageOption[];
      }>("/api/v1/schemes");
      setSchemes(res.items || []);
      setBatches(res.batches || []);
      setStages(res.stages || []);
      if (res.stages?.length && components.length === 0) {
        const fyp1Stages = res.stages.filter((s) => s.phase === "FYP1");
        const first = fyp1Stages[0] || res.stages[0];
        setComponents([
          {
            milestone_type_id: first.milestone_type_id,
            component_name: first.title,
            raw_max: 25,
            weight_pct: 100,
          },
        ]);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load grading schemes.");
    } finally {
      setLoading(false);
    }
  }, [components.length]);

  useEffect(() => {
    if (user) void load();
  }, [user, load]);

  const createScheme = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await apiRequest("/api/v1/schemes", {
        method: "POST",
        body: {
          scheme_name: schemeName.trim(),
          phase,
          evaluation_share_pct: Number(evalShare),
          supervisor_share_pct: Number(supShare),
          supervisor_raw_max: Number(supShare),
          assign_batch_id: assignBatchId || null,
          components: components.map((c) => ({
            milestone_type_id: c.milestone_type_id,
            component_name: c.component_name.trim(),
            raw_max: Number(c.raw_max),
            weight_pct: Number(c.weight_pct),
          })),
        },
      });
      setSchemeName("");
      setNotice("Grading scheme created and stored in PostgreSQL.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create grading scheme.");
    }
  };

  return (
    <PortalShell>
      <PageHeader
        title="Grading Scheme Management"
        subtitle={
          isCoordinator
            ? "Create and manage evaluation stages, component mark distribution, weightages, and academic batch assignments."
            : "Read-only official FYP grading scheme showing evaluation stages, weightages, supervisor share, and grade bands."
        }
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-6">
          {schemes.map((s) => (
            <section key={s.scheme_id} className="portal-card p-6">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E8ECF3] pb-4 dark:border-slate-800">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-[16px] font-semibold text-[#172033] dark:text-white">
                      {s.scheme_name}
                    </h2>
                    <StatusBadge status={s.status} label={s.version} />
                  </div>
                  <p className="mt-1 text-xs text-[#718096]">
                    Associated Batches:{" "}
                    <strong>
                      {s.assigned_batches.length > 0 ? s.assigned_batches.join(", ") : "Unassigned"}
                    </strong>
                  </p>
                </div>
              </div>

              <div className="mt-4 grid grid-cols-1 gap-5 lg:grid-cols-2">
                {s.phases.map((p) => (
                  <div
                    key={p.scheme_phase_id}
                    className="rounded-xl border border-[#E8ECF3] bg-[#F5F7FB]/50 p-4 dark:border-slate-800 dark:bg-slate-900/50"
                  >
                    <div className="flex items-center justify-between">
                      <h3 className="text-sm font-semibold text-[#4F46E5] dark:text-indigo-300">
                        {p.phase} Mark Distribution
                      </h3>
                      <span className="text-xs font-semibold text-[#172033] dark:text-white">
                        Panel {p.evaluation_share_pct}% · Supervisor {p.supervisor_share_pct}% (/{p.supervisor_raw_max})
                      </span>
                    </div>

                    <table className="mt-3 w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-[#E8ECF3] text-[#718096] dark:border-slate-800">
                          <th className="py-1.5">Assessment Category</th>
                          <th className="py-1.5 text-right">Max Marks</th>
                          <th className="py-1.5 text-right">Weightage</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E8ECF3]/70 dark:divide-slate-800/70">
                        {p.components.map((c) => (
                          <tr key={c.component_id}>
                            <td className="py-2 font-medium text-[#172033] dark:text-slate-200">
                              {c.component_name}
                            </td>
                            <td className="py-2 text-right">
                              {c.raw_max !== null ? c.raw_max : "TBC"}
                            </td>
                            <td className="py-2 text-right font-semibold text-[#4F46E5] dark:text-indigo-300">
                              {c.weight_pct}%
                            </td>
                          </tr>
                        ))}
                        <tr className="font-semibold">
                          <td className="pt-2.5 text-[#172033] dark:text-white">
                            Supervisor Evaluation
                          </td>
                          <td className="pt-2.5 text-right">{p.supervisor_raw_max}</td>
                          <td className="pt-2.5 text-right text-[#047857] dark:text-emerald-300">
                            {p.supervisor_share_pct}% of Total
                          </td>
                        </tr>
                      </tbody>
                    </table>

                    {p.grade_bands.length > 0 && (
                      <div className="mt-3 flex flex-wrap gap-1.5 border-t border-[#E8ECF3] pt-3 dark:border-slate-800">
                        {p.grade_bands.map((gb) => (
                          <span
                            key={gb.letter_grade}
                            className="rounded-lg bg-white px-2 py-0.5 text-[11px] font-medium text-[#475569] shadow-2xs dark:bg-slate-800 dark:text-slate-300"
                          >
                            <strong>{gb.letter_grade}</strong> ≥ {gb.minimum_score}%
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </section>
          ))}

          {/* Coordinator-Only Create Grading Scheme Form */}
          {isCoordinator && (
            <section id="create" className="portal-card p-6">
              <h2 className="mb-4 text-[15.5px] font-semibold text-[#172033] dark:text-white">
                Create New Grading Scheme
              </h2>
              <form onSubmit={createScheme} className="space-y-4">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
                  <div className="lg:col-span-2">
                    <label className="form-label">Scheme Name</label>
                    <input
                      required
                      minLength={3}
                      className="form-input"
                      value={schemeName}
                      onChange={(e) => setSchemeName(e.target.value)}
                      placeholder="e.g. BS-BDA 2026 Grading Scheme"
                    />
                  </div>
                  <div>
                    <label className="form-label">Phase</label>
                    <select className="form-input" value={phase} onChange={(e) => setPhase(e.target.value)}>
                      <option value="FYP1">FYP-I</option>
                      <option value="FYP2">FYP-II</option>
                    </select>
                  </div>
                  <div>
                    <label className="form-label">Panel % / Sup %</label>
                    <div className="flex gap-1.5">
                      <input
                        type="number"
                        className="form-input"
                        value={evalShare}
                        onChange={(e) => {
                          const v = Math.min(100, Math.max(0, Number(e.target.value)));
                          setEvalShare(String(v));
                          setSupShare(String(100 - v));
                        }}
                      />
                      <input type="number" readOnly className="form-input bg-slate-50 dark:bg-slate-900" value={supShare} />
                    </div>
                  </div>
                  <div>
                    <label className="form-label">Assign to Batch</label>
                    <select
                      className="form-input"
                      value={assignBatchId}
                      onChange={(e) => setAssignBatchId(e.target.value)}
                    >
                      <option value="">Optional...</option>
                      {batches.map((b) => (
                        <option key={b.batch_id} value={b.batch_id}>
                          {b.batch_code}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="form-label mb-0">
                      Evaluation Components (Weight Sum:{" "}
                      {components.reduce((acc, c) => acc + Number(c.weight_pct || 0), 0)}%)
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        const nextStage = stages[components.length % Math.max(stages.length, 1)];
                        if (!nextStage) return;
                        setComponents([
                          ...components,
                          {
                            milestone_type_id: nextStage.milestone_type_id,
                            component_name: nextStage.title,
                            raw_max: 25,
                            weight_pct: 25,
                          },
                        ]);
                      }}
                      className="btn-secondary px-2.5 py-1 text-xs"
                    >
                      <Plus className="h-3.5 w-3.5" />
                      Add Component
                    </button>
                  </div>

                  {components.map((c, idx) => (
                    <div
                      key={idx}
                      className="grid grid-cols-1 gap-2 rounded-xl border border-[#E8ECF3] bg-[#F5F7FB]/50 p-3 sm:grid-cols-12 dark:border-slate-800 dark:bg-slate-900/50"
                    >
                      <select
                        className="form-input text-xs sm:col-span-4"
                        value={c.milestone_type_id}
                        onChange={(e) =>
                          setComponents(
                            components.map((item, i) =>
                              i === idx ? { ...item, milestone_type_id: e.target.value } : item
                            )
                          )
                        }
                      >
                        {stages.map((st) => (
                          <option key={st.milestone_type_id} value={st.milestone_type_id}>
                            {st.phase} — {st.title}
                          </option>
                        ))}
                      </select>
                      <input
                        required
                        className="form-input text-xs sm:col-span-4"
                        placeholder="Component Name"
                        value={c.component_name}
                        onChange={(e) =>
                          setComponents(
                            components.map((item, i) =>
                              i === idx ? { ...item, component_name: e.target.value } : item
                            )
                          )
                        }
                      />
                      <input
                        type="number"
                        required
                        min={1}
                        className="form-input text-xs sm:col-span-2"
                        placeholder="Max"
                        value={c.raw_max}
                        onChange={(e) =>
                          setComponents(
                            components.map((item, i) =>
                              i === idx ? { ...item, raw_max: Number(e.target.value) } : item
                            )
                          )
                        }
                      />
                      <input
                        type="number"
                        required
                        min={1}
                        max={100}
                        className="form-input text-xs sm:col-span-2"
                        placeholder="Weight %"
                        value={c.weight_pct}
                        onChange={(e) =>
                          setComponents(
                            components.map((item, i) =>
                              i === idx ? { ...item, weight_pct: Number(e.target.value) } : item
                            )
                          )
                        }
                      />
                    </div>
                  ))}
                </div>

                <button type="submit" className="btn-primary">
                  Create Grading Scheme
                </button>
              </form>
            </section>
          )}
        </div>
      )}
    </PortalShell>
  );
}
