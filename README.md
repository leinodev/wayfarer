# Wayfarer

Track goal groups, goals and habits, log daily progress, get nudged toward what matters, and see
honest statistical insights about your patterns.
Break goals into subtasks, link goals across groups (blocks, leads to, supports, related), and
explore it all as an Obsidian-style graph.
A goal is active, paused, blocked, completed, cancelled or failed. Blocking, cancelling or failing
it by hand takes a reason, and every change is kept in its status history. A goal that another goal
blocks is blocked automatically while the blocker is open, and returns to its earlier status when
the blocker is completed, cancelled, failed or deleted. Subtasks inherit their goal's status:
pausing, blocking, completing, cancelling or failing a goal does the same to its open subtasks,
and setting it back to active returns each to its own status and reason. A goal with subtasks shows their average
progress, nested levels included; cancelled and failed subtasks are left out.
See everything with a date on the calendar: month, week, day, a Gantt-style timeline (by topic or
tag, with pace, overdue tails and crunch weeks) and a year heatmap, all filterable and reschedulable.
Keep artefacts on goals: markdown pages with files and `[[wikilinks]]`. They form a shadow graph
next to the goal graph, linked to their goal, to the artefacts they mention, and to the artefacts of
connected goals.

- **Backend**: FastAPI · SQLAlchemy 2 · PostgreSQL · S3-compatible storage · pandas/scipy (`backend/`)
- **Frontend**: React · TypeScript · Vite · TanStack Query · Recharts · Tailwind v4 (`frontend/`)

## Quickstart

```bash
cp .env.example .env          # then set JWT_SECRET
make db-up install migrate    # Postgres + RustFS (S3) and the bucket
make dev-api                  # http://localhost:8000/docs
make dev-web                  # http://localhost:5173
make seed                     # optional: demo@example.com / demo-password-123
```

