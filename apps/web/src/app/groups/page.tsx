"use client";

import React, { useCallback, useEffect, useState } from "react";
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

interface GroupSummary {
  group_id: string;
  batch_id: string;
  group_code: string;
  group_title: string | null;
  status: string;
  members?: Array<{ membership_id: string; full_name: string; registration_no: string; status: string }>;
  supervisors?: Array<{ supervisor_assignment_id: string; faculty_id: string; full_name: string; status: string }>;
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
  proposed_change?: string;
  reason: string;
  status: string;
  created_at: string;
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

  // Create draft group form
  const [newBatchId, setNewBatchId] = useState("");
  const [newGroupCode, setNewGroupCode] = useState("");
  const [newGroupTitle, setNewGroupTitle] = useState("");

  // Assign supervisor form
  const [assignFacultyId, setAssignFacultyId] = useState("");

  // Change request form
  const [reqType, setReqType] = useState("title_change");
  const [proposedChange, setProposedChange] = useState("");
  const [reqReason, setReqReason] = useState("");

  // Resource request form
  const [resDesc, setResDesc] = useState("");
  const [resCost, setResCost] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [g, w, ov] = await Promise.all([
        apiRequest<{ items: GroupSummary[] } | GroupSummary[]>("/api/v1/groups").then(unwrapList),
        apiRequest<{ items: WorkloadItem[] } | WorkloadItem[]>("/api/v1/groups/faculty/workload")
          .then(unwrapList)
          .catch(() => []),
        apiRequest<{ batches: BatchRef[] }>("/api/v1/academic/overview").catch(() => ({ batches: [] })),
      ]);
      setGroups(g);
      setWorkload(w);
      setBatches(ov.batches || []);
      if (ov.batches?.length && !newBatchId) setNewBatchId(ov.batches[0].batch_id);
      if (w.length && !assignFacultyId) setAssignFacultyId(w[0].faculty_id);

      const firstId = selectedGroupId || g[0]?.group_id || "";
      if (firstId && !selectedGroupId) setSelectedGroupId(firstId);
      if (firstId) {
        const cr = await apiRequest<{ items: ChangeReqItem[] } | ChangeReqItem[]>(
          `/api/v1/groups/${firstId}/change-requests`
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

  const createGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await apiRequest("/api/v1/groups", {
        method: "POST",
        body: {
          batch_id: newBatchId,
          group_code: newGroupCode.trim(),
          group_title: newGroupTitle.trim(),
        },
      });
      setNewGroupCode("");
      setNewGroupTitle("");
      setNotice("Draft FYP group created. Add 2–4 members before finalizing.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create group.");
    }
  };

