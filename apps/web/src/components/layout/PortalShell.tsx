"use client";

import React, { useEffect, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Award,
  Bell,
  Briefcase,
  ClipboardCheck,
  FileSearch,
  FileText,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Settings,
  Shield,
  Sun,
  TrendingUp,
  Users,
  X,
} from "lucide-react";
import { apiRequest, resolveRoleWorkspace, ROLE_LABELS, RoleWorkspace } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { LoadingState, StatusBadge } from "@/components/ui/Primitives";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  anyPermission?: string[];
}

const WORKSPACE_META: Record<RoleWorkspace, { badge: string; navHeader: string }> = {
  coordinator: { badge: "Coordinator Console", navHeader: "Academic Governance" },
  supervisor: { badge: "Supervisor Workspace", navHeader: "Supervision & Grading" },
  evaluator: { badge: "Evaluation Panel", navHeader: "Panel Assessment" },
  industry: { badge: "Industry Portal", navHeader: "Sponsored Capstone" },
  student: { badge: "Student Portal", navHeader: "My Capstone Journey" },
  tech_admin: { badge: "System Administration", navHeader: "Platform Operations" },
};

const ROLE_NAV_MAP: Record<RoleWorkspace, NavItem[]> = {
  coordinator: [
    { href: "/dashboard", label: "Coordinator Overview", icon: LayoutDashboard },
    { href: "/groups", label: "Groups & Supervision", icon: Users, anyPermission: ["groups:read"] },
    { href: "/academic", label: "Policies & Registrations", icon: GraduationCap, anyPermission: ["config:read"] },
    { href: "/proposals", label: "Proposals & Similarity", icon: FileSearch, anyPermission: ["groups:read"] },
    { href: "/evaluations", label: "Panels & Evaluations", icon: ClipboardCheck, anyPermission: ["milestones:read"] },
    { href: "/results", label: "Results & Exports", icon: Award, anyPermission: ["results:read"] },
    { href: "/admin", label: "Users & CSV Import", icon: Shield, anyPermission: ["users:read", "imports:manage"] },
  ],
  supervisor: [
    { href: "/dashboard", label: "Supervision Overview", icon: LayoutDashboard },
    { href: "/groups", label: "My Assigned Groups", icon: Users, anyPermission: ["groups:read"] },
    { href: "/progress", label: "Progress & Marks (/40)", icon: TrendingUp, anyPermission: ["progress:read"] },
    { href: "/proposals", label: "Scopes & Proposals", icon: FileSearch, anyPermission: ["groups:read"] },
    { href: "/documents", label: "Documents & Turnitin", icon: FileText, anyPermission: ["files:download"] },
    { href: "/evaluations", label: "Panel Evaluations", icon: ClipboardCheck, anyPermission: ["evaluations:score"] },
  ],
  evaluator: [
    { href: "/dashboard", label: "Evaluation Overview", icon: LayoutDashboard },
    { href: "/evaluations", label: "Rubric Scoring", icon: ClipboardCheck, anyPermission: ["milestones:read", "evaluations:score"] },
    { href: "/proposals", label: "Proposals & Scopes", icon: FileSearch, anyPermission: ["groups:read"] },
    { href: "/documents", label: "Submitted Documents", icon: FileText, anyPermission: ["files:download"] },
  ],
  industry: [
    { href: "/dashboard", label: "Partner Overview", icon: LayoutDashboard },
    { href: "/ideas", label: "Project Ideas & Messages", icon: Briefcase, anyPermission: ["ideas:read", "ideas:submit"] },
    { href: "/evaluations", label: "Assigned Evaluations", icon: ClipboardCheck, anyPermission: ["evaluations:score"] },
    { href: "/profile", label: "Account & Security", icon: Settings },
  ],
  student: [
    { href: "/dashboard", label: "My FYP Overview", icon: LayoutDashboard },
    { href: "/groups", label: "My Group & Teammates", icon: Users, anyPermission: ["groups:read"] },
    { href: "/academic", label: "FYP Registration", icon: GraduationCap, anyPermission: ["registration:self:submit", "config:read"] },
    { href: "/proposals", label: "Scope & Proposal", icon: FileSearch, anyPermission: ["scopes:write", "proposals:write"] },
    { href: "/progress", label: "Progress & Meetings", icon: TrendingUp, anyPermission: ["progress:read"] },
    { href: "/documents", label: "Documents & Uploads", icon: FileText, anyPermission: ["documents:submit", "files:upload"] },
    { href: "/ideas", label: "Approved Ideas Catalog", icon: Briefcase, anyPermission: ["ideas:read"] },
  ],
  tech_admin: [
    { href: "/admin", label: "Users, Jobs & Audit", icon: Shield, anyPermission: ["users:read", "jobs:manage", "audit:read"] },
    { href: "/profile", label: "Account & MFA Security", icon: Settings },
  ],
};

interface NotificationItem {
  notification_id: string;
  notification_type: string;
  message: string;
  status: string;
  created_at: string;
}

