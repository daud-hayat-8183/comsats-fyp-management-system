/**
 * Typed Same-Origin API Client for COMSATS FYP Management System.
 *
 * Security invariants:
 * - Zero direct database connections from the browser.
 * - Zero sensitive tokens stored in localStorage/sessionStorage (uses HttpOnly cookies).
 * - Reads double-submit CSRF cookie (`fyp_csrf`) and sends `X-CSRF-Token` on all mutations.
 * - Automatically retries once after silent `/api/v1/auth/refresh` on 401 when appropriate.
 */

export interface ApiProblem {
  type?: string;
  title?: string;
  status: number;
  code: string;
  detail: string;
  correlation_id?: string;
  errors?: Array<{ field?: string; message: string; type?: string }>;
}

export class ApiError extends Error {
  status: number;
  code: string;
  correlationId?: string;
  fieldErrors?: Array<{ field?: string; message: string }>;

  constructor(problem: ApiProblem) {
    super(problem.detail || "Request failed.");
    this.name = "ApiError";
    this.status = problem.status;
    this.code = problem.code || "api_error";
    this.correlationId = problem.correlation_id;
    this.fieldErrors = problem.errors;
  }
}

export function getCsrfCookie(): string {
  if (typeof document === "undefined") return "";
  const match = document.cookie
    .split("; ")
    .find((row) => row.startsWith("fyp_csrf="));
  return match ? decodeURIComponent(match.split("=").slice(1).join("=")) : "";
}

const MUTATION_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export async function apiRequest<T>(
  path: string,
  options: {
    method?: string;
    body?: unknown;
    isFormData?: boolean;
    skipRefresh?: boolean;
  } = {}
): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  const headers: Record<string, string> = {};

  if (MUTATION_METHODS.has(method)) {
    const csrf = getCsrfCookie();
    if (csrf) {
      headers["X-CSRF-Token"] = csrf;
    }
  }

  let fetchBody: BodyInit | undefined;
  if (options.body !== undefined) {
    if (options.isFormData && options.body instanceof FormData) {
      fetchBody = options.body;
    } else {
      headers["Content-Type"] = "application/json";
      fetchBody = JSON.stringify(options.body);
    }
  }

  const res = await fetch(path, {
    method,
    headers,
    body: fetchBody,
    credentials: "same-origin",
    cache: "no-store",
  });

  if (res.status === 401 && !options.skipRefresh && !path.startsWith("/api/v1/auth/")) {
    const refreshCsrf = getCsrfCookie();
    const refRes = await fetch("/api/v1/auth/refresh", {
      method: "POST",
      credentials: "same-origin",
      headers: refreshCsrf ? { "X-CSRF-Token": refreshCsrf } : {},
    });
    if (refRes.ok) {
      return apiRequest<T>(path, { ...options, skipRefresh: true });
    }
  }

  if (!res.ok) {
    let problem: ApiProblem = {
      status: res.status,
      code: `http_${res.status}`,
      detail: res.statusText || "Request failed.",
    };
    try {
      const parsed = (await res.json()) as Partial<ApiProblem>;
      problem = {
        status: res.status,
        code: parsed.code || problem.code,
        detail: parsed.detail || problem.detail,
        correlation_id: parsed.correlation_id,
        errors: parsed.errors,
      };
    } catch {
      // Non-JSON error response
    }
    throw new ApiError(problem);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) {
    return (await res.json()) as T;
  }
  return (await res.text()) as unknown as T;
}

export interface ActorProfile {
  user_id: string;
  full_name: string;
  email: string;
  mobile: string | null;
  account_status: string;
  email_verified_at: string | null;
  roles: string[];
  permissions: string[];
  student_id: string | null;
  faculty_id: string | null;
  representative_ids: string[];
  organization_ids: string[];
  mfa_enabled: boolean;
}

export const ROLE_LABELS: Record<string, string> = {
  student: "Student",
  supervisor: "Faculty Supervisor",
  faculty_evaluator: "Faculty Evaluator",
  industry_partner: "Industry Partner",
  industry_evaluator: "Industry Evaluator",
  fyp_coordinator: "FYP Coordinator",
  hod_committee_approver: "HoD / Committee",
  technical_admin: "Technical Admin",
};

export type RoleWorkspace =
  | "coordinator"
  | "tech_admin"
  | "supervisor"
  | "evaluator"
  | "industry"
  | "student";

export function resolveRoleWorkspace(roles: string[] | undefined | null): RoleWorkspace {
  const set = new Set(roles || []);
  if (set.has("fyp_coordinator") || set.has("hod_committee_approver")) return "coordinator";
  if (set.has("technical_admin")) return "tech_admin";
  if (set.has("supervisor")) return "supervisor";
  if (set.has("faculty_evaluator") || set.has("industry_evaluator")) return "evaluator";
  if (set.has("industry_partner")) return "industry";
  return "student";
}

export function getDefaultRouteForRoles(roles: string[] | undefined | null): string {
  return resolveRoleWorkspace(roles) === "tech_admin" ? "/admin" : "/dashboard";
}

export function unwrapList<T>(res: T[] | { items?: T[] } | null | undefined): T[] {
  if (!res) return [];
  if (Array.isArray(res)) return res;
  if (Array.isArray(res.items)) return res.items;
  return [];
}
