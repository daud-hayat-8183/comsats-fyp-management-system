"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Bell, CheckCheck } from "lucide-react";
import { ApiError, apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { PortalShell } from "@/components/layout/PortalShell";
import {
  AlertBanner,
  EmptyState,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "@/components/ui/Primitives";

interface NotificationRow {
  notification_id: string;
  notification_type: string;
  message: string;
  module_key?: string;
  action_url?: string;
  status: string;
  created_at: string;
}

export default function NotificationsPage() {
  const { user } = useAuth();
  const router = useRouter();
  const [items, setItems] = useState<NotificationRow[]>([]);
  const [filter, setFilter] = useState<"all" | "unread">("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiRequest<NotificationRow[]>("/api/v1/notifications");
      setItems(res || []);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load notifications.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (user) void load();
  }, [user, load]);

  const markRead = async (id: string) => {
    try {
      await apiRequest(`/api/v1/notifications/${id}/read`, { method: "POST" });
      setItems((prev) =>
        prev.map((n) => (n.notification_id === id ? { ...n, status: "read" } : n))
      );
    } catch {
      // ignore
    }
  };

  const openTarget = async (n: NotificationRow) => {
    if (n.status === "unread") {
      await markRead(n.notification_id);
    }
    router.push(n.action_url || "/dashboard");
  };

  const markAllRead = async () => {
    const unread = items.filter((n) => n.status === "unread");
    await Promise.all(unread.map((n) => markRead(n.notification_id)));
  };

  const visible = filter === "unread" ? items.filter((i) => i.status === "unread") : items;
  const unreadCount = items.filter((i) => i.status === "unread").length;

  return (
    <PortalShell>
      <PageHeader
        title="Centralized Notification Center"
        subtitle="Role-specific workflow alerts. Click any notification to mark it read and jump directly to the relevant student, group, proposal, panel, or evaluation page."
        actions={
          unreadCount > 0 ? (
            <button type="button" onClick={() => void markAllRead()} className="btn-secondary text-xs">
              <CheckCheck className="h-4 w-4" />
              Mark All Read ({unreadCount})
            </button>
          ) : undefined
        }
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}

      <div className="mb-4 flex gap-2">
        <button
          type="button"
          onClick={() => setFilter("all")}
          className={filter === "all" ? "btn-primary px-3.5 py-1.5 text-xs" : "btn-secondary px-3.5 py-1.5 text-xs"}
        >
          All ({items.length})
        </button>
        <button
          type="button"
          onClick={() => setFilter("unread")}
          className={filter === "unread" ? "btn-primary px-3.5 py-1.5 text-xs" : "btn-secondary px-3.5 py-1.5 text-xs"}
        >
          Unread ({unreadCount})
        </button>
      </div>

      {loading ? (
        <LoadingState />
      ) : visible.length === 0 ? (
        <EmptyState
          title="No notifications to display"
          description="Workflow events such as student registrations, group creations, IRS checks, panel allocations, and evaluation releases will appear here."
        />
      ) : (
        <div className="space-y-3">
          {visible.map((n) => (
            <div
              key={n.notification_id}
              className={`portal-card flex flex-col justify-between gap-3 p-5 sm:flex-row sm:items-center ${
                n.status === "unread" ? "border-[#C7D2FE] bg-[#EDE9FE]/25 dark:border-indigo-900/80" : ""
              }`}
            >
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Bell className="h-4 w-4 text-[#4F46E5]" />
                  <StatusBadge status={n.status} label={n.notification_type.replace(/_/g, " ")} />
                  {n.module_key && (
                    <span className="rounded-full bg-[#F1F5F9] px-2 py-0.5 text-[10.5px] font-medium capitalize text-[#475569] dark:bg-slate-800 dark:text-slate-300">
                      {n.module_key}
                    </span>
                  )}
                  <span className="text-[11px] text-[#94A3B8]">
                    {new Date(n.created_at).toLocaleString()}
                  </span>
                </div>
                <p className="mt-2 text-[13.5px] text-[#172033] dark:text-slate-100">{n.message}</p>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                {n.status === "unread" && (
                  <button
                    type="button"
                    onClick={() => void markRead(n.notification_id)}
                    className="btn-secondary px-3 py-1.5 text-xs"
                  >
                    Mark Read
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => void openTarget(n)}
                  className="btn-primary px-3 py-1.5 text-xs"
                >
                  Take Action
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </PortalShell>
  );
}
