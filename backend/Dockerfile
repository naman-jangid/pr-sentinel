# syntax=docker/dockerfile:1.7
# PR Sentinel backend: FastAPI + analysis engine + pinned security scanners.
# Scanners run as restricted subprocesses (see docs/architecture.md decision D3).

FROM python:3.15-slim-trixie

ARG TARGETARCH
ARG GITLEAKS_VERSION=8.30.1
ARG GITLEAKS_SHA256_AMD64=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb
ARG GITLEAKS_SHA256_ARM64=e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080
ARG OSV_SCANNER_VERSION=2.7.1
ARG OSV_SCANNER_SHA256_AMD64=fb7dab19a8bd9bbe5c3189f09d4b7ee1820c9553a23bac202648a56efd2f6ee8
ARG OSV_SCANNER_SHA256_ARM64=983d22fbad9724514e3fcc6acc83b5fa64c5ffa6b0d9f510028f22c1b223ff81
ARG SEMGREP_VERSION=1.189.0
ARG GUARDDOG_VERSION=3.2.0
# Interpreter for the Python scanners, separate from the app's Python: GuardDog depends on
# yara-python, which ships wheels only up to CPython 3.13 (checked 2026-12-13).
ARG SCANNER_PYTHON=3.13.18
# Semgrep community rules (Semgrep Rules License v1.0: internal use; review before hosting).
ARG SEMGREP_RULES_COMMIT=8eb1ac1eaf0926a8b0434a68552f74edcda40db4
ARG SEMGREP_RULES_SHA256=8ed3ded7ad8380329d56ac54885f25654b08bf70db3027523c14d8dc7fcfd8c2

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_TOOL_DIR=/opt/uv-tools \
    UV_TOOL_BIN_DIR=/usr/local/bin \
    UV_PYTHON_INSTALL_DIR=/opt/uv-python \
    SEMGREP_SEND_METRICS=off \
    SEMGREP_ENABLE_VERSION_CHECK=0

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /uvx /usr/local/bin/

# --- Go scanners: pinned versions, SHA-256 verified per architecture -------------------------
RUN set -eux; \
    case "${TARGETARCH:-amd64}" in \
      amd64) GL_ARCH=x64;   GL_SHA="${GITLEAKS_SHA256_AMD64}"; OSV_SHA="${OSV_SCANNER_SHA256_AMD64}" ;; \
      arm64) GL_ARCH=arm64; GL_SHA="${GITLEAKS_SHA256_ARM64}"; OSV_SHA="${OSV_SCANNER_SHA256_ARM64}" ;; \
      *) echo "unsupported arch ${TARGETARCH}"; exit 1 ;; \
    esac; \
    OSV_ARCH="${TARGETARCH:-amd64}"; \
    cd /tmp; \
    curl -fsSLo gitleaks.tgz "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION}_linux_${GL_ARCH}.tar.gz"; \
    echo "${GL_SHA}  gitleaks.tgz" | sha256sum -c -; \
    tar -xzf gitleaks.tgz gitleaks; install -m 0755 gitleaks /usr/local/bin/gitleaks; \
    curl -fsSLo osv-scanner "https://github.com/google/osv-scanner/releases/download/v${OSV_SCANNER_VERSION}/osv-scanner_linux_${OSV_ARCH}"; \
    echo "${OSV_SHA}  osv-scanner" | sha256sum -c -; \
    install -m 0755 osv-scanner /usr/local/bin/osv-scanner; \
    rm -rf /tmp/*

# --- Python scanners: isolated tool environments, pinned versions -----------------------------
# The scanner interpreter is a uv-managed CPython build, checksum-verified by uv; downloads are
# allowed for this step only (UV_PYTHON_DOWNLOADS stays "never" for everything else).
RUN UV_PYTHON_DOWNLOADS=manual uv python install "${SCANNER_PYTHON}" \
    && uv tool install --python "${SCANNER_PYTHON}" "semgrep==${SEMGREP_VERSION}" \
    && uv tool install --python "${SCANNER_PYTHON}" "guarddog==${GUARDDOG_VERSION}" \
    && semgrep --version && guarddog --version && gitleaks version && osv-scanner --version

# --- Semgrep rules: vendored at build time from a pinned commit; never fetched at runtime ---
RUN set -eux; \
    cd /tmp; \
    curl -fsSLo rules.tgz "https://github.com/semgrep/semgrep-rules/archive/${SEMGREP_RULES_COMMIT}.tar.gz"; \
    echo "${SEMGREP_RULES_SHA256}  rules.tgz" | sha256sum -c -; \
    tar -xzf rules.tgz; src="semgrep-rules-${SEMGREP_RULES_COMMIT}"; dst=/opt/semgrep-rules; \
    for d in python/lang python/flask python/django python/fastapi python/requests \
             python/sqlalchemy python/jwt python/cryptography python/pycryptodome python/jinja2 \
             python/boto3 javascript/lang javascript/express javascript/browser \
             javascript/jsonwebtoken javascript/sequelize javascript/node-crypto javascript/jose \
             javascript/vm2 javascript/shelljs javascript/serialize-javascript typescript/lang \
             typescript/react typescript/nestjs yaml/github-actions; do \
      mkdir -p "$dst/$d"; cp -r "$src/$d/." "$dst/$d/"; \
    done; \
    cp "$src/LICENSE" "$dst/LICENSE"; \
    find "$dst" -type f ! \( -name '*.yaml' -o -name '*.yml' -o -name LICENSE \) -delete; \
    find "$dst" -type f \( -name '*.test.yaml' -o -name '*.test.yml' -o -name '*.fixed.*' \) -delete; \
    echo "${SEMGREP_RULES_COMMIT}" > "$dst/COMMIT"; \
    rm -rf /tmp/*

ENV SEMGREP_RULES_DIR=/opt/semgrep-rules

# --- Application -----------------------------------------------------------------------------
RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin app

# GuardDog refreshes its popular-package lists (typosquatting) when they are >30 days old and
# writes them next to its code, which the non-root user cannot write: a successful refresh then
# crashed every run. Give it a cache the app user owns, seeded from the lists bundled with it.
ENV GUARDDOG_TOP_PACKAGES_CACHE_LOCATION=/var/cache/guarddog
RUN mkdir -p /var/cache/guarddog \
    && cp /opt/uv-tools/guarddog/lib/python3.*/site-packages/guarddog/analyzer/metadata/resources/* /var/cache/guarddog/ \
    && chown -R app:app /var/cache/guarddog
WORKDIR /app

COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-install-project

COPY . .
RUN uv sync --frozen && chmod 0755 docker-entrypoint.sh

ENV PATH="/opt/venv/bin:${PATH}" \
    WORKSPACE_ROOT=/tmp/pr-sentinel/workspaces

USER app
EXPOSE 8000
ENTRYPOINT ["./docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
