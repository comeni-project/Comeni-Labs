#!/bin/sh
# Install a release the way a person does, with its own install.sh, from images already on this
# machine; wait until it is healthy; remove it again: the check a release runs before it publishes.
#
#     tools/release_smoke.sh <release-dir> <version> [timeout-seconds]
#     SMOKE_VIA=launcher tools/release_smoke.sh …   # through the comeni-labs image instead
#
# <release-dir> holds the files the release publishes: comeni-<version>.tar.gz and install.sh.
# They are served from a temporary folder (COMENI_DOWNLOAD_BASE=file://...) with a SHA256SUMS
# computed here, so the installer's download, checksum, unpacking and `comeni` command all run.
# The images named by the bundle at that version must already be here (built and tagged locally,
# or pulled by digest and tagged by the release workflow): `comeni start` pulls only what is
# missing, so nothing unpublished is fetched. It runs as its own Compose project on its own port,
# with a temporary home folder, and touches no other project's containers or the caller's files.
set -eu

[ $# -ge 2 ] || { echo "usage: $0 <release-dir> <version> [timeout-seconds]" >&2; exit 2; }
release=$(cd "$1" && pwd)
version=$2
tools=$(cd "$(dirname "$0")" && pwd)
timeout=${3:-600}
port=${SMOKE_PORT:-18080}
archive="comeni-$version.tar.gz"
for file in "$archive" install.sh; do
    [ -f "$release/$file" ] || { echo "smoke: $release has no $file" >&2; exit 2; }
done
work=$(mktemp -d)

# A release as GitHub serves it: v<version>/<archive> and SHA256SUMS.
mkdir -p "$work/served/v$version"
cp "$release/$archive" "$work/served/v$version/"
(cd "$work/served/v$version" && sha256sum "$archive" | sed "s|  |  bundle/|" >SHA256SUMS)

export COMPOSE_PROJECT_NAME="comeni-smoke-$$"
export WEB_HOST_PORT="$port" WEB_BIND_ADDRESS=127.0.0.1
export COMENI_DOWNLOAD_BASE="file://$work/served"
# A temporary home: the installer's ~/.local/bin, startup-file line and remembered folder land
# there, not in the caller's. Docker keeps reading the caller's context and credentials.
export DOCKER_CONFIG="${DOCKER_CONFIG:-$HOME/.docker}"
export HOME="$work/user" XDG_CONFIG_HOME="$work/user/.config" SHELL=/bin/sh
unset COMENI_HOME COMENI_NO_MODIFY_PATH
mkdir -p "$HOME"
comeni="$HOME/comeni/comeni"

# On any failure, say what each container did before it is removed: a smoke test that fails
# without its logs cannot be fixed.
cleanup() {
    status=$?
    if [ "$status" -ne 0 ] && [ -x "$comeni" ]; then
        echo "smoke: failed (exit $status); the containers and their last lines:" >&2
        "$comeni" status --all >&2 || true
        "$comeni" logs --tail 80 >&2 || true
    fi
    # Its own containers and volumes only: `comeni uninstall` would also remove the images, which
    # the next smoke run (the other way in) needs.
    bundled="$HOME/comeni/releases/comeni-$version"
    if [ -f "$bundled/compose.yml" ] && [ -f "$HOME/comeni/settings.env" ]; then
        (cd "$bundled" && COMENI_HOME="$HOME/comeni" COMENI_VERSION="$version" \
            docker compose -p "$COMPOSE_PROJECT_NAME" --env-file "$HOME/comeni/settings.env" \
            down --volumes --remove-orphans >/dev/null 2>&1) || true
    fi
    rm -rf "$work" 2>/dev/null || true
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

# Never run a bundle that names a volume or network outright: it would attach to whatever
# project already owns that name (a developer's database volume, say) and `down --volumes`
# would then try to remove it.
mkdir "$work/inspect"
tar -xzf "$release/$archive" -C "$work/inspect"
if awk '/^[a-z]/ { section = $1 }
         (section == "volumes:" || section == "networks:") && /^    name: / { print; bad = 1 }
         END { exit bad }' "$work/inspect/comeni-$version/compose.yml"
then :; else
    echo "smoke: refusing a bundle with fixed volume or network names (above)" >&2
    exit 2
fi

via="${SMOKE_VIA:-installer}"
case "$via" in
    installer)
        # The one-line install exactly as the release notes give it, piped into sh, with the
        # installer served from the same folder: what a person runs, before GitHub serves it.
        cp "$release/install.sh" "$work/served/v$version/"
        curl -fsSL "$COMENI_DOWNLOAD_BASE/v$version/install.sh" | sh
        [ -x "$HOME/.local/bin/comeni" ] \
            || { echo "smoke: the installer wrote no comeni command" >&2; exit 1; }
        grep -q "^# Added by the Comeni installer" "$HOME/.profile" \
            || { echo "smoke: the installer did not put comeni on the PATH" >&2; exit 1; }
        ;;
    launcher)
        # The Docker-only line from the install guide, with this release's launcher image; the
        # port as an option, since only the Compose project name reaches the launcher's later runs.
        mkdir -p "$HOME/comeni"
        docker run --rm -i -v /var/run/docker.sock:/var/run/docker.sock \
            -v "$HOME/comeni:$HOME/comeni" -e COMENI_HOME="$HOME/comeni" \
            -e COMPOSE_PROJECT_NAME "ghcr.io/comeni-project/comeni-labs:$version" \
            start --port "$port" </dev/null
        [ -x "$comeni" ] || { echo "smoke: the launcher wrote no ~/comeni/comeni" >&2; exit 1; }
        ;;
    *) echo "smoke: SMOKE_VIA is installer or launcher, not $via" >&2; exit 2 ;;
esac

# Every running service is up, every service with a healthcheck reports healthy, and the API and
# Wiener answer through the web front end's proxy, as the browser asks them: no token sent
# (Wiener's settings are the run side's first request; 0.1.3 answered them 401).
ready() {
    "$comeni" status --all --format json \
        | python3 "$tools/release_ready.py" >"$work/state" || return 1
    for path in / /api/health /api/wiener/settings; do
        code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$port$path" || true)
        [ "$code" = 200 ] || { echo "$path answered $code" >"$work/state"; return 1; }
    done
}

wait_ready() {
    deadline=$(( $(date +%s) + timeout ))
    until ready; do
        if [ "$(date +%s)" -ge "$deadline" ]; then
            echo "smoke: not healthy after ${timeout}s ($1):" >&2
            cat "$work/state" >&2
            exit 1
        fi
        sleep 5
    done
}

wait_ready "after installing"
echo "smoke: installed by the $via, healthy on port $port"

# A backup, restored over the install it came from, on the real database: the same install must
# come back healthy, with a copy of what it replaced kept.
"$comeni" backup </dev/null
made=$(ls -1t "$HOME/comeni/backups"/comeni-*.tar.gz | head -n 1)
printf 'RESTORE\n' | "$comeni" restore "$made"
ls "$HOME/comeni/backups"/*-before-restore.tar.gz >/dev/null \
    || { echo "smoke: restore kept no copy of what it replaced" >&2; exit 1; }
wait_ready "after restoring"
echo "smoke: backed up and restored, healthy again"
"$comeni" status
