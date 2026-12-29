#!/bin/sh
# Install a release bundle from images already on this machine, wait until it is healthy, and
# remove it again: the check a release runs before it publishes.
#
#     tools/release_smoke.sh <bundle-dir> [timeout-seconds]
#
# The images named by the bundle's compose.yml at its COMENI_VERSION must already be here (built
# and tagged locally, or pulled by digest and tagged by the release workflow): install.sh starts
# with `--pull missing`, so nothing unpublished is fetched. It runs as its own Compose project on
# its own port, in a temporary COMENI_HOME, and touches no other project's containers.
set -eu

[ $# -ge 1 ] || { echo "usage: $0 <bundle-dir> [timeout-seconds]" >&2; exit 2; }
bundle=$(cd "$1" && pwd)
timeout=${2:-600}
port=${SMOKE_PORT:-18080}
work=$(mktemp -d)
mkdir "$work/bundle"
cp -R "$bundle/." "$work/bundle/"

export COMPOSE_PROJECT_NAME="comeni-smoke-$$"
export WEB_HOST_PORT="$port" WEB_BIND_ADDRESS=127.0.0.1

# On any failure, say what each container did before it is removed: a smoke test that fails
# without its logs cannot be fixed.
cleanup() {
    status=$?
    if [ "$status" -ne 0 ] && [ -f "$work/bundle/compose.yml" ]; then
        echo "smoke: failed (exit $status); the containers and their last lines:" >&2
        (cd "$work/bundle" && docker compose ps --all >&2 && docker compose logs --no-color --tail 80 >&2) || true
    fi
    (cd "$work/bundle" && docker compose down --volumes --remove-orphans >/dev/null 2>&1) || true
    rm -rf "$work" 2>/dev/null || true
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

# Never run a bundle that names a volume or network outright: it would attach to whatever
# project already owns that name (a developer's database volume, say) and `down --volumes`
# would then try to remove it.
if awk '/^[a-z]/ { section = $1 }
         (section == "volumes:" || section == "networks:") && /^    name: / { print; bad = 1 }
         END { exit bad }' "$work/bundle/compose.yml"
then :; else
    echo "smoke: refusing a bundle with fixed volume or network names (above)" >&2
    trap - EXIT
    rm -rf "$work"
    exit 2
fi

COMENI_HOME="$work/home" sh "$work/bundle/install.sh"
cd "$work/bundle"

# Every running service is up, every service with a healthcheck reports healthy, and the API and
# Wiener answer through the web front end's proxy.
ready() {
    docker compose ps --all --format json | python3 -c '
import json, sys
rows = [json.loads(line) for line in sys.stdin if line.strip()]
rows = rows[0] if len(rows) == 1 and isinstance(rows[0], list) else rows
bad = [f"{r[\"Service\"]}: {r[\"State\"]} {r.get(\"Health\", \"\")}".strip() for r in rows
       if r["State"] != "running" or r.get("Health", "") not in ("", "healthy")]
print("\n".join(bad))
sys.exit(1 if bad or not rows else 0)' >"$work/state" || return 1
    for path in / /api/health; do
        code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$port$path" || true)
        [ "$code" = 200 ] || { echo "$path answered $code" >"$work/state"; return 1; }
    done
}

deadline=$(( $(date +%s) + timeout ))
until ready; do
    if [ "$(date +%s)" -ge "$deadline" ]; then
        echo "smoke: not healthy after ${timeout}s:" >&2
        cat "$work/state" >&2
        exit 1
    fi
    sleep 5
done
echo "smoke: healthy on port $port"
docker compose ps
