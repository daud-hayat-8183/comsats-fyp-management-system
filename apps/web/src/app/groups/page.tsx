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
  capacity_limit?: number;
}

interface BatchRef {
  batch_id: string;
  batch_code: string;
}

export default function GroupsPage() {
  const { hasPermission } = useAuth();
  const [groups, setGroups] = useState<GroupSummary[]>([]);
  const [batches, setBatches] = useState<BatchRef[]>([]);
  const [workload, setWorkload] = useState<WorkloadItem[]>([]);
  const [selectedGroupId, setSelectedGroupId] = useState("");

  // Create draft group
  const [newBatchId, setNewBatchId] = useState("");
  const [newGroupCode, setNewGroupCode] = useState("");
  const [newGroupTitle, setNewGroupTitle] = useState("");

  // Search & Add Teammates
  const [teammateQuery, setTeammateQuery] = useState("");
  const [eligibleStudents, setEligibleStudents] = useState<EligibleStudentItem[]>([]);

  // Coordinator reject & supervisor assign
  const [rejectTarget, setRejectTarget] = useState<{ id: string; code: string } | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [assignFacultyId, setAssignFacultyId] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const searchTeammates = useCallback(
    async (q: string) => {
      if (!hasPermission("groups:write")) return;
      try {
        const params = q.trim() ? `?q=${encodeURIComponent(q.trim())}` : "";
        const res = await apiRequest<{ items: EligibleStudentItem[] }>(
          `/api/v1/groups/eligible-students${params}`
        );
        setEligibleStudents(unwrapList(res));
      } catch {
        setEligibleStudents([]);
      }
    },
    [hasPermission]
  );

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [g, w, ov] = await Promise.all([
        apiRequest<{ items: GroupSummary[] }>("/api/v1/groups").then(unwrapList),
        hasPermission("groups:admin")
          ? apiRequest<{ items: WorkloadItem[] }>("/api/v1/groups/faculty/workload")
              .then(unwrapList)
              .catch(() => [])
          : Promise.resolve([]),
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
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load groups.");
    } finally {
      setLoading(false);
    }
  }, [hasPermission, selectedGroupId, newBatchId, assignFacultyId]);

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
      setNotice(`Draft group ${created.group_code} created! Add 1–3 registered teammates below.`);
      await load();
      await searchTeammates("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create group.");
    }
  };

  const addTeammate = async (stu: EligibleStudentItem) => {
    if (!selectedDraftGroup) return;
    setError(null);
    try {
      await apiRequest(`/api/v1/groups/${selectedDraftGroup.group_id}/members`, {
        method: "POST",
        body: { student_id: stu.student_id, approve_immediately: hasPermission("groups:admin") },
      });
      setNotice(`Added ${stu.full_name} (${stu.registration_no}) to ${selectedDraftGroup.group_code}.`);
      await load();
      await searchTeammates(teammateQuery);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not add teammate.");
    }
  };

  const approveGroup = async (groupId: string, code: string) => {
    setError(null);
    try {
      await apiRequest(`/api/v1/groups/${groupId}/finalize`, { method: "POST" });
      setNotice(`Group ${code} approved and activated.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Approval failed (requires 2–4 members).");
    }
  };

  const rejectGroup = async (e: React.FormEvent) => {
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

  const assignSupervisor = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedGroupId || !assignFacultyId) return;
    setError(null);
    try {
      await apiRequest(`/api/v1/groups/${selectedGroupId}/supervisors`, {
        method: "POST",
        body: { faculty_id: assignFacultyId, assignment_role: "primary" },
      });
      setNotice("Supervisor assigned cleanly.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Supervisor assignment rejected.");
    }
  };

  const canCreateGroup =
    hasPermission("groups:write") && (hasPermission("groups:admin") || groups.length === 0);

  return (
    <PortalShell>
      <PageHeader
        title="Group Management"
        subtitle="Create FYP groups (2–4 members), add registered classmates without duplicate membership, and manage supervisor assignments."
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-8">
          <DataTable
            rows={groups}
            rowKey={(g) => g.group_id}
            emptyTitle="No FYP group created yet"
            emptyDescription="Use the Create Group form below to form your 2–4 member FYP team."
            columns={[
              {
                header: "Group ID",
                render: (g) => <span className="font-semibold text-[#4F46E5]">{g.group_code}</span>,
              },
              {
                header: "Group / Project Title & Members",
                render: (g) => (
                  <div>
                    <p className="font-semibold text-[#172033] dark:text-white">{g.group_title || "Untitled"}</p>
                    <p className="mt-0.5 text-xs text-[#718096]">
                      {(g.members || []).map((m) => `${m.full_name} (${m.registration_no})`).join(", ") || "No members"}
                    </p>
                  </div>
                ),
              },
              { header: "Size", render: (g) => `${g.members?.length ?? 0} / 4` },
              { header: "Supervisor", render: (g) => g.supervisors?.[0]?.full_name || "Unassigned" },
              { header: "Status", render: (g) => <StatusBadge status={g.status} /> },
              ...(hasPermission("groups:admin")
                ? [
                    {
                      header: "Action",
                      render: (g: GroupSummary) =>
                        g.status === "draft" ? (
                          <div className="flex gap-1.5">
                            <button
                              type="button"
                              onClick={() => void approveGroup(g.group_id, g.group_code)}
                              className="btn-primary px-2.5 py-1 text-xs"
                            >
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              Approve
                            </button>
                            <button
                              type="button"
                              onClick={() => setRejectTarget({ id: g.group_id, code: g.group_code })}
                              className="btn-secondary px-2.5 py-1 text-xs text-rose-700"
                            >
                              <XCircle className="h-3.5 w-3.5" />
                              Reject
                            </button>
                          </div>
                        ) : (
                          <span className="text-xs text-slate-400">—</span>
                        ),
                    },
                  ]
                : []),
            ]}
          />

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {canCreateGroup && batches.length > 0 && (
              <section id="create" className="portal-card p-6">
                <div className="mb-3 flex items-center gap-2">
                  <UserPlus className="h-4 w-4 text-[#4F46E5]" />
                  <h2 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                    Create FYP Group
                  </h2>
                </div>
                <form onSubmit={createGroup} className="space-y-3">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="form-label">Batch</label>
                      <select className="form-input" value={newBatchId} onChange={(e) => setNewBatchId(e.target.value)}>
                        {batches.map((b) => (
                          <option key={b.batch_id} value={b.batch_id}>{b.batch_code}</option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="form-label">Group ID / Code</label>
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
                    <label className="form-label">Group / Project Title</label>
                    <input
                      required
                      minLength={5}
                      placeholder="Enter proposed FYP title"
                      className="form-input"
                      value={newGroupTitle}
                      onChange={(e) => setNewGroupTitle(e.target.value)}
                    />
                  </div>
                  <button type="submit" className="btn-primary">Create Group</button>
                </form>
              </section>
            )}

            {selectedDraftGroup && hasPermission("groups:write") && (
              <section className="portal-card p-6">
                <div className="mb-2 flex items-center justify-between">
                  <h2 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                    Add Registered Group Members
                  </h2>
                  <StatusBadge
                    status="draft"
                    label={`${selectedDraftGroup.group_code} (${selectedDraftGroup.members?.length ?? 0}/4)`}
                  />
                </div>
                <div className="relative mt-3">
                  <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[#94A3B8]" />
                  <input
                    className="form-input pl-9 text-xs"
                    value={teammateQuery}
                    onChange={(e) => {
                      setTeammateQuery(e.target.value);
                      void searchTeammates(e.target.value);
                    }}
                    placeholder="Search registered students by Reg No or Name..."
                  />
                </div>
                <div className="mt-3 max-h-52 space-y-2 overflow-y-auto">
                  {eligibleStudents.slice(0, 8).map((stu) => (
                    <div
                      key={stu.student_id}
                      className="flex items-center justify-between rounded-xl border border-[#E8ECF3] bg-[#F5F7FB]/60 px-3 py-2 text-xs dark:border-slate-800"
                    >
                      <div>
                        <p className="font-semibold text-[#172033] dark:text-white">{stu.full_name}</p>
                        <p className="text-[11px] text-[#718096]">{stu.registration_no}</p>
                      </div>
                      {stu.already_in_group ? (
                        <span className="text-[11px] text-[#718096]">Already in Group</span>
                      ) : (
                        <button
                          type="button"
                          onClick={() => void addTeammate(stu)}
                          className="btn-primary px-2.5 py-1 text-xs"
                        >
                          + Add
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </section>
            )}

            {hasPermission("groups:admin") && workload.length > 0 && groups.length > 0 && (
              <section className="portal-card p-6">
                <h2 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                  Assign Primary Supervisor (Cap ≤ 4)
                </h2>
                <form onSubmit={assignSupervisor} className="mt-3 space-y-3">
                  <div>
                    <label className="form-label">Target Group</label>
                    <select className="form-input" value={selectedGroupId} onChange={(e) => setSelectedGroupId(e.target.value)}>
                      {groups.map((g) => (
                        <option key={g.group_id} value={g.group_id}>{g.group_code} — {g.group_title}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="form-label">Supervisor</label>
                    <select className="form-input" value={assignFacultyId} onChange={(e) => setAssignFacultyId(e.target.value)}>
                      {workload.map((w) => (
                        <option key={w.faculty_id} value={w.faculty_id}>
                          {w.full_name} ({w.active_groups}/{w.capacity_limit ?? 4})
                        </option>
                      ))}
                    </select>
                  </div>
                  <button type="submit" className="btn-primary">Assign Supervisor</button>
                </form>
              </section>
            )}
          </div>
        </div>
      )}

      <Modal
        open={Boolean(rejectTarget)}
        title={`Reject Draft Group ${rejectTarget?.code || ""}`}
        onClose={() => setRejectTarget(null)}
      >
        <form onSubmit={rejectGroup} className="space-y-4">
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
