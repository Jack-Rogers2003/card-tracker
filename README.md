# Card Tracker

**A full-stack trading card collection tracker built with a hexagonal FastAPI backend, a virtualized React/TypeScript frontend, and a hardened CI/CD pipeline.**

Multi-language card browsing, have/want lists, and per-set collection progress, built around a pluggable catalog adapter port (`CardSource`). Browse works without an account via the [interactive GitHub Pages demo](https://jack-rogers2003.github.io/card-tracker/) (powered by original sample cards stored in your browser), or run the full stack locally with Postgres and Docker.

<img width="2560" height="1262" alt="Card Tracker UI" src="https://github.com/user-attachments/assets/6d467600-1d3d-4973-9c15-511dd475ec51" />

## Highlights

- **Catalog filtering & set metadata.** Syncs set names, series, and release dates into Postgres (`sets`), exposes `GET /sets`, supports filtering by language, set, search query, and collection status (`have` / `want` / `unowned`) plus sorting (`number`, `name`, `set`) in Browse, and displays human-readable set metadata in Collection progress.
- **Collection import/export & account management.** Export and import collections as CSV or JSON (`GET /collection/export`, `POST /collection/import`), plus password change (`/auth/password`), token-based password reset (`/auth/password/reset*`), and account deletion (`DELETE /auth/me`).
- **Collection entry details.** Track copy quantities, card variants (`normal`, `holo`, `reverse_holo`, `first_edition`), condition (`mint` through `damaged`), and personal/trade notes per card.
- **Hexagonal API architecture.** Strict `domain` / `application` / `adapters` separation enforced in CI by `import-linter`—domain and application layers stay framework-free (`fastapi`, `sqlalchemy`, `pydantic`, `httpx`, `boto3` forbidden).
- **End-to-end type safety.** OpenAPI schema from FastAPI is compiled directly into TypeScript types (`apps/web/src/api/schema.d.ts`); CI fails if the checked-in schema drifts.
- **Hardened auth & API security.** Argon2 password hashing, short-lived JWT access tokens, rotating `HttpOnly` refresh cookies with token-family reuse revocation, origin checks on cookie endpoints, per-IP sliding-window rate limiting on auth/search routes, and `Content-Security-Policy` + security headers across FastAPI and Nginx.
- **Query performance & data lifecycle.** Composite `(language, set_id, number)` and PostgreSQL `pg_trgm` GIN indexes for fast card search, cursor/keyset pagination on `/cards`, `ON DELETE CASCADE` foreign keys, and a `cards-cleanup-tokens` CLI + Kubernetes `CronJob` for pruning expired/revoked refresh tokens.
- **Observability & resilience.** Structured JSON logs with `X-Request-ID` propagated via `contextvars`, a Prometheus `/metrics` endpoint (`http_requests_in_progress`, `http_requests_total`, `http_request_duration_seconds`), structured unhandled-exception reporting, and a React `ErrorBoundary` + structured API error parsing on the client.
- **Automated quality & supply-chain gates.** Ruff, `ty`, `import-linter`, Biome, ESLint, `tsc`, Vitest, Storybook, Playwright + `axe-core` WCAG 2.1 A/AA checks, `yamllint`, `actionlint`, `hadolint`, `kubeconform`, `markdownlint-cli2`, `pip-audit`, `pnpm audit`, and Trivy container image scanning.

## Architecture & Infrastructure

```mermaid
flowchart LR
    Browser["React SPA (Cloudflare Pages / Nginx + CSP)"]
    API["FastAPI API (Render / K8s)"]
    DB[("Postgres (Neon / StatefulSet)")]
    TCGdex["TCGdex API"]
    R2[("Cloudflare R2 / Local Volume")]
    Sync["cards-sync (Manual / Job)"]
    Cleanup["cards-cleanup-tokens (K8s CronJob)"]
    Metrics["Prometheus /metrics & JSON Logs"]

    Browser -->|"HTTPS JSON + Bearer JWT + HttpOnly Refresh Cookie"| API
    API -->|"SQLAlchemy + Alembic (Keyset Pagination + pg_trgm)"| DB
    API -->|"X-Request-ID + Metrics"| Metrics
    Sync -->|"Upsert Catalog"| DB
    Sync -->|"Metadata / Opt-in Thumbnails"| TCGdex
    Sync -->|"Opt-in Images"| R2
    Cleanup -->|"Prune Expired & Revoked Tokens"| DB
    Browser -->|"Upstream / R2 Card Images"| TCGdex
```

### API layers

```text
adapters/inbound   FastAPI routes, rate limiter, Prometheus /metrics, CLI (cards-sync, cards-cleanup-tokens)  ─┐
adapters/outbound  SQLAlchemy repositories, TCGdex adapter, R2/local image store, Argon2 + JWT               ├─ depend inward only
application        Use-case services + Protocol ports                                                        │
domain             Entities, domain errors, repository ports                                                ─┘
```

| Part | Stack |
|---|---|
| `apps/web` | React 19, Vite, TypeScript, Tailwind CSS, TanStack Query + Virtual, Storybook, Vitest, Playwright + `axe-core` |
| `apps/api` | FastAPI, SQLAlchemy 2, Alembic, Postgres 17 (`pg_trgm`), PyJWT, Argon2 (`pwdlib`), Pydantic Settings |
| `infra/` | Non-root Dockerfiles (`api.Dockerfile`, `web.Dockerfile` + Nginx CSP), Kubernetes manifests (Kustomize + `CronJob`) |
| `docker-compose.yml` | Full local stack (Postgres, API, Web, optional `sync` profile) |

## Quick start

Prerequisites: Node 26 + pnpm, Python 3.12+ (CI tests 3.12–3.15) + [uv](https://docs.astral.sh/uv/), and Docker. Open `card-tracker.code-workspace` in VS Code and accept the recommended extensions.

- Local processes: [docs/running-locally.md](docs/running-locally.md)
- Docker Compose: [docs/docker.md](docs/docker.md)
- Kubernetes (minikube): [docs/kubernetes.md](docs/kubernetes.md)
- Architecture and deployment: [docs/architecture.md](docs/architecture.md)
- Operations, sync, and troubleshooting: [docs/operations.md](docs/operations.md)

Common tasks: `make install`, `make test`, `make test-e2e`, `make lint`, `make format`, `make up`.

> An optional [TCGdex](https://tcgdex.dev) adapter is included for catalog sync; metadata sync does not copy images unless `--download-images` is explicitly passed. Confirm redistribution rights before hosting card art publicly.

## Testing & Code Quality

| Area | Tools & Gates |
|---|---|
| **Python API** | `ruff check`, `ruff format --check`, `ty check` (targeting Python 3.12), `lint-imports` (hexagonal contracts), `pytest` with `>=80%` coverage gate |
| **TypeScript Web** | `biome ci` (format, lint, imports), `eslint` (type-aware rules), `tsc --noEmit`, `vitest`, `storybook build` |
| **API / Schema Contract** | `export_openapi.py` + `openapi-typescript` verified via `git diff --exit-code` in CI |
| **End-to-End & A11y** | Playwright browser tests + `@axe-core/playwright` WCAG 2.1 A/AA audits against live Postgres + API |
| **Infra & Docs** | `yamllint`, `actionlint`, `hadolint`, `kubeconform -strict`, `kubectl kustomize`, `markdownlint-cli2` |
| **Security & Supply Chain** | `pip-audit --strict`, `pnpm audit --audit-level=high`, Trivy image scans (`CRITICAL,HIGH`) |

## Continuous Integration

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs six jobs on pushes to `main` and pull requests:

1. **`web`**: OpenAPI/TS schema sync check, Biome, ESLint, `tsc`, Vitest, Vite production build, and Storybook build.
2. **`api`**: Runs on Python `3.12`, `3.13`, `3.14`, and `3.15` against Postgres 17—Ruff, `ty`, `import-linter`, Alembic `upgrade head`, and `pytest`.
3. **`e2e`**: Full-stack Playwright + `axe-core` accessibility suite against Postgres 17.
4. **`quality`**: `yamllint`, `actionlint`, `hadolint`, `kubeconform`, and `markdownlint-cli2`.
5. **`security`**: `pnpm audit --audit-level=high` and `pip-audit --strict`.
6. **`docker`**: Builds `api.Dockerfile` and `web.Dockerfile`, scans both images with Trivy, and validates `kubectl kustomize infra/k8s`.

Separately, [`.github/workflows/pages.yml`](.github/workflows/pages.yml) deploys the static demo build (`VITE_DEMO_MODE=true`) to GitHub Pages on push to `main`.

## Project layout

```text
apps/api/
  src/cardtracker/domain/           entities, errors, repository ports
  src/cardtracker/application/      auth, cards, collection, sync services + ports
  src/cardtracker/adapters/inbound/ FastAPI app, schemas, rate limiter, observability, CLI
  src/cardtracker/adapters/outbound/ SQLAlchemy models/repos, TCGdex, R2/local images, Argon2/JWT
  migrations/                       Alembic schema & index migrations
  tests/                            unit & HTTP integration tests
apps/web/
  src/api/                          typed OpenAPI client + structured error parsing
  src/components/                   shared UI primitives, Layout, ErrorBoundary, stories
  src/features/cards/               virtualized grid, card modal, TanStack Query hooks
  src/pages/                        Browse, Collection, Login, Register, Welcome
  src/pages/                        Browse, Collection, Account, Login, Register, ResetPassword, Welcome
  src/demo/                         offline browser demo adapter & SVG art
  e2e/                              Playwright + axe-core E2E specs
infra/
  docker/                           non-root API & Nginx web Dockerfiles
  k8s/                              Kustomize manifests, migration Job, token-cleanup CronJob
```

## Roadmap

### Near-term (Catalog & Collection UX)

- **Set metadata & richer filtering**: Store set names, series, and release dates in a `sets` table; add set, status (`have` / `want` / unowned), and sort filters to Browse and human-readable set names to Collection progress.
- **Quantities, variants & notes**: Track copy counts, card variants (holo, reverse holo, first edition), condition, and personal/trade notes per collection entry.
- **Import / export & account management**: CSV/JSON collection import and export, plus password change/reset and account deletion.

- **Card scanner**: Add a `Matcher` port in `application/ports.py`, a CLIP embedding adapter under `adapters/outbound`, and camera/image-upload scanning in the web app.
- **Automated catalog sync**: Scheduled incremental sync jobs with sync-history tracking and failure alerting.
