"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { getDefaultRouteForRoles } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { LoadingState } from "@/components/ui/Primitives";

export default function HomePage() {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading) {
      router.replace(user ? getDefaultRouteForRoles(user.roles) : "/login");
    }
  }, [loading, user, router]);

  return (
    <div className="flex min-h-screen items-center justify-center p-6">
      <LoadingState label="Redirecting to COMSATS FYP Portal..." />
    </div>
  );
}
