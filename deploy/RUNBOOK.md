# Wayfarer production runbook

Hosted Wayfarer runs on OVHcloud in France:

| What | Where |
|---|---|
| App server | One VPS (Gravelines or Strasbourg), Ubuntu 24.04: Caddy, API, worker, Postgres, backup (`deploy/docker-compose.prod.yml`) |
| Monitoring server | A second small VPS (1 GB RAM or more): GlitchTip (`deploy/monitoring/docker-compose.yml`) |
| Artefact files | OVHcloud Object Storage, region `gra`, versioning on |
| Backups | OVHcloud Object Storage in a second region (`sbg`), separate credentials |
| Email | Postmark: sign-up, verification, password reset and email change links (section 9) |
| Sign in with Google and Apple | Optional; each is off until its keys are set (section 10) |

Settings live in `deploy/.env` and `deploy/monitoring/.env` on the servers (copied from the
`.env.example` files, `chmod 600`). They are never committed.

## 1. Provision a server

1. Order the VPS in a French region, with Ubuntu 24.04 and your SSH key.
2. Harden it:
   ```sh
   adduser --disabled-password deploy && usermod -aG sudo deploy   # then copy your key to ~deploy/.ssh
   sed -i 's/^#\?PasswordAuthentication.*/PasswordAuthentication no/; s/^#\?PermitRootLogin.*/PermitRootLogin no/' /etc/ssh/sshd_config
   systemctl restart ssh
   apt update && apt install -y unattended-upgrades ufw git
   ufw allow 22/tcp && ufw allow 80/tcp && ufw allow 443/tcp && ufw allow 443/udp && ufw enable
   ```
   Also allow only ports 22, 80 and 443 in the OVHcloud Network Firewall.
3. Install Docker Engine and the compose plugin from Docker's apt repository, then add `deploy`
   to the `docker` group.
4. DNS: an `A` (and `AAAA`) record for the app domain pointing to the app server, and one for
   the GlitchTip domain pointing to the monitoring server. Caddy gets certificates on first start.

## 2. Object storage

1. In the OVHcloud console, create an S3 user and the artefact bucket in `gra`. Turn on
   versioning for it.
2. Create the backup bucket in `sbg` with a different S3 user that can only reach that bucket.
3. Put the artefact credentials in `deploy/.env` (`S3_*`), then create the CORS rule once:
   ```sh
   docker compose -f deploy/docker-compose.prod.yml run --rm api python -m scripts.init_storage
   ```
   If OVHcloud refuses the call, add the CORS rule in the console: allowed origin is the app
   origin, and the methods are `GET`, `PUT` and `POST`. Browsers upload artefact files and data
   imports straight to the bucket, so without this rule both fail.
4. Once a week, copy artefact files to the second region as well. For example, run
   `rclone sync ovh-gra:<bucket> ovh-sbg:<bucket>-copy` from cron on the monitoring server.

## 3. First deploy

```sh
git clone <repository> wayfarer && cd wayfarer
cp deploy/.env.example deploy/.env && chmod 600 deploy/.env   # fill every value
docker compose -f deploy/docker-compose.prod.yml build --build-arg GIT_SHA=$(git rev-parse --short HEAD)
TAG=$(git rev-parse --short HEAD) docker compose -f deploy/docker-compose.prod.yml up -d
curl -fsS https://<app domain>/api/health/ready
```

- Set `TAG` in `deploy/.env` to the revision you built. Then `/meta` and the "Source code" link
  point at the exact code that runs (AGPL section 13).
- `migrate` runs core and module migrations before `api` and `worker` start.
- Email has to work before anyone can sign up (section 9). To create an account without
  email (the first one, or for a check), use the operator command. It reads the password from
  stdin and marks the email as confirmed:

  ```sh
  docker compose -f deploy/docker-compose.prod.yml exec -T api \
    python -m app.cli create-user --email you@example.com --name "Your name" --timezone Europe/Paris < password.txt
  ```
- For images built elsewhere (CI or a registry), set `API_IMAGE`, `WEB_IMAGE`, `BACKUP_IMAGE`
  and `TAG`, then use `docker compose pull` instead of `build`.

## 4. Upgrade and roll back

```sh
git fetch && git checkout <revision>
# set TAG=<revision> in deploy/.env
docker compose -f deploy/docker-compose.prod.yml build && docker compose -f deploy/docker-compose.prod.yml up -d
```

