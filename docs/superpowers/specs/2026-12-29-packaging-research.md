# Packaging Comeni for a one-command launch: research

- Date recorded: 2026-12-29
- Status: research and a recommendation; nothing built.

## The problem

A PI wants "a Docker image" they can launch. Today `make dev`/`make prod` **build** every image
locally from `docker-compose.yml` (one Python image shared by the API, the workers and Wiener, and
the frontend's image), which compiles dependencies and the frontend on the PI's machine. That is
the slow part. The release workflow publishes 30 files to GitHub Releases but no images.

## What comparable projects do

- **Prebuilt images on a registry plus a Compose file that only pulls.** The common shape for
  self-hosted, multi-service apps: a versioned image per service on GHCR or Docker Hub, and a
  `docker-compose.yml` with `image:` and no `build:`. Immich publishes its compose file and an
  example `.env` as **release assets**, with one variable pinning every service to the same
  version; installing is "download two files, `docker compose up -d`", and upgrading is "change
  the version, `docker compose pull`, `up -d`". Langfuse publishes prebuilt images on GHCR.
  Several projects keep two paths: prebuilt images for users, a build-from-source Compose for
  developers.
- **A single all-in-one container** is used where the app can run its jobs inside itself. Galaxy
  stopped maintaining its Compose setup in 24.1 and recommends one container,
  `docker run -d -p 8080:80 quay.io/bgruening/galaxy`, with a Helm chart for larger installs.
- **Publishing:** a GitHub Actions workflow on a release tag builds with Buildx for
  `linux/amd64` and `linux/arm64` (Apple silicon), logs in to GHCR with `GITHUB_TOKEN`
  (`packages: write`), tags from the release with `docker/metadata-action`, caches layers with
  `type=gha`, and pins every action by commit SHA (this repository already does).

## What constrains Comeni

- **Several services, not one process:** Postgres, Redis, the API, two Mendel workers, the AI
  worker, Wiener's API, ingest, worker and terminal, and the web front end; optional Ollama,
  telemetry and docs behind Compose profiles.
- **Nextflow needs the host's Docker.** The Wiener worker starts each step as a sibling container
  through the host Docker socket, with the run directory mounted at the same absolute path inside
  and outside (CLAUDE.md). A single all-in-one container would still need the socket and the
  same-path mounts, so it would not be simpler to launch, and it would put the database, the
  workers and host-level Docker control in one process space.
- **Signed registry data** is required in production (`MENDEL_REGISTRY_SIGNATURES: require`).

## Recommendation

1. **Publish versioned images on every release**: `ghcr.io/comeni-project/comeni` (the shared
   Python image; each service keeps its own command) and `ghcr.io/comeni-project/comeni-web`,
   multi-arch, built by a job in the release workflow, signed with Sigstore (as the registry
   already is) and with SBOM and provenance attestations.
2. **Attach a pull-only Compose file and `.env.example` to each release**, every service pinned
   by `COMENI_VERSION`, optional services behind profiles. Install: download, set the passwords
   and data roots in `.env`, `docker compose up -d`. Upgrade: change the version, `pull`, back up,
   `up -d` (the backup-before-migrate step already exists).
3. **Keep building from source for contributors**: the development Compose keeps `build:`, or an
   override file adds it over the pull-only file, so there is one list of services.
4. **Not now: a single all-in-one image.** Revisit only if a host without Docker Compose matters;
   a small launcher script around the pull-only Compose gives the same "one command" without
   merging the services.

## What it would take (estimate)

A release-workflow job for the two images, the pull-only Compose and `.env.example` as release
assets, a check that the pull-only file and the development file list the same services, and an
install page. Startup time after that is the image pull and the database migration; first-run
model downloads (Ollama) stay optional.

## Sources

- [Immich: docker compose and release assets](https://docs.vultr.com/how-to-deploy-immich-self-hosted-photo-and-video-management), [Immich compose builder](https://immich.app/blog/docker-compose-builder)
- [Langfuse: prebuilt Docker image](https://langfuse.com/changelog/2023-08-16-prebuilt-docker-image)
- [Galaxy Docker 24.1: single container, Compose no longer maintained](https://galaxyproject.org/news/2024-11-16-galaxy-docker-24-1)
- [GitHub Docs: publishing Docker images](https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images)
- [Docker Docs: multi-platform builds with GitHub Actions](https://docs.docker.com/build/ci/github-actions/multi-platform)
- [Docker Docs: tags and labels with GitHub Actions](https://docs.docker.com:443/build/ci/github-actions/manage-tags-labels/)
- [Nextflow: containers](https://nextflow.io/docs/edge/container.html); [Datadog: Docker socket mounted in a container](https://docs.datadoghq.com/security/code_security/iac_security/iac_rules/dockercompose-docker-socket-mounted-in-container/)
