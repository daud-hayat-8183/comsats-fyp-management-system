"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Search, UserPlus, XCircle } from "lucide-react";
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

interface GroupSummary {
  group_id: string;
  batch_id: string;
  group_code: string;
  group_title: string | null;
  status: string;
  members?: Array<{
    membership_id: string;
    student_id: string;
    full_name: string;
    registration_no: string;
    status: string;
  }>;
  supervisors?: Array<{
    supervisor_assignment_id: string;
    faculty_id: string;
    full_name: string;
    status: string;
  }>;
}

interface EligibleStudentItem {
  student_id: string;
  full_name: string;
  registration_no: string;
  batch_id: string;
  already_in_group: boolean;
}

interface WorkloadItem {
  faculty_id: string;
  full_name: string;
  department: string;
  employment_type: string;
  active_groups: number;
  max_capacity?: number;
  capacity_limit?: number;
}

interface ChangeReqItem {
  request_id: string;
  request_type: string;
  proposed_change?: Record<string, unknown> | string;
  reason: string;
  status: string;
  created_at?: string;
}

interface BatchRef {
  batch_id: string;
  batch_code: string;
}

export default function GroupsPage() {
  const { hasPermission, hasRole } = useAuth();
  const [groups, setGroups] = useState<GroupSummary[]>([]);
  const [batches, setBatches] = useState<BatchRef[]>([]);
  const [workload, setWorkload] = useState<WorkloadItem[]>([]);
  const [changeRequests, setChangeRequests] = useState<ChangeReqItem[]>([]);
  const [selectedGroupId, setSelectedGroupId] = useState<string>("");

  // Create draft group form (Students & Coordinators with groups:write)
  const [newBatchId, setNewBatchId] = useState("");
  const [newGroupCode, setNewGroupCode] = useState("");
  const [newGroupTitle, setNewGroupTitle] = useState("");

  // Search & Add Registered Teammates widget
  const [teammateQuery, setTeammateQuery] = useState("");
  const [eligibleStudents, setEligibleStudents] = useState<EligibleStudentItem[]>([]);
  const [searchingStudents, setSearchingStudents] = useState(false);

  // Reject Draft Group modal (Coordinator)
  const [rejectTarget, setRejectTarget] = useState<{ id: string; code: string } | null>(null);
  const [rejectReason, setRejectReason] = useState("");

  // Assign supervisor form
  const [assignFacultyId, setAssignFacultyId] = useState("");

  // Change request & resource request forms
  const [reqType, setReqType] = useState("title_change");
  const [proposedChange, setProposedChange] = useState("");
  const [reqReason, setReqReason] = useState("");
  const [resDesc, setResDesc] = useState("");
  const [resCost, setResCost] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const searchTeammates = useCallback(
    async (q: string) => {
      if (!hasPermission("groups:write")) return;
      setSearchingStudents(true);
      try {
        const params = q.trim() ? `?q=${encodeURIComponent(q.trim())}` : "";
        const res = await apiRequest<{ items: EligibleStudentItem[] }>(
          `/api/v1/groups/eligible-students${params}`
        );
        setEligibleStudents(unwrapList(res));
      } catch {
        setEligibleStudents([]);
      } finally {
        setSearchingStudents(false);
      }
    },
    [hasPermission]
  );

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [g, w, ov] = await Promise.all([
        apiRequest<{ items: GroupSummary[] } | GroupSummary[]>("/api/v1/groups").then(unwrapList),
        apiRequest<{ items: WorkloadItem[] } | WorkloadItem[]>("/api/v1/groups/faculty/workload")
          .then(unwrapList)
          .catch(() => []),
        apiRequest<{ batches: BatchRef[] }>("/api/v1/academic/overview").catch(() => ({
          batches: [],
        })),
      ]);
      setGroups(g);
      setWorkload(w);
      setBatches(ov.batches || []);
      if (ov.batches?.length && !newBatchId) setNewBatchId(ov.batches[0].batch_id);
      if (w.length && !assignFacultyId) setAssignFacultyId(w[0].faculty_id);

      const activeId =
        selectedGroupId && g.some((item) => item.group_id === selectedGroupId)
          ? selectedGroupId
          : g[0]?.group_id || "";
      setSelectedGroupId(activeId);

      if (activeId) {
        const cr = await apiRequest<{ items: ChangeReqItem[] } | ChangeReqItem[]>(
          `/api/v1/groups/${activeId}/change-requests`
        )
          .then(unwrapList)
          .catch(() => []);
        setChangeRequests(cr);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load groups.");
    } finally {
      setLoading(false);
    }
  }, [selectedGroupId, newBatchId, assignFacultyId]);

  useEffect(() => {
    void load();
  }, [load]);

  const draftGroups = groups.filter((g) => g.status === "draft");
  const selectedDraftGroup =
    draftGroups.find((g) => g.group_id === selectedGroupId) || draftGroups[0] || null;

  useEffect(() => {
    if (selectedDraftGroup && hasPermission("groups:write")) {
      void searchTeammates(teammateQuery);
    }
  }, [selectedDraftGroup?.group_id, hasPermission, searchTeammates]); // eslint-disable-line react-hooks/exhaustive-deps

  const createGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const created = await apiRequest<{ group_id: string; group_code: string }>("/api/v1/groups", {
        method: "POST",
        body: {
          batch_id: newBatchId,
          group_code: newGroupCode.trim(),
          group_title: newGroupTitle.trim(),
        },
      });
      setNewGroupCode("");
      setNewGroupTitle("");
      setSelectedGroupId(created.group_id);
      setNotice(
        `Draft group ${created.group_code} created! Now search and add 1–3 registered teammates below so your group has 2–4 members for Coordinator approval.`
      );
      await load();
      await searchTeammates("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create group.");
    }
  };

  const addTeammateToDraft = async (student: EligibleStudentItem) => {
    if (!selectedDraftGroup) return;
    setError(null);
    try {
      await apiRequest(`/api/v1/groups/${selectedDraftGroup.group_id}/members`, {
        method: "POST",
        body: {
          student_id: student.student_id,
          approve_immediately: hasPermission("groups:admin"),
        },
      });
      setNotice(
        `Added ${student.full_name} (${student.registration_no}) to ${selectedDraftGroup.group_code}.`
      );
      await load();
      await searchTeammates(teammateQuery);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not add teammate.");
    }
  };

  const finalizeGroup = async (groupId: string, code: string) => {
    setError(null);
    try {
      await apiRequest(`/api/v1/groups/${groupId}/finalize`, { method: "POST" });
      setNotice(`Group ${code} approved and activated (2–4 member constraint verified by PostgreSQL).`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Group approval blocked.");
    }
  };

  const rejectDraftGroup = async (e: React.FormEvent) => {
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

  const assignSupervisor = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedGroupId || !assignFacultyId) return;
    setError(null);
    try {
      await apiRequest(`/api/v1/groups/${selectedGroupId}/supervisors`, {
        method: "POST",
        body: { faculty_id: assignFacultyId, assignment_role: "primary" },
      });
      setNotice("Full-time DMS supervisor assigned (≤4 active load constraint verified).");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Supervisor assignment rejected.");
    }
  };

  const submitChangeRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedGroupId) return;
    setError(null);
    try {
      await apiRequest(`/api/v1/groups/${selectedGroupId}/change-requests`, {
        method: "POST",
        body: {
          request_type: reqType,
          proposed_change: { details: proposedChange.trim() },
          reason: reqReason.trim(),
        },
      });
      setProposedChange("");
      setReqReason("");
      setNotice("Formal post-finalization change request submitted.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not submit change request.");
    }
  };

  const decideChangeRequest = async (requestId: string, decision: "approved" | "rejected") => {
    setError(null);
    const capacity = hasRole("fyp_coordinator")
      ? "coordinator"
      : hasRole("hod_committee_approver")
        ? "hod"
        : "supervisor";
    try {
      await apiRequest(`/api/v1/groups/change-requests/${requestId}/approvals`, {
        method: "POST",
        body: {
          approval_capacity: capacity,
          decision,
          reason: `Reviewed as ${capacity}`,
          finalize_request: capacity !== "supervisor",
        },
      });
      setNotice(`Change request ${decision}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not record approval.");
    }
  };

  const submitResourceRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedGroupId) return;
    setError(null);
    try {
      await apiRequest(`/api/v1/groups/${selectedGroupId}/resource-requests`, {
        method: "POST",
        body: {
          description: resDesc.trim(),
          estimated_cost: resCost ? Number(resCost) : null,
          currency_code: "PKR",
        },
      });
      setResDesc("");
      setResCost("");
      setNotice("Hardware/software resource request recorded.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not submit resource request.");
    }
  };

  // Students who have no group yet OR Coordinators can create draft groups
  const canShowCreateGroup =
    hasPermission("groups:write") && (hasPermission("groups:admin") || groups.length === 0);

  return (
    <PortalShell>
      <PageHeader
        title="FYP Groups, Teammate Formation & DMS Supervision"
        subtitle="Student-led 2–4 member group formation, privacy-safe registered classmate search, coordinator approval/rejection, and full-time DMS faculty supervision (≤4 active groups)."
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-8">
          {/* 1. Authorized Groups Table with Coordinator Approve / Reject */}
          <section className="space-y-3">
            <h2 className="text-base font-semibold text-[#172033] dark:text-white">
              {hasPermission("groups:admin")
                ? `Cohort FYP Groups (${groups.length})`
                : `My Authorized Groups (${groups.length})`}
            </h2>
            <DataTable
              rows={groups}
              rowKey={(g) => g.group_id}
              emptyTitle="No FYP group assigned yet"
              emptyDescription="Use the Create Draft FYP Group form below to form a 2–4 member team and invite registered classmates."
              columns={[
                {
                  header: "Code",
                  render: (g) => <span className="font-semibold text-[#4F46E5] dark:text-indigo-300">{g.group_code}</span>,
                },
                {
                  header: "Title & Team Roster",
                  render: (g) => (
                    <div>
                      <p className="font-medium text-[#172033] dark:text-white">
                        {g.group_title || "Untitled"}
                      </p>
                      {g.members && g.members.length > 0 && (
                        <p className="mt-0.5 text-xs text-[#718096]">
                          {g.members
                            .map((m) => `${m.full_name} (${m.registration_no})`)
                            .join(", ")}
                        </p>
                      )}
                    </div>
                  ),
                },
                { header: "Members", render: (g) => `${g.members?.length ?? 0} / 4` },
                {
                  header: "DMS Supervisor",
                  render: (g) => g.supervisors?.[0]?.full_name || "Unassigned",
                },
                { header: "Status", render: (g) => <StatusBadge status={g.status} /> },
                {
                  header: "Governance",
                  render: (g) =>
                    hasPermission("groups:admin") && g.status === "draft" ? (
                      <div className="flex flex-wrap gap-1.5">
                        <button
                          type="button"
                          onClick={() => void finalizeGroup(g.group_id, g.group_code)}
                          className="btn-primary px-2.5 py-1 text-xs"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Approve (2–4)
                        </button>
                        <button
                          type="button"
                          onClick={() => setRejectTarget({ id: g.group_id, code: g.group_code })}
                          className="btn-secondary px-2.5 py-1 text-xs text-rose-700 hover:border-rose-300 dark:text-rose-300"
                        >
                          <XCircle className="h-3.5 w-3.5" />
                          Reject
                        </button>
                      </div>
                    ) : (
                      <span className="text-xs text-slate-400">—</span>
                    ),
                },
              ]}
            />
          </section>

          {/* 2. Create Draft Group (Students & Coordinators) + Search & Add Teammates */}
          {(canShowCreateGroup || selectedDraftGroup || hasPermission("groups:admin")) && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              {canShowCreateGroup && batches.length > 0 && (
                <section className="portal-card p-6">
                  <div className="mb-3 flex items-center gap-2">
                    <UserPlus className="h-4 w-4 text-[#4F46E5]" />
                    <h3 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                      Create Draft FYP Group
                    </h3>
                  </div>
                  <p className="mb-3 text-xs text-[#718096]">
                    Creates a draft group (adding you automatically if you are a student). Add 1–3
                    registered classmates to reach the 2–4 member requirement for Coordinator approval.
                  </p>
                  <form onSubmit={createGroup} className="space-y-3">
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <div>
                        <label className="form-label">Batch</label>
                        <select
                          className="form-input"
                          value={newBatchId}
                          onChange={(e) => setNewBatchId(e.target.value)}
                        >
                          {batches.map((b) => (
                            <option key={b.batch_id} value={b.batch_id}>
                              {b.batch_code}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="form-label">Proposed Group Code</label>
                        <input
                          required
                          placeholder="e.g. DEMO-FA23-10"
                          className="form-input"
                          value={newGroupCode}
                          onChange={(e) => setNewGroupCode(e.target.value)}
                        />
                      </div>
                    </div>
                    <div>
                      <label className="form-label">Proposed Capstone Project Title</label>
                      <input
                        required
                        minLength={5}
                        placeholder="e.g. Real-Time Supply Chain Fraud & Margin Analytics"
                        className="form-input"
                        value={newGroupTitle}
                        onChange={(e) => setNewGroupTitle(e.target.value)}
                      />
                    </div>
                    <button type="submit" className="btn-primary">
                      Create Draft Group
                    </button>
                  </form>
                </section>
              )}

              {/* Search & Add Registered Teammates Widget */}
              {selectedDraftGroup && hasPermission("groups:write") && (
                <section className="portal-card p-6">
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <h3 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                      Search &amp; Add Registered Teammates
                    </h3>
                    <StatusBadge
                      status="draft"
                      label={`${selectedDraftGroup.group_code} (${selectedDraftGroup.members?.length ?? 0}/4)`}
                    />
                  </div>
                  <p className="mb-3 text-xs text-[#718096]">
                    Search registered BS-BDA students by <strong>Registration No</strong>,{" "}
                    <strong>Full Name</strong>, or <strong>Phone</strong>.
                  </p>

                  {draftGroups.length > 1 && (
                    <div className="mb-3">
                      <label className="form-label">Target Draft Group</label>
                      <select
                        className="form-input text-xs"
                        value={selectedDraftGroup.group_id}
                        onChange={(e) => setSelectedGroupId(e.target.value)}
                      >
                        {draftGroups.map((dg) => (
                          <option key={dg.group_id} value={dg.group_id}>
                            {dg.group_code} — {dg.group_title}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}

                  <div className="flex gap-2">
                    <div className="relative flex-1">
                      <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[#94A3B8]" />
                      <input
                        className="form-input pl-9 text-xs"
                        value={teammateQuery}
                        onChange={(e) => {
                          setTeammateQuery(e.target.value);
                          void searchTeammates(e.target.value);
                        }}
                        placeholder="Type DEMO-FA23-BBD-006, name, or phone..."
                      />
                    </div>
                    <button
                      type="button"
                      onClick={() => void searchTeammates(teammateQuery)}
                      className="btn-secondary px-3 text-xs"
                    >
                      {searchingStudents ? "..." : "Find"}
                    </button>
                  </div>

                  <div className="mt-3 max-h-52 space-y-2 overflow-y-auto">
                    {eligibleStudents.length === 0 ? (
                      <p className="py-4 text-center text-xs text-[#94A3B8]">
                        No matching registered students found.
                      </p>
                    ) : (
                      eligibleStudents.slice(0, 8).map((stu) => (
                        <div
                          key={stu.student_id}
                          className="flex items-center justify-between gap-2 rounded-xl border border-[#E8ECF3] bg-[#F5F7FB]/60 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900/50"
                        >
                          <div>
                            <p className="font-semibold text-[#172033] dark:text-white">
                              {stu.full_name}
                            </p>
                            <p className="text-[11px] text-[#718096]">{stu.registration_no}</p>
                          </div>
                          {stu.already_in_group ? (
                            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] text-[#718096] dark:bg-slate-800">
                              Already Grouped
                            </span>
                          ) : (selectedDraftGroup.members?.length ?? 0) >= 4 ? (
                            <span className="text-[11px] text-amber-700">Max 4 Reached</span>
                          ) : (
                            <button
                              type="button"
                              onClick={() => void addTeammateToDraft(stu)}
                              className="btn-primary px-2.5 py-1 text-xs"
                            >
                              + Add Teammate
                            </button>
                          )}
                        </div>
                      ))
                    )}
                  </div>
                </section>
              )}

              {/* Coordinator Supervisor Assignment */}
              {hasPermission("groups:admin") && workload.length > 0 && groups.length > 0 && (
                <section className="portal-card p-6">
                  <h3 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                    Assign Full-Time DMS Supervisor (Cap ≤ 4)
                  </h3>
                  <form onSubmit={assignSupervisor} className="mt-3 space-y-3">
                    <div>
                      <label className="form-label">Target Group</label>
                      <select
                        className="form-input"
                        value={selectedGroupId}
                        onChange={(e) => setSelectedGroupId(e.target.value)}
                      >
                        {groups.map((g) => (
                          <option key={g.group_id} value={g.group_id}>
                            {g.group_code} — {g.group_title}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="form-label">Verified DMS Faculty Member</label>
                      <select
                        className="form-input"
                        value={assignFacultyId}
                        onChange={(e) => setAssignFacultyId(e.target.value)}
                      >
                        {workload.map((w) => (
                          <option key={w.faculty_id} value={w.faculty_id}>
                            {w.full_name} ({w.employment_type} · {w.active_groups}/
                            {w.capacity_limit ?? w.max_capacity ?? 4})
                          </option>
                        ))}
                      </select>
                    </div>
                    <button type="submit" className="btn-primary">
                      Assign Primary Supervisor
                    </button>
                  </form>
                </section>
              )}
            </div>
          )}

          {/* 3. DMS Faculty Supervision Workload */}
          {workload.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-base font-semibold text-[#172033] dark:text-white">
                DMS Faculty Supervision Workload (Handbook Cap ≤ 4)
              </h2>
              <DataTable
                rows={workload}
                rowKey={(w) => w.faculty_id}
                columns={[
                  {
                    header: "Faculty Member",
                    render: (w) => <span className="font-medium">{w.full_name}</span>,
                  },
                  { header: "Department", render: (w) => w.department },
                  {
                    header: "Employment",
                    render: (w) => (
                      <StatusBadge
                        status={w.employment_type === "full_time" ? "active" : "draft"}
                        label={w.employment_type}
                      />
                    ),
                  },
                  {
                    header: "Active Load",
                    render: (w) => {
                      const cap = w.capacity_limit ?? w.max_capacity ?? 4;
                      return (
                        <span className={w.active_groups >= cap ? "font-semibold text-rose-700" : "font-semibold"}>
                          {w.active_groups} / {cap}
                        </span>
                      );
                    },
                  },
                ]}
              />
            </section>
          )}

          {/* 4. Post-Finalization Change Requests & Resource Requests */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {hasPermission("change_requests:submit") && groups.length > 0 && (
              <section className="portal-card p-6">
                <h3 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                  Submit Formal Group Change Request
                </h3>
                <form onSubmit={submitChangeRequest} className="mt-3 space-y-3">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="form-label">Group</label>
                      <select
                        className="form-input"
                        value={selectedGroupId}
                        onChange={(e) => setSelectedGroupId(e.target.value)}
                      >
                        {groups.map((g) => (
                          <option key={g.group_id} value={g.group_id}>
                            {g.group_code}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="form-label">Request Type</label>
                      <select
                        className="form-input"
                        value={reqType}
                        onChange={(e) => setReqType(e.target.value)}
                      >
                        <option value="title_change">Title Change</option>
                        <option value="idea_change">Idea Change</option>
                        <option value="member_add">Add Member</option>
                        <option value="member_remove">Remove Member</option>
                        <option value="supervisor_change">Supervisor Change</option>
                      </select>
                    </div>
                  </div>
                  <div>
                    <label className="form-label">Proposed Change Details</label>
                    <input
                      required
                      minLength={5}
                      className="form-input"
                      value={proposedChange}
                      onChange={(e) => setProposedChange(e.target.value)}
                      placeholder="Exact new title, scope adjustment, or membership change"
                    />
                  </div>
                  <div>
                    <label className="form-label">Academic Justification</label>
                    <textarea
                      required
                      minLength={5}
                      rows={2}
                      className="form-input"
                      value={reqReason}
                      onChange={(e) => setReqReason(e.target.value)}
                    />
                  </div>
                  <button type="submit" className="btn-primary">
                    Submit Change Request
                  </button>
                </form>
              </section>
            )}

            {hasPermission("resource_requests:submit") && groups.length > 0 && (
              <section className="portal-card p-6">
                <h3 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                  Submit Hardware / Software Resource Request
                </h3>
                <form onSubmit={submitResourceRequest} className="mt-3 space-y-3">
                  <div>
                    <label className="form-label">Required Dataset, Cloud Credit, or Hardware</label>
                    <textarea
                      required
                      minLength={5}
                      rows={2}
                      className="form-input"
                      value={resDesc}
                      onChange={(e) => setResDesc(e.target.value)}
                      placeholder="Describe required software licenses, dataset access, or compute resources"
                    />
                  </div>
                  <div>
                    <label className="form-label">Estimated Cost (PKR, Optional)</label>
                    <input
                      type="number"
                      min={0}
                      className="form-input"
                      value={resCost}
                      onChange={(e) => setResCost(e.target.value)}
                    />
                  </div>
                  <button type="submit" className="btn-secondary">
                    Submit Resource Request
                  </button>
                </form>
              </section>
            )}
          </div>

          {changeRequests.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-base font-semibold text-[#172033] dark:text-white">
                Change Request History ({changeRequests.length})
              </h2>
              <DataTable
                rows={changeRequests}
                rowKey={(r) => r.request_id}
                columns={[
                  { header: "Type", render: (r) => r.request_type.replace(/_/g, " ") },
                  {
                    header: "Proposed Change",
                    render: (r) =>
                      typeof r.proposed_change === "string"
                        ? r.proposed_change
                        : r.proposed_change
                          ? JSON.stringify(r.proposed_change)
                          : "—",
                  },
                  { header: "Reason", render: (r) => r.reason },
                  { header: "Status", render: (r) => <StatusBadge status={r.status} /> },
                  {
                    header: "Review",
                    render: (r) =>
                      hasPermission("change_requests:approve") &&
                      (r.status === "submitted" || r.status === "under_review") ? (
                        <div className="flex gap-1.5">
                          <button
                            type="button"
                            onClick={() => void decideChangeRequest(r.request_id, "approved")}
                            className="btn-primary px-2 py-1 text-xs"
                          >
                            Approve
                          </button>
                          <button
                            type="button"
                            onClick={() => void decideChangeRequest(r.request_id, "rejected")}
                            className="btn-secondary px-2 py-1 text-xs"
                          >
                            Reject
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
        </div>
      )}

      {/* Coordinator Reject Draft Group Modal */}
      <Modal
        open={Boolean(rejectTarget)}
        title={`Reject Draft Group ${rejectTarget?.code || ""}`}
        onClose={() => setRejectTarget(null)}
      >
        <form onSubmit={rejectDraftGroup} className="space-y-4">
          <p className="text-xs text-[#718096]">
            Rejecting dissolves this draft group, records your reason in the append-only audit log,
            and frees all students in the draft so they can form or join another group.
          </p>
          <div>
            <label className="form-label">Rejection Reason</label>
            <textarea
              required
              minLength={3}
              rows={3}
              className="form-input"
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              placeholder="Explain why this draft group or topic is being returned..."
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setRejectTarget(null)} className="btn-secondary">
              Cancel
            </button>
            <button type="submit" className="btn-primary bg-rose-600 hover:bg-rose-700">
              Confirm Reject
            </button>
          </div>
        </form>
      </Modal>
    </PortalShell>
  );
}