- **Roll back:** set `TAG` back to the previous revision and run `up -d`. Images stay on the
  server until you prune them.
- **A migration that can't run backwards:** restore the backup taken before the upgrade (see
  section 6). Before any upgrade that includes a migration, run a backup by hand:
  `docker compose -f deploy/docker-compose.prod.yml run --rm backup backup`.

## 5. Secrets

| Secret | Rotation |
|---|---|
| `JWT_SECRET` | Change, then `up -d`. Everyone is signed out. |
| `RATE_LIMIT_SECRET` | Change, then `up -d`. Current lockouts reset. |
| `POSTGRES_PASSWORD` | `ALTER USER wayfarer PASSWORD '...'` in psql, then update `POSTGRES_PASSWORD` and `DATABASE_URL`, then `up -d`. |
| S3 keys | Create new keys in the console, update `deploy/.env`, `up -d`, then delete the old keys. |
| age backup key | See section 6. |
| `POSTMARK_SERVER_TOKEN` | Add a second token to the server in Postmark, update `deploy/.env`, `up -d`, then delete the old token. |
| `GOOGLE_CLIENT_SECRET` | Add a secret to the OAuth client in Google Cloud, update `deploy/.env`, `up -d`, then disable the old secret. |
| Apple key (`APPLE_KEY_ID`, `APPLE_PRIVATE_KEY`) | Create a new Sign in with Apple key, update both values, `up -d`, then revoke the old key. Nobody is signed out. |

## 6. Backups

- **What runs:** every night at 03:15 Europe/Paris, the `backup` container runs `pg_dump`,
  encrypts the dump with age to the public key `BACKUP_AGE_RECIPIENT`, and uploads it to
  `s3://$BACKUP_BUCKET/daily/` in `sbg`.
  - Sunday dumps are also copied to `weekly/`, and dumps on the 1st to `monthly/`.
  - Retention: 7 daily, 4 weekly, 6 monthly.
  - Each success pings `BACKUP_HEARTBEAT_URL`.
- **The key:** generate it offline with `age-keygen -o wayfarer-backup.key`.
  - Put only the public key (`age1...`) on the server.
  - Keep the private key in two offline places, for example a password manager and a printed
    copy. Without it, no backup can be restored. With it, anyone holding the backups can read them.
- **Run a backup now:** `docker compose -f deploy/docker-compose.prod.yml run --rm backup backup`
- **Restore:** do this on a scratch database first, never straight into production.
  ```sh
  docker compose -f deploy/docker-compose.prod.yml run --rm \
    -e PGHOST=<scratch host> -e PGDATABASE=<scratch db> -e AGE_KEY_FILE=/key/age.key \
    -v /path/to/wayfarer-backup.key:/key/age.key:ro backup restore latest
  ```
- CI proves the whole cycle on every change: `make ci-restore`.

### Quarterly restore drill

- [ ] Restore last night's backup into a scratch database, using the offline key.
- [ ] Compare row counts of all tables with production (the query is in `deploy/backup/restore-check.sh`).
- [ ] Sign in to a staging instance pointed at the restored database.
- [ ] Check that `weekly/` and `monthly/` hold the expected objects.
- [ ] Record the date and how long the restore took.

## 7. Monitoring

1. On the monitoring server, copy `deploy/monitoring/.env.example` to `.env` and fill it in.
   Then run `docker compose -f deploy/monitoring/docker-compose.yml up -d`.
2. Open `https://<glitchtip domain>`, create the admin account, then set
   `ENABLE_USER_REGISTRATION=false` and run `up -d` again.
3. Create an organisation and two projects, `wayfarer-api` (Python) and `wayfarer-web`
   (JavaScript).
   - Put the first project's DSN in `SENTRY_DSN`.
   - Put the second project's DSN in `VITE_SENTRY_DSN`; it is baked into the web image at build time.
   - Set `SENTRY_ORIGIN` to the GlitchTip origin, so the CSP allows the browser to send events.
4. Uptime monitors in GlitchTip:
   - **App:** a GET to `https://<app domain>/api/health/ready`, expecting 200. If
     `worker_last_seen` in the body is more than 5 minutes old, the worker is down.
   - **Backups:** a heartbeat monitor with a 25-hour interval. Put its URL in `BACKUP_HEARTBEAT_URL`.