  const finalizeGroup = async (groupId: string) => {
    setError(null);
    try {
      await apiRequest(`/api/v1/groups/${groupId}/finalize`, { method: "POST" });
      setNotice("Group finalized (2–4 member constraint verified by PostgreSQL).");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Group finalization blocked.");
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
          proposed_change: proposedChange.trim(),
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

  return (
    <PortalShell>
      <PageHeader
        title="FYP Groups & DMS Supervision"
        subtitle="Strict 2–4 member group bounds, full-time DMS faculty supervision (≤4 active groups), resource requests, and audited post-finalization change requests."
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-8">
          <section className="space-y-3">
            <h2 className="text-base font-semibold text-navy-900 dark:text-white">
              Authorized Groups ({groups.length})
            </h2>
            <DataTable
              rows={groups}
              rowKey={(g) => g.group_id}
              columns={[
                { header: "Code", render: (g) => <span className="font-semibold">{g.group_code}</span> },
                {
                  header: "Title & Roster",
                  render: (g) => (
                    <div>
                      <p className="font-medium">{g.group_title || "Untitled"}</p>
                      {g.members && g.members.length > 0 && (
                        <p className="mt-0.5 text-xs text-slate-500">
                          {g.members.map((m) => m.full_name).join(", ")}
                        </p>
                      )}
                    </div>
                  ),
                },
                { header: "Members", render: (g) => `${g.members?.length ?? 0} / 4` },
                { header: "Supervisor", render: (g) => g.supervisors?.[0]?.full_name || "Unassigned" },
                { header: "Status", render: (g) => <StatusBadge status={g.status} /> },
                {
                  header: "Action",
                  render: (g) =>
                    hasPermission("groups:admin") && g.status === "draft" ? (
                      <button type="button" onClick={() => void finalizeGroup(g.group_id)} className="btn-primary px-2.5 py-1 text-xs">
                        Finalize (2–4)
                      </button>
                    ) : (
                      <span className="text-xs text-slate-400">—</span>
                    ),
                },
              ]}
            />
          </section>

          {/* Coordinator Group Creation & DMS Supervisor Assignment */}
          {hasPermission("groups:admin") && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <section className="portal-card p-5">
                <h3 className="text-sm font-semibold text-navy-900 dark:text-white">
                  Create Draft FYP Group
                </h3>
                <form onSubmit={createGroup} className="mt-3 space-y-3">
                  <div>
                    <label className="form-label">Batch</label>
                    <select className="form-input" value={newBatchId} onChange={(e) => setNewBatchId(e.target.value)}>
                      {batches.map((b) => (
                        <option key={b.batch_id} value={b.batch_id}>
                          {b.batch_code}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="form-label">Group Code</label>
                    <input required placeholder="e.g. DEMO-FA23-03" className="form-input" value={newGroupCode} onChange={(e) => setNewGroupCode(e.target.value)} />
                  </div>
                  <div>
                    <label className="form-label">Working Project Title</label>
                    <input required minLength={5} className="form-input" value={newGroupTitle} onChange={(e) => setNewGroupTitle(e.target.value)} />
                  </div>
                  <button type="submit" className="btn-primary">
                    Create Draft Group
                  </button>
                </form>
              </section>

              {workload.length > 0 && groups.length > 0 && (
                <section className="portal-card p-5">
                  <h3 className="text-sm font-semibold text-navy-900 dark:text-white">
                    Assign Full-Time DMS Supervisor (Cap ≤ 4)
                  </h3>
                  <form onSubmit={assignSupervisor} className="mt-3 space-y-3">
                    <div>
                      <label className="form-label">Target Group</label>
                      <select className="form-input" value={selectedGroupId} onChange={(e) => setSelectedGroupId(e.target.value)}>
                        {groups.map((g) => (
                          <option key={g.group_id} value={g.group_id}>
                            {g.group_code}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="form-label">DMS Faculty Member</label>
                      <select className="form-input" value={assignFacultyId} onChange={(e) => setAssignFacultyId(e.target.value)}>
                        {workload.map((w) => (
                          <option key={w.faculty_id} value={w.faculty_id}>
                            {w.full_name} ({w.employment_type} · {w.active_groups}/{w.capacity_limit ?? w.max_capacity ?? 4})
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

          {workload.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-base font-semibold text-navy-900 dark:text-white">
                Faculty Supervision Workload (DMS Cap ≤ 4)
              </h2>
              <DataTable
                rows={workload}
                rowKey={(w) => w.faculty_id}
                columns={[
                  { header: "Faculty Member", render: (w) => <span className="font-medium">{w.full_name}</span> },
                  { header: "Department", render: (w) => w.department },
                  {
                    header: "Employment",
                    render: (w) => (
                      <StatusBadge status={w.employment_type === "full_time" ? "active" : "draft"} label={w.employment_type} />
                    ),
                  },
                  {
                    header: "Active Load",
                    render: (w) => {
                      const cap = w.capacity_limit ?? w.max_capacity ?? 4;
                      return (
                        <span className={w.active_groups >= cap ? "font-semibold text-rose-700" : ""}>
                          {w.active_groups} / {cap}
                        </span>
                      );
                    },
                  },
                ]}
              />
            </section>
          )}

          {/* Change Requests & Resource Requests */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {hasPermission("change_requests:submit") && groups.length > 0 && (
              <section className="portal-card p-5">
                <h3 className="text-sm font-semibold text-navy-900 dark:text-white">
                  Submit Formal Group Change Request
                </h3>
                <form onSubmit={submitChangeRequest} className="mt-3 space-y-3">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="form-label">Group</label>
                      <select className="form-input" value={selectedGroupId} onChange={(e) => setSelectedGroupId(e.target.value)}>
                        {groups.map((g) => (
                          <option key={g.group_id} value={g.group_id}>
                            {g.group_code}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="form-label">Request Type</label>
                      <select className="form-input" value={reqType} onChange={(e) => setReqType(e.target.value)}>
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
              <section className="portal-card p-5">
                <h3 className="text-sm font-semibold text-navy-900 dark:text-white">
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
                    <input type="number" min={0} className="form-input" value={resCost} onChange={(e) => setResCost(e.target.value)} />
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
              <h2 className="text-base font-semibold text-navy-900 dark:text-white">
                Change Request History ({changeRequests.length})
              </h2>
              <DataTable
                rows={changeRequests}
                rowKey={(r) => r.request_id}
                columns={[
                  { header: "Type", render: (r) => r.request_type.replace(/_/g, " ") },
                  { header: "Proposed Change", render: (r) => r.proposed_change || "—" },
                  { header: "Reason", render: (r) => r.reason },
                  { header: "Status", render: (r) => <StatusBadge status={r.status} /> },
                  {
                    header: "Review",
                    render: (r) =>
                      hasPermission("change_requests:approve") &&
                      (r.status === "submitted" || r.status === "under_review") ? (
                        <div className="flex gap-1.5">
                          <button type="button" onClick={() => void decideChangeRequest(r.request_id, "approved")} className="btn-primary px-2 py-1 text-xs">
                            Approve
                          </button>
                          <button type="button" onClick={() => void decideChangeRequest(r.request_id, "rejected")} className="btn-secondary px-2 py-1 text-xs">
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
    </PortalShell>
  );
}
