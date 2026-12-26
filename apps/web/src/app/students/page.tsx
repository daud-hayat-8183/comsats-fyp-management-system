"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Check, Copy, ExternalLink, Search, ShieldAlert } from "lucide-react";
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

interface EnrolledStudent {
  student_id: string;
  user_id: string;
  full_name: string;
  email: string;
  mobile: string | null;
  registration_no: string;
  completed_credit_hours: number;
  batch_id: string;
  batch_code: string;
  batch_name: string;
  group_code: string | null;
  group_title: string | null;
  group_status: string;
  account_status: string;
}

interface BatchItem {
  batch_id: string;
  batch_code: string;
}

export default function StudentsManagementPage() {
  const { user, hasPermission } = useAuth();
  const [students, setStudents] = useState<EnrolledStudent[]>([]);
  const [ineligibleBlocked, setIneligibleBlocked] = useState(0);
  const [batches, setBatches] = useState<BatchItem[]>([]);
  const [search, setSearch] = useState("");
  const [batchFilter, setBatchFilter] = useState("");
  const [groupFilter, setGroupFilter] = useState("");
  const [copied, setCopied] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(
    async (q = search, b = batchFilter, g = groupFilter) => {
      setLoading(true);
      setError(null);
      try {
        const params = new URLSearchParams();
        if (q.trim()) params.set("search", q.trim());
        if (b) params.set("batch_id", b);
        if (g) params.set("group_status", g);
        const [stuRes, ov] = await Promise.all([
          apiRequest<{
            total: number;
            ineligible_blocked_count: number;
            items: EnrolledStudent[];
          }>(`/api/v1/students?${params.toString()}`),
          apiRequest<{ batches: BatchItem[] }>("/api/v1/academic/overview").catch(() => ({
            batches: [],
          })),
        ]);
        setStudents(unwrapList(stuRes));
        setIneligibleBlocked(stuRes.ineligible_blocked_count || 0);
        setBatches(ov.batches || []);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Failed to load enrolled students.");
      } finally {
        setLoading(false);
      }
    },
    [search, batchFilter, groupFilter]
  );

  useEffect(() => {
    if (user && hasPermission("users:read")) {
      void load();
    } else if (user) {
      setLoading(false);
    }
  }, [user, hasPermission]); // eslint-disable-line react-hooks/exhaustive-deps

  const regUrl =
    typeof window !== "undefined"
      ? `${window.location.origin}/register-student`
      : "https://comsats-fyp-web.vercel.app/register-student";

  const copyLink = async () => {
    if (typeof navigator === "undefined") return;
    await navigator.clipboard.writeText(regUrl);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  if (!hasPermission("users:read")) {
    return (
      <PortalShell>
        <AlertBanner tone="warning" message="Student Management is restricted to the FYP Coordinator." />
      </PortalShell>
    );
  }

  return (
    <PortalShell>
      <PageHeader
        title="Student Management"
        subtitle="Enrolled students who passed the 19-credit-hour eligibility check and completed account creation. Ineligible attempts are excluded automatically."
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}

      {/* Supervisor/Student Registration Link Card */}
      <section
        id="registration-link"
        className="portal-card mb-6 flex flex-col justify-between gap-4 p-5 sm:flex-row sm:items-center"
      >
        <div>
          <h2 className="text-[14.5px] font-semibold text-[#172033] dark:text-white">
            Student Self-Registration Link (19 Credit-Hour Gate)
          </h2>
          <p className="mt-0.5 text-xs text-[#718096] dark:text-slate-400">
            Supervisors share this link with students. Students with &lt;19 credits are blocked before password creation.
          </p>
          <p className="mt-1.5 font-mono text-xs text-[#4F46E5] dark:text-indigo-300">{regUrl}</p>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          {ineligibleBlocked > 0 && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
              <ShieldAlert className="h-3.5 w-3.5" />
              {ineligibleBlocked} Ineligible Blocked
            </span>
          )}
          <button type="button" onClick={() => void copyLink()} className="btn-secondary text-xs">
            {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
            {copied ? "Copied" : "Copy Link"}
          </button>
          <a href="/register-student" target="_blank" rel="noreferrer" className="btn-primary text-xs">
            <ExternalLink className="h-3.5 w-3.5" />
            Open Form
          </a>
        </div>
      </section>

      {/* Search & Filters */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void load(search, batchFilter, groupFilter);
        }}
        className="mb-4 flex flex-wrap items-center gap-2.5"
      >
        <div className="relative min-w-[240px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[#94A3B8]" />
          <input
            className="form-input pl-9 text-xs"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by Student Name, Email, Registration No, or Phone..."
          />
        </div>
        <select
          className="form-input w-40 text-xs"
          value={batchFilter}
          onChange={(e) => {
            setBatchFilter(e.target.value);
            void load(search, e.target.value, groupFilter);
          }}
        >
          <option value="">All Batches</option>
          {batches.map((b) => (
            <option key={b.batch_id} value={b.batch_id}>
              {b.batch_code}
            </option>
          ))}
        </select>
        <select
          className="form-input w-44 text-xs"
          value={groupFilter}
          onChange={(e) => {
            setGroupFilter(e.target.value);
            void load(search, batchFilter, e.target.value);
          }}
        >
          <option value="">All Group Statuses</option>
          <option value="grouped">Assigned to Group</option>
          <option value="unassigned">No Group Yet</option>
        </select>
        <button type="submit" className="btn-primary px-4 py-2 text-xs">
          Search
        </button>
      </form>

      {loading ? (
        <LoadingState />
      ) : (
        <DataTable
          rows={students}
          rowKey={(s) => s.student_id}
          emptyTitle="No matching enrolled students"
          emptyDescription="Only eligible students (≥ 19 credit hours) who completed account creation appear here."
          columns={[
            {
              header: "Student Name & Email",
              render: (s) => (
                <div>
                  <p className="font-semibold text-[#172033] dark:text-white">{s.full_name}</p>
                  <p className="text-xs text-[#718096]">{s.email}</p>
                </div>
              ),
            },
            {
              header: "Registration No",
              render: (s) => (
                <span className="font-semibold text-[#4F46E5] dark:text-indigo-300">
                  {s.registration_no}
                </span>
              ),
            },
            {
              header: "Credit Hours",
              render: (s) => <span className="font-medium">{s.completed_credit_hours} cr</span>,
            },
            { header: "Batch", render: (s) => s.batch_code },
            {
              header: "Group Status",
              render: (s) =>
                s.group_code ? (
                  <div>
                    <span className="font-semibold">{s.group_code}</span>{" "}
                    <StatusBadge status={s.group_status} />
                  </div>
                ) : (
                  <StatusBadge status="draft" label="Unassigned" />
                ),
            },
            {
              header: "Account Status",
              render: (s) => <StatusBadge status={s.account_status} />,
            },
          ]}
        />
      )}
    </PortalShell>
  );
}
