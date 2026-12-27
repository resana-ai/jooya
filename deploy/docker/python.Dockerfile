# syntax=docker/dockerfile:1
# Hardened multi-stage Python container with non-root user (UID 10001) — T091
ARG PYTHON=python:3.14-slim@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0

FROM ghcr.io/astral-sh/uv:0.12@sha256:3af4716e991d6956a41e573eab705d0ee08500cd829ed30293eb8472f372c65a AS uv

FROM ${PYTHON} AS build
COPY --from=uv /uv /uvx /bin/
ARG APP=api
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src

# 1) Third-party dependencies: cached until uv.lock changes
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=apps,target=apps \
    --mount=type=bind,source=packages,target=packages \
    uv sync --locked --no-dev --package "jooya-${APP}" --no-install-workspace

# 2) Full workspace packages installed non-editable
COPY . .
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --package "jooya-${APP}" --no-editable

FROM ${PYTHON} AS runtime
ARG APP=api
LABEL org.opencontainers.image.source="https://github.com/resana-ai/jooya" \
      org.opencontainers.image.vendor="Resana AI" \
      org.opencontainers.image.licenses="LicenseRef-Proprietary"

# Run as non-root user UID/GID 10001 (R-10.1, R-6.6)
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid 10001 --home-dir /nonexistent --shell /usr/sbin/nologin app

COPY --from=build --chown=10001:10001 /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    APP_MODULE="jooya_${APP}" \
    ENVIRONMENT=production

WORKDIR /app
# "alembic upgrade head" runs in the api image
COPY --chown=10001:10001 alembic.ini /app/alembic.ini

USER 10001:10001
EXPOSE 9340
ENTRYPOINT ["python", "-m"]
CMD ["jooya_api"]
