#!/usr/bin/env bash
# Runs this pipeline with only Docker installed: Nextflow runs in a container, and starts each
# tool in a container of its own. README.md says how to use it.
set -euo pipefail

IMAGE='@IMAGE@'
NEEDS='@NEEDS@'
BUNDLED='@BUNDLED@'
HAS_TEST='@HAS_TEST@'

stop() { printf '%s\n' "$*" >&2; exit 1; }

usage() {
  cat <<'HELP'
Usage: bash run.sh [--data FOLDER]... [inputs and Nextflow options]
       bash run.sh test

  --data FOLDER   let the pipeline read files in FOLDER; repeat it for more folders
  --outdir NAME   where the results go (default: results)
  test            run the small public example, when there is one

Give your own files by their full path.
HELP
}

# Folders are read from where the person is, before moving to the pipeline's own.
MOUNTED=()
FORWARD=()
GIVEN=' '
PROFILE='docker'
OUTDIR='results'
PARAMS_FILE=''
if [ "$BUNDLED" = yes ]; then PARAMS_FILE='@PARAMS@'; fi

if [ "${1:-}" = test ]; then
  [ "$HAS_TEST" = yes ] || stop 'This pipeline has no public test: not every input has example data.'
  PROFILE='test,docker'
  NEEDS=''
  PARAMS_FILE=''
  shift
fi

while [ $# -gt 0 ]; do
  case "$1" in
    -h|--help) usage; exit 0 ;;
    --data|--data=*)
      if [ "$1" = --data ]; then
        [ $# -ge 2 ] || stop '--data needs a folder.'
        shift; folder=$1
      else
        folder=${1#--data=}
      fi
      [ -d "$folder" ] || stop "There is no folder $folder."
      MOUNTED+=("$(cd "$folder" && pwd -P)") ;;
    --outdir) [ $# -ge 2 ] || stop '--outdir needs a name.'; shift; OUTDIR=$1 ;;
    --outdir=*) OUTDIR=${1#--outdir=} ;;
    -params-file) [ $# -ge 2 ] || stop '-params-file needs a file.'; shift; PARAMS_FILE=$1; NEEDS='' ;;
    --*=*) GIVEN="$GIVEN${1%%=*} "; FORWARD+=("$1") ;;
    *) GIVEN="$GIVEN$1 "; FORWARD+=("$1") ;;
  esac
  shift
done

cd "$(dirname "${BASH_SOURCE[0]}")"
HERE=$(pwd -P)
# Nextflow does not quote this path everywhere, and every tool's container must see the same one.
case "$HERE" in
  *[[:space:]\(\)\[\]{}\<\>\'\"\`\$\&\;\|\*\?\!\\:]*)
    stop "Nextflow cannot work in $HERE: the path has a space or a special character. Move this folder somewhere without one." ;;
esac

missing=''
for name in $NEEDS; do
  case "$GIVEN" in *" --$name "*) ;; *) missing="$missing --$name" ;; esac
done
[ -z "$missing" ] || stop "This pipeline still needs:$missing

Give each one, for example: bash run.sh$(for name in $missing; do printf ' %s FILE' "$name"; done)"

# A file outside the folders the container is given does not exist for it.
for value in ${FORWARD[@]+"${FORWARD[@]}"} "$OUTDIR" "$PARAMS_FILE"; do
  case "$value" in --*=/*) value=${value#*=} ;; esac
  case "$value" in /*) ;; *) continue ;; esac
  [ -e "$value" ] || [ "$value" = "$OUTDIR" ] || continue
  seen=no
  for folder in "$HERE" ${MOUNTED[@]+"${MOUNTED[@]}"}; do
    case "$value/" in "$folder"/*) seen=yes ;; esac
  done
  if [ "$value" = "$OUTDIR" ]; then
    case "$value/" in "$HERE"/*) ;; *) stop "Results are written inside the pipeline's folder: give --outdir a name." ;; esac
  elif [ "$seen" = no ]; then
    stop "The pipeline cannot see $value. Add its folder: --data $(dirname "$value")"
  fi
done

SOCKET=/var/run/docker.sock
case "${DOCKER_HOST:-}" in
  '') ;;
  unix://*) SOCKET=${DOCKER_HOST#unix://} ;;
  *) stop "DOCKER_HOST points to another machine, which cannot see these files. Run this on the machine that has Docker." ;;
esac
command -v docker >/dev/null 2>&1 || stop 'Docker is not installed. Install Docker, then run this again.'
info=$(docker info --format '{{.NCPU}} {{.MemTotal}} {{.SecurityOptions}}' 2>/dev/null) \
  || stop 'Docker is installed but not answering. Start it, and check that your user may use it (docker info).'
case "$info" in
  *rootless*) stop 'This Docker runs in rootless mode, which this script does not support. Use Nextflow directly: README.md says how.' ;;
esac

# Steps ask for what a cluster would give them, and Nextflow stops rather than give less. This caps
# them at what Docker has here. The test has smaller limits of its own, kept where they fit.
LIMITS=''
if [[ "$info" =~ ^([0-9]+)\ ([0-9]+)\  ]]; then
  cpus=${BASH_REMATCH[1]}
  memory=$((BASH_REMATCH[2] / 1073741824))
  time=''
  if [ "$PROFILE" = 'test,docker' ]; then
    if [ "$cpus" -gt 4 ]; then cpus=4; fi
    if [ "$memory" -gt 12 ]; then memory=12; fi
    time=', time: 1.h'
  fi
  if [ "$memory" -lt 1 ]; then memory=1; fi
  LIMITS='.comeni/limits.config'
  mkdir -p .comeni
  printf 'process.resourceLimits = [ cpus: %s, memory: %s.GB%s ]\n' "$cpus" "$memory" "$time" > "$LIMITS"
fi

RUN=(run --rm --init --platform linux/amd64)
if [ -t 1 ]; then RUN+=(-t); fi
RUN+=(-v "$SOCKET:/var/run/docker.sock" -v "$HERE:$HERE")
for folder in ${MOUNTED[@]+"${MOUNTED[@]}"}; do RUN+=(-v "$folder:$folder:ro"); done
RUN+=(-w "$HERE" -e "RUN_UID=$(id -u)" -e "RUN_GID=$(id -g)" -e "HOME=$HERE/.comeni" "$IMAGE")

NEXTFLOW=(run . -profile "$PROFILE")
if [ -n "$LIMITS" ]; then NEXTFLOW+=(-c "$LIMITS"); fi
if [ -n "$PARAMS_FILE" ]; then NEXTFLOW+=(-params-file "$PARAMS_FILE"); fi
NEXTFLOW+=(${FORWARD[@]+"${FORWARD[@]}"} --outdir "$OUTDIR")

# Root only until it becomes the person who ran this, so that the results are theirs.
exec docker "${RUN[@]}" bash -c 'chown -R "$RUN_UID:$RUN_GID" /.nextflow \
  && exec setpriv --reuid "$RUN_UID" --regid "$RUN_GID" \
       --groups "$RUN_GID,$(stat -c %g /var/run/docker.sock)" nextflow "$@"' run "${NEXTFLOW[@]}"
