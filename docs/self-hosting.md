# Self-hosting Wayfarer

Wayfarer is free software (AGPL-3.0). You can run all of it, with every Plus feature, on one
small server. This guide is for people running their own copy; the hosted service's operations
live in `deploy/RUNBOOK.md`, which goes deeper on each topic.

## What you need

- A Linux server with Docker Engine and Docker Compose 2.17 or newer: 2 vCPU, 2 GB RAM and
  20 GB of disk are plenty for a household or a small group.
- A domain name pointing at the server (for example `wayfarer.example.org`). Caddy gets the
  TLS certificate automatically.
- S3-compatible object storage for uploads (any provider, or RustFS/MinIO on the same box).
- Optional: an email provider (Postmark) for sign-up links and reminders. Without one, use the
  `create-user` command to make accounts.

## Install

```sh
git clone <this repository> wayfarer && cd wayfarer
cp deploy/.env.example deploy/.env && chmod 600 deploy/.env
# Fill in deploy/.env (see the reference below). At least: APP_DOMAIN, POSTGRES_PASSWORD,
# DATABASE_URL, JWT_SECRET, RATE_LIMIT_SECRET, PUBLIC_BASE_URL, CORS_ORIGINS and the S3_* values.
docker compose -f deploy/docker-compose.prod.yml up -d --build
docker compose -f deploy/docker-compose.prod.yml exec api \
  python -m app.cli create-user --email you@example.org --name "You"
```

Generate each secret with `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`.
The database is migrated on every start. Open `https://APP_DOMAIN` and sign in.

Leave `BILLING=off` (the default): every account then has every feature, with no limits.
`INVITE_ONLY`, `FEEDBACK_URL` and the `UMAMI_*` settings are for the hosted service and can stay
empty.

## The landing page (optional)

The web image also carries the public landing page. It is served on `SITE_DOMAIN`, which
defaults to `http://site.localhost` so nothing is requested for a domain you don't own. To use
it, set `SITE_DOMAIN=example.org` and `VITE_APP_URL=https://app.example.org` in `deploy/.env`
and rebuild the web image. Most self-hosters don't need it.

## Upgrades, backups and restores

- Upgrade: `git pull`, then `docker compose -f deploy/docker-compose.prod.yml up -d --build`.
  Roll back by checking out the previous revision and running the same command.
