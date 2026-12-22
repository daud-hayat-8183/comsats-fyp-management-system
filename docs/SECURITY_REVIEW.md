# Application Security Review (OWASP Alignment)

> **Honest Scope Statement:** No software system can be guaranteed vulnerability-free. This review documents the concrete security controls implemented, verified by automated regression tests, and the external/institutional hardening items still required before full university production certification.

---

## 1. Verified OWASP Controls & Automated Test Evidence

| Threat Category | Implemented Control | Verification Evidence |
|---|---|---|
| **SQL Injection** | Parameterized SQLAlchemy 2.0 ORM and bound Psycopg 3 parameters exclusively; zero untrusted string concatenation into SQL. | Tested in `test_auth_csrf_refresh_rotation_reuse_detection_and_logout` & live Neon integration tests. |
| **Broken Access Control / IDOR** | Default-deny 8-role RBAC (`require_permission`) + server-side resource-level ABAC (`assert_group_access`, `_assert_file_download_authorized`, RAG SQL pre-retrieval ACLs). | Verified across all 8 roles in `test_eight_role_rbac_abac_and_idor_boundaries` and live Chrome E2E (`DEMO-FA23-02` strictly hidden from Student 1; Academic modules separated from Tech Admin). |
| **Privilege Escalation** | Technical Admin blocked from academic roles/grading/files; Coordinator blocked from granting Technical Admin; no self-selected privileged registration. | Verified in `admin/router.py` and `test_eight_role_rbac_abac_and_idor_boundaries`. |
| **Auth / Session Hijacking & Replay** | Argon2id password hashing; Ed25519 signed `HttpOnly` `SameSite=Lax` cookies; 15-min access + 7-day rotating refresh tokens with **reuse detection revoking the entire session family**; TOTP MFA; logout & logout-all revocation. | Verified end-to-end in `test_auth_csrf_refresh_rotation_reuse_detection_and_logout`. |
| **CSRF** | Double-submit `fyp_csrf` cookie + `X-CSRF-Token` constant-time header middleware enforced on every cookie-authenticated mutation (`POST/PUT/PATCH/DELETE`). | Verified: missing CSRF returns `403 csrf_failed`; valid header succeeds. |
| **Mass Assignment** | Strict Pydantic v2 `ConfigDict(extra="forbid")` across request schemas. | Verified: extra `role_code` field in login rejected with `422`. |
| **Malicious File Uploads & Path Traversal** | Extension allowlist, 25 MB hard cap, binary **magic-byte verification (`filetype`)**, sanitized filenames, path-traversal guard, mandatory quarantine (`pending`), EICAR rejection, and **strict 409 block on unscanned/infected/scan_failed downloads**. | Verified in `test_file_quarantine_magic_bytes_eicar_and_turnitin_boundary` (`.exe`, spoofed `.pdf`, `pending`, EICAR, and cross-group IDOR download all blocked). |
| **XSS & Security Headers** | React JSX auto-escaping; strict CSP, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store`. | Verified on API responses (`test_health_readiness_and_security_headers`) and Next.js `next.config.ts`. |
| **Spreadsheet Formula Injection** | OWASP `sanitize_csv_cell()` prefixes leading `=`, `+`, `-`, `@`, `\t`, `\r` with `'` on all CSV exports. | Verified in `test_similarity_metadata_privacy_rag_sql_acl_and_csv_sanitization`. |
| **Audit Log Tampering** | PostgreSQL `BEFORE UPDATE OR DELETE` trigger + `fyp_app` restricted to `SELECT/INSERT` ONLY (owns 0 tables, zero DDL/`TRUNCATE`). | Verified in `test_02_roles_and_audit_immutability.py`. |
| **AI Prompt Injection & Data Leakage** | RAG isolated behind `FEATURE_RAG_ENABLED`; SQL pre-retrieval ACL filter ensures unauthorized documents never enter prompt context; `<UNTRUSTED_EVIDENCE>` delimiter & system guardrails; student similarity search strictly strips member identities & full text. | Verified in `test_similarity_metadata_privacy_rag_sql_acl_and_csv_sanitization` (coordinator canary never leaks to student even under prompt-injection text). |
| **Known Dependency CVEs** | Next.js upgraded from `15.1.6` to patched **`15.5.31`** resolving `CVE-2025-66478` and Dec-2025 security advisories. | Verified via `npm install` + `next build`. |

---

## 2. Critical Security Actions Required Before Production Certification

1. **Rotate Credentials Exposed During Setup:** The Neon database owner connection strings and Gemini API key pasted in the conversation prompt **MUST be rotated immediately** in Neon Console and Google AI Studio, and local `.env` updated accordingly.
2. **Deploy Real ClamAV Daemon & Private S3 Storage:** Configure `MALWARE_SCAN_MODE=clamav` against a live internal `clamd` instance and configure private Neon S3 / Cloudflare R2 / AWS S3 credentials with public access disabled.
3. **Production HTTPS & Cookie `Secure` Flag:** Enforce TLS termination and `Secure` cookie flags (`APP_ENV=production`) plus tighten CSP (`script-src` nonces without `unsafe-eval`) before serving real users.
4. **Institutional Data Governance Approval:** Obtain formal COMSATS University approval before sending any genuine student submissions or confidential handbooks to external Gemini API endpoints.
5. **Independent Penetration Testing & Dependency Auditing:** Run `pip-audit` / `npm audit` in CI and schedule an independent external security audit prior to institutional launch.
