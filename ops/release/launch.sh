#!/bin/sh
# Comeni Labs as one `docker run`: the launcher image's entry point.
#
#     mkdir -p ~/comeni && docker run --rm -it \
#       -v /var/run/docker.sock:/var/run/docker.sock \
#       -v "$HOME/comeni:$HOME/comeni" -e COMENI_HOME="$HOME/comeni" \
#       ghcr.io/comeni-project/comeni-labs [start|stop|status|logs|backup|doctor|uninstall …]
#
# It places this image's bundle in Comeni's folder (releases/comeni-<version>, the curl install's
# layout: the bundle mounts its own files by path, which the host's Docker resolves), writes
# ~/comeni/comeni to run this same line again, and runs the bundle's `comeni` script as the
# folder's owner, with the Docker socket's group: never as root, so the files are yours.
set -eu

VERSION="${COMENI_LAUNCHER_VERSION:?the image sets it}"
IMAGE="ghcr.io/comeni-project/comeni-labs"
BUNDLE="${COMENI_LAUNCHER_BUNDLE:-/opt/comeni-labs}"
SOCKET="${COMENI_LAUNCHER_SOCKET:-/var/run/docker.sock}"
RUN='mkdir -p ~/comeni && docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock -v "$HOME/comeni:$HOME/comeni" -e COMENI_HOME="$HOME/comeni" '"$IMAGE"

fail() {
    printf '\n  x %s\n    To fix it: %s\n' "$1" "$2" >&2
    exit 2
}

[ -S "$SOCKET" ] || fail "The launcher cannot reach Docker." "run it with the Docker socket mounted: $RUN"
home="${COMENI_HOME:-}"
[ -n "$home" ] || fail "The launcher was not told where Comeni's folder is." "run: $RUN"
case "$home" in
    /*) ;;
    *) fail "COMENI_HOME must be an absolute path (got $home)." "run: $RUN" ;;
esac
[ -d "$home" ] || fail "Comeni's folder ($home) is not mounted into the launcher." \
                       "mount it at the same path: $RUN"

owner="$(stat -c %u "$home")" group="$(stat -c %g "$home")"
if [ "$(id -u)" = 0 ] && [ "$owner" = 0 ]; then
    # Docker makes a missing folder for a mount, owned by root: everything Comeni wrote there would
    # be root's. Docker Desktop shows mounted folders as root's but writes as the person; allowed.
    # Rootless Docker maps the person to root inside containers, so it shows root's too.
    case "$(docker info --format '{{.OperatingSystem}} {{.SecurityOptions}}' 2>/dev/null || true)" in
        *"Docker Desktop"*|*rootless*) ;;
        *) fail "Comeni's folder ($home) belongs to root: Docker made it because it did not exist." \
                "remove it (sudo rmdir $home), then run: $RUN" ;;
    esac
fi

# The person's home on the host, when the folder is in one: messages then say ~/comeni.
host_home="$(printf '%s' "$home" | sed -n 's|^\(/home/[^/]*\)/.*|\1|p; s|^\(/Users/[^/]*\)/.*|\1|p; s|^\(/root\)/.*|\1|p')"
command_name="$home/comeni"
[ -z "$host_home" ] || command_name="~/${command_name#"$host_home"/}"

# As the folder's owner with the socket's group. HOME is the person's home when the folder is in
# one, else a path nothing is under, so no message says ~/ for a folder outside a home.
run_home="${host_home:-/nonexistent}"
as_owner() {
    if [ "$(id -u)" = 0 ] && [ "$owner" != 0 ]; then
        setpriv --reuid="$owner" --regid="$group" --groups="$(stat -c %g "$SOCKET")" \
            --inh-caps=-all env HOME="$run_home" "$@"
    else
        env HOME="$run_home" "$@"
    fi
}

# Placed, or placed again when it differs from this image's (a tag pushed again, a hand edit).
release="$home/releases/comeni-$VERSION"
if ! cmp -s "$BUNDLE/comeni" "$release/comeni" 2>/dev/null \
        || ! cmp -s "$BUNDLE/compose.yml" "$release/compose.yml" 2>/dev/null; then
    as_owner mkdir -p "$home/releases"
    as_owner rm -rf "$release.new"
    as_owner cp -R "$BUNDLE" "$release.new"
    as_owner rm -rf "$release"
    as_owner mv "$release.new" "$release"
fi

# ~/comeni/comeni: this same line, at this version, for the folder it sits in (so it follows a
# move); -t only in a terminal, -i always (a typed DELETE); a rootless socket passed through.
as_owner sh -c 'cat >"$1" && chmod 755 "$1"' _ "$home/comeni" <<EOF
#!/bin/sh
# Comeni Labs $VERSION through its Docker launcher. A newer launcher replaces this file.
home="\$(cd "\$(dirname "\$0")" && pwd)"
tty=-i
[ -t 0 ] && [ -t 1 ] && tty=-it
extra=""
[ -z "\${COMPOSE_PROJECT_NAME:-}" ] || extra="-e COMPOSE_PROJECT_NAME"
[ -z "\${DOCKER_SOCKET:-}" ] || extra="\$extra -e DOCKER_SOCKET"
exec docker run --rm \$tty \$extra -v "\${DOCKER_SOCKET:-/var/run/docker.sock}:/var/run/docker.sock" \\
    -v "\$home:\$home" -e COMENI_HOME="\$home" $IMAGE:$VERSION "\$@"
EOF

[ $# -gt 0 ] || set -- start
as_owner env COMENI_HOME="$home" COMENI_COMMAND="$command_name" COMENI_LAUNCHER=1 \
    XDG_CONFIG_HOME=/tmp/comeni-config sh "$release/comeni" "$@"
