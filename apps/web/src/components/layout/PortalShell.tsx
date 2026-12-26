"use client";

import React, { useEffect, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Award,
  Bell,
  Building2,
  Calculator,
  ChevronDown,
  ChevronRight,
  ClipboardCheck,
  FileSearch,
  GraduationCap,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  Moon,
  Settings,
  Sun,
  UserPlus,
  Users,
  UsersRound,
  X,
} from "lucide-react";
import { apiRequest, resolveRoleWorkspace, ROLE_LABELS, RoleWorkspace } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { LoadingState, StatusBadge } from "@/components/ui/Primitives";

interface SubItem {
  href: string;
  label: string;
}

interface SidebarSection {
  id: string;
  title: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
  countKey?: "students" | "groups" | "proposals" | "panels" | "evaluations" | "notifications";
  children: SubItem[];
}

interface SidebarCounts {
  students: number;
  groups: number;
  proposals: number;
  panels: number;
  evaluations: number;
  notifications: number;
}

interface NotificationItem {
  notification_id: string;
  notification_type: string;
  message: string;
  module_key?: string;
  action_url?: string;
  status: string;
  created_at: string;
}

const WORKSPACE_META: Record<RoleWorkspace, string> = {
  coordinator: "Coordinator Portal",
  supervisor: "Supervisor Portal",
  evaluator: "Panel Member Portal",
  industry: "Industry Partner Portal",
  student: "Student Portal",
  tech_admin: "Coordinator Portal",
};

