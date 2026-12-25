"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { ActorProfile, ApiError, apiRequest } from "./api";

interface AuthContextValue {
  user: ActorProfile | null;
  loading: boolean;
  refreshUser: () => Promise<ActorProfile | null>;
  logout: () => Promise<void>;
  hasPermission: (perm: string) => boolean;
  hasRole: (role: string) => boolean;
  hasAnyRole: (...roles: string[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<ActorProfile | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = useCallback(async (): Promise<ActorProfile | null> => {
    try {
      const profile = await apiRequest<ActorProfile>("/api/v1/auth/me", { skipRefresh: true });
      setUser(profile);
      return profile;
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setUser(null);
      } else {
        setUser(null);
      }
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (typeof document !== "undefined" && !document.cookie.includes("fyp_csrf=")) {
      setLoading(false);
      return;
    }
    void refreshUser();
  }, [refreshUser]);

  const logout = useCallback(async () => {
    try {
      await apiRequest("/api/v1/auth/logout", { method: "POST" });
    } catch {
      // Ignore logout error if already expired
    } finally {
      setUser(null);
    }
  }, []);

  const hasPermission = useCallback(
    (perm: string) => Boolean(user?.permissions.includes(perm)),
    [user]
  );

  const hasRole = useCallback(
    (role: string) => Boolean(user?.roles.includes(role)),
    [user]
  );

  const hasAnyRole = useCallback(
    (...roles: string[]) => roles.some((r) => user?.roles.includes(r)),
    [user]
  );

  return (
    <AuthContext.Provider
      value={{ user, loading, refreshUser, logout, hasPermission, hasRole, hasAnyRole }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
