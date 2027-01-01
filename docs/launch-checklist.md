# Launch checklist

Everything between "the code is done" and "the hosted service is public". Work top to bottom;
each item says who does it and how to check it. The code side is ready: what's left is people,
accounts and judgement.

## 1. Legal and money

- [ ] **Lawyer review** (EU consumer and data protection law, UAE law) of `frontend/src/features/legal/content/terms.md` and `privacy.md`:
      the 14-day withdrawal waiver at checkout, auto-renewal wording, the founder plan ("for
      life" means the service's life), data retention and processors.
- [ ] **Company, VAT and OSS.** Leino Systems Software Design FZCO (Dubai) sells to EU
      consumers: register for the EU non-Union One-Stop Shop, and for UAE VAT if the accountant
      says so. Turn on Stripe Tax with the right registrations.
- [ ] **Stripe live mode**: products and prices (€5 monthly, €39 yearly, €99 founder),
      customer portal settings, webhook endpoint, live keys in `deploy/.env` (RUNBOOK §13).
- [ ] Run the billing journeys once in **Stripe test mode** with the Stripe CLI (RUNBOOK §13).
- [ ] Fill in the legal pages' operator details (name, address, SIRET, contact).

## 2. Operations

- [ ] **Restore drill**: restore last night's backup to a scratch server, sign in, check a goal
      (RUNBOOK §6). Note how long it took.
- [ ] **Monitoring**: GlitchTip receives a test error from the API and the browser; uptime
      checks for the app, the landing page and the backup heartbeat alert you by email.
- [ ] **Status page**: a GlitchTip status page (or uptime monitor page) on `status.wayfarer.leino.dev`,
      linked from the app's footer and the support email signature.
- [ ] **Support address** (`support@wayfarer.leino.dev`) with a monitored inbox; set `FEEDBACK_URL`.
- [ ] **Email**: Postmark domain verified (DKIM, Return-Path), DMARC record published, a sign-up
      email lands in Gmail and Outlook inboxes (not spam).
- [ ] **Load test** against a staging copy: `deploy/k6/load.js` passes its thresholds at 200
      virtual users (p95 under 400 ms for Today and logging). Record the server size it ran on.

## 3. Security

- [ ] **Dependency audit**: `make audit` (pip-audit and pnpm audit; it sends the dependency
      lists to PyPI's and npm's advisory services). Fix or document every finding.
- [ ] **OWASP pass** over the API: authentication and sessions, access to other users' data
      (every id in a URL), uploads, rate limits, headers (`make ci-smoke` checks CSP and HSTS).
      Consider a paid external pentest before charging money at scale.
- [ ] Secrets: every value in `deploy/.env` generated fresh for production, file mode 600,
      nothing from `.env.smoke` reused. Rotate anything that was ever pasted into a chat.
- [ ] `SOURCE_URL` points at the public repository, so the AGPL source offer works.

## 4. Analytics and metrics

- [ ] Umami running on the monitoring server (RUNBOOK §14); a website each for the landing page
      and the app; `UMAMI_*` and `VITE_UMAMI_*` set; the CSP allows `UMAMI_ORIGIN`.
- [ ] The privacy policy mentions the cookieless, aggregate counts (no personal data).
- [ ] `python -m app.cli metrics` runs on the server; pick the targets that say "launch":
      e.g. activation over 40%, week-4 retention over 20%, trial to paid over 5%.

## 5. Closed beta

- [ ] `INVITE_ONLY=true`, `FEEDBACK_URL` set, deploy.
- [ ] Invite 20–50 people in waves: `python -m app.cli invites create --count 25 --note "wave 1"`.
- [ ] Two to four weeks of feedback: fix what blocks people, re-check `metrics` weekly.
- [ ] Decide what the beta testers get (an extended trial, a founder discount).

## 6. Going public

- [ ] `INVITE_ONLY=false`, deploy. The landing page is live on the bare domain.
- [ ] Launch posts, one per community, written for that community: r/selfhosted (self-hosting
      and AGPL first), r/getdisciplined and r/productivity (insights first), Hacker News
      ("Show HN", the statistics and privacy), Product Hunt, and French/European communities.
- [ ] Watch GlitchTip, the server load and the support inbox closely for the first 72 hours.
