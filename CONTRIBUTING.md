# Contributing to Blanket Run

We are a team of four shipping in four days. Follow these rules to avoid merge conflicts and broken demos:

1. **Feature branches only** — Never push directly to `main`. Branch from `main` (e.g. `feat/claims-create`, `fix/shelter-form`).
2. **Keep PRs small** — One logical change per PR. Shared files (`ddb.py`, `errors.py`, `validation.py`, `docs/API_CONTRACT.md`) should only be changed in small, focused PRs reviewed by the team.
3. **No force-push** — Never force-push to shared branches or `main`.
4. **Merge `main` daily** — Pull and merge `main` into your feature branch at least once a day.
5. **Deploy only from `main`** — Do not deploy local experimental branches to the shared demo environment.
6. **Announce before resetting shared tables** — Always message the team before running `scripts/seed.py --reset` against shared DynamoDB tables.
