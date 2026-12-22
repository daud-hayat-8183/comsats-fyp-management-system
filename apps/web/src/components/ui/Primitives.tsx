"use client";

import React from "react";
import { AlertCircle, CheckCircle2, Info, Loader2, ShieldAlert, X } from "lucide-react";

const STATUS_STYLES: Record<string, string> = {
  active:
    "bg-[#DDF7EE] text-[#047857] border-[#A7F3D0]/70 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/70",
  approved:
    "bg-[#DDF7EE] text-[#047857] border-[#A7F3D0]/70 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/70",
  accepted:
    "bg-[#DDF7EE] text-[#047857] border-[#A7F3D0]/70 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/70",
  clean:
    "bg-[#DDF7EE] text-[#047857] border-[#A7F3D0]/70 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/70",
  completed:
    "bg-[#DDF7EE] text-[#047857] border-[#A7F3D0]/70 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/70",
  eligible:
    "bg-[#DDF7EE] text-[#047857] border-[#A7F3D0]/70 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/70",
  pass:
    "bg-[#DDF7EE] text-[#047857] border-[#A7F3D0]/70 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/70",
  released:
    "bg-[#DDF7EE] text-[#047857] border-[#A7F3D0]/70 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/70",
  verified:
    "bg-[#DDF7EE] text-[#047857] border-[#A7F3D0]/70 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/70",
  locked:
    "bg-[#EDE9FE] text-[#4F46E5] border-[#DDD6FE] dark:bg-indigo-950/60 dark:text-indigo-300 dark:border-indigo-800/70",
  submitted:
    "bg-[#E8F0FF] text-[#2563EB] border-[#BFDBFE]/80 dark:bg-blue-950/60 dark:text-blue-300 dark:border-blue-800/70",
  taken:
    "bg-[#E8F0FF] text-[#2563EB] border-[#BFDBFE]/80 dark:bg-blue-950/60 dark:text-blue-300 dark:border-blue-800/70",
  pending:
    "bg-[#FEF3C7] text-[#B45309] border-[#FDE68A] dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800/70",
  draft:
    "bg-[#F1F5F9] text-[#475569] border-[#E2E8F0] dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  queued:
    "bg-[#FEF3C7] text-[#B45309] border-[#FDE68A] dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800/70",
  under_review:
    "bg-[#FEF3C7] text-[#B45309] border-[#FDE68A] dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800/70",
  pending_policy:
    "bg-[#FEF3C7] text-[#B45309] border-[#FDE68A] dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800/70",
  changes_requested:
    "bg-[#FEF3C7] text-[#B45309] border-[#FDE68A] dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800/70",
  rejected:
    "bg-[#FEE2E2] text-[#B91C1C] border-[#FECACA] dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800/70",
  failed:
    "bg-[#FEE2E2] text-[#B91C1C] border-[#FECACA] dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800/70",
  fail:
    "bg-[#FEE2E2] text-[#B91C1C] border-[#FECACA] dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800/70",
  infected:
    "bg-[#FEE2E2] text-[#B91C1C] border-[#FECACA] dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800/70",
  scan_failed:
    "bg-[#FEE2E2] text-[#B91C1C] border-[#FECACA] dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800/70",
  suspended:
    "bg-[#FEE2E2] text-[#B91C1C] border-[#FECACA] dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800/70",
  dead_letter:
    "bg-[#FEE2E2] text-[#B91C1C] border-[#FECACA] dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800/70",
  not_eligible:
    "bg-[#FEE2E2] text-[#B91C1C] border-[#FECACA] dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800/70",
};

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  const key = (status || "").toLowerCase();
  const cls =
    STATUS_STYLES[key] ||
    "bg-[#F1F5F9] text-[#475569] border-[#E2E8F0] dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700";
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11.5px] font-medium capitalize ${cls}`}
    >
      {label || status.replace(/_/g, " ")}
    </span>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
  badge,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  badge?: React.ReactNode;
}) {
  return (
    <div className="mb-7 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {badge && <div className="mb-2">{badge}</div>}
        <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.02em] text-[#172033] dark:text-white sm:text-[28px]">
          {title}
        </h1>
        {subtitle && (
          <p className="mt-1.5 max-w-3xl text-[13.5px] leading-relaxed text-[#718096] dark:text-slate-400">
            {subtitle}
          </p>
        )}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2.5">{actions}</div>}
    </div>
  );
}

export function LoadingState({ label = "Loading authorized records..." }: { label?: string }) {
  return (
    <div className="portal-card flex items-center justify-center gap-3 p-12 text-[13.5px] text-[#718096] dark:text-slate-400">
      <Loader2 className="h-5 w-5 animate-spin text-[#4F46E5] dark:text-indigo-400" />
      <span>{label}</span>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="portal-card flex flex-col items-center justify-center p-10 text-center">
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-[#F5F7FB] text-[#94A3B8] dark:bg-slate-800">
        <Info className="h-5 w-5" />
      </div>
      <h3 className="text-[14px] font-semibold text-[#172033] dark:text-slate-200">{title}</h3>
      <p className="mt-1 max-w-md text-[12.5px] leading-relaxed text-[#718096] dark:text-slate-400">
        {description}
      </p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function AlertBanner({
  tone,
  title,
  message,
  onDismiss,
}: {
  tone: "error" | "success" | "warning" | "info";
  title?: string;
  message: string;
  onDismiss?: () => void;
}) {
  const palette = {
    error:
      "border-rose-200/80 bg-rose-50/90 text-rose-900 dark:border-rose-800/80 dark:bg-rose-950/60 dark:text-rose-200",
    success:
      "border-emerald-200/80 bg-[#DDF7EE]/70 text-emerald-950 dark:border-emerald-800/80 dark:bg-emerald-950/60 dark:text-emerald-200",
    warning:
      "border-amber-200/80 bg-amber-50/90 text-amber-950 dark:border-amber-800/80 dark:bg-amber-950/60 dark:text-amber-200",
    info:
      "border-indigo-200/80 bg-[#EDE9FE]/60 text-indigo-950 dark:border-indigo-800/80 dark:bg-indigo-950/50 dark:text-indigo-200",
  }[tone];
  const Icon =
    tone === "success"
      ? CheckCircle2
      : tone === "error"
        ? AlertCircle
        : tone === "warning"
          ? ShieldAlert
          : Info;

  return (
    <div
      role="alert"
      className={`mb-5 flex items-start gap-3 rounded-xl border p-4 text-[13px] ${palette}`}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="flex-1">
        {title && <p className="font-semibold">{title}</p>}
        <p className="leading-relaxed opacity-95">{message}</p>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss alert"
          className="rounded-md p-0.5 opacity-70 transition hover:opacity-100"
        >
          <X className="h-4 w-4" />
        </button>
      )}
    </div>
  );
}

export type StatAccent = "indigo" | "mint" | "lavender" | "blue";

const ACCENT_MAP: Record<StatAccent, string> = {
  indigo: "bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/70 dark:text-indigo-300",
  mint: "bg-[#DDF7EE] text-[#10B981] dark:bg-emerald-950/70 dark:text-emerald-300",
  lavender: "bg-[#EDE9FE] text-[#8065E8] dark:bg-purple-950/70 dark:text-purple-300",
  blue: "bg-[#E8F0FF] text-[#2563EB] dark:bg-blue-950/70 dark:text-blue-300",
};

export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  accent = "indigo",
}: {
  label: string;
  value: string | number;
  hint?: string;
  icon?: React.ComponentType<{ className?: string }>;
  accent?: StatAccent;
}) {
  return (
    <div className="portal-card-interactive flex h-full flex-col justify-between p-5">
      <div className="flex items-start justify-between gap-3">
        <p className="text-[12.5px] font-medium capitalize text-[#718096] dark:text-slate-400">
          {label}
        </p>
        {Icon && (
          <div
            className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${ACCENT_MAP[accent]}`}
          >
            <Icon className="h-[18px] w-[18px]" />
          </div>
        )}
      </div>
      <div className="mt-3">
        <p className="text-[32px] font-semibold leading-none tracking-[-0.02em] text-[#172033] dark:text-white">
          {value}
        </p>
        {hint && (
          <p className="mt-2 text-[11.5px] text-[#94A3B8] dark:text-slate-500">{hint}</p>
        )}
      </div>
    </div>
  );
}

