# Contributing to Wayfarer

Thanks for helping. Wayfarer is free software under the AGPL-3.0; contributions are accepted
under the same licence, with a Developer Certificate of Origin sign-off. There is no CLA.

## Sign off your commits (DCO)

By signing off you certify the [Developer Certificate of Origin](https://developercertificate.org):
that you wrote the change, or otherwise have the right to submit it under the project's licence.
Add the line with `-s`:

```sh
git commit -s -m "fix(goals): keep the order after a drag"
# adds: Signed-off-by: Your Name <you@example.com>
```

Forgot? `git commit --amend -s` for the last commit, or `git rebase --signoff main` for a
branch. `scripts/check-dco.sh main..HEAD` lists commits without a sign-off; CI runs the same
check on pull requests.

## Set up

Follow the Quickstart in [README.md](README.md): `make db-up install migrate`, then
`make dev-api` and `make dev-web`.
You need Docker, Python 3.13 with [uv](https://docs.astral.sh/uv/), Node 24 and pnpm.

## Before you open a pull request

```sh
make ci-backend    # ruff, mypy (strict), migrations without drift, pytest with coverage
make ci-frontend   # oxlint, tsc, API types up to date, vitest with coverage
make e2e           # Playwright journeys (needs the dev database)
```

- Write the test first. Bugs get a test that fails without the fix.
- Keep coverage at 80% or more on both sides.
- Changing the API? Run `make types` and commit `frontend/src/api/schema.d.ts` and
  `openapi.json` with it.
- Changing the database? Add an Alembic migration (`make revision m="..."`); `alembic check`
  must report no drift.

## House rules

- **Privacy first.** Never log what users write (titles, notes, comments, amounts) or their
  email addresses, tokens or codes. Log ids, counts and enums.
- **No third parties in the browser.** No CDNs, web fonts from elsewhere, or trackers. Every
  asset is served from our own origin.
- **Modules stay pluggable.** The core never imports a module; modules never import each other;
  the app works with every module switched off (`MODULES=`). See "Modules" in the README.
- **Accessible by default.** Every page passes axe in the E2E suite, works by keyboard and
  respects reduced motion.
- **Plain words.** UI text and docs say what happens, briefly, without jargon.

## Commit messages

[Conventional commits](https://www.conventionalcommits.org): `feat(scope): ...`, `fix(...)`,
`test(...)`, `docs(...)`, `refactor(...)`, `chore(...)`. One logical change per commit.

## Security

Please don't open public issues for vulnerabilities. Email the address in the app's privacy
policy instead; we'll answer within a few days.
