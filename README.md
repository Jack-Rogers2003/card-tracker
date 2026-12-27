# Card Tracker

Trading card collection tracker: multi-language card browsing, have/want lists, and per-set collection progress, built around a pluggable catalog adapter port (`CardSource`). A scanner is a future extension.

<img width="2560" height="1262" alt="image" src="https://github.com/user-attachments/assets/6d467600-1d3d-4973-9c15-511dd475ec51" />

| Part | Stack |
|---|---|
| `apps/web` | React, Vite, TypeScript, Tailwind, TanStack Query + Virtual, Storybook, Vitest |
| `apps/api` | FastAPI, SQLAlchemy, Alembic, Postgres, JWT; hexagonal (`domain` / `application` / `adapters`) |
| `infra/` | Dockerfiles, Kubernetes manifests (kustomize) |
| `docker-compose.yml` | Full stack locally |

## Quick start

Prerequisites: Node 26 + pnpm, Python 3.15 + [uv](https://docs.astral.sh/uv/), Docker. The API declares compatibility with Python 3.12 and newer; CI tests Python 3.12, 3.13, 3.14, and 3.15. Open `card-tracker.code-workspace` in VS Code and accept the recommended extensions.

- Local processes: [docs/running-locally.md](docs/running-locally.md)
- Docker Compose: [docs/docker.md](docs/docker.md)
- Kubernetes (minikube): [docs/kubernetes.md](docs/kubernetes.md)
- Architecture and deployment: [docs/architecture.md](docs/architecture.md)

Common tasks: `make install`, `make test`, `make test-e2e`, `make lint`, `make up`.

Browse works without an account. Try the [interactive GitHub Pages demo](https://jack-rogers2003.github.io/card-tracker/) (powered by original sample cards stored in your browser), or run the full stack locally. An optional [TCGdex](https://tcgdex.dev) adapter is included for catalog sync; metadata sync does not copy images. See [operations](docs/operations.md) for deployment settings, data sync, and troubleshooting.
