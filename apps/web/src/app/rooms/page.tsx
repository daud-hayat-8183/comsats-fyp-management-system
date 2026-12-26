"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Building2, Pencil, Plus, Trash2 } from "lucide-react";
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

interface RoomRow {
  room_id: string;
  room_code: string;
  room_name: string;
  building_location: string;
  gate_info: string;
  availability_status: string;
  assigned_notes: string | null;
}

export default function RoomsPage() {
  const { user, hasPermission } = useAuth();
  const isCoordinator = hasPermission("config:write");

  const [rooms, setRooms] = useState<RoomRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Add form
  const [roomCode, setRoomCode] = useState("");
  const [roomName, setRoomName] = useState("");
  const [building, setBuilding] = useState("");
  const [gateInfo, setGateInfo] = useState("");
  const [availability, setAvailability] = useState("available");
  const [notes, setNotes] = useState("");

  // Edit modal
  const [editing, setEditing] = useState<RoomRow | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiRequest<{ items: RoomRow[] }>("/api/v1/rooms");
      setRooms(unwrapList(res));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load rooms & gates.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (user) void load();
  }, [user, load]);

  const addRoom = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await apiRequest("/api/v1/rooms", {
        method: "POST",
        body: {
          room_code: roomCode.trim(),
          room_name: roomName.trim(),
          building_location: building.trim(),
          gate_info: gateInfo.trim(),
          availability_status: availability,
          assigned_notes: notes.trim() || null,
        },
      });
      setRoomCode("");
      setRoomName("");
      setBuilding("");
      setGateInfo("");
      setNotes("");
      setNotice("Room & gate record added.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add room.");
    }
  };

  const saveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    setError(null);
    try {
      await apiRequest(`/api/v1/rooms/${editing.room_id}`, {
        method: "PATCH",
        body: {
          room_name: editing.room_name,
          building_location: editing.building_location,
          gate_info: editing.gate_info,
          availability_status: editing.availability_status,
          assigned_notes: editing.assigned_notes || null,
        },
      });
      setEditing(null);
      setNotice("Room & gate record updated.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Update failed.");
    }
  };

  const deleteRoom = async (r: RoomRow) => {
    setError(null);
    try {
      await apiRequest(`/api/v1/rooms/${r.room_id}`, { method: "DELETE" });
      setNotice(`Room ${r.room_code} deleted.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed.");
    }
  };

  return (
    <PortalShell>
      <PageHeader
        title="Room List & Gate Management"
        subtitle={
          isCoordinator
            ? "Add, view, update, and remove evaluation rooms, building locations, and campus gate information."
            : "Read-only directory of evaluation rooms, building locations, campus gates, and availability."
        }
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      <div className="space-y-7">
        {loading ? (
          <LoadingState />
        ) : (
          <DataTable
            rows={rooms}
            rowKey={(r) => r.room_id}
            columns={[
              {
                header: "Room ID / Code",
                render: (r) => (
                  <div className="flex items-center gap-2">
                    <Building2 className="h-4 w-4 text-[#4F46E5]" />
                    <span className="font-semibold text-[#172033] dark:text-white">{r.room_code}</span>
                  </div>
                ),
              },
              { header: "Room Name", render: (r) => r.room_name },
              { header: "Building / Location", render: (r) => r.building_location },
              { header: "Gate Information", render: (r) => r.gate_info },
              {
                header: "Availability",
                render: (r) => (
                  <StatusBadge
                    status={
                      r.availability_status === "available"
                        ? "active"
                        : r.availability_status === "occupied"
                          ? "pending"
                          : "rejected"
                    }
                    label={r.availability_status}
                  />
                ),
              },
              { header: "Assignment Notes", render: (r) => r.assigned_notes || "—" },
              ...(isCoordinator
                ? [
                    {
                      header: "Actions",
                      render: (r: RoomRow) => (
                        <div className="flex gap-1.5">
                          <button
                            type="button"
                            onClick={() => setEditing({ ...r })}
                            className="btn-secondary px-2 py-1 text-xs"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                            Edit
                          </button>
                          <button
                            type="button"
                            onClick={() => void deleteRoom(r)}
                            className="btn-secondary px-2 py-1 text-xs text-rose-700 hover:border-rose-300 dark:text-rose-300"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                            Delete
                          </button>
                        </div>
                      ),
                    },
                  ]
                : []),
            ]}
          />
        )}

        {/* Coordinator-Only Add Room Form */}
        {isCoordinator && (
          <section id="add" className="portal-card p-6">
            <div className="mb-4 flex items-center gap-2">
              <Plus className="h-4 w-4 text-[#4F46E5]" />
              <h2 className="text-[15px] font-semibold text-[#172033] dark:text-white">
                Add New Room &amp; Gate Record
              </h2>
            </div>
            <form onSubmit={addRoom} className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-3">
              <div>
                <label className="form-label">Room Code</label>
                <input required className="form-input" value={roomCode} onChange={(e) => setRoomCode(e.target.value)} placeholder="e.g. C-301" />
              </div>
              <div>
                <label className="form-label">Room Name</label>
                <input required className="form-input" value={roomName} onChange={(e) => setRoomName(e.target.value)} placeholder="e.g. Analytics Lab 3" />
              </div>
              <div>
                <label className="form-label">Building / Location</label>
                <input required className="form-input" value={building} onChange={(e) => setBuilding(e.target.value)} placeholder="e.g. Faculty Block C, 3rd Floor" />
              </div>
              <div>
                <label className="form-label">Gate Information</label>
                <input required className="form-input" value={gateInfo} onChange={(e) => setGateInfo(e.target.value)} placeholder="e.g. Gate 2 (Main Entry)" />
              </div>
              <div>
                <label className="form-label">Availability</label>
                <select className="form-input" value={availability} onChange={(e) => setAvailability(e.target.value)}>
                  <option value="available">Available</option>
                  <option value="occupied">Occupied</option>
                  <option value="maintenance">Maintenance</option>
                </select>
              </div>
              <div>
                <label className="form-label">Assignment Notes (Optional)</label>
                <input className="form-input" value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Panel / session assignment notes" />
              </div>
              <div className="sm:col-span-2 lg:col-span-3">
                <button type="submit" className="btn-primary">
                  Add Room &amp; Gate
                </button>
              </div>
            </form>
          </section>
        )}
      </div>

      {/* Coordinator Edit Modal */}
      <Modal
        open={Boolean(editing)}
        title={`Update Room ${editing?.room_code || ""}`}
        onClose={() => setEditing(null)}
      >
        {editing && (
          <form onSubmit={saveEdit} className="space-y-3.5">
            <div>
              <label className="form-label">Room Name</label>
              <input
                required
                className="form-input"
                value={editing.room_name}
                onChange={(e) => setEditing({ ...editing, room_name: e.target.value })}
              />
            </div>
            <div>
              <label className="form-label">Building / Location</label>
              <input
                required
                className="form-input"
                value={editing.building_location}
                onChange={(e) => setEditing({ ...editing, building_location: e.target.value })}
              />
            </div>
            <div>
              <label className="form-label">Gate Information</label>
              <input
                required
                className="form-input"
                value={editing.gate_info}
                onChange={(e) => setEditing({ ...editing, gate_info: e.target.value })}
              />
            </div>
            <div>
              <label className="form-label">Availability</label>
              <select
                className="form-input"
                value={editing.availability_status}
                onChange={(e) => setEditing({ ...editing, availability_status: e.target.value })}
              >
                <option value="available">Available</option>
                <option value="occupied">Occupied</option>
                <option value="maintenance">Maintenance</option>
              </select>
            </div>
            <div>
              <label className="form-label">Assignment Notes</label>
              <input
                className="form-input"
                value={editing.assigned_notes || ""}
                onChange={(e) => setEditing({ ...editing, assigned_notes: e.target.value })}
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setEditing(null)} className="btn-secondary">Cancel</button>
              <button type="submit" className="btn-primary">Save Changes</button>
            </div>
          </form>
        )}
      </Modal>
    </PortalShell>
  );
}