To try the hosted service by hand (billing on against a local fake Stripe, invite-only sign-up,
feedback link), run `make dev-hosted`: it prints the app URL (http://localhost:5180), an invite
code and the commands to end a trial or fail a renewal. `make dev-site` serves the landing page on
http://localhost:4175 with its links pointing at that app (`APP_URL=...` to point elsewhere).
Emails are written to `backend/.outbox/` instead of being sent.

`make db-up` also starts [RustFS](https://rustfs.com), an S3-compatible store for artefact files
(API on :9000, console on :9001), and creates the bucket with a CORS rule for `CORS_ORIGINS`.
Browsers upload and download files straight from storage through short-lived presigned URLs, so
`S3_PUBLIC_ENDPOINT_URL` must be reachable from the browser (`S3_ENDPOINT_URL` only from the API).
Any S3-compatible service works in production; set the `S3_*` variables from `.env.example`.

## Modules

Optional features live outside the core app (`backend/modules/`, `frontend/src/modules/`) and are
switched on per deployment. With none enabled, Wayfarer is exactly the core app: no extra tables,
routes, tabs or calls.

**Finances** tracks incomes and expenses (one-time or recurring, in any of 33 currencies including
AED, GEL and RUB), user-defined categories with their own typed fields, which incomes pay for which
expenses, and which goals cause them. It also keeps assets and liabilities (accounts, property,
shares, crypto, loans, mortgages and more, 26 types). Each one has optional dated values, and
incomes and expenses can name the asset they come from. What an asset is worth feeds a separate
net-worth figure and is never counted in the income/expense views.
It adds a Finances tab (network and flow graphs over Regular, Year, 6M, 3M, 1M, 2W, Week and Today
windows), a Money layer on the calendar, bill reminders on Today, and a Money card on goals.

**Travelling** puts your trips on a rotatable particle globe. A trip is a dated route of up to 30
stops, with an optional departure and final destination (a round trip by default), drawn as arcs
(upcoming trips dashed; the way back runs beside the way out). Zoom in and coastlines, continent names and then every
country border fade in. A period picker (all time, past year … past week, next week … next year)
filters what is shown. Goals can be bound to trips (many-to-many) from either side, and a goal can be
given a place: the globe then ranks the places where you completed the most goals. Places come from
a bundled offline list of 34,298 cities (GeoNames cities15000), typed coordinates, or a click on the
globe. No place, coordinate or search ever leaves the server.

**Finances + Travelling.** With both on, an income or expense can be bound to trips (many-to-many),
from the item dialog (a Trips list) or from the trip dialog (a Money list), and each trip row shows
what it cost: "Spent … · Earned …" in the base currency. A one-time item counts in full for every
trip it is on, wherever its date falls (flights are booked weeks ahead); a recurring one counts only
its occurrences inside the trip's dates. With either module off, the option isn't shown and nothing
is asked for; bindings are kept and come back when both are on again. The modules still never
import each other: finances finds trips through core's entity registry (`ModuleSpec.entities`, kind
`travelling.trip`) and fills the generic `EntityFormSection` / `EntityPanel` slots that Travelling
hosts.

```bash
# .env
MODULES=finances,travelling
make migrate                 # core migrations, then each enabled module's own
make module-drop id=finances # removes the module's tables and data for good
```

- Module tables (`fin_*`, `trv_*`) have no foreign keys to core tables and core has none to them. Turning a
  module off keeps its data; turning it back on picks it up again. Rows of deleted users are cleaned
  by `cd backend && uv run python -m app.core.modules gc`.
- Exchange rates come from [Frankfurter](https://frankfurter.dev) v2: central-bank reference rates,
  blended across sources (which also covers AED, GEL and RUB, which the ECB doesn't publish). They
  are cached in the database. Only dates and currency codes are sent, never amounts or titles. Set
  `FINANCES_FX_PROVIDER=off` to make no outside calls; items in another currency than the base then
  show as "no exchange rate yet" and are left out of totals.
- `make types` always includes every module's API types (the frontend only loads a module when the
  API reports it enabled); `make seed` also seeds enabled modules. E2E: start the API with
  `MODULES=finances FINANCES_FX_PROVIDER=off` and run `E2E_MODULES=finances make e2e`. To run beside
  dev servers that are already up, move the ports with `E2E_API_PORT=8765 E2E_WEB_PORT=5199`.
  The modules-off check needs the API without modules: if `.env` enables them, run with an empty
  `MODULES=` (environment variables override `.env`). Travelling's journey runs when `E2E_MODULES`
  includes `travelling`; the trip-money journey runs when it includes both, and its
  finances-only check when it includes `finances` alone.
- Travelling data: cities from [GeoNames](https://www.geonames.org) (CC BY 4.0), rebuilt with
  `cd backend && uv run python -m modules.travelling.scripts.build_places cities15000.txt countryInfo.txt modules/travelling/data/places.tsv.gz`; country
  borders and coastlines from [Natural Earth](https://www.naturalearthdata.com) (public domain) via
  `world-atlas`, served from our own origin. The globe needs WebGL and says so when it is missing.

## Tests

```bash
make db-up
make test        # backend pytest (+coverage) and frontend vitest
make lint
make e2e         # Playwright; E2E_S3=1 make e2e also runs the file upload journey
```

Backend tests use the `wayfarer_test` database (created automatically by `docker/initdb`). If the
Postgres volume existed before that script was added, recreate it with `docker compose down -v`.

## Production

- Run your own copy: [docs/self-hosting.md](docs/self-hosting.md), including every setting.
- The hosted service (OVHcloud, France): deploys, upgrades, backups and restore drills, secrets
  and self-hosted error monitoring and analytics in [deploy/RUNBOOK.md](deploy/RUNBOOK.md); the
  steps before going public in [docs/launch-checklist.md](docs/launch-checklist.md).
- The landing page lives in [site/](site/) and ships in the web image.

`make ci` runs every check locally, the same targets the GitHub Actions workflow runs.

## Contributing

Contributions are welcome under the AGPL with a Developer Certificate of Origin sign-off
(`git commit -s`). See [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

Wayfarer is free software under the [GNU Affero General Public License v3.0](LICENSE)
(AGPL-3.0-only). If you run a modified version for other people over a network, you must
offer them its source code; set `SOURCE_URL` and the app shows a "Source code" link.
Attributions (GeoNames city data, fonts) and the third-party licence list are in
[NOTICE.md](NOTICE.md).
