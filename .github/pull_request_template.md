## What and why

<!-- What does this change, and what problem does it solve? Link an issue if there is one. -->

## How it was tested

<!-- The tests you added or ran: unit, API, E2E. Screenshots for UI changes. -->

## Checklist

- [ ] Every commit is signed off (`git commit -s`, see CONTRIBUTING.md)
- [ ] `make ci-backend` and `make ci-frontend` pass
- [ ] Nothing logs user text, emails, tokens or codes
- [ ] API changes: `make types` run and the generated files committed
- [ ] Database changes: a migration, and `alembic check` reports no drift
- [ ] UI changes: keyboard, screen reader labels, reduced motion and phone width checked
