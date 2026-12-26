"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Check, Copy, Mail, UserPlus } from "lucide-react";
import { ApiError, apiRequest, ROLE_LABELS, unwrapList } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { PortalShell } from "@/components/layout/PortalShell";
import {
  AlertBanner,
  DataTable,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "@/components/ui/Primitives";

interface StaffUserRow {
  user_id: string;
  full_name: string;
  email: string;
  mobile?: string | null;
  account_status: string;
  roles: string[];
}

interface InvitationReceipt {
  full_name: string;
  username: string;
  role_code: string;
  temporary_password: string;
  login_path: string;
  change_password_path: string;
  instructions: string;
}

export default function InvitationsPage() {
  const { user, hasPermission } = useAuth();
  const [directory, setDirectory] = useState<StaffUserRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<InvitationReceipt | null>(null);
  const [copied, setCopied] = useState(false);

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [mobile, setMobile] = useState("");
  const [roleCode, setRoleCode] = useState("supervisor");
  const [department, setDepartment] = useState("Department of Management Sciences (DMS)");
  const [companyName, setCompanyName] = useState("");
  const [designation, setDesignation] = useState("Technical Partner");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiRequest<{ items: StaffUserRow[] }>("/api/v1/admin/users?limit=150");
      const all = unwrapList(res).filter((u) => !u.roles.includes("student"));
      setDirectory(all);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load staff directory.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (user && hasPermission("users:academic_manage")) {
      void load();
    } else if (user) {
      setLoading(false);
    }
  }, [user, hasPermission, load]);

  const sendInvitation = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setReceipt(null);
    setCopied(false);
    const isIndustry = roleCode.startsWith("industry");
    try {
      const res = await apiRequest<InvitationReceipt>("/api/v1/invitations", {
        method: "POST",
        body: {
          full_name: fullName.trim(),
          email: email.trim(),
          mobile: mobile.trim() || null,
          role_code: roleCode,
          department: isIndustry ? null : department.trim(),
          company_name: isIndustry ? companyName.trim() || "Industry Partner Org" : null,
          designation: isIndustry ? designation.trim() : null,
        },
      });
      setReceipt(res);
      setFullName("");
      setEmail("");
      setMobile("");
      setCompanyName("");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Invitation failed.");
    }
  };

  const copyInviteEmail = async () => {
    if (!receipt || typeof navigator === "undefined") return;
    const origin =
      typeof window !== "undefined" ? window.location.origin : "https://comsats-fyp-web.vercel.app";
    const body = [
      `COMSATS FYP Management System — Account Invitation (${ROLE_LABELS[receipt.role_code] || receipt.role_code})`,
      `Name: ${receipt.full_name}`,
      `Username / Email: ${receipt.username}`,
      `Temporary Password: ${receipt.temporary_password}`,
      `Login Link: ${origin}${receipt.login_path}`,
      `Change Password After Login: ${origin}${receipt.change_password_path}`,
    ].join("\n");
    await navigator.clipboard.writeText(body);
    setCopied(true);
    setTimeout(() => setCopied(false), 2500);
  };

  if (!hasPermission("users:academic_manage")) {
    return (
      <PortalShell>
        <AlertBanner tone="warning" message="User Invitations are restricted to the FYP Coordinator." />
      </PortalShell>
    );
  }

  const isIndustry = roleCode.startsWith("industry");

  return (
    <PortalShell>
      <PageHeader
        title="Faculty, Supervisor, Panel & Industry Invitations"
        subtitle="Create and invite Faculty Members, Supervisors, Panel Members, and Industry Partners with role-specific credentials, login link, and password-change option."
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="portal-card p-6 lg:col-span-6">
          <div className="mb-4 flex items-center gap-2">
            <UserPlus className="h-4 w-4 text-[#4F46E5]" />
            <h2 className="text-[15px] font-semibold text-[#172033] dark:text-white">
              Invite Staff or Industry Partner
            </h2>
          </div>
          <form onSubmit={sendInvitation} className="space-y-3.5">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="form-label">Full Name</label>
                <input
                  required
                  minLength={2}
                  className="form-input"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="e.g. Dr. Salman Ahmad"
                />
              </div>
              <div>
                <label className="form-label">Assigned Role</label>
                <select
                  className="form-input"
                  value={roleCode}
                  onChange={(e) => setRoleCode(e.target.value)}
                >
                  <option value="supervisor">Supervisor (DMS Faculty)</option>
                  <option value="faculty_evaluator">Faculty / Panel Member</option>
                  <option value="industry_partner">Industry Partner</option>
                  <option value="industry_evaluator">Industry Panel Evaluator</option>
                </select>
              </div>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="form-label">Email (Login Username)</label>
                <input
                  required
                  type="email"
                  className="form-input"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="user@comsats.edu.pk"
                />
              </div>
              <div>
                <label className="form-label">Phone (Optional)</label>
                <input
                  className="form-input"
                  value={mobile}
                  onChange={(e) => setMobile(e.target.value)}
                  placeholder="+92-300-1234567"
                />
              </div>
            </div>

            {isIndustry ? (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="form-label">Company / Organization Name</label>
                  <input
                    required
                    className="form-input"
                    value={companyName}
                    onChange={(e) => setCompanyName(e.target.value)}
                    placeholder="e.g. Analytics Corp"
                  />
                </div>
                <div>
                  <label className="form-label">Designation</label>
                  <input
                    className="form-input"
                    value={designation}
                    onChange={(e) => setDesignation(e.target.value)}
                  />
                </div>
              </div>
            ) : (
              <div>
                <label className="form-label">Department</label>
                <input
                  required
                  className="form-input"
                  value={department}
                  onChange={(e) => setDepartment(e.target.value)}
                />
              </div>
            )}

            <button type="submit" className="btn-primary">
              <Mail className="h-4 w-4" />
              Create Account &amp; Generate Invitation Email
            </button>
          </form>
        </section>

        <section className="portal-card p-6 lg:col-span-6">
          <h2 className="text-[15px] font-semibold text-[#172033] dark:text-white">
            Generated Invitation Email &amp; Initial Credentials
          </h2>
          {!receipt ? (
            <p className="mt-3 text-xs leading-relaxed text-[#718096]">
              When you invite a Faculty Member, Supervisor, Panel Member, or Industry Partner,
              their account is created with a secure Argon2id-hashed temporary password and an
              invitation summary appears here ready to share or test immediately at <code>/login</code>.
            </p>
          ) : (
            <div className="mt-4 space-y-3 rounded-xl border border-emerald-200 bg-[#DDF7EE]/50 p-4 text-xs dark:border-emerald-800 dark:bg-emerald-950/40">
              <p className="font-semibold text-[#047857] dark:text-emerald-300">
                Invitation Ready for {receipt.full_name} ({ROLE_LABELS[receipt.role_code] || receipt.role_code})
              </p>
              <div className="space-y-1.5 font-mono text-[11.5px] text-[#172033] dark:text-slate-200">
                <p><strong>Username:</strong> {receipt.username}</p>
                <p><strong>Temporary Password:</strong> {receipt.temporary_password}</p>
                <p><strong>Login Link:</strong> {receipt.login_path}</p>
                <p><strong>Change Password:</strong> {receipt.change_password_path} (Profile &amp; Security)</p>
              </div>
              <p className="text-[11.5px] text-[#475569] dark:text-slate-300">{receipt.instructions}</p>
              <button type="button" onClick={() => void copyInviteEmail()} className="btn-primary text-xs">
                {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                {copied ? "Copied Email Credentials" : "Copy Invitation Email"}
              </button>
            </div>
          )}
        </section>
      </div>

      <section id="directory" className="mt-8 space-y-3">
        <h2 className="text-base font-semibold text-[#172033] dark:text-white">
          Faculty, Supervisors, Panel Members &amp; Industry Partners ({directory.length})
        </h2>
        {loading ? (
          <LoadingState />
        ) : (
          <DataTable
            rows={directory}
            rowKey={(u) => u.user_id}
            columns={[
              { header: "Full Name", render: (u) => <span className="font-semibold">{u.full_name}</span> },
              { header: "Email / Username", render: (u) => u.email },
              {
                header: "Assigned Roles",
                render: (u) => u.roles.map((r) => ROLE_LABELS[r] || r).join(", "),
              },
              { header: "Status", render: (u) => <StatusBadge status={u.account_status} /> },
            ]}
          />
        )}
      </section>
    </PortalShell>
  );
}
