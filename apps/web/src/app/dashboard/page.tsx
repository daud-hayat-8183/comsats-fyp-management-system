"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  Award,
  Briefcase,
  CalendarClock,
  CheckCircle2,
  ClipboardCheck,
  FileSpreadsheet,
  GraduationCap,
  Lightbulb,
  Plus,
  TrendingUp,
  UserPlus,
  Users,
  XCircle,
} from "lucide-react";
import {
  ApiError,
  apiRequest,
  resolveRoleWorkspace,
  ROLE_LABELS,
  RoleWorkspace,
} from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { PortalShell } from "@/components/layout/PortalShell";
import {
  AlertBanner,
  DataTable,
  LoadingState,
  Modal,
  PageHeader,
  StatCard,
  StatusBadge,
} from "@/components/ui/Primitives";
import {
  AnalyticsChartCard,
  BreakdownBarListCard,
  ComparisonBarChartCard,
} from "@/components/dashboard/AnalyticsChartCard";

interface ProgressPoint {
  period_label: string;
  period_end: string;
  implementation_pct: number;
  iterations_completed: number;
  work_done?: string;
}

interface SupervisorGroupItem {
  group_id: string;
  group_code: string;
  group_title: string;
  status: string;
  member_count: number;
  members: Array<{ full_name: string; registration_no: string }>;
  latest_implementation_pct: number;
  iterations_completed: number;
  progress_series: ProgressPoint[];
}

interface AnalyticsPayload {
  scope: "institutional" | "personal";
  role_view: RoleWorkspace;
  unread_notifications: number;
  target_pct?: number;
  kpis?: Record<string, number>;
  // Coordinator
  groups_by_status?: Array<{ status: string; count: number }>;
  groups_progress_comparison?: Array<{
    group_id: string;
    group_code: string;
    title: string;
    status: string;
    supervisor_name: string;
    member_count: number;
    latest_implementation_pct: number;
    iterations_completed: number;
  }>;
  evaluation_pipeline?: Array<{ stage: string; count: number }>;
  pending_approvals?: {
    draft_groups: Array<{
      group_id: string;
      group_code: string;
      group_title: string;
      member_count: number;
      members: Array<{ full_name: string; registration_no: string; status: string }>;
    }>;
    pending_registrations: Array<{
      registration_id: string;
      student_name: string;
      registration_no: string;
      phase: string;
      group_code: string;
      earned_credits: number | null;
      eligibility_status: string;
    }>;
    flagged_similarity: Array<{
      match_id: string;
      group_code: string;
      proposal_title: string;
      similarity_pct: number;
    }>;
    pending_ideas: Array<{
      idea_id: string;
      title: string;
      difficulty_level: string;
    }>;
    pending_change_requests: Array<{
      request_id: string;
      group_code: string;
      request_type: string;
      reason: string;
    }>;
  };
  // Supervisor
  groups_comparison?: SupervisorGroupItem[];
  // Evaluator
  sessions_by_status?: Array<{ status: string; count: number }>;
  assigned_sessions?: Array<{
    session_id: string;
    group_id: string;
    group_code: string;
    group_title: string;
    milestone_title: string;
    rubric_name: string;
    scheduled_at: string | null;
    room: string | null;
    session_status: string;
    my_evaluation_status: string;
  }>;
  // Industry
  ideas_by_status?: Array<{ status: string; count: number }>;
  my_ideas?: Array<{
    idea_id: string;
    title: string;
    difficulty_level: string;
    status: string;
    allocated_group_code: string | null;
    created_at: string;
  }>;
  // Student
  group?: {
    group_id: string;
    group_code: string;
    group_title: string;
    status: string;
    membership_status: string;
    supervisor_name: string;
    members: Array<{ full_name: string; registration_no: string; status: string }>;
  } | null;
  progress_series?: ProgressPoint[];
  next_milestone?: {
    title: string;
    due_at: string;
    days_remaining: number;
    late_policy: string;
  } | null;
  marks_summary?: {
    phase?: string;
    evaluation_marks: string;
    supervisor_marks: string;
    final_score: string;
    letter_grade: string;
    publication_status: string;
  };
}