5. What reaches GlitchTip is scrubbed on both sides. Ids, routes, exception types and stack
   traces arrive; bodies, query strings, cookies, emails, IP addresses, local variables and
   exception messages never do (`app/core/monitoring.py`, `frontend/src/lib/monitoring.ts`).
6. After a deploy, check that monitoring works: raise a test error from a Python shell in the
   `api` container (`sentry_sdk.capture_message("deploy check")`) and look for it in GlitchTip.

## 8. Local checks before shipping

```sh
make ci          # backend, frontend, E2E (both module setups), images, smoke, restore
make ci-smoke    # production compose on https://localhost:8443 with a self-signed certificate
```

Managed OVHcloud Postgres is a later upgrade path: point `DATABASE_URL` at it, remove the
`postgres` service, and keep the backup job, which also works against a managed database.

## 9. Email (Postmark)

Every emailed link goes through Postmark. The API queues each email as a job, the worker sends
it, and the job's payload (address, link) is emptied once it is sent. Logs carry the template
name only, never addresses or links.

1. In Postmark, create a server named `wayfarer` and sign the data processing agreement.
   Account emails contain the recipient's address and display name.
2. **Sender signature:** add the domain of `EMAIL_FROM` (`wayfarer.leino.dev`; keep it off `leino.dev` itself so
   Wayfarer's sending reputation stays separate). Add
   the DKIM TXT record and the Return-Path CNAME Postmark shows, then wait until both are
   verified. Without them, mail lands in spam or bounces.
3. **Streams:** the default transactional stream is `outbound` (`POSTMARK_TRANSACTIONAL_STREAM`).
   Create a broadcast stream `broadcasts` now (`POSTMARK_BROADCAST_STREAM`); reminders and
   reports (phase 5) use it, and Postmark wants bulk mail kept apart.
4. Put the server's API token in `POSTMARK_SERVER_TOKEN`, set `EMAIL_FROM`, then `up -d`. The
   API refuses to start in production without both.
5. **Check:** sign up with an address you can read. The email should arrive within a minute.
   If it doesn't, look at the worker's logs for `email_rejected` (Postmark refused the message,
   for example an unverified sender; not retried) or `job_failed` (network or Postmark errors;
   retried with backoff).

Limits: each address can ask for 5 emails an hour, and each client IP for 30
(`EMAIL_REQUESTS_PER_ADDRESS`, `EMAIL_REQUESTS_PER_IP`). Sign-up and password reset answer
the same whether or not the address has an account.

## 10. Google and Apple sign-in

Both are optional. A provider appears on the sign-in page once its client id is set. The API
refuses to start if the id is set without the rest. The redirect URI is always
`https://<app domain>/api/auth/oauth/<google|apple>/callback`.

An existing account is never joined to Google or Apple just because the email matches.
The person has to enter that account's password once, or connect the provider from Settings
while signed in.

**Google**

1. In Google Cloud, create a project, then set up the OAuth consent screen: type External, app
   name Wayfarer, the support email, the app domain, and the privacy policy URL. Wayfarer
   asks for `openid`, `email` and `profile` only.
2. Credentials, then Create OAuth client ID, type Web application. Authorized redirect URI:
   `https://<app domain>/api/auth/oauth/google/callback`.
3. Put the client id and secret in `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`, then `up -d`.
4. Publish the consent screen; until then only test users can sign in.

**Apple** (needs a paid Apple Developer account)

1. Certificates, Identifiers and Profiles: create an App ID with Sign in with Apple enabled.
2. Create a Services ID (for example `com.example.wayfarer.web`). This is `APPLE_CLIENT_ID`.
   Turn on Sign in with Apple, choose the App ID, then add the app domain and the return URL
   `https://<app domain>/api/auth/oauth/apple/callback`.
3. Keys: create a key with Sign in with Apple and download the `.p8` file (it can only be
   downloaded once). The key id is `APPLE_KEY_ID`, the team id (top right) is `APPLE_TEAM_ID`.
4. `APPLE_PRIVATE_KEY` is the `.p8` contents on one line, with each newline written as `\n`:
   `awk 'NF {printf "%s\\n", $0}' AuthKey_XXXX.p8`.
5. **Hide My Email:** people may share a `@privaterelay.appleid.com` address. To email them,
   register `EMAIL_FROM`'s domain under Sign in with Apple for Email Communication, and make
   sure SPF and DKIM pass. Otherwise Apple drops the mail.
6. `up -d`, then sign in with an Apple ID to check.


## 11. Data rights and legal pages

**Before launch (blockers):**

1. A lawyer reviews `frontend/src/features/legal/content/*.md` (privacy policy, terms, legal
   notice, subprocessors) and `docs/legal/record-of-processing.md`.
2. Replace every placeholder. The company is Leino Systems Software Design FZCO (Dubai); still
   open: `<registered address>`, `<trade licence number>`, `<licensing authority>`,
   `<vat registration numbers>`, `<person responsible>`, `<representative in the eu>`,
   `<transfer safeguard for access from the uae>`, `<accounting retention period>`,
   `<contact email>`, `<date>`. Check with
   `grep -rn '<[a-z ]*>' frontend/src/features/legal/content docs/legal`.
3. Sign the data processing agreements of every subprocessor listed (OVHcloud, Postmark).
4. Decide on retention: `RETENTION_ENABLED=true` only once the privacy policy states the same
   periods as `RETENTION_WARN_DAYS` and `RETENTION_DELETE_DAYS`.

**How it runs (all in the job worker):**

| Job | When | What |
|---|---|---|
| `data.export` | on request | ZIP to `users/{id}/exports/`, `export_ready` email |
| `data.import` | on request | checks the ZIP, imports into an empty account, `import_done`/`import_failed` |
| `data.prune_exports` | hourly | deletes exports older than `EXPORT_TTL_HOURS` |
| `accounts.purge_due` | hourly | purges accounts whose grace period is over |
| `retention.sweep` | daily | inactivity warnings, then schedules deletion (if enabled) |

A purge deletes every module's rows (enabled or not), the user's objects under `users/{id}/`,
the address from Postmark's suppression lists (best effort; logged as
`suppression_removal_failed`), sends `account_deleted`, then deletes the user row. The log line
`account_purged` has the user id and counts only.

