# Comeni Labs as one `docker run` (ops/release/launch.sh): the Docker client with Compose, and the
# release's bundle, which the launcher places in Comeni's folder and runs as the folder's owner.
# Built by the release workflow from the bundle tools/release_bundle.py generated:
#     docker buildx build -f ops/release/launcher.Dockerfile --build-arg VERSION=<v> \
#       --build-context bundle=<dir>/comeni-<v> .
FROM docker:27.5-cli AS launcher
# setpriv: run the bundle as the folder's owner with the socket's group. GNU tar: BusyBox's cannot
# restore a backup's read-only registry layers as a normal user (it sets folder modes too early).
RUN apk add --no-cache setpriv tar
ARG VERSION=dev
ARG REVISION=unknown
COPY --from=bundle / /opt/comeni-labs
COPY ops/release/launch.sh /usr/local/bin/comeni-launch
# UTF-8, so its messages show the same ticks and arrows as the curl install's.
ENV COMENI_LAUNCHER_VERSION=${VERSION} LANG=C.UTF-8
LABEL org.opencontainers.image.title="comeni-labs" \
      org.opencontainers.image.description="Comeni Labs in one docker run: starts and looks after Comeni's containers" \
      org.opencontainers.image.source="https://github.com/comeni-project/Comeni-Labs" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}"
ENTRYPOINT ["sh", "/usr/local/bin/comeni-launch"]
CMD ["start"]
