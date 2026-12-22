# Free-Tier Deployment Guide (Render + Neon PostgreSQL)

> **Deployment Gate:** Public deployment has **NOT** been executed. This guide and `infra/render.yaml` prepare the zero-additional-cost Render configuration so deployment can proceed cleanly once you explicitly authorize it.

---

## 1. Zero-Additional-Cost Architecture

The prepared Render Blueprint (`infra/render.yaml`) defines **two lightweight Free-Tier Web Services** (necessary to keep Next.js SSR/proxy and FastAPI cleanly separated with zero additional paid infrastructure):

1. **`comsats-fyp-api` (Docker / Python 3.12-slim)**
   - Built from `apps/api/Dockerfile` (non-root user `appuser`, Noto/DejaVu fonts, single Uvicorn worker).
   - Health check: `GET /api/v1/health`.
   - Connects ONLY via Neon **pooled** URI using restricted non-owner `fyp_app` role (`NullPool`, `prepare_threshold=None`).
2. **`comsats-fyp-web` (Node.js / Next.js 15.5.31)**
   - Build: `npm ci && npm run build`
   - Start: `npm run start -- -H 0.0.0.0 -p $PORT`
   - Proxies `/api/v1/*` internally to `API_INTERNAL_ORIGIN` so `HttpOnly` cookies & CSRF tokens remain same-origin.

---

## 2. Mandatory Separation of Migrations from Runtime

- **NEVER** put `DATABASE_DIRECT_URL` (`fyp_migrator` or `neondb_owner`) into Render runtime service environment variables.
- Execute database migrations separately from a trusted CI runner or operator shell prior to deploying a new release:

```bash
export APP_ENV=staging # or production when authorized
export DATABASE_DIRECT_URL="postgresql+psycopg://fyp_migrator:<SECRET>@<DIRECT_NEON_HOST>/neondb?sslmode=require"
cd apps/api
python -m scripts.verify_db_branch
python -m alembic upgrade head
```

---

## 3. Free-Tier Limitations vs. Institutional Production Readiness

| Area | Free-Tier Demonstration Behavior | Institutional Production Requirement |
|---|---|---|
| **Web Service Sleep** | Render Free web services spin down after 15 minutes idle (cold start ~30–60s). | Paid always-on Render / institutional VM or Kubernetes tier. |
| **Ephemeral Disk** | Render filesystem resets on restart/deploy. Permanent documents MUST use private S3-compatible storage (`Neon S3`, Cloudflare R2, or AWS S3). | Private institutional S3 / Neon Object Storage bucket with lifecycle retention & encryption. |
| **Background Worker** | No free always-on Render Background Worker. Uses durable PostgreSQL `background_jobs` drained via local CLI (`python -m app.workers.runner --once`) or authorized Coordinator bounded drain (`POST /api/v1/admin/jobs/drain`). | Dedicated continuously running worker container (`python -m app.workers.runner --poll-sec 3`). |
| **Malware Scanning** | In `clamav` mode without a reachable ClamAV daemon, uploaded files honestly remain quarantined (`scan_failed`) and downloads stay blocked (zero silent bypass). | Sidecar or internal ClamAV `clamd` TCP service (`CLAMAV_HOST:3310`). |
| **Transactional Email** | Defaults to `sandbox` outbox mode (honestly recording outbox entries without pretending external delivery). | Verified institutional SMTP / Resend / SES credentials with SPF/DKIM/DMARC. |
| **Database Connections** | Neon Free PgBouncer pooled connections via `NullPool` (small footprint). | Dedicated Neon Compute / PostgreSQL cluster with PITR backups & automated failover. |