export default function DashboardPage() {
  const { user } = useAuth();
  const router = useRouter();
  const [data, setData] = useState<AnalyticsPayload | null>(null);
  const [selectedSupGroupId, setSelectedSupGroupId] = useState<string>("");
  const [rejectTarget, setRejectTarget] = useState<{ id: string; code: string } | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiRequest<AnalyticsPayload>("/api/v1/reports/analytics");
      setData(res);
      if (res.groups_comparison && res.groups_comparison.length > 0) {
        setSelectedSupGroupId((prev) => prev || res.groups_comparison![0].group_id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load dashboard overview.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    if (resolveRoleWorkspace(user.roles) === "tech_admin") {
      router.replace("/admin");
      return;
    }
    void load();
  }, [user, router, load]);

  const approveDraftGroup = async (groupId: string, code: string) => {
    setError(null);
    try {
      await apiRequest(`/api/v1/groups/${groupId}/finalize`, { method: "POST" });
      setNotice(`Group ${code} approved and activated (2–4 member rule verified).`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Group approval blocked.");
    }
  };

  const submitRejectDraftGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rejectTarget) return;
    setError(null);
    try {
      await apiRequest(`/api/v1/groups/${rejectTarget.id}/reject`, {
        method: "POST",
        body: { reason: rejectReason.trim() },
      });
      setNotice(`Draft group ${rejectTarget.code} rejected and member locks released.`);
      setRejectTarget(null);
      setRejectReason("");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not reject draft group.");
    }
  };

  const decideRegistration = async (regId: string, decision: "approved" | "rejected") => {
    setError(null);
    try {
      await apiRequest(`/api/v1/academic/registrations/${regId}/decide`, {
        method: "POST",
        body: {
          decision,
          comsis_confirmed: decision === "approved",
          reason: `Coordinator ${decision} from governance overview`,
        },
      });
      setNotice(`Student registration ${decision}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Registration decision failed.");
    }
  };

  const roleBadges = (
    <div className="inline-flex flex-wrap items-center gap-1.5">
      {user?.roles.map((r) => (
        <span
          key={r}
          className="rounded-full bg-[#EDE9FE] px-2.5 py-0.5 text-[11px] font-medium text-[#4F46E5] dark:bg-indigo-950/70 dark:text-indigo-300"
        >
          {ROLE_LABELS[r] || r}
        </span>
      ))}
    </div>
  );

  const view = data?.role_view || resolveRoleWorkspace(user?.roles);
  const targetPct = data?.target_pct ?? 45;

  return (
    <PortalShell>
      {/* Role-Specific Header */}
      {view === "coordinator" && (
        <PageHeader
          badge={roleBadges}
          title={`Coordinator Overview — ${user?.full_name || ""}`}
          subtitle="Live cohort governance across BS-BDA groups, supervisor capacity, Handbook V2.1 progress benchmarks, and pending approvals."
          actions={
            <>
              <Link href="/admin" className="btn-secondary">
                <FileSpreadsheet className="h-4 w-4" />
                CSV Student Import
              </Link>
              <Link href="/groups" className="btn-primary">
                <Users className="h-4 w-4" />
                Manage Groups &amp; Supervisors
              </Link>
            </>
          }
        />
      )}

      {view === "supervisor" && (
        <PageHeader
          badge={
            <div className="flex flex-wrap items-center gap-2">
              {roleBadges}
              {data?.kpis && (
                <span className="rounded-full border border-emerald-200 bg-[#DDF7EE] px-2.5 py-0.5 text-[11px] font-semibold text-[#047857] dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300">
                  DMS Workload: {data.kpis.assigned_groups_count ?? 0} / {data.kpis.max_cap ?? 4} Active Groups
                </span>
              )}
            </div>
          }
          title={`Supervision Workspace — ${user?.full_name || ""}`}
          subtitle="Compare implementation progress across all your supervised FYP groups, inspect monthly trends, and record progress or /40 supervisor marks."
          actions={
            <>
              <Link href="/progress" className="btn-secondary">
                <TrendingUp className="h-4 w-4" />
                Log Progress Report
              </Link>
              <Link href="/progress" className="btn-primary">
                <Award className="h-4 w-4" />
                Enter Supervisor Marks (/40)
              </Link>
            </>
          }
        />
      )}

      {view === "student" && (
        <PageHeader
          badge={roleBadges}
          title={`Welcome, ${user?.full_name || ""}`}
          subtitle="Track your FYP group roster, monthly implementation progress against the 45% FYP-I benchmark, upcoming deadlines, and official released grades."
          actions={
            data?.group ? (
              <Link href="/proposals" className="btn-primary">
                Scope &amp; Proposal Workspace
                <ArrowRight className="h-4 w-4" />
              </Link>
            ) : (
              <Link href="/groups" className="btn-primary">
                <UserPlus className="h-4 w-4" />
                Create Your FYP Group
              </Link>
            )
          }
        />
      )}

      {view === "evaluator" && (
        <PageHeader
          badge={roleBadges}
          title={`Panel Evaluation Workspace — ${user?.full_name || ""}`}
          subtitle="Assigned evaluation sessions, official criterion-level rubrics, and scoring sheet lock status."
          actions={
            <Link href="/evaluations" className="btn-primary">
              <ClipboardCheck className="h-4 w-4" />
              Open Rubric Scoring Console
            </Link>
          }
        />
      )}

      {view === "industry" && (
        <PageHeader
          badge={roleBadges}
          title={`Industry Partner Portal — ${user?.full_name || ""}`}
          subtitle="Sponsor real-world Business Data Analytics capstone projects and monitor group allocations."
          actions={
            <Link href="/ideas" className="btn-primary">
              <Plus className="h-4 w-4" />
              Submit New Project Idea
            </Link>
          }
        />
      )}

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      {loading || !data ? (
        <LoadingState />
      ) : (
        <div className="space-y-6">
          {/* ================================================================
              1. COORDINATOR / HoD WORKSPACE
             ================================================================ */}
          {view === "coordinator" && data.kpis && (
            <>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <StatCard
                  label="Total FYP Groups"
                  value={data.kpis.total_groups ?? 0}
                  hint={`${data.kpis.active_groups ?? 0} active · ${data.kpis.draft_groups ?? 0} draft pending`}
                  icon={Users}
                  accent="indigo"
                />
                <StatCard
                  label="Enrolled Cohort"
                  value={data.kpis.total_students ?? 0}
                  hint={`${data.kpis.total_supervisors ?? 0} verified DMS supervisors`}
                  icon={GraduationCap}
                  accent="mint"
                />
                <StatCard
                  label="Pending Approvals"
                  value={
                    (data.kpis.draft_groups ?? 0) +
                    (data.kpis.pending_registrations ?? 0) +
                    (data.kpis.pending_ideas ?? 0) +
                    (data.kpis.pending_change_requests ?? 0)
                  }
                  hint={`${data.kpis.pending_registrations ?? 0} regs · ${data.kpis.draft_groups ?? 0} groups · ${data.kpis.pending_ideas ?? 0} ideas`}
                  icon={ClipboardCheck}
                  accent="blue"
                />
                <StatCard
                  label="Flagged Similarity (≥75%)"
                  value={data.kpis.flagged_similarity ?? 0}
                  hint="3-year proposal reuse policy gate"
                  icon={AlertTriangle}
                  accent="lavender"
                />
              </div>

              {/* 3 Purpose-Built Coordinator Charts */}
              <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
                <div className="xl:col-span-6">
                  <ComparisonBarChartCard
                    title="Group Implementation % vs. Handbook Target"
                    subtitle="Latest verified supervisor progress report across all cohort groups."
                    items={(data.groups_progress_comparison || []).map((g) => ({
                      id: g.group_id,
                      label: g.group_code,
                      value: g.latest_implementation_pct,
                      unit: "%",
                      subtitle: `${g.title} · Sup: ${g.supervisor_name}`,
                    }))}
                    targetLine={{ value: targetPct, label: `${targetPct}% FYP-I Target` }}
                  />
                </div>
                <div className="xl:col-span-3">
                  <BreakdownBarListCard
                    title="Groups by Status"
                    subtitle="Current cohort group lifecycle breakdown."
                    items={(data.groups_by_status || []).map((s) => ({
                      label: s.status,
                      value: s.count,
                      tone:
                        s.status === "active" || s.status === "finalized"
                          ? "emerald"
                          : s.status === "draft"
                            ? "amber"
                            : "indigo",
                    }))}
                  />
                </div>
                <div className="xl:col-span-3">
                  <BreakdownBarListCard
                    title="Pending & Evaluation Queue"
                    subtitle="Items awaiting coordinator or panel action."
                    items={[
                      { label: "Draft Groups", value: data.kpis.draft_groups ?? 0, tone: "amber" },
                      { label: "Pending Registrations", value: data.kpis.pending_registrations ?? 0, tone: "indigo" },
                      { label: "Pending Ideas", value: data.kpis.pending_ideas ?? 0, tone: "indigo" },
                      { label: "Flagged Similarity", value: data.kpis.flagged_similarity ?? 0, tone: "rose" },
                      ...(data.evaluation_pipeline || []).slice(0, 2).map((e) => ({
                        label: `${e.stage} Sessions`,
                        value: e.count,
                        tone: "emerald" as const,
                      })),
                    ]}
                  />
                </div>
              </div>

              {/* Actionable Pending Approvals Queue */}
              {data.pending_approvals && (
                <section className="portal-card p-6">
                  <div className="mb-4 flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <h2 className="text-[16px] font-semibold text-[#172033] dark:text-white">
                        Actionable Governance &amp; Approval Queue
                      </h2>
                      <p className="text-[12.5px] text-[#718096] dark:text-slate-400">
                        Approve or reject draft student groups, pending FYP registrations, and flagged proposals directly.
                      </p>
                    </div>
                    <Link
                      href="/groups"
                      className="text-xs font-semibold text-[#4F46E5] hover:underline dark:text-indigo-400"
                    >
                      Open Full Groups Console →
                    </Link>
                  </div>

                  <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                    {/* Draft Groups Awaiting Approve / Reject */}
                    <div className="space-y-2.5">
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-[#718096]">
                        Draft Groups Awaiting Approval ({data.pending_approvals.draft_groups.length})
                      </h3>
                      {data.pending_approvals.draft_groups.length === 0 ? (
                        <p className="rounded-xl border border-[#E8ECF3] bg-[#F5F7FB]/60 p-4 text-xs text-[#718096] dark:border-slate-800 dark:bg-slate-900/40">
                          All submitted student groups have been reviewed.
                        </p>
                      ) : (
                        data.pending_approvals.draft_groups.map((dg) => (
                          <div
                            key={dg.group_id}
                            className="flex flex-col justify-between gap-3 rounded-xl border border-[#E8ECF3] bg-[#F5F7FB]/50 p-4 sm:flex-row sm:items-center dark:border-slate-800 dark:bg-slate-900/50"
                          >
                            <div className="min-w-0">
                              <div className="flex items-center gap-2">
                                <span className="text-xs font-bold text-[#4F46E5] dark:text-indigo-300">
                                  {dg.group_code}
                                </span>
                                <StatusBadge status="draft" label={`${dg.member_count} Members`} />
                              </div>
                              <p className="mt-1 truncate text-[13.5px] font-semibold text-[#172033] dark:text-white">
                                {dg.group_title}
                              </p>
                              <p className="mt-0.5 text-xs text-[#718096] dark:text-slate-400">
                                {dg.members.map((m) => `${m.full_name} (${m.registration_no})`).join(", ")}
                              </p>
                            </div>
                            <div className="flex shrink-0 items-center gap-2">
                              <button
                                type="button"
                                onClick={() => void approveDraftGroup(dg.group_id, dg.group_code)}
                                className="btn-primary px-3 py-1.5 text-xs"
                              >
                                <CheckCircle2 className="h-3.5 w-3.5" />
                                Approve
                              </button>
                              <button
                                type="button"
                                onClick={() => setRejectTarget({ id: dg.group_id, code: dg.group_code })}
                                className="btn-secondary px-3 py-1.5 text-xs text-rose-700 hover:border-rose-300 dark:text-rose-300"
                              >
                                <XCircle className="h-3.5 w-3.5" />
                                Reject
                              </button>
                            </div>
                          </div>
                        ))
                      )}
                    </div>

                    {/* Pending Registrations & Alerts */}
                    <div className="space-y-2.5">
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-[#718096]">
                        Pending Student Registrations ({data.pending_approvals.pending_registrations.length})
                      </h3>
                      {data.pending_approvals.pending_registrations.length === 0 ? (
                        <p className="rounded-xl border border-[#E8ECF3] bg-[#F5F7FB]/60 p-4 text-xs text-[#718096] dark:border-slate-800 dark:bg-slate-900/40">
                          No pending student registrations in queue.
                        </p>
                      ) : (
                        data.pending_approvals.pending_registrations.slice(0, 4).map((reg) => (
                          <div
                            key={reg.registration_id}
                            className="flex flex-col justify-between gap-3 rounded-xl border border-[#E8ECF3] bg-[#F5F7FB]/50 p-3.5 sm:flex-row sm:items-center dark:border-slate-800 dark:bg-slate-900/50"
                          >
                            <div>
                              <p className="text-[13px] font-semibold text-[#172033] dark:text-white">
                                {reg.student_name}{" "}
                                <span className="font-normal text-[#718096]">({reg.registration_no})</span>
                              </p>
                              <p className="mt-0.5 text-xs text-[#718096]">
                                {reg.phase} · Group: {reg.group_code} · Credits:{" "}
                                {reg.earned_credits !== null ? `${reg.earned_credits} cr` : "Pending"}
                              </p>
                            </div>
                            <div className="flex shrink-0 gap-1.5">
                              <button
                                type="button"
                                onClick={() => void decideRegistration(reg.registration_id, "approved")}
                                className="btn-primary px-2.5 py-1 text-xs"
                              >
                                Approve
                              </button>
                              <button
                                type="button"
                                onClick={() => void decideRegistration(reg.registration_id, "rejected")}
                                className="btn-secondary px-2.5 py-1 text-xs"
                              >
                                Reject
                              </button>
                            </div>
                          </div>
                        ))
                      )}

                      {/* Flagged Similarity & Pending Ideas Strip */}
                      {(data.pending_approvals.flagged_similarity.length > 0 ||
                        data.pending_approvals.pending_ideas.length > 0) && (
                        <div className="mt-3 space-y-2 pt-1">
                          {data.pending_approvals.flagged_similarity.map((fs) => (
                            <div
                              key={fs.match_id}
                              className="flex items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50/70 px-3.5 py-2.5 text-xs dark:border-amber-800/70 dark:bg-amber-950/30"
                            >
                              <span className="font-medium text-amber-950 dark:text-amber-200">
                                <strong>{fs.group_code}</strong> flagged at{" "}
                                <strong>{fs.similarity_pct.toFixed(1)}%</strong> semantic similarity
                              </span>
                              <Link
                                href="/proposals"
                                className="shrink-0 font-semibold text-[#4F46E5] hover:underline dark:text-indigo-300"
                              >
                                Review →
                              </Link>
                            </div>
                          ))}
                          {data.pending_approvals.pending_ideas.map((pi) => (
                            <div
                              key={pi.idea_id}
                              className="flex items-center justify-between gap-3 rounded-xl border border-[#E8ECF3] bg-white px-3.5 py-2.5 text-xs dark:border-slate-800 dark:bg-slate-900"
                            >
                              <span className="truncate font-medium text-[#172033] dark:text-slate-200">
                                Industry Idea: <strong>{pi.title}</strong> ({pi.difficulty_level})
                              </span>
                              <Link
                                href="/ideas"
                                className="shrink-0 font-semibold text-[#4F46E5] hover:underline dark:text-indigo-300"
                              >
                                Review →
                              </Link>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                </section>
              )}
            </>
          )}

          {/* ================================================================
              2. SUPERVISOR WORKSPACE (Multi-Group Switcher & Comparison)
             ================================================================ */}
          {view === "supervisor" && data.kpis && (
            <>
              {(() => {
                const groups = data.groups_comparison || [];
                const activeGrp =
                  groups.find((g) => g.group_id === selectedSupGroupId) || groups[0] || null;

                return (
                  <>
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
                      <StatCard
                        label="Supervised Groups"
                        value={`${data.kpis.assigned_groups_count ?? 0} / ${data.kpis.max_cap ?? 4}`}
                        hint="Verified full-time DMS cap"
                        icon={Users}
                        accent="indigo"
                      />
                      <StatCard
                        label="Supervised Students"
                        value={data.kpis.total_supervised_students ?? 0}
                        hint="Across active capstone teams"
                        icon={GraduationCap}
                        accent="mint"
                      />
                      <StatCard
                        label={activeGrp ? `${activeGrp.group_code} Progress` : "Latest Progress"}
                        value={activeGrp ? `${activeGrp.latest_implementation_pct}%` : "0%"}
                        hint={`FYP-I benchmark: ${targetPct}%`}
                        icon={TrendingUp}
                        accent="lavender"
                      />
                      <StatCard
                        label="Pending Change Requests"
                        value={data.kpis.pending_change_requests ?? 0}
                        hint="Awaiting supervisor endorsement"
                        icon={ClipboardCheck}
                        accent="blue"
                      />
                    </div>

                    {/* Multi-Group Switcher Pills */}
                    {groups.length > 0 && (
                      <div className="portal-card flex flex-wrap items-center justify-between gap-3 p-4">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="mr-1 text-xs font-semibold uppercase tracking-wider text-[#718096]">
                            Switch Supervised Group:
                          </span>
                          {groups.map((g) => {
                            const selected = activeGrp?.group_id === g.group_id;
                            return (
                              <button
                                key={g.group_id}
                                type="button"
                                onClick={() => setSelectedSupGroupId(g.group_id)}
                                className={`rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                                  selected
                                    ? "bg-[#4F46E5] text-white shadow-xs"
                                    : "border border-[#E8ECF3] bg-[#F5F7FB] text-[#475569] hover:border-[#4F46E5]/40 hover:text-[#172033] dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
                                }`}
                              >
                                {g.group_code} · {g.latest_implementation_pct}%
                              </button>
                            );
                          })}
                        </div>
                        {activeGrp && (
                          <Link
                            href="/groups"
                            className="text-xs font-semibold text-[#4F46E5] hover:underline dark:text-indigo-400"
                          >
                            View {activeGrp.group_code} Details →
                          </Link>
                        )}
                      </div>
                    )}

                    {/* Comparative Bar Chart + Selected Group Monthly Trend */}
                    <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
                      <ComparisonBarChartCard
                        title="Comparative Implementation % Across My Groups"
                        subtitle="Click any bar to inspect that group's monthly progress curve."
                        items={groups.map((g) => ({
                          id: g.group_id,
                          label: g.group_code,
                          value: g.latest_implementation_pct,
                          unit: "%",
                          subtitle: `${g.group_title} (${g.member_count} members)`,
                        }))}
                        targetLine={{ value: targetPct, label: `${targetPct}% Target` }}
                        selectedId={activeGrp?.group_id}
                        onSelect={setSelectedSupGroupId}
                      />

                      <AnalyticsChartCard
                        title={
                          activeGrp
                            ? `${activeGrp.group_code} — Monthly Progress Trend`
                            : "Monthly Progress Trend"
                        }
                        subtitle={
                          activeGrp
                            ? activeGrp.group_title
                            : "Select an assigned group to view its monthly curve."
                        }
                        seriesLabel="Implementation %"
                        ySuffix="%"
                        maxOverride={100}
                        targetLine={{ value: targetPct, label: `${targetPct}% Target` }}
                        points={(activeGrp?.progress_series || []).map((p) => ({
                          label: p.period_label,
                          value: p.implementation_pct,
                          unit: "%",
                          subtitle: `${p.iterations_completed} iteration(s) · ${p.work_done || ""}`,
                        }))}
                      />
                    </div>

                    {/* Selected Group Roster & Latest Summary */}
                    {activeGrp && (
                      <section className="portal-card p-6">
                        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
                          <div>
                            <div className="flex items-center gap-2.5">
                              <span className="text-sm font-bold text-[#4F46E5] dark:text-indigo-300">
                                {activeGrp.group_code}
                              </span>
                              <StatusBadge status={activeGrp.status} />
                              <span className="text-xs text-[#718096]">
                                {activeGrp.iterations_completed} iterations completed
                              </span>
                            </div>
                            <h3 className="mt-1 text-[16px] font-semibold text-[#172033] dark:text-white">
                              {activeGrp.group_title}
                            </h3>
                            <p className="mt-1 text-xs text-[#718096] dark:text-slate-400">
                              Team Roster:{" "}
                              {activeGrp.members
                                .map((m) => `${m.full_name} (${m.registration_no})`)
                                .join(" · ")}
                            </p>
                          </div>
                          <div className="flex shrink-0 flex-wrap gap-2">
                            <Link href="/documents" className="btn-secondary text-xs">
                              Review Submissions
                            </Link>
                            <Link href="/progress" className="btn-primary text-xs">
                              Add Report / Marks
                            </Link>
                          </div>
                        </div>
                      </section>
                    )}
                  </>
                );
              })()}
            </>
          )}

          {/* ================================================================
              3. STUDENT WORKSPACE
             ================================================================ */}
          {view === "student" && (
            <>
              {!data.group ? (
                <section className="portal-card border-[#DDD6FE] bg-gradient-to-br from-white to-[#EDE9FE]/40 p-7 dark:border-indigo-900/60 dark:from-[#111827] dark:to-indigo-950/30">
                  <div className="flex flex-col justify-between gap-5 lg:flex-row lg:items-center">
                    <div className="max-w-2xl">
                      <span className="rounded-full bg-[#EDE9FE] px-3 py-1 text-xs font-semibold text-[#4F46E5] dark:bg-indigo-950 dark:text-indigo-300">
                        Action Required · Group Formation Open
                      </span>
                      <h2 className="mt-3 text-xl font-semibold text-[#172033] dark:text-white">
                        Create Your FYP Group &amp; Invite Registered Teammates
                      </h2>
                      <p className="mt-1.5 text-[13.5px] leading-relaxed text-[#475569] dark:text-slate-300">
                        Per COMSATS BS-BDA Handbook V2.1, capstone groups consist of{" "}
                        <strong>2 to 4 registered students</strong> supervised by a full-time DMS
                        faculty member. Create a draft group, search classmates by registration
                        number or name, and submit for FYP Coordinator approval.
                      </p>
                    </div>
                    <div className="flex shrink-0 flex-wrap gap-3">
                      <Link href="/ideas" className="btn-secondary">
                        Browse Approved Ideas
                      </Link>
                      <Link href="/groups" className="btn-primary">
                        <UserPlus className="h-4 w-4" />
                        Create FYP Group Now
                      </Link>
                    </div>
                  </div>
                </section>
              ) : (
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
                  <StatCard
                    label="My FYP Group"
                    value={data.group.group_code}
                    hint={`Status: ${data.group.status} · ${data.group.members.length} members`}
                    icon={Users}
                    accent="indigo"
                  />
                  <StatCard
                    label="Implementation Progress"
                    value={
                      data.progress_series && data.progress_series.length > 0
                        ? `${data.progress_series[data.progress_series.length - 1].implementation_pct}%`
                        : "Pending"
                    }
                    hint={`FYP-I target benchmark: ${targetPct}%`}
                    icon={TrendingUp}
                    accent="mint"
                  />
                  <StatCard
                    label="Next Milestone Deadline"
                    value={
                      data.next_milestone
                        ? `${data.next_milestone.days_remaining} Days`
                        : "Scheduled"
                    }
                    hint={data.next_milestone?.title || "Check milestone schedule"}
                    icon={CalendarClock}
                    accent="blue"
                  />
                  <StatCard
                    label="Official Released Grade"
                    value={data.marks_summary?.letter_grade || "Pending"}
                    hint={data.marks_summary?.publication_status || "Pending Official Release"}
                    icon={Award}
                    accent="lavender"
                  />
                </div>
              )}

              <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
                {data.group && (
                  <div className="lg:col-span-7">
                    <AnalyticsChartCard
                      title={`${data.group.group_code} — Implementation Progress`}
                      subtitle={`${data.group.group_title} · Supervisor: ${data.group.supervisor_name}`}
                      seriesLabel="Implementation %"
                      ySuffix="%"
                      maxOverride={100}
                      targetLine={{ value: targetPct, label: `${targetPct}% FYP-I Target` }}
                      points={(data.progress_series || []).map((p) => ({
                        label: p.period_label,
                        value: p.implementation_pct,
                        unit: "%",
                        subtitle: `${p.iterations_completed} iteration(s) completed`,
                      }))}
                      emptyTitle="Awaiting first supervisor progress entry"
                      emptyDescription="Once your DMS supervisor logs monthly progress percentages, your implementation curve will appear here."
                    />
                  </div>
                )}

                <div className={data.group ? "space-y-5 lg:col-span-5" : "grid grid-cols-1 gap-5 md:grid-cols-2 lg:col-span-12"}>
                  {/* Group Roster Card (if in group) or Next Milestone Card */}
                  {data.group ? (
                    <section className="portal-card p-6">
                      <div className="flex items-center justify-between">
                        <h3 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                          Group Roster &amp; Supervision
                        </h3>
                        <StatusBadge status={data.group.status} />
                      </div>
                      <p className="mt-1 text-xs text-[#718096] dark:text-slate-400">
                        Primary Supervisor: <strong className="text-[#172033] dark:text-slate-200">{data.group.supervisor_name}</strong>
                      </p>
                      <div className="mt-3.5 space-y-2">
                        {data.group.members.map((m) => (
                          <div
                            key={m.registration_no}
                            className="flex items-center justify-between rounded-xl border border-[#E8ECF3] bg-[#F5F7FB]/60 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900/50"
                          >
                            <div>
                              <span className="font-semibold text-[#172033] dark:text-white">
                                {m.full_name}
                              </span>
                              <span className="ml-2 text-[#718096]">{m.registration_no}</span>
                            </div>
                            <StatusBadge status={m.status} />
                          </div>
                        ))}
                      </div>
                    </section>
                  ) : (
                    <section className="portal-card p-6">
                      <h3 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                        Next Cohort Milestone
                      </h3>
                      <p className="mt-2 text-sm font-medium text-[#4F46E5] dark:text-indigo-300">
                        {data.next_milestone?.title || "FYP-I Registration & Group Finalization"}
                      </p>
                      <p className="mt-1 text-xs text-[#718096]">
                        {data.next_milestone
                          ? `Due ${new Date(data.next_milestone.due_at).toLocaleDateString()} (${data.next_milestone.days_remaining} days remaining)`
                          : "Complete group creation and phase registration to unlock milestone submissions."}
                      </p>
                    </section>
                  )}

                  {/* Official Released Marks Summary (Strictly 'Pending' when unreleased, NEVER 0) */}
                  <section className="portal-card p-6">
                    <div className="flex items-center justify-between">
                      <h3 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                        Released Marks Summary
                      </h3>
                      <StatusBadge
                        status={
                          data.marks_summary?.letter_grade &&
                          data.marks_summary.letter_grade !== "Pending"
                            ? "released"
                            : "pending"
                        }
                        label={data.marks_summary?.publication_status || "Pending"}
                      />
                    </div>
                    <p className="mt-1 text-xs text-[#718096] dark:text-slate-400">
                      Unpublished marks remain sealed as <strong>Pending</strong> until official coordinator release.
                    </p>
                    <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
                      <div className="rounded-xl border border-[#E8ECF3] bg-[#F5F7FB]/60 p-3 dark:border-slate-800 dark:bg-slate-900/50">
                        <span className="text-[#718096]">Panel Evaluation (60%)</span>
                        <p className="mt-1 text-sm font-semibold text-[#172033] dark:text-white">
                          {data.marks_summary?.evaluation_marks || "Pending"}
                        </p>
                      </div>
                      <div className="rounded-xl border border-[#E8ECF3] bg-[#F5F7FB]/60 p-3 dark:border-slate-800 dark:bg-slate-900/50">
                        <span className="text-[#718096]">Supervisor (/40)</span>
                        <p className="mt-1 text-sm font-semibold text-[#172033] dark:text-white">
                          {data.marks_summary?.supervisor_marks || "Pending"}
                        </p>
                      </div>
                      <div className="rounded-xl border border-[#E8ECF3] bg-[#F5F7FB]/60 p-3 dark:border-slate-800 dark:bg-slate-900/50">
                        <span className="text-[#718096]">Weighted Total</span>
                        <p className="mt-1 text-sm font-semibold text-[#172033] dark:text-white">
                          {data.marks_summary?.final_score || "Pending"}
                        </p>
                      </div>
                      <div className="rounded-xl border border-[#E8ECF3] bg-[#F5F7FB]/60 p-3 dark:border-slate-800 dark:bg-slate-900/50">
                        <span className="text-[#718096]">Letter Grade</span>
                        <p className="mt-1 text-sm font-semibold text-[#4F46E5] dark:text-indigo-300">
                          {data.marks_summary?.letter_grade || "Pending"}
                        </p>
                      </div>
                    </div>
                  </section>
                </div>
              </div>
            </>
          )}

          {/* ================================================================
              4. EVALUATOR / PANEL WORKSPACE
             ================================================================ */}
          {view === "evaluator" && data.kpis && (
            <>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <StatCard
                  label="Assigned Panel Sessions"
                  value={data.kpis.total_sessions ?? 0}
                  hint="Authorized panel assignments"
                  icon={ClipboardCheck}
                  accent="indigo"
                />
                <StatCard
                  label="Pending Scoring"
                  value={(data.kpis.pending_sheets ?? 0) + (data.kpis.draft_sheets ?? 0)}
                  hint="Awaiting criterion scores"
                  icon={CalendarClock}
                  accent="blue"
                />
                <StatCard
                  label="Submitted Sheets"
                  value={data.kpis.submitted_sheets ?? 0}
                  hint="Ready for coordinator lock"
                  icon={CheckCircle2}
                  accent="mint"
                />
                <StatCard
                  label="Locked Sheets"
                  value={data.kpis.locked_sheets ?? 0}
                  hint="Immutable official evaluations"
                  icon={Award}
                  accent="lavender"
                />
              </div>

              <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
                <div className="lg:col-span-4">
                  <BreakdownBarListCard
                    title="My Evaluation Sheets"
                    subtitle="Status across assigned panel sessions."
                    items={(data.sessions_by_status || []).map((s) => ({
                      label: s.status,
                      value: s.count,
                      tone:
                        s.status === "Locked" || s.status === "Submitted"
                          ? "emerald"
                          : s.status === "Draft"
                            ? "amber"
                            : "indigo",
                    }))}
                  />
                </div>
                <div className="lg:col-span-8">
                  <section className="space-y-3">
                    <h2 className="text-[15.5px] font-semibold text-[#172033] dark:text-white">
                      Assigned Evaluation Sessions ({data.assigned_sessions?.length ?? 0})
                    </h2>
                    <DataTable
                      rows={data.assigned_sessions || []}
                      rowKey={(s) => s.session_id}
                      columns={[
                        {
                          header: "Group",
                          render: (s) => (
                            <div>
                              <p className="font-semibold text-[#172033] dark:text-white">{s.group_code}</p>
                              <p className="max-w-[220px] truncate text-xs text-[#718096]">{s.group_title}</p>
                            </div>
                          ),
                        },
                        {
                          header: "Milestone & Rubric",
                          render: (s) => (
                            <div>
                              <p className="font-medium">{s.milestone_title}</p>
                              <p className="text-xs text-[#718096]">{s.rubric_name}</p>
                            </div>
                          ),
                        },
                        {
                          header: "Schedule",
                          render: (s) => (
                            <span className="text-xs">
                              {s.scheduled_at ? new Date(s.scheduled_at).toLocaleDateString() : "TBD"} ·{" "}
                              {s.room || "TBA"}
                            </span>
                          ),
                        },
                        {
                          header: "My Sheet",
                          render: (s) => <StatusBadge status={s.my_evaluation_status} />,
                        },
                        {
                          header: "Action",
                          render: () => (
                            <Link href="/evaluations" className="btn-primary px-2.5 py-1 text-xs">
                              Score Rubric →
                            </Link>
                          ),
                        },
                      ]}
                    />
                  </section>
                </div>
              </div>
            </>
          )}

          {/* ================================================================
              5. INDUSTRY PARTNER WORKSPACE
             ================================================================ */}
          {view === "industry" && data.kpis && (
            <>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <StatCard
                  label="Sponsored Ideas"
                  value={data.kpis.total_ideas ?? 0}
                  hint="Submitted by your organization"
                  icon={Briefcase}
                  accent="indigo"
                />
                <StatCard
                  label="Awaiting Review"
                  value={data.kpis.submitted ?? 0}
                  hint="Queued with FYP Coordinator"
                  icon={CalendarClock}
                  accent="blue"
                />
                <StatCard
                  label="Approved in Catalog"
                  value={data.kpis.approved ?? 0}
                  hint="Visible to BS-BDA student groups"
                  icon={Lightbulb}
                  accent="mint"
                />
                <StatCard
                  label="Allocated to Teams"
                  value={data.kpis.taken ?? 0}
                  hint="Active industry-sponsored capstones"
                  icon={Users}
                  accent="lavender"
                />
              </div>

              <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
                <div className="lg:col-span-4">
                  <BreakdownBarListCard
                    title="Ideas by Lifecycle Stage"
                    subtitle="Status across your sponsored submissions."
                    items={(data.ideas_by_status || []).map((i) => ({
                      label: i.status,
                      value: i.count,
                      tone:
                        i.status === "Approved" || i.status === "Allocated"
                          ? "emerald"
                          : i.status === "Submitted"
                            ? "amber"
                            : "rose",
                    }))}
                  />
                </div>
                <div className="lg:col-span-8">
                  <section className="space-y-3">
                    <h2 className="text-[15.5px] font-semibold text-[#172033] dark:text-white">
                      My Sponsored Project Ideas ({data.my_ideas?.length ?? 0})
                    </h2>
                    <DataTable
                      rows={data.my_ideas || []}
                      rowKey={(i) => i.idea_id}
                      columns={[
                        { header: "Idea Title", render: (i) => <span className="font-semibold">{i.title}</span> },
                        { header: "Difficulty", render: (i) => <span className="capitalize">{i.difficulty_level}</span> },
                        { header: "Status", render: (i) => <StatusBadge status={i.status} /> },
                        {
                          header: "Assigned Group",
                          render: (i) =>
                            i.allocated_group_code ? (
                              <span className="font-semibold text-[#4F46E5]">{i.allocated_group_code}</span>
                            ) : (
                              <span className="text-xs text-[#94A3B8]">Open</span>
                            ),
                        },
                      ]}
                    />
                  </section>
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* Reject Draft Group Modal */}
      <Modal
        open={Boolean(rejectTarget)}
        title={`Reject Draft Group ${rejectTarget?.code || ""}`}
        onClose={() => setRejectTarget(null)}
      >
        <form onSubmit={submitRejectDraftGroup} className="space-y-4">
          <p className="text-xs text-[#718096]">
            Rejecting this draft group dissolves the draft record, logs an append-only audit entry,
            and releases its students so they can form or join another group.
          </p>
          <div>
            <label className="form-label">Rejection Reason (Audited)</label>
            <textarea
              required
              minLength={3}
              rows={3}
              className="form-input"
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              placeholder="e.g. Proposed scope overlaps an active BDA capstone; revise team or topic."
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setRejectTarget(null)} className="btn-secondary">
              Cancel
            </button>
            <button type="submit" className="btn-primary bg-rose-600 hover:bg-rose-700">
              Confirm Rejection
            </button>
          </div>
        </form>
      </Modal>
    </PortalShell>
  );
}
