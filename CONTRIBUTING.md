# Contributing

## Development Setup

Requirements: Python 3.14+, [`uv`](https://docs.astral.sh/uv/), and optionally [`just`](https://just.systems/).

```bash
just install
# or
uv sync --all-groups
```

## Checks & Tests

Run all linters, type-checking, and tests with coverage:

```bash
just check
```

Or run individual commands:

```bash
just format               # ruff format + ruff check --fix
just lint                 # ruff, slotscheck, typos, zizmor
just type-check           # ty check
just test                 # pytest
just cov                  # coverage run + report + xml
just build                # uv build (sdist & wheel)
just benchmarks           # run local rendering benchmark
just audit                # advisory duplicate-code and complexity reports
```

Without `just`:

```bash
uv run --group lint ruff check
uv run --group lint ruff format --check
uv run --group lint slotscheck -m textcompose
uv run --group lint typos
uv run --group lint zizmor .github
uv run --group lint ty check
uv run pytest
```

## Project Layout

The library lives in `src/textcompose`:

- `core/` — node schemas, registries, policies, compiler, and runtime evaluation
- `nodes/` — built-in block, inline, loop, and control nodes (`nodes/aliases.py` provides short names)
- `targets/` — output formats (`Plain`, `TelegramHTML`, `TelegramMarkdownV2`, `TelegramRich`, `GFM`)
- `integrations/` — optional framework adapters (`aiogram-dialog`, `maxo`, `sulguk`)
- `api.py` & `ext.py` — public rendering entry points and extension authoring API

Tests are organized by subsystem under `tests/`, and local performance benchmarks live in `benchmarks/`.

## Pull Requests & Releases

Versioning, GitHub Releases, and `CHANGELOG.md` are automated with [Release Please](https://github.com/googleapis/release-please) and published to PyPI via Trusted Publishing:

- Do not manually edit `version` in `pyproject.toml`, `.release-please-manifest.json`, or `CHANGELOG.md`.
- Name Pull Requests and commits using [Conventional Commits](https://www.conventionalcommits.org/) (e.g., `feat: ...`, `fix: ...`, `docs: ...`, `refactor: ...`, `chore: ...`). Use `feat!: ...` for breaking changes.
- Run `just check` before opening a PR.