**Erasure request by email** (the person can't sign in, or asks you directly): check it comes
from the account's address, then purge at once:

```sh
docker compose -f deploy/docker-compose.prod.yml exec -T api \
  python -m app.cli purge-user --email <address> --yes
```

Backups keep a deleted account until they rotate out (6 monthly backups, so about 6 months);
the privacy policy says so. After restoring a backup, purge again every account deleted since
that backup was taken: search the logs for `account_purged` after the backup date.

**Access requests:** point the person to Settings > Your data. If they can't sign in, ask
them to reset their password first (that proves they control the address), then download
from Settings.

## 12. Reminders (email and web push)

Everything is off until a user turns it on in Settings > Notifications. Every 5 minutes the
worker's `notifications.tick` job looks at who has a reminder due in their own timezone and
queues one `notifications.deliver` job per reminder. Each kind goes out at most once a
person per local day. A reminder whose time passed more than `REMINDER_CATCHUP_MINUTES` ago
(120) is skipped for the day, so a worker that was down doesn't send a pile of stale ones.
Nothing goes out during the person's quiet hours. Logs carry ids, kinds and counts only.

Kinds: check-in (skipped once they've checked in), habits due today, the weekly review (top
insights with their numbers, on the chosen day), and kinds from modules (Finances: bills
due). Subjects and push text contain counts only. Goal and bill titles appear only inside
the email body, never on a lock screen.

1. **Email:** reminders use the broadcast stream (`POSTMARK_BROADCAST_STREAM`, section 9). Each
   one carries `List-Unsubscribe` and `List-Unsubscribe-Post: List-Unsubscribe=One-Click`
   (RFC 8058). Gmail and Yahoo require both for bulk senders. The one-click POST goes to
   `/api/notifications/unsubscribe` and turns reminder email off for that person; account
   emails keep coming. In Postmark, open the broadcast stream's unsubscribe settings and make
   sure Postmark doesn't add a second unsubscribe link or header on top of Wayfarer's. Then send
   yourself a test (step 3) and look at the raw headers.
2. **Web push keys** (once per server; changing them drops every browser's subscription):

   ```sh
   docker compose -f deploy/docker-compose.prod.yml run --rm api python -m app.cli vapid-keys
   ```

   Put the two lines in `.env` (`VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`), set `VAPID_SUBJECT`
   to a `mailto:` address you read, then `up -d`. With both keys empty, push is off and the
   settings page says so. Treat the private key like any other secret (section 5).
3. **Check:** in Settings > Notifications, turn on Email and push, save, and press "Send a test
   notification". To check one real reminder kind for one person:

   ```sh
   docker compose -f deploy/docker-compose.prod.yml exec -T api \
     python -m app.cli notify-now --email <address> --kind checkin
   ```

   Nothing is sent if there is nothing to remind about (for example, they already checked in).
4. **Troubleshooting:** `push failed` in the worker logs means the push service refused or
   couldn't be reached; the device is kept and tried at the next reminder. Devices the push
   service reports as gone (404/410) are deleted. On iPhone and iPad, push only works from
   the app added to the Home Screen (iOS 16.4 or later).

Data: notification settings are part of the export. Push subscriptions belong to one
browser, so they aren't exported; after an import the person turns push on again. The send
log keeps 30 days.

## 13. Billing (hosted service only)

Self-hosted servers leave `BILLING=off`: every account is unlimited, Settings has no Plan
section, and `/api/billing/*` answers 404 (except `GET /api/billing`, which says
`{"enabled": false}`). The rest of this section is for the hosted service.

With `BILLING=stripe`, a new account gets `BILLING_TRIAL_DAYS` (30) of Plus without a card,
counted from sign-up. After that it is on Free (10 open goals, 30 days of insight history,
100 MB of files; all settings) unless it pays for Plus (€5/month, €39/year) or bought a
founder seat (€99 once, `FOUNDER_SEATS`). Going over a Free limit shows an upgrade prompt.
Nothing is ever deleted when a plan ends; older history is kept but not analyzed.

1. **Stripe account** (Leino Systems Software Design FZCO, United Arab Emirates; you are the
   seller, Stripe Tax computes VAT):
   - Register for EU VAT under the non-Union One-Stop Shop (non-EU sellers of digital services
     to EU consumers register in one EU country of their choice), and for UAE VAT if the
     accountant says so; then add the registrations under Stripe Tax > Registrations. Set the origin address and a default tax code for
     "software as a service".
   - Products: "Wayfarer Plus" with two prices (€5 monthly, €39 yearly) and "Wayfarer
     Founder" with one price (€99 one time). Use tax behaviour **inclusive** so the price
     shown in the app is the price paid. Put the three price ids in `.env`.
   - Settings > Public details: the business name, support email and the terms and privacy
     URLs (`https://app.wayfarer.leino.dev/terms`, `/privacy`). Checkout shows a required "I agree to
     the Terms" box with Wayfarer's text about starting now and losing the 14-day withdrawal
     right; it only appears once the terms URL is set.
   - Customer portal (Settings > Billing > Customer portal): allow updating payment
     methods, viewing invoices, cancelling at the end of the period, and pausing if you want
     to offer it; switching between monthly and yearly is optional.
   - Emails (Settings > Customer emails): turn on receipts, failed-payment emails and the
     upcoming renewal reminder (EU consumer rules expect a reminder before a yearly
     renewal). Wayfarer also sends its own short "payment didn't go through" email.
2. **Webhook:** Developers > Webhooks > Add endpoint `https://app.wayfarer.leino.dev/api/billing/webhook`
   with the events `checkout.session.completed`, `customer.subscription.created`,
   `customer.subscription.updated`, `customer.subscription.deleted`, `invoice.paid` and
   `invoice.payment_failed`. Copy its signing secret into `STRIPE_WEBHOOK_SECRET`. Events
   are verified by signature, handled once per event id, and old ones arriving late are
   ignored, so retries and replays are safe.
3. **Switch on:** set `BILLING=stripe`, `STRIPE_SECRET_KEY` and the four values above in
   `.env`, then `up -d`. The API refuses to start in production if any is missing.
4. **Test mode first** (before using live keys), with the Stripe CLI:

   ```sh
   stripe login
   stripe listen --forward-to https://app.wayfarer.leino.dev/api/billing/webhook   # prints a whsec_...
   ```

   With test keys and that secret, go through: trial → upgrade monthly (card 4242 4242 4242
   4242) → Plus; `stripe trigger invoice.payment_failed` or a 4000 0000 0000 0341 card for a
   failed renewal (Settings shows the warning, the email arrives); cancel in the portal; buy
   the founder seat; set `FOUNDER_SEATS` to the number sold and check the offer disappears.
   `make ci-e2e-billing` runs the same journeys against a local fake Stripe on every change.
5. **Founder seats:** sold seats are counted in the `billing_counters` table (row `founder`).
   To see them:

   ```sh
   docker compose -f deploy/docker-compose.prod.yml exec -T db \
     psql -U wayfarer -c "select used from billing_counters where name = 'founder'"
   ```

   A purchase paid in the same second as the last seat is honoured (logged as
   `founder_oversold`), never refused after payment.
6. **Account deletion:** asking to delete an account sets the subscription to end at the
   period end, so nobody is charged again. The purge deletes the Stripe customer, which
   cancels anything still running. Invoices stay in Stripe for your tax records.

Logs: `checkout_started`, `subscription_changed` (plan and status), `payment_failed`,
`founder_granted`, `billing_event` (type). No emails, amounts or card details are logged.
Stripe errors are logged with their HTTP status and Stripe code only.

## 14. Launch: landing page, closed beta, analytics and metrics

The checklist for going public is `docs/launch-checklist.md`; this section is the how-to.

**Landing page.** `site/` is built into the web image and served by the same Caddy on
`SITE_DOMAIN` (`wayfarer.leino.dev`), with the app on `APP_DOMAIN`
(`app.wayfarer.leino.dev`). Point both DNS records at the server. `VITE_APP_URL` (a build argument)
is where its buttons go; prices on the page are checked against the app by
`tests/unit/test_site.py`, so change them in both places. Preview locally with
`cd frontend && pnpm exec vite build -c vite.site.config.ts && pnpm exec vite preview -c vite.site.config.ts`.

**Closed beta.** Set `INVITE_ONLY=true` and restart the API. New accounts then need a code;
existing accounts and Google/Apple sign-in for them work as before. Google/Apple cannot create
new accounts while the beta is closed (people sign up with a code, then connect Google or Apple).

```sh
docker compose -f deploy/docker-compose.prod.yml exec api \
  python -m app.cli invites create --count 25 --uses 1 --days 30 --note "wave 1"
docker compose -f deploy/docker-compose.prod.yml exec api python -m app.cli invites list
```

Codes are printed once and stored only as hashes; `list` shows notes and usage. A code is used
up when the account is created (the emailed link is opened), not when the form is sent. Set
`FEEDBACK_URL` (a `mailto:` or a form) to show "Send feedback" in the app.

**Analytics (Umami).** Runs on the monitoring server (`deploy/monitoring`), beside GlitchTip:

1. In `deploy/monitoring/.env` set `UMAMI_HOST`, `UMAMI_DB_PASSWORD`, `UMAMI_APP_SECRET` and
   pin `UMAMI_IMAGE` to a released tag. `docker compose -f deploy/monitoring/docker-compose.yml up -d`.
2. Sign in at `https://UMAMI_HOST` (default `admin`/`umami`), change the password at once.
3. Add two websites: the landing page and the app. In `deploy/.env` set `UMAMI_ORIGIN`,
   `UMAMI_SCRIPT_URL` and `UMAMI_WEBSITE_ID` (the app's id), and `VITE_UMAMI_SRC` and
   `VITE_UMAMI_WEBSITE_ID` (the landing page's id). Rebuild the web image and restart.

The landing page counts page views. The app sends no page views (its URLs contain ids), only
four events: `signup-requested`, `signup-completed`, `onboarding-finished`,
`checkout-started`. Umami sets no cookies and stores no personal data; self-hosted servers
without these settings load nothing.

**Product metrics.** From the database, counts only:

```sh
docker compose -f deploy/docker-compose.prod.yml exec api python -m app.cli metrics --weeks 12
docker compose -f deploy/docker-compose.prod.yml exec api python -m app.cli metrics --json
```

One row per sign-up week (Monday, UTC): sign-ups; activated (saved progress or a check-in
within 24 hours); week 1 and week 4 (active on days 7–13 and 28–34; "-" until the whole week's
accounts have had that window); paid (on Plus or founder today); churned (Plus plans that ended
that week). "Active" means something was saved that day, whichever day it was about.

**Load test.** `deploy/k6/load.js`, against a staging copy only; see the comment at its top.
