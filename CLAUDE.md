# cumplo-spotter

## Overview
FastAPI service that reads the opportunities published by Cumplo, applies each user's filters and publishes the matches
via Pub/Sub. It runs in Santiago (`southamerica-west1`) because **Cumplo answers 403 to other countries**.

## Architecture
- `ports/`: what the business logic needs. `FundingRequestSource` is where opportunities come from.
- `integrations/cumplo/`: the adapter. Nothing outside it knows Cumplo's format.
  - `client.py` makes requests, `schemas/` validates answers, `dicom.py` reads descriptions, `mapper.py` builds the
    domain model, `source.py` combines them with the cache.
- `business/`: ranking and selection. The conditions live in `cumplo_common.filters`.
- Each fetch also publishes `funding_request.listed`, with every listed ID, for cumplo-historian.
- `dependencies.py`: connects ports to adapters.

## Build & Run
- Install deps: `poetry install`
- Start locally: `make start` (Docker Compose)
- Stop: `make down`
- Build image: `make build`

Python 3.13, Poetry 2.4.x. Requires environment variables — copy `.env.example` to `.env`.

## Code Quality
- Auto-fix lint + format: `make format`
- Verify code quality (CI gate): `make lint`
- Run tests: `poetry run pytest`

`.github/workflows/ci.yml` runs `make lint` and the tests on every PR.

## What is ordered automatically
Before alerting, `integrations/investor.py` asks cumplo-investor what it orders by itself, and that is left out. Without an
answer in 3 seconds, or without `INVESTOR_URL`, everything is alerted.

## Git Workflow
- Branch prefixes: `feat/`, `fix/`, `chore/`, `ci/`. Conventional-commit subjects.
- `master` is protected: every change needs a **PR + code-owner review** (`@cnsfeir-reviewer`).
  **Never push to `master` directly** — it is rejected. Open a PR.

## Build and deploy
- Images are built by `cloudbuild.yaml` on every push to `master` and deployed to Cloud Run.
- No registry key exists anywhere: builds mount a short-lived token as a BuildKit secret.
- Locally, `make build` uses your own `gcloud` login. For the dev container, export
  `CUMPLO_PYPI_TOKEN=$(gcloud auth print-access-token)` before opening it.

## Gotchas
- `cumplo-common` is the shared domain library. Update it with `make update-common`.
- Take the rate from the detail (`tir`). The list's `annualRate` is a different figure, and the one the simulator needs.
- In the simulator, `monto_cuota` has the fees subtracted for some products and not for others. Don't use it as the payment.
- Details are cached in memory for 10 minutes, so the service runs a single worker.
- An unknown product is skipped and logged. Add it to `CREDIT_TYPE_BY_PRODUCT` in `mapper.py`.
- Alerts watch these log messages: `Fetch completed`, `Source failed with` and `Skipped opportunity`.
- This repository is public. Never commit real answers from Cumplo: `tests/fixtures` has the companies replaced.

## Before Committing
- [ ] Run `make format`, then `make lint` and ensure it passes.
- [ ] No hardcoded secrets or credential files committed.
