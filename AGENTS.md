# Repository Guidelines

## Project Structure & Module Organization

- `01-localhost-vs-production/` through `05-scaling-reliability/` contain deployment lessons, usually pairing `develop/` and `production/` examples with separate dependencies.
- `06-lab-complete/app/` contains the final project: FastAPI, authentication, Redis, and budget controls. Keep Part 6 implementation here.
- `06-lab-complete/benchmark-observability/develop/` contains load tests and quality evaluation; `production/` contains the observable agent, Locust, Prometheus rules, Grafana dashboards, and tracing configuration.
- `utils/mock_llm.py` and lesson-local copies provide offline LLM responses. Go container examples live in `02-docker/layer-order/` and `02-docker/multi-stages/`.
- Read root `README.md`, `RULES.md`, and `CHECKPOINTS.md` first; the README's K5 corrections clarify older walkthroughs.

## Build, Test, and Development Commands

Use Python 3.11+ and Docker Compose. On Windows, run Python inside WSL2 with Docker Desktop integration so SIGTERM checks work.

From `06-lab-complete/`, inside a virtual environment:

```bash
python -m pip install -r requirements.txt  # Install this lesson's dependencies
cp .env.example .env                     # Create local configuration
uvicorn app.main:app --reload            # Start the development API
docker compose up --build               # Build and run the configured stack
python check_production_ready.py         # Run the complete readiness checks
```

Run the complete readiness checker before submission. For Part 2, build from the repository root, for example `docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .`. Give separate Compose lessons distinct project names with `-p` and reuse that name for cleanup.

## Coding Style & Naming Conventions

Use four-space Python indentation, `snake_case` functions/modules, `PascalCase` classes, and uppercase environment variables. Follow existing type annotations and Pydantic models. Use two-space YAML indentation and `gofmt` for Go changes. No repository-wide formatter or linter is configured.

## Testing Guidelines

Validation uses custom scripts; no pytest suite or coverage threshold is configured. Part 6 requires `PASS 12/12` with Docker; `--skip-docker` is only an interim check. Name standalone checks descriptively, such as `test_stateless.py`.

For benchmark changes, run `load_test.py` and `eval/run_eval.py` from the benchmark `develop/` directory against a running agent. Supply `--url` and `--out reports/<name>.json` to preserve measurements.

## Commit & Pull Request Guidelines

Recent documentation commits use `docs: <description>`; follow that pattern and keep commits focused. PRs should explain the affected lesson, behavior changes, validation commands/results, and related issues. Include screenshots for dashboard changes.

## Lab Integrity & Configuration

Do not modify `06-lab-complete/check_production_ready.py` or the evaluation `golden_dataset.jsonl`. Record actual benchmark results and log AI assistance for Part 6 code or answers in `MISSION_ANSWERS.md`, as required by `RULES.md`. Commit only `.env.example` configuration templates; keep secrets and tokens out of Git and screenshots.
