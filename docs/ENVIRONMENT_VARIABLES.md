# Environment Variables Reference

All runtime secrets are loaded strictly from environment variables (or local gitignored `.env` via Pydantic Settings v2). Placeholder definitions are tracked in `.env.example`. **Never commit real credentials or secrets.**

| Variable | Scope | Required | Description / Safe Default |
|---|---|---|---|
| `APP_ENV` | API | Yes | `development` \| `test` \| `staging` \| `production` |
| `LOG_LEVEL` | API | No | `INFO` (structured logs; secrets scrubbed) |
| `EXPECTED_DB_BRANCH_MARKER` | API/CLI | Yes | Non-production branch safety marker (`dev`, `test`, `staging`) |
| `DATABASE_POOLED_URL` | API Runtime | Yes | Neon **pooled** URI using restricted non-owner `fyp_app` role (`postgresql+psycopg://...?sslmode=require`) |
| `DATABASE_DIRECT_URL` | Migration CLI Only | Migration only | Neon **direct** (unpooled) URI using `fyp_migrator` role. **NEVER set in deployed web runtime.** |
| `TEST_DATABASE_URL` | Pytest Runtime | Test only | Isolated Neon test branch pooled URI (`fyp_app`) |
| `TEST_DATABASE_DIRECT_URL` | Pytest Migrations | Test only | Isolated Neon test branch direct URI (`fyp_migrator`) |
| `AUTH_JWT_PRIVATE_KEY` | API | Yes | Ed25519 PEM private key (PKCS8) for access tokens |
| `AUTH_JWT_PUBLIC_KEY` | API | Yes | Matching Ed25519 PEM public key |
| `AUTH_JWT_KEY_ID` | API | No | Active JWT `kid` header (`dev-key-1`) |
| `AUTH_COOKIE_SECRET` | API | Yes | 32+ byte random secret for HMAC download token signing & cookies |
| `AUTH_ACCESS_TOKEN_MINUTES` | API | No | Default `15` (5–60 min) |
| `AUTH_REFRESH_TOKEN_DAYS` | API | No | Default `7` (1–30 days) |
| `CORS_ALLOWED_ORIGINS` | API | Yes | Comma-separated explicit origins (e.g. `http://localhost:3000,http://127.0.0.1:3000`) |
| `GEMINI_API_KEY` | API/Worker | Optional | Gemini API key (only used for synthetic/approved data; never sent genuine confidential docs without approval) |
| `EMBEDDING_PROVIDER` | API/Worker | No | `gemini` \| `mock` (honestly labeled local lexical fallback) |
| `EMBEDDING_MODEL_ID` | API/Worker | No | `gemini-embedding-001` |
| `EMBEDDING_MODEL_VERSION` | API/Worker | No | `2025-01` |
| `EMBEDDING_DIMENSIONS` | API/Worker | No | `1536` (server-side L2 normalized; matches `pgvector` HNSW index) |
| `FEATURE_RAG_ENABLED` | API | No | `false` by default; independently gates `/api/v1/rag/query` |
| `STORAGE_PROVIDER` | API/Worker | No | `neon_s3` \| `r2` \| `s3` \| `minio` (falls back to private local vault in `$0` dev if creds absent) |
| `STORAGE_ENDPOINT_URL` | API/Worker | Prod/Staging | Private S3-compatible endpoint URL |
| `STORAGE_BUCKET` | API/Worker | Prod/Staging | Private bucket name (public access disabled) |
| `STORAGE_REGION` | API/Worker | No | `auto` |
| `STORAGE_ACCESS_KEY_ID` | API/Worker | Prod/Staging | Least-privilege S3 access key |
| `STORAGE_SECRET_ACCESS_KEY` | API/Worker | Prod/Staging | Matching S3 secret key |
| `STORAGE_PRESIGNED_TTL_SECONDS` | API | No | Default `90` (30–300 s) |
| `MALWARE_SCAN_MODE` | API/Worker | No | `clamav` (production default; blocks downloads as `scan_failed` if ClamAV unreachable) \| `test_eicar` (dev/test only) |
| `CLAMAV_HOST` / `CLAMAV_PORT` | Worker | ClamAV mode | Default `127.0.0.1:3310` |
| `WORKER_MODE` | API | No | `cli` (default) \| `bounded_inline` \| `dedicated` |
| `EMAIL_PROVIDER` | Worker | No | `sandbox` (honestly records outbox without pretending external delivery) \| `smtp` \| `resend` \| `ses` |
| `API_INTERNAL_ORIGIN` | Next.js Web | Yes | Internal FastAPI URL proxied at `/api/v1/*` (default `http://127.0.0.1:8000`) |
