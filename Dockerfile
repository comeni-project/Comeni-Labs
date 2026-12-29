# Shared Python image for Mendel and Wiener APIs and workers.
# The builder installs the workspace; the runtime adds a trimmed Java, Nextflow and the Docker CLI.
# Two targets: `runtime`, the published release image (no git: the forge, which commits to
# registries, needs a source install), and `forge`, which adds git and is what the development
# Compose builds. Compose selects each service's command; the default starts Mendel's API.

# -----------------------------------------------------------------------------
# 1. Build the Python environment
# -----------------------------------------------------------------------------
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app

# Resolve third-party dependencies from the lock before workspace source is copied.
# Frozen mode is required here because package manifests are not present yet.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --frozen --no-install-workspace --no-dev --no-default-groups --all-packages

# Include package metadata, licences and source together, then validate the lockfile.
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY packages/ ./packages/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-default-groups --all-packages

# -----------------------------------------------------------------------------
# 2. A Java runtime with only the modules Nextflow uses, and the Docker client alone
# -----------------------------------------------------------------------------
# A full JRE is ~190 MB; jlink keeps the Java SE modules plus the few JDK ones Nextflow and its
# TLS need, without debug symbols or man pages.
FROM eclipse-temurin:17-jdk-jammy AS jre
RUN jlink --add-modules java.se,jdk.unsupported,jdk.crypto.ec,jdk.zipfs,jdk.management,jdk.charsets,jdk.localedata \
      --strip-debug --no-man-pages --no-header-files --compress=2 --output /opt/jre

# Only the client: the services talk to the host's daemon through the mounted socket, so the
# engine, containerd and runc of Debian's docker.io (~250 MB) were never used.
FROM docker:27.5-cli AS docker-cli

# -----------------------------------------------------------------------------
# 3. Assemble the runtime
# -----------------------------------------------------------------------------
FROM python:3.12-slim-bookworm AS runtime

# No documentation, manual pages or translations from system packages (copyright files kept).
RUN printf '%s\n' 'path-exclude=/usr/share/doc/*' 'path-include=/usr/share/doc/*/copyright' \
      'path-exclude=/usr/share/man/*' 'path-exclude=/usr/share/info/*' \
      'path-exclude=/usr/share/locale/*' > /etc/dpkg/dpkg.cfg.d/01-slim \
 && apt-get update \
 && apt-get install -y --no-install-recommends curl procps \
 && rm -rf /var/lib/apt/lists/*

# Java and Nextflow run gates and pipelines; the Docker client talks to the host's daemon through
# the socket Compose mounts for the Wiener worker.
COPY --from=jre /opt/jre /opt/jre
ENV JAVA_HOME=/opt/jre PATH="/opt/jre/bin:$PATH"
COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker
RUN curl -fsSL https://get.nextflow.io -o /usr/local/bin/nextflow \
 && chmod +x /usr/local/bin/nextflow

WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY packages/ ./packages/

# Bundle registry declarations and modules; Compose mounts a writable clone here.
COPY registry/ ./registry/
COPY examples/ ./examples/

# -----------------------------------------------------------------------------
# 4. Prepare Nextflow and the default API command
# -----------------------------------------------------------------------------
ENV NXF_HOME=/app/.nextflow
# Pinned, so a rebuild cannot change how runs behave: 26 moved run events into nf-weblog
# (#471). The plugin version is `WEBLOG_PLUGIN` in wiener_api/services/launcher.py.
ENV NXF_VER=26.10.2
# Download the Nextflow runtime during the build, before a worker needs it.
# Its launcher writes temporary files in the working directory; run it while /app is writable.
# Readable and writable by any user: Compose runs the services as the host's user, and a published
# image cannot know which uid a lab has.
RUN nextflow -version \
 && nextflow plugin install nf-weblog@1.2.0 \
 && chmod -R a+rwX /app/.nextflow

ENV PATH="/app/.venv/bin:$PATH"

# Where the image came from (OCI labels): the release workflow passes the version and commit.
ARG VERSION=dev
ARG REVISION=unknown
LABEL org.opencontainers.image.title="comeni" \
      org.opencontainers.image.description="Comeni Labs: Mendel and Wiener services" \
      org.opencontainers.image.source="https://github.com/comeni-project/Comeni-Labs" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}"
EXPOSE 8000
CMD ["uvicorn", "mendel_agent.main:app", "--host", "0.0.0.0", "--port", "8000"]

# -----------------------------------------------------------------------------
# 5. The forge target: the runtime plus git, for registry commits and module fetching
# -----------------------------------------------------------------------------
FROM runtime AS forge
RUN apt-get update \
 && apt-get install -y --no-install-recommends git \
 && rm -rf /var/lib/apt/lists/*