- Backups: the `backup` service dumps the database nightly, encrypts it with
  [age](https://age-encryption.org) and uploads it to a bucket. Set the `BACKUP_*` values in
  `deploy/.env` (see RUNBOOK section 6). Uploaded files live in your object storage; back up
  the bucket with your provider's tools.
- Restore: `deploy/backup/restore.sh` (RUNBOOK section 6). Try a restore before you need one.

## Modules

`MODULES` lists the optional modules to switch on, comma-separated: `finances`, `travelling`.
Empty means the core app only. Modules can be switched on later; switching one off hides it
without deleting its data.

| Module setting | Default | What it does |
|---|---|---|
| `FINANCES_FX_PROVIDER` | `frankfurter` | Exchange rates for other currencies. `off` never calls out. |
| `FINANCES_FX_URL` | `https://api.frankfurter.dev/v2` | Rates API (ECB data, no key). |
| `FINANCES_FX_TIMEOUT_SECONDS` | `5` | Timeout for one rates request. |

## Environment reference

Every setting the API and worker read, from `deploy/.env` (or the environment). Booleans accept
`true`/`false`. With `APP_ENV=prod` the server refuses to start on development secrets, insecure
cookies, or missing values that production needs.

### Core

| Setting | Default | What it does |
|---|---|---|
| `APP_ENV` | `dev` | `dev`, `test` or `prod`. `prod` turns on the startup safety checks. |
| `APP_VERSION` | `dev` | Running revision, set by the image build. Shown in Settings and the source offer. |
| `DATABASE_URL` | local Postgres | SQLAlchemy URL, `postgresql+psycopg://user:password@host:5432/db`. |
| `TEST_DATABASE_URL` | local Postgres | Database for the test suite only. |
| `JWT_SECRET` | dev value | Signs session cookies. Required in production, at least 32 characters. |
| `JWT_EXPIRE_DAYS` | `14` | How long a session lasts without use. |
| `COOKIE_SECURE` | `false` | Send the session cookie over HTTPS only. Must be `true` in production. |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated origins allowed to call the API (your app URL). |
| `PUBLIC_BASE_URL` | `http://localhost:5173` | The app's public URL, used in email links and sign-in callbacks. |
| `SOURCE_URL` | empty | AGPL source offer link; `{version}` becomes the running revision. |
| `LOG_FORMAT` | `text` | `json` in production. Logs never contain what users write. |
| `MODULES` | empty | Optional modules to enable: `finances`, `travelling`. |
| `RATE_LIMIT_BACKEND` | `memory` | `postgres` in production (shared by every process). |
| `RATE_LIMIT_SECRET` | dev value | Keys the hashed addresses the rate limiter stores. Required in production. |
| `EMAIL_REQUESTS_PER_ADDRESS` | `5` | Emails (sign-up, reset, …) one address can request per hour. |
| `EMAIL_REQUESTS_PER_IP` | `30` | Email requests one IP address can make per hour. |

### File storage

| Setting | Default | What it does |
|---|---|---|
| `S3_ENDPOINT_URL` | `http://localhost:9000` | Object storage endpoint the API uses. |
| `S3_PUBLIC_ENDPOINT_URL` | `http://localhost:9000` | Endpoint browsers use for uploads and downloads. |
| `S3_REGION` | `us-east-1` | Storage region. |
| `S3_BUCKET` | `wayfarer` | Bucket for uploads. |
| `S3_ACCESS_KEY` | dev value | Storage access key. |
| `S3_SECRET_KEY` | dev value | Storage secret key. |
| `MAX_UPLOAD_BYTES` | `26214400` | Largest single upload (25 MB). |
| `PRESIGN_TTL_SECONDS` | `300` | How long an upload or download link works. |

### Background jobs

| Setting | Default | What it does |
|---|---|---|
| `JOB_POLL_SECONDS` | `1.0` | How often the worker looks for work. |
| `JOB_MAX_ATTEMPTS` | `5` | Retries before a job is given up. |

### Email

| Setting | Default | What it does |
|---|---|---|
| `EMAIL_BACKEND` | `file` | `postmark` in production; `file` writes emails to a folder; `fake` in tests. |
| `EMAIL_OUTBOX_DIR` | `.outbox` | Folder for the `file` backend. |
| `EMAIL_FROM` | `Wayfarer <hello@localhost>` | Sender; must be on a domain verified with your provider. |
| `POSTMARK_SERVER_TOKEN` | empty | Postmark server API token. |
| `POSTMARK_API_URL` | `https://api.postmarkapp.com` | Postmark API (changed only in tests). |
| `POSTMARK_TRANSACTIONAL_STREAM` | `outbound` | Stream for sign-up, reset and reminder emails. |
| `POSTMARK_BROADCAST_STREAM` | `broadcasts` | Stream for announcements. |

### Reminders and push

| Setting | Default | What it does |
|---|---|---|
| `VAPID_PUBLIC_KEY` | empty | Web push public key (`python -m app.cli vapid-keys`). Empty turns push off. |
| `VAPID_PRIVATE_KEY` | empty | Web push private key. |
| `VAPID_SUBJECT` | `mailto:hello@localhost` | Contact address push services can reach. |
| `PUSH_BACKEND` | `webpush` | `webpush`, or `fake` in tests. |
| `REMINDER_CATCHUP_MINUTES` | `120` | After downtime, reminders this late are still sent. |

### Data rights

| Setting | Default | What it does |
|---|---|---|
| `EXPORT_TTL_HOURS` | `24` | How long a data export can be downloaded. |
| `EXPORT_COOLDOWN_HOURS` | `24` | Time between exports for one account. |
| `IMPORT_MAX_BYTES` | `1073741824` | Largest import archive (1 GB). |
| `IMPORT_MAX_ENTRIES` | `100000` | Most files in an import archive. |
| `IMPORT_MAX_UNCOMPRESSED_BYTES` | `4294967296` | Largest unpacked import (4 GB). |
| `DELETION_GRACE_DAYS` | `7` | Days to change your mind after asking to delete an account. |
| `RETENTION_ENABLED` | `false` | Warn about, then delete, accounts nobody has used for a long time. |
| `RETENTION_WARN_DAYS` | `365,700` | Days of inactivity at which to send the warnings. |
| `RETENTION_DELETE_DAYS` | `730` | Days of inactivity after which the account is deleted. |

### Google and Apple sign-in

Optional; empty client ids hide the buttons. See RUNBOOK section 10.

| Setting | Default | What it does |
|---|---|---|
| `GOOGLE_CLIENT_ID` | empty | OAuth client id from Google Cloud. |
| `GOOGLE_CLIENT_SECRET` | empty | OAuth client secret. |
| `GOOGLE_AUTHORIZE_URL` | Google | Changed only in tests. |
| `GOOGLE_TOKEN_URL` | Google | Changed only in tests. |
| `GOOGLE_JWKS_URL` | Google | Changed only in tests. |
| `GOOGLE_ISSUER` | Google | Changed only in tests. |
| `APPLE_CLIENT_ID` | empty | Services ID from Apple Developer. |
| `APPLE_TEAM_ID` | empty | Apple team id. |
| `APPLE_KEY_ID` | empty | Id of the Sign in with Apple key. |
| `APPLE_PRIVATE_KEY` | empty | The key's PEM contents. |
| `APPLE_AUTHORIZE_URL` | Apple | Changed only in tests. |
| `APPLE_TOKEN_URL` | Apple | Changed only in tests. |
| `APPLE_JWKS_URL` | Apple | Changed only in tests. |
| `APPLE_ISSUER` | Apple | Changed only in tests. |

### Error monitoring

| Setting | Default | What it does |
|---|---|---|
| `SENTRY_DSN` | empty | DSN of your self-hosted GlitchTip (Sentry-compatible). Empty: off. |
| `SENTRY_ENVIRONMENT` | `dev` | Environment name on reported errors. |
| `SENTRY_TRACES_SAMPLE_RATE` | `0.0` | Share of requests traced for performance (0 to 1). |

### Hosted service only

Self-hosters can leave all of these at their defaults.

| Setting | Default | What it does |
|---|---|---|
| `INVITE_ONLY` | `false` | Closed beta: new accounts need an invite code (`python -m app.cli invites create`). |
| `FEEDBACK_URL` | empty | Where "Send feedback" points (`mailto:` or a form). Empty hides the link. |
| `UMAMI_SCRIPT_URL` | empty | Self-hosted Umami script for sign-up funnel counts. Both Umami values empty: off. |
| `UMAMI_WEBSITE_ID` | empty | The app's website id in Umami. |
| `BILLING` | `off` | `stripe` turns on plans and limits. `off`: every account has everything. |
| `BILLING_TRIAL_DAYS` | `30` | Length of the Plus trial for new accounts. |
| `PLAN_FREE_OPEN_GOALS` | `10` | Open goals on Free. |
| `PLAN_FREE_HISTORY_DAYS` | `30` | Days of history insights use on Free. |
| `PLAN_FREE_STORAGE_MB` | `100` | File storage on Free. |
| `PLAN_PLUS_STORAGE_MB` | `10240` | File storage on Plus. |
| `FOUNDER_SEATS` | `300` | Lifetime founder plans for sale. |
| `STRIPE_SECRET_KEY` | empty | Stripe secret key (restricted key recommended). |
| `STRIPE_WEBHOOK_SECRET` | empty | Signing secret of the Stripe webhook endpoint. |
| `STRIPE_PRICE_PLUS_MONTHLY` | empty | Stripe price id of Plus monthly. |
| `STRIPE_PRICE_PLUS_YEARLY` | empty | Stripe price id of Plus yearly. |
| `STRIPE_PRICE_FOUNDER` | empty | Stripe price id of the founder plan. |
| `STRIPE_API_BASE` | `https://api.stripe.com` | Changed only in tests. |
| `STRIPE_BACKEND` | `http` | `fake` in tests only. |

### Compose and Caddy (deploy/.env only)

| Setting | What it does |
|---|---|
| `APP_DOMAIN` | Domain of the app, for example `app.example.org`. |
| `SITE_DOMAIN` | Domain of the landing page; default `http://site.localhost` (not served publicly). |
| `VITE_APP_URL` | Build argument: where the landing page links to (the app's URL). |
| `VITE_UMAMI_SRC`, `VITE_UMAMI_WEBSITE_ID` | Build arguments: Umami on the landing page. Empty: none. |
| `UMAMI_ORIGIN` | Origin of your Umami, allowed by the Content-Security-Policy. |
| `S3_PUBLIC_ORIGIN`, `SENTRY_ORIGIN` | Origins allowed by the Content-Security-Policy for files and error reports. |
| `CADDY_GLOBAL_OPTIONS`, `CADDY_SITE_TLS` | Extra Caddy options; `tls internal` for local tests only. |
| `HTTP_PORT`, `HTTPS_PORT` | Published ports. |
| `POSTGRES_PASSWORD` | Database password (also inside `DATABASE_URL`). |
| `API_IMAGE`, `WEB_IMAGE`, `BACKUP_IMAGE`, `TAG` | Images and revision to run. |
| `BACKUP_*` | Encrypted nightly backups (RUNBOOK section 6). |
| `WEB_CONCURRENCY` | API worker processes. |

## Getting help

Open an issue in the repository. Please never paste your `deploy/.env` or logs with secrets.
