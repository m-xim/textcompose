set shell := ["bash", "-eu", "-o", "pipefail", "-c"]
set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

_default:
    @just --list --unsorted

install:
    uv sync --all-groups

format:
    uv run --no-sync ruff format
    uv run --no-sync ruff check --fix

lint:
    uv run --no-sync ruff check
    uv run --no-sync ruff format --check
    uv run --no-sync slotscheck -m textcompose
    uv run --no-sync typos
    uv run --no-sync zizmor .github

type-check:
    uv run --no-sync ty check

test *args:
    uv run --no-sync pytest {{args}}

cov:
    uv run --no-sync coverage run -m pytest
    uv run --no-sync coverage report
    uv run --no-sync coverage xml

build:
    uv build

benchmarks:
    uv run python -I benchmarks/render.py

check: lint type-check cov

# Advisory static analysis reports
audit: audit-duplicates audit-complexity

audit-duplicates:
    uv tool run --from pylint==4.1.3 pylint --disable=all --enable=duplicate-code --exit-zero src/textcompose

audit-complexity:
    uv tool run --from radon==6.0.1 radon cc src --show-complexity --min C
