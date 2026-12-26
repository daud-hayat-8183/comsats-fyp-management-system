"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Award,
  Bell,
  Briefcase,
  Building2,
  Calculator,
  Check,
  CheckCircle2,
  ClipboardCheck,
  Copy,
  FileSearch,
  GraduationCap,
  ListChecks,
  Share2,
  UserPlus,
  Users,
  UsersRound,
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

interface NotificationRow {
  notification_id: string;
  notification_type: string;
  message: string;
  action_url?: string;
  status: string;
  created_at: string;
}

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
  role_view: RoleWorkspace;
  unread_notifications: number;
  target_pct?: number;
  kpis?: Record<string, number>;
  groups_by_status?: Array<{ status: string; count: number }>;
  proposals_by_status?: Array<{ status: string; count: number }>;
  panel_allocation_stats?: Array<{ status: string; count: number }>;
  groups_progress_comparison?: Array<{
    group_id: string;
    group_code: string;
    title: string;
    supervisor_name: string;
    latest_implementation_pct: number;
  }>;
  pending_approvals?: {
    draft_groups: Array<{
      group_id: string;
      group_code: string;
      group_title: string;
      member_count: number;
      members: Array<{ full_name: string; registration_no: string }>;
    }>;
  };
  groups_comparison?: SupervisorGroupItem[];
  sessions_by_status?: Array<{ status: string; count: number }>;
  assigned_sessions?: Array<{
    session_id: string;
    group_code: string;
    group_title: string;
    milestone_title: string;
    rubric_name: string;
    scheduled_at: string | null;
    room: string | null;
    my_evaluation_status: string;
  }>;
  group?: {
    group_id: string;
    group_code: string;
    group_title: string;
    status: string;
    supervisor_name: string;
    members: Array<{ full_name: string; registration_no: string; status: string }>;
  } | null;
  progress_series?: ProgressPoint[];
  marks_summary?: {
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
  const [notifications, setNotifications] = useState<NotificationRow[]>([]);
  const [selectedSupGroupId, setSelectedSupGroupId] = useState("");
  const [copiedRegLink, setCopiedRegLink] = useState(false);
  const [rejectTarget, setRejectTarget] = useState<{ id: string; code: string } | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [res, notifs] = await Promise.all([
        apiRequest<AnalyticsPayload>("/api/v1/reports/analytics"),
        apiRequest<NotificationRow[]>("/api/v1/notifications").catch(() => []),
      ]);
      setData(res);
      setNotifications(notifs);
      if (res.groups_comparison && res.groups_comparison.length > 0) {
        setSelectedSupGroupId((prev) => prev || res.groups_comparison![0].group_id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load dashboard.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (user) void load();
  }, [user, load]);

  const openNotification = async (n: NotificationRow) => {
    if (n.status === "unread") {
      await apiRequest(`/api/v1/notifications/${n.notification_id}/read`, { method: "POST" }).catch(
        () => undefined
      );
    }
    router.push(n.action_url || "/notifications");
  };

  const approveDraftGroup = async (groupId: string, code: string) => {
    setError(null);
    try {
      await apiRequest(`/api/v1/groups/${groupId}/finalize`, { method: "POST" });
      setNotice(`Group ${code} approved and activated.`);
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
      setNotice(`Draft group ${rejectTarget.code} rejected.`);
      setRejectTarget(null);
      setRejectReason("");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Rejection failed.");
    }
  };

  const supervisorShareLink =
    typeof window !== "undefined" && user
      ? `${window.location.origin}/register-student?ref=${user.user_id}`
      : "https://comsats-fyp-web.vercel.app/register-student";

  const copySupervisorLink = async () => {
    if (typeof navigator === "undefined") return;
    await navigator.clipboard.writeText(supervisorShareLink);
    setCopiedRegLink(true);
    setTimeout(() => setCopiedRegLink(false), 2500);
  };

  const view = data?.role_view || resolveRoleWorkspace(user?.roles);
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

  return (
    <PortalShell>
      <PageHeader
        badge={roleBadges}
        title={
          view === "coordinator" || view === "tech_admin"
            ? `Coordinator Dashboard — ${user?.full_name || ""}`
            : view === "supervisor"
              ? `Supervisor Dashboard — ${user?.full_name || ""}`
              : view === "evaluator"
                ? `Panel Member Dashboard — ${user?.full_name || ""}`
                : view === "industry"
                  ? `Industry Partner Dashboard — ${user?.full_name || ""}`
                  : `Student Dashboard — ${user?.full_name || ""}`
        }
        subtitle={
          view === "coordinator" || view === "tech_admin"
            ? "Centralized overview of FYP batches, eligible students, groups, IRS proposals, panel allocations, and workflow notifications."
            : view === "supervisor"
              ? "Share the student registration link, monitor assigned groups, and evaluate assigned projects."
              : view === "evaluator"
                ? "Review assigned evaluation panels, groups, rubrics, and complete rubric-based evaluations."
                : view === "industry"
                  ? "View campus rooms, official evaluation rubrics, grading schemes, and notifications."
                  : "Manage your group, submit IRS proposals, view assigned supervisor & panel, and access your complete marksheet."
        }
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      {loading || !data ? (
        <LoadingState />
      ) : (
        <div className="space-y-7">
          {/* ================================================================
              1. COORDINATOR DASHBOARD (Section 3)
             ================================================================ */}
          {(view === "coordinator" || view === "tech_admin") && data.kpis && (
            <>
              {/* Section 3.1 & 3.4: Prominent Centralized Notifications Panel */}
              <section className="portal-card p-6">
                <div className="mb-3 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Bell className="h-4 w-4 text-[#4F46E5]" />
                    <h2 className="text-[15.5px] font-semibold text-[#172033] dark:text-white">
                      Priority Workflow Notifications ({notifications.filter((n) => n.status === "unread").length} Unread)
                    </h2>
                  </div>
                  <Link href="/notifications" className="text-xs font-semibold text-[#4F46E5] hover:underline">
                    Open Notification Center →
                  </Link>
                </div>
                {notifications.length === 0 ? (
                  <p className="text-xs text-[#718096]">No recent notifications.</p>
                ) : (
                  <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
                    {notifications.slice(0, 4).map((n) => (
                      <button
                        key={n.notification_id}
                        type="button"
                        onClick={() => void openNotification(n)}
                        className={`flex items-start justify-between gap-3 rounded-xl border p-3.5 text-left text-xs transition hover:border-[#4F46E5]/50 ${
                          n.status === "unread"
                            ? "border-[#DDD6FE] bg-[#EDE9FE]/35 dark:border-indigo-900/70"
                            : "border-[#E8ECF3] bg-[#F5F7FB]/50 dark:border-slate-800"
                        }`}
                      >
                        <div className="min-w-0">
                          <StatusBadge status={n.status} label={n.notification_type.replace(/_/g, " ")} />
                          <p className="mt-1.5 text-[#172033] dark:text-slate-200">{n.message}</p>
                        </div>
                        <span className="shrink-0 font-semibold text-[#4F46E5]">Open →</span>
                      </button>
                    ))}
                  </div>
                )}
              </section>

              {/* Section 3.2: Summarized System Statistics (10 Official Metrics) */}
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
                <StatCard label="Total Batches" value={data.kpis.total_batches ?? 0} icon={GraduationCap} accent="indigo" />
                <StatCard label="Total Groups" value={data.kpis.total_groups ?? 0} icon={Users} accent="mint" />
                <StatCard label="Registered Students" value={data.kpis.total_registered_students ?? 0} icon={UserPlus} accent="blue" />
                <StatCard label="Eligible Students" value={data.kpis.total_eligible_students ?? 0} icon={CheckCircle2} accent="mint" />
                <StatCard label="Total Panels" value={data.kpis.total_panels ?? 0} icon={UsersRound} accent="lavender" />
                <StatCard label="Faculty Members" value={data.kpis.total_faculty_members ?? 0} icon={Users} accent="indigo" />
                <StatCard label="Supervisors" value={data.kpis.total_supervisors ?? 0} icon={Users} accent="blue" />
                <StatCard label="Industry Partners" value={data.kpis.total_industry_partners ?? 0} icon={Briefcase} accent="lavender" />
                <StatCard label="Pending Proposals" value={data.kpis.pending_proposals ?? 0} icon={FileSearch} accent="indigo" />
                <StatCard label="Pending Evaluations" value={data.kpis.pending_evaluations ?? 0} icon={ClipboardCheck} accent="blue" />
              </div>

              {/* Section 3.3: Interactive Graphical Visualizations */}
              <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
                <BreakdownBarListCard
                  title="Group Status Distribution"
                  subtitle="Active, draft, and completed FYP groups."
                  items={(data.groups_by_status || []).map((s) => ({
                    label: s.status,
                    value: s.count,
                    tone: s.status === "active" ? "emerald" : s.status === "draft" ? "amber" : "indigo",
                  }))}
                />
                <BreakdownBarListCard
                  title="Proposal / IRS Outcomes"
                  subtitle="Accepted (<70%) vs Rejected (≥70%) proposals."
                  items={(data.proposals_by_status || []).map((p) => ({
                    label: p.status,
                    value: p.count,
                    tone: p.status.includes("Accept") ? "emerald" : p.status.includes("Reject") ? "rose" : "amber",
                  }))}
                />
                <BreakdownBarListCard
                  title="Panel Allocation Statistics"
                  subtitle="Groups assigned to a panel vs awaiting allocation."
                  items={(data.panel_allocation_stats || []).map((pa) => ({
                    label: pa.status,
                    value: pa.count,
                    tone: pa.status.includes("Assigned") ? "indigo" : "amber",
                  }))}
                />
              </div>

              {/* Draft Group Approvals Queue */}
              {data.pending_approvals && data.pending_approvals.draft_groups.length > 0 && (
                <section className="portal-card p-6">
                  <h2 className="mb-3 text-[15.5px] font-semibold text-[#172033] dark:text-white">
                    Draft Groups Awaiting Coordinator Action ({data.pending_approvals.draft_groups.length})
                  </h2>
                  <div className="space-y-2.5">
                    {data.pending_approvals.draft_groups.map((dg) => (
                      <div
                        key={dg.group_id}
                        className="flex flex-col justify-between gap-3 rounded-xl border border-[#E8ECF3] bg-[#F5F7FB]/50 p-4 sm:flex-row sm:items-center dark:border-slate-800"
                      >
                        <div>
                          <span className="text-xs font-bold text-[#4F46E5]">{dg.group_code}</span>
                          <p className="font-semibold text-[#172033] dark:text-white">{dg.group_title}</p>
                          <p className="text-xs text-[#718096]">
                            {dg.members.map((m) => `${m.full_name} (${m.registration_no})`).join(", ")}
                          </p>
                        </div>
                        <div className="flex gap-2">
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
                            className="btn-secondary px-3 py-1.5 text-xs text-rose-700"
                          >
                            <XCircle className="h-3.5 w-3.5" />
                            Reject
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </section>
              )}
            </>
          )}

          {/* ================================================================
              2. SUPERVISOR DASHBOARD (Section 2.1 Registration Link + Assigned Groups)
             ================================================================ */}
          {view === "supervisor" && data.kpis && (
            <>
              {/* Supervisor Shareable Student Registration Link */}
              <section className="portal-card border-[#DDD6FE] bg-gradient-to-r from-white to-[#EDE9FE]/40 p-6 dark:border-indigo-900/60 dark:from-[#111827] dark:to-indigo-950/30">
                <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
                  <div>
                    <div className="flex items-center gap-2 text-xs font-semibold text-[#4F46E5] dark:text-indigo-300">
                      <Share2 className="h-4 w-4" />
                      <span>Step 1 — Initiate Student Registration</span>
                    </div>
                    <h2 className="mt-1 text-[16px] font-semibold text-[#172033] dark:text-white">
                      Share Student FYP Registration Link (19 Credit-Hour Gate)
                    </h2>
                    <p className="mt-1 font-mono text-xs text-[#475569] dark:text-slate-300">
                      {supervisorShareLink}
                    </p>
                  </div>
                  <div className="flex shrink-0 gap-2">
                    <button type="button" onClick={() => void copySupervisorLink()} className="btn-primary text-xs">
                      {copiedRegLink ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
                      {copiedRegLink ? "Link Copied!" : "Copy Registration Link"}
                    </button>
                    <Link href="/evaluations" className="btn-secondary text-xs">
                      Evaluate Assigned Groups
                    </Link>
                  </div>
                </div>
              </section>

              {(() => {
                const groups = data.groups_comparison || [];
                const activeGrp = groups.find((g) => g.group_id === selectedSupGroupId) || groups[0] || null;
                return (
                  <>
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                      <StatCard
                        label="Assigned Groups"
                        value={`${data.kpis.assigned_groups_count ?? 0} / ${data.kpis.max_cap ?? 4}`}
                        icon={Users}
                        accent="indigo"
                      />
                      <StatCard
                        label="Supervised Students"
                        value={data.kpis.total_supervised_students ?? 0}
                        icon={GraduationCap}
                        accent="mint"
                      />
                      <StatCard
                        label="Unread Notifications"
                        value={data.unread_notifications}
                        icon={Bell}
                        accent="blue"
                      />
                    </div>

                    {groups.length > 0 && (
                      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
                        <ComparisonBarChartCard
                          title="Assigned Groups Implementation %"
                          subtitle="Click any group bar to inspect its monthly progress trend."
                          items={groups.map((g) => ({
                            id: g.group_id,
                            label: g.group_code,
                            value: g.latest_implementation_pct,
                            unit: "%",
                            subtitle: g.group_title,
                          }))}
                          targetLine={{ value: data.target_pct ?? 45, label: "45% Target" }}
                          selectedId={activeGrp?.group_id}
                          onSelect={setSelectedSupGroupId}
                        />
                        <AnalyticsChartCard
                          title={activeGrp ? `${activeGrp.group_code} Progress Trend` : "Progress Trend"}
                          subtitle={activeGrp?.group_title || "Select an assigned group"}
                          seriesLabel="Implementation %"
                          ySuffix="%"
                          maxOverride={100}
                          points={(activeGrp?.progress_series || []).map((p) => ({
                            label: p.period_label,
                            value: p.implementation_pct,
                            unit: "%",
                          }))}
                        />
                      </div>
                    )}
                  </>
                );
              })()}
            </>
          )}

          {/* ================================================================
              3. STUDENT DASHBOARD (Section 5 — Exact 9 Core Workflow Actions)
             ================================================================ */}
          {view === "student" && (
            <>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <StatCard
                  label="My FYP Group"
                  value={data.group ? data.group.group_code : "Not Created"}
                  hint={data.group ? data.group.status : "Create your group now"}
                  icon={Users}
                  accent="indigo"
                />
                <StatCard
                  label="Assigned Supervisor"
                  value={data.group?.supervisor_name || "Pending"}
                  icon={GraduationCap}
                  accent="mint"
                />
                <StatCard
                  label="Final Grade / Result"
                  value={data.marks_summary?.letter_grade || "Pending"}
                  hint={data.marks_summary?.publication_status || "Pending Official Release"}
                  icon={Award}
                  accent="lavender"
                />
                <StatCard
                  label="Unread Notifications"
                  value={data.unread_notifications}
                  icon={Bell}
                  accent="blue"
                />
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                <Link href="/groups" className="portal-card-interactive p-5">
                  <Users className="h-5 w-5 text-[#4F46E5]" />
                  <h3 className="mt-3 text-sm font-semibold text-[#172033] dark:text-white">
                    {data.group ? "View Group Information" : "Create FYP Group"}
                  </h3>
                  <p className="mt-1 text-xs text-[#718096]">
                    {data.group
                      ? `${data.group.group_code}: ${data.group.group_title}`
                      : "Form your 2–4 member group and invite registered classmates."}
                  </p>
                </Link>

                <Link href="/proposals" className="portal-card-interactive p-5">
                  <FileSearch className="h-5 w-5 text-[#4F46E5]" />
                  <h3 className="mt-3 text-sm font-semibold text-[#172033] dark:text-white">
                    Submit IRS / Proposal &amp; Similarity
                  </h3>
                  <p className="mt-1 text-xs text-[#718096]">
                    Submit your IRS with live similarity screening (&lt;70% required).
                  </p>
                </Link>

                <Link href="/panels" className="portal-card-interactive p-5">
                  <UsersRound className="h-5 w-5 text-[#4F46E5]" />
                  <h3 className="mt-3 text-sm font-semibold text-[#172033] dark:text-white">
                    Assigned Panel &amp; Schedule
                  </h3>
                  <p className="mt-1 text-xs text-[#718096]">
                    View your stage-based evaluation panel members and assigned room.
                  </p>
                </Link>

                <Link href="/results" className="portal-card-interactive p-5">
                  <Award className="h-5 w-5 text-[#4F46E5]" />
                  <h3 className="mt-3 text-sm font-semibold text-[#172033] dark:text-white">
                    Evaluation Results &amp; Marksheet
                  </h3>
                  <p className="mt-1 text-xs text-[#718096]">
                    Inspect your criterion-level evaluation marks, feedback, and complete marksheet.
                  </p>
                </Link>

                <Link href="/rubrics" className="portal-card-interactive p-5">
                  <ListChecks className="h-5 w-5 text-[#4F46E5]" />
                  <h3 className="mt-3 text-sm font-semibold text-[#172033] dark:text-white">
                    Rubrics &amp; Grading Scheme
                  </h3>
                  <p className="mt-1 text-xs text-[#718096]">
                    View read-only official rubrics, maximum marks, and weightages.
                  </p>
                </Link>

                <Link href="/rooms" className="portal-card-interactive p-5">
                  <Building2 className="h-5 w-5 text-[#4F46E5]" />
                  <h3 className="mt-3 text-sm font-semibold text-[#172033] dark:text-white">
                    Rooms &amp; Gates Directory
                  </h3>
                  <p className="mt-1 text-xs text-[#718096]">
                    Check room locations, gate access info, and availability.
                  </p>
                </Link>
              </div>
            </>
          )}

          {/* ================================================================
              4. PANEL MEMBER DASHBOARD
             ================================================================ */}
          {view === "evaluator" && data.kpis && (
            <>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
                <StatCard label="Assigned Sessions" value={data.kpis.total_sessions ?? 0} icon={ClipboardCheck} accent="indigo" />
                <StatCard label="Pending Evaluations" value={(data.kpis.pending_sheets ?? 0) + (data.kpis.draft_sheets ?? 0)} icon={UsersRound} accent="blue" />
                <StatCard label="Submitted Sheets" value={data.kpis.submitted_sheets ?? 0} icon={CheckCircle2} accent="mint" />
                <StatCard label="Locked Sheets" value={data.kpis.locked_sheets ?? 0} icon={Award} accent="lavender" />
              </div>

              <DataTable
                rows={data.assigned_sessions || []}
                rowKey={(s) => s.session_id}
                columns={[
                  { header: "Group", render: (s) => <span className="font-semibold text-[#4F46E5]">{s.group_code}</span> },
                  { header: "Project Title", render: (s) => s.group_title },
                  { header: "Stage & Rubric", render: (s) => `${s.milestone_title} (${s.rubric_name})` },
                  { header: "Room", render: (s) => s.room || "TBA" },
                  { header: "Status", render: (s) => <StatusBadge status={s.my_evaluation_status} /> },
                  {
                    header: "Action",
                    render: () => (
                      <Link href="/evaluations" className="btn-primary px-3 py-1 text-xs">
                        Evaluate Rubric →
                      </Link>
                    ),
                  },
                ]}
              />
            </>
          )}

          {/* ================================================================
              5. INDUSTRY PARTNER DASHBOARD
             ================================================================ */}
          {view === "industry" && (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <Link href="/rooms" className="portal-card-interactive p-6">
                <Building2 className="h-5 w-5 text-[#4F46E5]" />
                <h3 className="mt-3 text-sm font-semibold text-[#172033] dark:text-white">
                  Campus Rooms &amp; Gate Information
                </h3>
                <p className="mt-1 text-xs text-[#718096]">
                  View evaluation room locations and gate entry guidelines.
                </p>
              </Link>
              <Link href="/rubrics" className="portal-card-interactive p-6">
                <ListChecks className="h-5 w-5 text-[#4F46E5]" />
                <h3 className="mt-3 text-sm font-semibold text-[#172033] dark:text-white">
                  Official Evaluation Rubrics
                </h3>
                <p className="mt-1 text-xs text-[#718096]">
                  Review industry evaluation criteria and mark breakdown (read-only).
                </p>
              </Link>
              <Link href="/schemes" className="portal-card-interactive p-6">
                <Calculator className="h-5 w-5 text-[#4F46E5]" />
                <h3 className="mt-3 text-sm font-semibold text-[#172033] dark:text-white">
                  FYP Grading Scheme
                </h3>
                <p className="mt-1 text-xs text-[#718096]">
                  Inspect assessment categories and weightages (read-only).
                </p>
              </Link>
            </div>
          )}
        </div>
      )}

      <Modal
        open={Boolean(rejectTarget)}
        title={`Reject Draft Group ${rejectTarget?.code || ""}`}
        onClose={() => setRejectTarget(null)}
      >
        <form onSubmit={submitRejectDraftGroup} className="space-y-4">
          <div>
            <label className="form-label">Rejection Reason</label>
            <textarea
              required
              minLength={3}
              rows={3}
              className="form-input"
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setRejectTarget(null)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary bg-rose-600 hover:bg-rose-700">Confirm Reject</button>
          </div>
        </form>
      </Modal>
    </PortalShell>
  );
}