export function Modal({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#172033]/40 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
    >
      <div className="portal-card max-h-[90vh] w-full max-w-xl overflow-y-auto p-6 shadow-popover">
        <div className="mb-5 flex items-center justify-between border-b border-[#E8ECF3] pb-3.5 dark:border-slate-800">
          <h2 className="text-[16px] font-semibold text-[#172033] dark:text-white">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close dialog"
            className="rounded-lg p-1.5 text-[#718096] transition hover:bg-[#F5F7FB] hover:text-[#172033] dark:hover:bg-slate-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  emptyTitle = "No records found",
  emptyDescription = "There are no authorized records matching this view.",
}: {
  columns: Array<{ header: string; render: (row: T) => React.ReactNode; className?: string }>;
  rows: T[];
  rowKey: (row: T, idx: number) => string;
  emptyTitle?: string;
  emptyDescription?: string;
}) {
  if (!rows.length) {
    return <EmptyState title={emptyTitle} description={emptyDescription} />;
  }
  return (
    <div className="portal-card overflow-hidden">
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-[#E8ECF3] text-left text-[13.5px] dark:divide-slate-800">
          <thead className="bg-[#F8FAFC] text-[11.5px] font-semibold uppercase tracking-wider text-[#718096] dark:bg-slate-900/80 dark:text-slate-400">
            <tr>
              {columns.map((c, i) => (
                <th key={i} className={`px-5 py-3.5 ${c.className || ""}`}>
                  {c.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-[#E8ECF3] bg-white dark:divide-slate-800/80 dark:bg-[#111827]">
            {rows.map((row, idx) => (
              <tr
                key={rowKey(row, idx)}
                className="transition-colors duration-150 hover:bg-[#F5F7FB]/70 dark:hover:bg-slate-800/40"
              >
                {columns.map((c, ci) => (
                  <td
                    key={ci}
                    className={`px-5 py-3.5 align-top text-[#172033] dark:text-slate-200 ${c.className || ""}`}
                  >
                    {c.render(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