function getSidebarSections(workspace: RoleWorkspace): SidebarSection[] {
  if (workspace === "coordinator" || workspace === "tech_admin") {
    return [
      {
        id: "dashboard",
        title: "Dashboard",
        href: "/dashboard",
        icon: LayoutDashboard,
        children: [
          { href: "/dashboard", label: "Overview & Analytics" },
          { href: "/notifications", label: "Notification Center" },
        ],
      },
      {
        id: "students",
        title: "Student Management",
        href: "/students",
        icon: GraduationCap,
        countKey: "students",
        children: [
          { href: "/students", label: "Enrolled Students" },
          { href: "/students#registration-link", label: "Registration Link" },
        ],
      },
      {
        id: "invitations",
        title: "User Invitations",
        href: "/invitations",
        icon: UserPlus,
        children: [
          { href: "/invitations", label: "Invite Staff & Partners" },
          { href: "/invitations#directory", label: "Staff Directory" },
        ],
      },
      {
        id: "groups",
        title: "Group Management",
        href: "/groups",
        icon: Users,
        countKey: "groups",
        children: [{ href: "/groups", label: "All FYP Groups" }],
      },
      {
        id: "proposals",
        title: "Proposal / IRS Management",
        href: "/proposals",
        icon: FileSearch,
        countKey: "proposals",
        children: [
          { href: "/proposals", label: "Submitted Proposals" },
          { href: "/proposals#threshold", label: "Similarity Policy (70%)" },
        ],
      },
      {
        id: "panels",
        title: "Panel Allocation",
        href: "/panels",
        icon: UsersRound,
        countKey: "panels",
        children: [
          { href: "/panels", label: "Assign Panels by Stage" },
          { href: "/panels#records", label: "Panel Records" },
        ],
      },
      {
        id: "rooms",
        title: "Room & Gate Management",
        href: "/rooms",
        icon: Building2,
        children: [
          { href: "/rooms", label: "Room & Gate Directory" },
          { href: "/rooms#add", label: "Add Room / Gate" },
        ],
      },
      {
        id: "rubrics",
        title: "Rubric Management",
        href: "/rubrics",
        icon: ListChecks,
        children: [
          { href: "/rubrics", label: "Existing Rubrics" },
          { href: "/rubrics#create", label: "Create Rubric" },
        ],
      },
      {
        id: "schemes",
        title: "Grading Scheme",
        href: "/schemes",
        icon: Calculator,
        children: [
          { href: "/schemes", label: "Active Schemes" },
          { href: "/schemes#create", label: "Create Scheme" },
        ],
      },
      {
        id: "evaluations",
        title: "Evaluation Management",
        href: "/evaluations",
        icon: ClipboardCheck,
        countKey: "evaluations",
        children: [{ href: "/evaluations", label: "Monitor Evaluations" }],
      },
      {
        id: "results",
        title: "Marksheet & Results",
        href: "/results",
        icon: Award,
        children: [{ href: "/results", label: "Cohort Marksheets" }],
      },
    ];
  }

  if (workspace === "student") {
    return [
      {
        id: "dashboard",
        title: "Dashboard",
        href: "/dashboard",
        icon: LayoutDashboard,
        children: [
          { href: "/dashboard", label: "My FYP Overview" },
          { href: "/notifications", label: "Notifications" },
        ],
      },
      {
        id: "groups",
        title: "Group Management",
        href: "/groups",
        icon: Users,
        countKey: "groups",
        children: [
          { href: "/groups", label: "My Group Info" },
          { href: "/groups#create", label: "Create Group" },
        ],
      },
      {
        id: "proposals",
        title: "IRS / Proposal",
        href: "/proposals",
        icon: FileSearch,
        countKey: "proposals",
        children: [
          { href: "/proposals#submit", label: "Submit IRS & Similarity" },
          { href: "/proposals", label: "Proposal Status" },
        ],
      },
      {
        id: "panels",
        title: "Assigned Panel",
        href: "/panels",
        icon: UsersRound,
        countKey: "panels",
        children: [{ href: "/panels", label: "View Assigned Panel" }],
      },
      {
        id: "rooms",
        title: "Room & Gate List",
        href: "/rooms",
        icon: Building2,
        children: [{ href: "/rooms", label: "View Rooms & Gates" }],
      },
      {
        id: "rubrics",
        title: "Rubrics",
        href: "/rubrics",
        icon: ListChecks,
        children: [{ href: "/rubrics", label: "View Evaluation Rubrics" }],
      },
      {
        id: "schemes",
        title: "Grading Scheme",
        href: "/schemes",
        icon: Calculator,
        children: [{ href: "/schemes", label: "View Mark Distribution" }],
      },
      {
        id: "results",
        title: "Marksheet & Results",
        href: "/results",
        icon: Award,
        children: [{ href: "/results", label: "My Complete Marksheet" }],
      },
    ];
  }

  if (workspace === "supervisor") {
    return [
      {
        id: "dashboard",
        title: "Dashboard",
        href: "/dashboard",
        icon: LayoutDashboard,
        children: [
          { href: "/dashboard", label: "Supervision Overview" },
          { href: "/notifications", label: "Notifications" },
        ],
      },
      {
        id: "groups",
        title: "Group Management",
        href: "/groups",
        icon: Users,
        countKey: "groups",
        children: [{ href: "/groups", label: "Assigned Groups" }],
      },
      {
        id: "proposals",
        title: "Proposal / IRS",
        href: "/proposals",
        icon: FileSearch,
        countKey: "proposals",
        children: [{ href: "/proposals", label: "Assigned Proposals" }],
      },
      {
        id: "panels",
        title: "Panel Allocation",
        href: "/panels",
        icon: UsersRound,
        children: [{ href: "/panels", label: "View Assignments" }],
      },
      {
        id: "evaluations",
        title: "Evaluation Management",
        href: "/evaluations",
        icon: ClipboardCheck,
        countKey: "evaluations",
        children: [{ href: "/evaluations", label: "Evaluate Assigned Groups" }],
      },
      {
        id: "results",
        title: "Marksheet & Results",
        href: "/results",
        icon: Award,
        children: [{ href: "/results", label: "Group Results" }],
      },
      {
        id: "rooms",
        title: "Room & Gate List",
        href: "/rooms",
        icon: Building2,
        children: [{ href: "/rooms", label: "View Rooms & Gates" }],
      },
      {
        id: "rubrics",
        title: "Rubrics",
        href: "/rubrics",
        icon: ListChecks,
        children: [{ href: "/rubrics", label: "View Rubrics" }],
      },
      {
        id: "schemes",
        title: "Grading Scheme",
        href: "/schemes",
        icon: Calculator,
        children: [{ href: "/schemes", label: "View Grading Scheme" }],
      },
    ];
  }

  if (workspace === "evaluator") {
    return [
      {
        id: "dashboard",
        title: "Dashboard",
        href: "/dashboard",
        icon: LayoutDashboard,
        children: [
          { href: "/dashboard", label: "Panel Overview" },
          { href: "/notifications", label: "Notifications" },
        ],
      },
      {
        id: "evaluations",
        title: "Evaluation Management",
        href: "/evaluations",
        icon: ClipboardCheck,
        countKey: "evaluations",
        children: [{ href: "/evaluations", label: "Rubric-Based Scoring" }],
      },
      {
        id: "panels",
        title: "Panel Allocation",
        href: "/panels",
        icon: UsersRound,
        countKey: "panels",
        children: [{ href: "/panels", label: "My Panel Assignments" }],
      },
      {
        id: "groups",
        title: "Assigned Groups",
        href: "/groups",
        icon: Users,
        children: [{ href: "/groups", label: "View Groups" }],
      },
      {
        id: "proposals",
        title: "Assigned Proposals",
        href: "/proposals",
        icon: FileSearch,
        children: [{ href: "/proposals", label: "View IRS Records" }],
      },
      {
        id: "rooms",
        title: "Room & Gate List",
        href: "/rooms",
        icon: Building2,
        children: [{ href: "/rooms", label: "View Rooms & Gates" }],
      },
      {
        id: "rubrics",
        title: "Rubrics",
        href: "/rubrics",
        icon: ListChecks,
        children: [{ href: "/rubrics", label: "View Rubrics" }],
      },
      {
        id: "schemes",
        title: "Grading Scheme",
        href: "/schemes",
        icon: Calculator,
        children: [{ href: "/schemes", label: "View Grading Scheme" }],
      },
    ];
  }

  // Industry Partner
  return [
    {
      id: "dashboard",
      title: "Dashboard",
      href: "/dashboard",
      icon: LayoutDashboard,
      children: [
        { href: "/dashboard", label: "Partner Overview" },
        { href: "/notifications", label: "Notifications" },
      ],
    },
    {
      id: "rooms",
      title: "Room & Gate List",
      href: "/rooms",
      icon: Building2,
      children: [{ href: "/rooms", label: "View Rooms & Gates" }],
    },
    {
      id: "rubrics",
      title: "Rubrics",
      href: "/rubrics",
      icon: ListChecks,
      children: [{ href: "/rubrics", label: "View Evaluation Rubrics" }],
    },
    {
      id: "schemes",
      title: "Grading Scheme",
      href: "/schemes",
      icon: Calculator,
      children: [{ href: "/schemes", label: "View Grading Scheme" }],
    },
  ];
}

