SHELL := /bin/bash

.PHONY: check docs hooks audit audit-deps
check:
	uv run --locked --no-sync ruff check
	uv run --locked --no-sync ruff format --check
	uv run --locked --no-sync mypy
	uv run --locked --no-sync coverage run -m pytest
	uv run --locked --no-sync coverage report -m

docs:
	uv run --locked --no-sync mkdocs build --strict

hooks:
	sh scripts/install-gitleaks.sh
	sh scripts/bootstrap.sh

audit:
	uv run --locked --no-sync wapptune security audit

audit-deps:
	@set -euo pipefail; umask 077; requirements=$$(mktemp); \
		trap 'rm -f "$$requirements"' EXIT; \
		uv export --locked --all-groups --no-emit-project --no-hashes --no-annotate \
			--no-header --format requirements-txt | \
		sed -E 's/^(torch==[0-9.]+)\+cu126([ ;]|$$)/\1\2/' > "$$requirements"; \
		uv run --locked --no-sync pip-audit --strict --disable-pip --no-deps -r "$$requirements"