export function PortalShell({ children }: { children: React.ReactNode }) {
  const { user, loading, logout, hasPermission } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [darkMode, setDarkMode] = useState(false);

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  useEffect(() => {
    if (!user) return;
    apiRequest<NotificationItem[]>("/api/v1/notifications")
      .then(setNotifications)
      .catch(() => setNotifications([]));
  }, [user, pathname]);

  const toggleTheme = () => {
    const next = !darkMode;
    setDarkMode(next);
    if (typeof document !== "undefined") {
      document.documentElement.classList.toggle("dark", next);
    }
  };

  const markRead = async (id: string) => {
    try {
      await apiRequest(`/api/v1/notifications/${id}/read`, { method: "POST" });
      setNotifications((prev) =>
        prev.map((n) => (n.notification_id === id ? { ...n, status: "read" } : n))
      );
    } catch {
      // Ignore
    }
  };

  const handleSignOut = async () => {
    await logout();
    router.replace("/login");
  };

  if (loading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F5F7FB] p-6 dark:bg-[#0B1120]">
        <LoadingState label="Verifying authenticated session..." />
      </div>
    );
  }

  const workspace = resolveRoleWorkspace(user.roles);
  const meta = WORKSPACE_META[workspace];
  const visibleNav = ROLE_NAV_MAP[workspace].filter(
    (item) => !item.anyPermission || item.anyPermission.some((p) => hasPermission(p))
  );
  const unreadCount = notifications.filter((n) => n.status === "unread").length;
  const initials = user.full_name
    .split(" ")
    .map((p) => p[0])
    .filter(Boolean)
    .slice(0, 2)
    .join("")
    .toUpperCase();

  const sidebarContent = (
    <div className="flex h-full flex-col bg-white text-[#172033] dark:bg-[#111827] dark:text-slate-100">
      {/* Brand Header */}
      <div className="flex h-[64px] items-center gap-3 border-b border-[#E8ECF3] px-5 dark:border-slate-800/90">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-full border border-[#E8ECF3] bg-white p-0.5 shadow-sm dark:border-slate-700">
          <Image
            src="/cui-logo.jpg"
            alt="COMSATS University Islamabad logo"
            width={36}
            height={36}
            className="h-full w-full rounded-full object-contain"
            priority
          />
        </div>
        <div className="min-w-0">
          <p className="truncate text-[14.5px] font-semibold tracking-tight text-[#172033] dark:text-white">
            COMSATS FYP
          </p>
          <p className="truncate text-[11px] font-medium text-[#4F46E5] dark:text-indigo-400">
            {meta.badge}
          </p>
        </div>
      </div>

      {/* Role-Tailored Primary Navigation (4-7 Focused Links) */}
      <div className="flex-1 overflow-y-auto px-3.5 py-4">
        <p className="mb-2 px-3 text-[10.5px] font-semibold uppercase tracking-wider text-[#94A3B8] dark:text-slate-500">
          {meta.navHeader}
        </p>
        <nav className="space-y-1" aria-label="Primary">
          {visibleNav.map((item) => {
            const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                title={item.label}
                onClick={() => setMobileOpen(false)}
                className={`group flex items-center gap-3 rounded-xl px-3 py-2.5 text-[13.5px] font-medium transition-all duration-180 ease-out ${
                  active
                    ? "bg-[#EDE9FE] text-[#4F46E5] dark:bg-indigo-950/70 dark:text-indigo-300"
                    : "text-[#475569] hover:bg-[#F5F7FB] hover:text-[#172033] dark:text-slate-400 dark:hover:bg-slate-800/60 dark:hover:text-slate-100"
                }`}
              >
                <Icon
                  className={`h-[17px] w-[17px] shrink-0 transition-colors ${
                    active
                      ? "text-[#4F46E5] dark:text-indigo-300"
                      : "text-[#94A3B8] group-hover:text-[#475569] dark:text-slate-500 dark:group-hover:text-slate-300"
                  }`}
                />
                <span className="truncate">{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>

      {/* Bottom Profile Card (Links to Profile & Security) */}
      <div className="border-t border-[#E8ECF3] p-4 dark:border-slate-800/90">
        <Link
          href="/profile"
          onClick={() => setMobileOpen(false)}
          title="Profile & Security Settings"
          className="group flex items-center gap-3 rounded-xl bg-[#F5F7FB] p-3 transition hover:bg-[#EDE9FE]/50 dark:bg-slate-800/60 dark:hover:bg-slate-800"
        >
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#EDE9FE] text-xs font-semibold text-[#4F46E5] dark:bg-indigo-950 dark:text-indigo-300">
            {initials || "CU"}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-[12.5px] font-semibold text-[#172033] dark:text-white">
              {user.full_name}
            </p>
            <p className="truncate text-[11px] text-[#718096] dark:text-slate-400">{user.email}</p>
          </div>
          <Settings className="h-4 w-4 shrink-0 text-[#94A3B8] transition group-hover:text-[#4F46E5]" />
        </Link>
        <div className="mt-2.5 flex flex-wrap gap-1">
          {user.roles.map((r) => (
            <span
              key={r}
              className="rounded-full bg-[#EDE9FE]/80 px-2.5 py-0.5 text-[10.5px] font-medium text-[#4F46E5] dark:bg-indigo-950/70 dark:text-indigo-300"
            >
              {ROLE_LABELS[r] || r}
            </span>
          ))}
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#F5F7FB] dark:bg-[#0B1120]">
      {/* Desktop Sidebar (252px) */}
      <aside className="hidden w-[252px] shrink-0 border-r border-[#E8ECF3] bg-white lg:block dark:border-slate-800/90 dark:bg-[#111827]">
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-72 max-w-[85vw] shadow-popover">{sidebarContent}</div>
          <button
            type="button"
            aria-label="Close navigation"
            className="flex-1 bg-[#172033]/40 backdrop-blur-xs"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      )}

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-[62px] items-center justify-between border-b border-[#E8ECF3] bg-white/95 px-4 backdrop-blur-xs dark:border-slate-800/90 dark:bg-[#111827]/95 sm:px-7">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg p-2 text-[#718096] transition hover:bg-[#F5F7FB] hover:text-[#172033] lg:hidden dark:text-slate-300 dark:hover:bg-slate-800"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="hidden items-center gap-2 text-[12.5px] sm:flex">
              <span className="font-medium text-[#172033] dark:text-slate-200">
                COMSATS University Islamabad
              </span>
              <span className="text-[#CBD5E1] dark:text-slate-600">/</span>
              <span className="truncate text-[#718096] dark:text-slate-400">
                BS Business Data Analytics · {meta.badge}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle color theme"
              title="Toggle light/dark mode"
              className="flex h-9 w-9 items-center justify-center rounded-lg text-[#718096] transition duration-180 hover:bg-[#F5F7FB] hover:text-[#172033] dark:text-slate-300 dark:hover:bg-slate-800"
            >
              {darkMode ? <Sun className="h-[17px] w-[17px]" /> : <Moon className="h-[17px] w-[17px]" />}
            </button>

            <button
              type="button"
              onClick={() => setNotifOpen((v) => !v)}
              aria-label="Notifications"
              title="Notifications"
              className="relative flex h-9 w-9 items-center justify-center rounded-lg text-[#718096] transition duration-180 hover:bg-[#F5F7FB] hover:text-[#172033] dark:text-slate-300 dark:hover:bg-slate-800"
            >
              <Bell className="h-[17px] w-[17px]" />
              {unreadCount > 0 && (
                <span className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-[#4F46E5] px-1 text-[10px] font-semibold text-white">
                  {unreadCount}
                </span>
              )}
            </button>

            <div className="mx-1 h-5 w-px bg-[#E8ECF3] dark:bg-slate-800" />

            <button
              type="button"
              onClick={handleSignOut}
              className="btn-secondary px-3 py-1.5 text-[12.5px]"
            >
              <LogOut className="h-3.5 w-3.5 text-[#718096]" />
              <span className="hidden sm:inline">Sign Out</span>
            </button>
          </div>
        </header>

        {/* Notifications Popover */}
        {notifOpen && (
          <div className="fixed right-4 top-[70px] z-40 w-96 max-w-[92vw] portal-card p-4 shadow-popover">
            <div className="mb-3 flex items-center justify-between border-b border-[#E8ECF3] pb-2.5 dark:border-slate-800">
              <h3 className="text-[13.5px] font-semibold text-[#172033] dark:text-white">
                Notifications ({unreadCount} unread)
              </h3>
              <button
                type="button"
                onClick={() => setNotifOpen(false)}
                aria-label="Close notifications"
                className="rounded-md p-1 text-[#718096] hover:bg-[#F5F7FB] dark:hover:bg-slate-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="max-h-80 space-y-2 overflow-y-auto">
              {notifications.length === 0 ? (
                <p className="py-6 text-center text-xs text-[#94A3B8]">No notifications yet.</p>
              ) : (
                notifications.map((n) => (
                  <div
                    key={n.notification_id}
                    className={`rounded-xl border p-3 text-xs transition ${
                      n.status === "unread"
                        ? "border-[#DDD6FE] bg-[#EDE9FE]/40 dark:border-indigo-900 dark:bg-indigo-950/30"
                        : "border-[#E8ECF3] bg-white dark:border-slate-800 dark:bg-slate-900"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <StatusBadge
                        status={n.status}
                        label={n.notification_type.replace(/_/g, " ")}
                      />
                      {n.status === "unread" && (
                        <button
                          type="button"
                          onClick={() => void markRead(n.notification_id)}
                          className="text-[11px] font-medium text-[#4F46E5] hover:underline dark:text-indigo-400"
                        >
                          Mark read
                        </button>
                      )}
                    </div>
                    <p className="mt-1.5 leading-relaxed text-[#475569] dark:text-slate-300">
                      {n.message}
                    </p>
                  </div>
                ))
              )}
            </div>
          </div>
        )}

        <main className="mx-auto w-full max-w-[1360px] flex-1 px-4 py-6 sm:px-7 sm:py-8">
          {children}
        </main>
      </div>
    </div>
  );
}