export function PortalShell({ children }: { children: React.ReactNode }) {
  const { user, loading, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [counts, setCounts] = useState<SidebarCounts>({
    students: 0,
    groups: 0,
    proposals: 0,
    panels: 0,
    evaluations: 0,
    notifications: 0,
  });
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const [darkMode, setDarkMode] = useState(false);

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  useEffect(() => {
    if (!user) return;
    Promise.all([
      apiRequest<NotificationItem[]>("/api/v1/notifications").catch(() => []),
      apiRequest<SidebarCounts>("/api/v1/sidebar-counts").catch(() => ({
        students: 0,
        groups: 0,
        proposals: 0,
        panels: 0,
        evaluations: 0,
        notifications: 0,
      })),
    ]).then(([notifs, cnts]) => {
      setNotifications(notifs);
      setCounts(cnts);
    });
  }, [user, pathname]);

  const toggleTheme = () => {
    const next = !darkMode;
    setDarkMode(next);
    if (typeof document !== "undefined") {
      document.documentElement.classList.toggle("dark", next);
    }
  };

  const openNotification = async (n: NotificationItem) => {
    if (n.status === "unread") {
      try {
        await apiRequest(`/api/v1/notifications/${n.notification_id}/read`, { method: "POST" });
        setNotifications((prev) =>
          prev.map((item) =>
            item.notification_id === n.notification_id ? { ...item, status: "read" } : item
          )
        );
      } catch {
        // ignore
      }
    }
    setNotifOpen(false);
    router.push(n.action_url || "/notifications");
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
  const sections = getSidebarSections(workspace);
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
      <div className="flex h-[64px] shrink-0 items-center gap-3 border-b border-[#E8ECF3] px-5 dark:border-slate-800/90">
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
            {WORKSPACE_META[workspace]}
          </p>
        </div>
      </div>

      {/* Hierarchical Main Headings + Subheadings + Dynamic Counters */}
      <nav className="flex-1 space-y-1.5 overflow-y-auto px-3 py-4" aria-label="Primary">
        {sections.map((sec) => {
          const Icon = sec.icon;
          const baseHref = sec.href.split("#")[0];
          const isActiveSection =
            pathname === baseHref ||
            sec.children.some((c) => pathname === c.href.split("#")[0]);
          const isOpen = collapsed[sec.id] !== undefined ? !collapsed[sec.id] : isActiveSection || sec.children.length > 1;
          const badgeVal = sec.countKey ? counts[sec.countKey] : 0;

          return (
            <div key={sec.id} className="rounded-xl">
              <div
                className={`flex items-center justify-between rounded-xl px-2.5 py-2 text-[13px] font-semibold transition ${
                  isActiveSection
                    ? "bg-[#EDE9FE] text-[#4F46E5] dark:bg-indigo-950/70 dark:text-indigo-300"
                    : "text-[#172033] hover:bg-[#F5F7FB] dark:text-slate-200 dark:hover:bg-slate-800/60"
                }`}
              >
                <Link
                  href={sec.href}
                  onClick={() => setMobileOpen(false)}
                  className="flex min-w-0 flex-1 items-center gap-2.5"
                >
                  <Icon
                    className={`h-4 w-4 shrink-0 ${
                      isActiveSection
                        ? "text-[#4F46E5] dark:text-indigo-300"
                        : "text-[#718096] dark:text-slate-400"
                    }`}
                  />
                  <span className="truncate">{sec.title}</span>
                </Link>

                <div className="flex shrink-0 items-center gap-1">
                  {badgeVal > 0 && (
                    <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-[#4F46E5] px-1.5 text-[10.5px] font-semibold text-white">
                      {badgeVal}
                    </span>
                  )}
                  <button
                    type="button"
                    aria-label={`Toggle ${sec.title} subheadings`}
                    onClick={() =>
                      setCollapsed((prev) => ({ ...prev, [sec.id]: isOpen }))
                    }
                    className="rounded p-0.5 text-[#94A3B8] hover:text-[#475569]"
                  >
                    {isOpen ? (
                      <ChevronDown className="h-3.5 w-3.5" />
                    ) : (
                      <ChevronRight className="h-3.5 w-3.5" />
                    )}
                  </button>
                </div>
              </div>

              {isOpen && (
                <div className="mt-0.5 space-y-0.5 pl-8 pr-2">
                  {sec.children.map((sub) => {
                    const subPath = sub.href.split("#")[0];
                    const subActive = pathname === subPath && !sub.href.includes("#");
                    return (
                      <Link
                        key={sub.href}
                        href={sub.href}
                        onClick={() => setMobileOpen(false)}
                        className={`block truncate rounded-lg px-2.5 py-1.5 text-[12px] font-medium transition ${
                          subActive
                            ? "text-[#4F46E5] dark:text-indigo-300"
                            : "text-[#64748B] hover:bg-[#F5F7FB] hover:text-[#172033] dark:text-slate-400 dark:hover:bg-slate-800/60 dark:hover:text-slate-100"
                        }`}
                      >
                        {sub.label}
                      </Link>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}
      </nav>

      {/* Bottom Profile Card (Links to Profile & Change Password) */}
      <div className="shrink-0 border-t border-[#E8ECF3] p-3.5 dark:border-slate-800/90">
        <Link
          href="/profile"
          onClick={() => setMobileOpen(false)}
          title="Profile & Change Password"
          className="group flex items-center gap-3 rounded-xl bg-[#F5F7FB] p-2.5 transition hover:bg-[#EDE9FE]/50 dark:bg-slate-800/60 dark:hover:bg-slate-800"
        >
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#EDE9FE] text-xs font-semibold text-[#4F46E5] dark:bg-indigo-950 dark:text-indigo-300">
            {initials || "CU"}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-[12px] font-semibold text-[#172033] dark:text-white">
              {user.full_name}
            </p>
            <p className="truncate text-[10.5px] text-[#718096] dark:text-slate-400">
              {user.roles.map((r) => ROLE_LABELS[r] || r).join(" · ")}
            </p>
          </div>
          <Settings className="h-4 w-4 shrink-0 text-[#94A3B8] transition group-hover:text-[#4F46E5]" />
        </Link>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#F5F7FB] dark:bg-[#0B1120]">
      <aside className="hidden w-[264px] shrink-0 border-r border-[#E8ECF3] bg-white lg:block dark:border-slate-800/90 dark:bg-[#111827]">
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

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
                FYP Management System · {WORKSPACE_META[workspace]}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle color theme"
              title="Toggle light/dark mode"
              className="flex h-9 w-9 items-center justify-center rounded-lg text-[#718096] transition hover:bg-[#F5F7FB] hover:text-[#172033] dark:text-slate-300 dark:hover:bg-slate-800"
            >
              {darkMode ? <Sun className="h-[17px] w-[17px]" /> : <Moon className="h-[17px] w-[17px]" />}
            </button>

            <button
              type="button"
              onClick={() => setNotifOpen((v) => !v)}
              aria-label="Notifications"
              title="Notification Center"
              className="relative flex h-9 w-9 items-center justify-center rounded-lg text-[#718096] transition hover:bg-[#F5F7FB] hover:text-[#172033] dark:text-slate-300 dark:hover:bg-slate-800"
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

        {/* Centralized Notification Popover with Action Redirect */}
        {notifOpen && (
          <div className="fixed right-4 top-[70px] z-40 w-96 max-w-[92vw] portal-card p-4 shadow-popover">
            <div className="mb-3 flex items-center justify-between border-b border-[#E8ECF3] pb-2.5 dark:border-slate-800">
              <h3 className="text-[13.5px] font-semibold text-[#172033] dark:text-white">
                Notifications ({unreadCount} unread)
              </h3>
              <div className="flex items-center gap-2">
                <Link
                  href="/notifications"
                  onClick={() => setNotifOpen(false)}
                  className="text-[11px] font-semibold text-[#4F46E5] hover:underline"
                >
                  View All
                </Link>
                <button
                  type="button"
                  onClick={() => setNotifOpen(false)}
                  aria-label="Close notifications"
                  className="rounded-md p-1 text-[#718096] hover:bg-[#F5F7FB] dark:hover:bg-slate-800"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>
            <div className="max-h-80 space-y-2 overflow-y-auto">
              {notifications.length === 0 ? (
                <p className="py-6 text-center text-xs text-[#94A3B8]">No notifications yet.</p>
              ) : (
                notifications.slice(0, 10).map((n) => (
                  <button
                    key={n.notification_id}
                    type="button"
                    onClick={() => void openNotification(n)}
                    className={`w-full rounded-xl border p-3 text-left text-xs transition hover:border-[#4F46E5]/50 ${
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
                      <span className="text-[10.5px] font-semibold text-[#4F46E5]">Open →</span>
                    </div>
                    <p className="mt-1.5 leading-relaxed text-[#475569] dark:text-slate-300">
                      {n.message}
                    </p>
                  </button>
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
