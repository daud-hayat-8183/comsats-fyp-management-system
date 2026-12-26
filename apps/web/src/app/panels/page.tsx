"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Plus, UsersRound } from "lucide-react";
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

interface AssignmentRow {
  panel_assignment_id: string;
  group_id: string;
  group_code: string;
  group_title: string;
  panel_id: string;
  panel_name: string;
  panel_type: string;
  panel_members: Array<{ user_id: string; full_name: string; member_role: string }>;
  stage_code: string;
  stage_title: string;
  phase: string;
  room: string | null;
  scheduled_at: string | null;
  assigned_at: string;
  status: string;
}

interface StageOption {
  milestone_type_id: string;
  milestone_code: string;
  phase: string;
  title: string;
}

interface PanelRecord {
  panel_id: string;
  panel_name: string;
  panel_type: string;
  status: string;
  members: Array<{ user_id: string; full_name: string; member_role: string }>;
}

interface GroupOption {
  group_id: string;
  group_code: string;
  group_title: string;
  status: string;
}

interface RoomOption {
  room_code: string;
  room_name: string;
}

interface FacultyOption {
  user_id: string;
  full_name: string;
  roles: string[];
}

export default function PanelsPage() {
  const { user, hasPermission } = useAuth();
  const isCoordinator = hasPermission("panels:manage");

  const [assignments, setAssignments] = useState<AssignmentRow[]>([]);
  const [stages, setStages] = useState<StageOption[]>([]);
  const [panels, setPanels] = useState<PanelRecord[]>([]);
  const [groups, setGroups] = useState<GroupOption[]>([]);
  const [rooms, setRooms] = useState<RoomOption[]>([]);
  const [faculty, setFaculty] = useState<FacultyOption[]>([]);
  const [batchId, setBatchId] = useState("");

  // Assign panel to group & stage
  const [assignGroupId, setAssignGroupId] = useState("");
  const [assignPanelId, setAssignPanelId] = useState("");
  const [assignStageId, setAssignStageId] = useState("");
  const [assignRoom, setAssignRoom] = useState("DMS-Lab-2");

  // Create new panel
  const [newPanelName, setNewPanelName] = useState("");
  const [newPanelType, setNewPanelType] = useState("technical");
  const [selectedMemberIds, setSelectedMemberIds] = useState<string[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [asRes, panRes, grpRes, roomRes, ovRes, usrRes] = await Promise.all([
        apiRequest<{ items: AssignmentRow[]; stages: StageOption[] }>("/api/v1/panels/assignments"),
        apiRequest<{ items: PanelRecord[] }>("/api/v1/panels").catch(() => ({ items: [] })),
        isCoordinator
          ? apiRequest<{ items: GroupOption[] }>("/api/v1/groups").catch(() => ({ items: [] }))
          : Promise.resolve({ items: [] }),
        apiRequest<{ items: RoomOption[] }>("/api/v1/rooms").catch(() => ({ items: [] })),
        isCoordinator
          ? apiRequest<{ batches: Array<{ batch_id: string }> }>("/api/v1/academic/overview").catch(() => ({
              batches: [],
            }))
          : Promise.resolve({ batches: [] }),
        isCoordinator
          ? apiRequest<{ items: FacultyOption[] }>("/api/v1/admin/users?limit=150").catch(() => ({
              items: [],
            }))
          : Promise.resolve({ items: [] }),
      ]);

      setAssignments(asRes.items || []);
      setStages(asRes.stages || []);
      const pList = unwrapList(panRes);
      setPanels(pList);
      const gList = unwrapList(grpRes).filter((g) => g.status !== "dissolved");
      setGroups(gList);
      const rList = unwrapList(roomRes);
      setRooms(rList);
      setFaculty(
        unwrapList(usrRes).filter(
          (u) =>
            u.roles.includes("faculty_evaluator") ||
            u.roles.includes("supervisor") ||
            u.roles.includes("industry_evaluator")
        )
      );

      if (ovRes.batches?.[0]?.batch_id && !batchId) setBatchId(ovRes.batches[0].batch_id);
      if (gList.length && !assignGroupId) setAssignGroupId(gList[0].group_id);
      if (pList.length && !assignPanelId) setAssignPanelId(pList[0].panel_id);
      if (asRes.stages?.length && !assignStageId) setAssignStageId(asRes.stages[0].milestone_type_id);
      if (rList.length && !assignRoom) setAssignRoom(rList[0].room_code);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load panel allocations.");
    } finally {
      setLoading(false);
    }
  }, [isCoordinator, batchId, assignGroupId, assignPanelId, assignStageId, assignRoom]);

  useEffect(() => {
    if (user) void load();
  }, [user, load]);

  const assignPanel = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const res = await apiRequest<{ group_code: string; panel_name: string; stage_title: string }>(
        "/api/v1/panels/assign",
        {
          method: "POST",
          body: {
            group_id: assignGroupId,
            panel_id: assignPanelId,
            milestone_type_id: assignStageId,
            room: assignRoom,
          },
        }
      );
      setNotice(
        `Assigned ${res.panel_name} to ${res.group_code} for ${res.stage_title}. Group members and panel evaluators have been notified.`
      );
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not assign panel.");
    }
  };

  const createPanel = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!batchId) return;
    setError(null);
    try {
      await apiRequest("/api/v1/panels", {
        method: "POST",
        body: {
          batch_id: batchId,
          panel_name: newPanelName.trim(),
          panel_type: newPanelType,
          member_user_ids: selectedMemberIds,
          convener_user_id: selectedMemberIds[0] || null,
        },
      });
      setNewPanelName("");
      setSelectedMemberIds([]);
      setNotice("New evaluation panel created.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create panel.");
    }
  };

  const toggleMember = (uid: string) => {
    setSelectedMemberIds((prev) =>
      prev.includes(uid) ? prev.filter((id) => id !== uid) : [...prev, uid]
    );
  };

  return (
    <PortalShell>
      <PageHeader
        title="Stage-Based Panel Allocation"
        subtitle={
          isCoordinator
            ? "Manage evaluation panels and allocate panels to FYP groups separately for each evaluation stage."
            : "View your assigned evaluation panels, panel members, evaluation stages, and scheduled rooms."
        }
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-8">
          {/* Coordinator Stage-Based Panel Assignment Form */}
          {isCoordinator && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <section id="assign" className="portal-card p-6">
                <div className="mb-4 flex items-center gap-2">
                  <UsersRound className="h-4 w-4 text-[#4F46E5]" />
                  <h2 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                    Assign Panel to Group (By Evaluation Stage)
                  </h2>
                </div>
                <form onSubmit={assignPanel} className="space-y-3">
                  <div>
                    <label className="form-label">FYP Group</label>
                    <select
                      className="form-input"
                      value={assignGroupId}
                      onChange={(e) => setAssignGroupId(e.target.value)}
                    >
                      {groups.map((g) => (
                        <option key={g.group_id} value={g.group_id}>
                          {g.group_code} — {g.group_title} ({g.status})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="form-label">Evaluation Stage</label>
                      <select
                        className="form-input"
                        value={assignStageId}
                        onChange={(e) => setAssignStageId(e.target.value)}
                      >
                        {stages.map((s) => (
                          <option key={s.milestone_type_id} value={s.milestone_type_id}>
                            {s.phase} — {s.title}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="form-label">Evaluation Panel</label>
                      <select
                        className="form-input"
                        value={assignPanelId}
                        onChange={(e) => setAssignPanelId(e.target.value)}
                      >
                        {panels.map((p) => (
                          <option key={p.panel_id} value={p.panel_id}>
                            {p.panel_name} ({p.panel_type})
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                  <div>
                    <label className="form-label">Assigned Room</label>
                    <select
                      className="form-input"
                      value={assignRoom}
                      onChange={(e) => setAssignRoom(e.target.value)}
                    >
                      {rooms.map((r) => (
                        <option key={r.room_code} value={r.room_code}>
                          {r.room_code} — {r.room_name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <button type="submit" className="btn-primary">
                    Save Stage Panel Assignment
                  </button>
                </form>
              </section>

              <section className="portal-card p-6">
                <div className="mb-4 flex items-center gap-2">
                  <Plus className="h-4 w-4 text-[#4F46E5]" />
                  <h2 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                    Create New Evaluation Panel
                  </h2>
                </div>
                <form onSubmit={createPanel} className="space-y-3">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="form-label">Panel Name</label>
                      <input
                        required
                        className="form-input"
                        value={newPanelName}
                        onChange={(e) => setNewPanelName(e.target.value)}
                        placeholder="e.g. Panel C — Proposal Defense"
                      />
                    </div>
                    <div>
                      <label className="form-label">Panel Type</label>
                      <select
                        className="form-input"
                        value={newPanelType}
                        onChange={(e) => setNewPanelType(e.target.value)}
                      >
                        <option value="scope">Scope Presentation</option>
                        <option value="proposal_defense">Proposal Defense</option>
                        <option value="technical">Technical Evaluation</option>
                        <option value="poster">Poster Evaluation</option>
                        <option value="industrial">Industrial Panel</option>
                        <option value="final">Final Defense</option>
                      </select>
                    </div>
                  </div>
                  <div>
                    <label className="form-label">Select Panel Members</label>
                    <div className="max-h-32 space-y-1.5 overflow-y-auto rounded-xl border border-[#E8ECF3] p-2.5 dark:border-slate-800">
                      {faculty.map((f) => (
                        <label
                          key={f.user_id}
                          className="flex cursor-pointer items-center gap-2 text-xs text-[#172033] dark:text-slate-200"
                        >
                          <input
                            type="checkbox"
                            checked={selectedMemberIds.includes(f.user_id)}
                            onChange={() => toggleMember(f.user_id)}
                          />
                          <span>{f.full_name}</span>
                        </label>
                      ))}
                    </div>
                  </div>
                  <button type="submit" className="btn-secondary">
                    Create Panel
                  </button>
                </form>
              </section>
            </div>
          )}

          {/* Stage-Based Panel Assignments Table */}
          <section className="space-y-3">
            <h2 className="text-base font-semibold text-[#172033] dark:text-white">
              Stage-Based Panel Assignments ({assignments.length})
            </h2>
            <DataTable
              rows={assignments}
              rowKey={(a) => a.panel_assignment_id}
              emptyTitle="No panel assignments recorded yet"
              emptyDescription="Once the Coordinator assigns an evaluation panel to your group for a stage, details will appear here."
              columns={[
                {
                  header: "Group",
                  render: (a) => (
                    <div>
                      <p className="font-semibold text-[#4F46E5] dark:text-indigo-300">{a.group_code}</p>
                      <p className="max-w-[200px] truncate text-xs text-[#718096]">{a.group_title}</p>
                    </div>
                  ),
                },
                {
                  header: "Evaluation Stage",
                  render: (a) => (
                    <div>
                      <span className="font-semibold">{a.phase}</span> · {a.stage_title}
                    </div>
                  ),
                },
                {
                  header: "Assigned Panel & Members",
                  render: (a) => (
                    <div>
                      <p className="font-semibold text-[#172033] dark:text-white">{a.panel_name}</p>
                      <p className="text-xs text-[#718096]">
                        {a.panel_members.map((m) => m.full_name).join(", ") || "No members listed"}
                      </p>
                    </div>
                  ),
                },
                { header: "Room", render: (a) => a.room || "TBA" },
                {
                  header: "Assigned Date",
                  render: (a) => new Date(a.assigned_at).toLocaleDateString(),
                },
                { header: "Status", render: (a) => <StatusBadge status={a.status} /> },
              ]}
            />
          </section>

          {/* Existing Panel Records */}
          {isCoordinator && panels.length > 0 && (
            <section id="records" className="space-y-3">
              <h2 className="text-base font-semibold text-[#172033] dark:text-white">
                Panel Records ({panels.length})
              </h2>
              <DataTable
                rows={panels}
                rowKey={(p) => p.panel_id}
                columns={[
                  { header: "Panel Name", render: (p) => <span className="font-semibold">{p.panel_name}</span> },
                  { header: "Type", render: (p) => <span className="capitalize">{p.panel_type.replace(/_/g, " ")}</span> },
                  {
                    header: "Members",
                    render: (p) =>
                      p.members.map((m) => `${m.full_name} (${m.member_role})`).join(", ") || "—",
                  },
                  { header: "Status", render: (p) => <StatusBadge status={p.status} /> },
                ]}
              />
            </section>
          )}
        </div>
      )}
    </PortalShell>
  );
}
