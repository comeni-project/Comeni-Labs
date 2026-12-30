# A Docker-only launcher image

*Approved by the operator 2026-12-30 (option A of two; release as 0.1.3).*

## Why

Labs whose people know Docker but not install scripts want Comeni as "a Docker image". Comeni is
several services and runs analyses as sibling containers, so a single self-contained container
is not possible without a second, hand-kept definition of the services (option B, rejected:
about twice the work and two definitions that drift). A launcher image gives one familiar
`docker run` command over the bundle that already exists.

## What a person runs

```sh
mkdir -p ~/comeni && docker run --rm -it \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v "$HOME/comeni:$HOME/comeni" -e COMENI_HOME="$HOME/comeni" \
  ghcr.io/comeni-project/comeni-labs
```

The default command is `start`; any `comeni` command and option follows the image name. The output
is the same as the curl install's. Afterwards `~/comeni/comeni <command>` runs the same
`docker run` line, so nobody retypes it.

## Decisions

- **Same layout as the curl install.** The bundle mounts its own files (PostgreSQL's init
  scripts, telemetry configuration) by relative path, which Docker resolves on the host, so the
  launcher copies its bundle to `$COMENI_HOME/releases/comeni-<version>/` and runs that copy's
  `comeni` script. One definition of how Comeni runs; the launcher only places it.
- **Same path inside and out.** `COMENI_HOME` is mounted at its own host path, since Compose's
  bind mounts are read by the host's Docker.
- **Runs as the folder's owner, never as root.** The launcher starts as root (to reach the
  socket), reads the owner of `COMENI_HOME`, and runs the `comeni` script as that user with the
  socket's group added (`setpriv`). A folder owned by root (Docker creates a missing one that
  way) is refused with "run `mkdir -p ~/comeni` first", since everything Comeni wrote there would
  otherwise be root's.
- **`~/comeni/comeni`** is written on each start: the `docker run` line pinned to the launcher's
  version, with `-it` only in a terminal. Upgrading is running a newer launcher.
- **The image:** Alpine 3.21 with the Docker client and Compose copied from `docker:27.5-cli`
  (not its Buildx, git or SSH, which the launcher never uses), `setpriv`, GNU tar and the bundle:
  about 45 MB to download. linux/amd64 and linux/arm64, signed and smoke-tested like the other two
  images; tagged `<version>` and `latest` on publish.
- **The release smoke test** installs through the launcher as well as through `install.sh`.

## Left to the builder

The launcher's messages when the socket or `COMENI_HOME` is missing; how the workflow hands the
generated bundle to the image build.
