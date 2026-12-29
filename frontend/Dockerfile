# Compile the browser app, then serve static files and proxy API requests through nginx.
# Application APIs retain their own OpenAPI-described surfaces.
# Use the repository root as build context so ops/nginx/default.conf.template is available to COPY.
FROM node:22-alpine AS builder
WORKDIR /app
# Copy dependency manifests first so source edits can reuse the installed dependency layer.
COPY frontend/package.json frontend/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci
COPY frontend/ ./
RUN npm run build

FROM nginx:alpine AS runtime
COPY --from=builder /app/dist /usr/share/nginx/html
# A template: the image's entrypoint writes conf.d/default.conf from it with the environment.
COPY ops/nginx/default.conf.template /etc/nginx/templates/default.conf.template

# Where the image came from (OCI labels): the release workflow passes the version and commit.
ARG VERSION=dev
ARG REVISION=unknown
LABEL org.opencontainers.image.title="comeni-web" \
      org.opencontainers.image.description="Comeni Labs: the browser app and its proxy" \
      org.opencontainers.image.source="https://github.com/comeni-project/Comeni-Labs" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}"
