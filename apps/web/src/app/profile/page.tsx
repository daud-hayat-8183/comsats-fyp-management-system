"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { ShieldCheck } from "lucide-react";
import { ApiError, apiRequest, ROLE_LABELS } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { PortalShell } from "@/components/layout/PortalShell";
import { AlertBanner, PageHeader, StatusBadge } from "@/components/ui/Primitives";

export default function ProfilePage() {
  const { user, refreshUser } = useAuth();
  const router = useRouter();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [mobile, setMobile] = useState(user?.mobile || "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [mfaUri, setMfaUri] = useState<string | null>(null);
  const [mfaSecret, setMfaSecret] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiRequest("/api/v1/auth/me", {
        method: "PATCH",
        body: { full_name: fullName.trim(), mobile: mobile.trim() || null },
      });
      await refreshUser();
      setNotice("Profile updated.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not update profile.");
    }
  };

  const changePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiRequest("/api/v1/auth/change-password", {
        method: "POST",
        body: { current_password: currentPassword, new_password: newPassword },
      });
      setCurrentPassword("");
      setNewPassword("");
      setNotice("Password updated and other sessions revoked.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not change password.");
    }
  };

  const setupMfa = async () => {
    setError(null);
    try {
      const res = await apiRequest<{ otpauth_uri: string; secret_base32: string }>(
        "/api/v1/auth/mfa/setup",
        { method: "POST" }
      );
      setMfaUri(res.otpauth_uri);
      setMfaSecret(res.secret_base32);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not initialize MFA.");
    }
  };

  const enableMfa = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await apiRequest("/api/v1/auth/mfa/enable", {
        method: "POST",
        body: { totp_code: mfaCode.trim() },
      });
      setMfaUri(null);
      setMfaSecret(null);
      setMfaCode("");
      await refreshUser();
      setNotice("TOTP Multifactor Authentication enabled.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Invalid TOTP code.");
    }
  };

  const logoutAll = async () => {
    try {
      await apiRequest("/api/v1/auth/logout-all", { method: "POST" });
      router.replace("/login");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to revoke sessions.");
    }
  };

  return (
    <PortalShell>
      <PageHeader
        title="Profile & Account Security"
        subtitle="Manage your institutional profile, Argon2id credentials, TOTP MFA, and active session revocation."
        actions={
          <button type="button" onClick={logoutAll} className="btn-danger text-xs">
            Revoke All Active Sessions
          </button>
        }
      />

      {error && <AlertBanner tone="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner tone="success" message={notice} onDismiss={() => setNotice(null)} />}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="portal-card p-5">
          <h2 className="text-sm font-semibold text-navy-900 dark:text-white">Personal Information</h2>
          <p className="mt-1 text-xs text-slate-500">
            Assigned roles: {user?.roles.map((r) => ROLE_LABELS[r] || r).join(", ")}
          </p>
          <form onSubmit={saveProfile} className="mt-4 space-y-3">
            <div>
              <label className="form-label">Full Name</label>
              <input required className="form-input" value={fullName} onChange={(e) => setFullName(e.target.value)} />
            </div>
            <div>
              <label className="form-label">Mobile Number</label>
              <input className="form-input" value={mobile} onChange={(e) => setMobile(e.target.value)} />
            </div>
            <button type="submit" className="btn-primary">
              Save Changes
            </button>
          </form>
        </section>

        <section className="portal-card p-5">
          <h2 className="text-sm font-semibold text-navy-900 dark:text-white">Change Password</h2>
          <form onSubmit={changePassword} className="mt-4 space-y-3">
            <div>
              <label className="form-label">Current Password</label>
              <input type="password" required className="form-input" value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} />
            </div>
            <div>
              <label className="form-label">New Password (min 12 chars)</label>
              <input type="password" required minLength={12} className="form-input" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
            </div>
            <button type="submit" className="btn-primary">
              Update Password
            </button>
          </form>
        </section>

        <section className="portal-card p-5 lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-5 w-5 text-blue-700" />
              <h2 className="text-sm font-semibold text-navy-900 dark:text-white">
                Multifactor Authentication (TOTP)
              </h2>
            </div>
            <StatusBadge status={user?.mfa_enabled ? "active" : "draft"} label={user?.mfa_enabled ? "MFA Enabled" : "Not Enrolled"} />
          </div>

          {!user?.mfa_enabled && !mfaSecret && (
            <button type="button" onClick={setupMfa} className="btn-secondary mt-3">
              Initialize TOTP Authenticator Secret
            </button>
          )}

          {mfaSecret && (
            <form onSubmit={enableMfa} className="mt-4 space-y-3">
              <div className="rounded bg-slate-100 p-3 text-xs dark:bg-slate-800">
                <p className="font-semibold">Authenticator Secret (Base32):</p>
                <code className="break-all">{mfaSecret}</code>
                {mfaUri && <p className="mt-1 break-all text-[11px] text-slate-500">{mfaUri}</p>}
              </div>
              <div className="flex max-w-sm gap-2">
                <input
                  required
                  maxLength={6}
                  minLength={6}
                  placeholder="6-digit TOTP code"
                  className="form-input"
                  value={mfaCode}
                  onChange={(e) => setMfaCode(e.target.value)}
                />
                <button type="submit" className="btn-primary shrink-0">
                  Verify &amp; Enable
                </button>
              </div>
            </form>
          )}
        </section>
      </div>
    </PortalShell>
  );
}
