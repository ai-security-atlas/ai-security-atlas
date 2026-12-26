#!/usr/bin/env bash
# Get a laptop ready for a workshop track (labs/learning-path.yaml `tracks:`), or pack and restore
# that state for a room without network.
#
#   _tools/prefetch.sh A|B [--variant] [--no-run] [--with-ollama "MODEL ..."] [--save OUT.tar [--platforms LIST]]
#   _tools/prefetch.sh --load OUT.tar [--into DIR]
#
# Prepare (online, from labs/; attendee or facilitator):
#   1. Creates the cache volumes without Compose labels, so no lab's `down -v` can remove them.
#   2. Pulls every image the track's labs use, only when missing. The lab images are published for
#      linux/amd64 and linux/arm64 (labs/_tools/publish_images.sh); when a pull fails, an image that
#      has a `build:` in compose is built locally instead, for this machine's CPU.
#   3. Runs each track lab once (`_tools/verify.py <lab>`, LAB_BACKEND unset, reference mode), which
#      downloads its model files into the HF cache. This is also the dress rehearsal: the `[time]`
#      totals are printed at the end, and a lab that fails makes the script exit 1. --no-run skips it.
#      --variant adds the track's variant_labs, run with `verify.py --quick` on host Ollama
#      (labs/.env must have the host-Ollama block active, and the model pulled on the host).
#   4. --with-ollama "qwen2.5:3b ..." pulls models into the container-Ollama volume (off by default).
#   Without --save it fills the shared volumes atlas-labs-hf-cache-v1 / atlas-labs-ollama-models-v1.
#
# --save OUT.tar (facilitator): fills track-scoped volumes instead (atlas-labs-hf-cache-track-<id>,
#   which must not exist yet), so the tarball holds what the track downloads and nothing else, then
#   writes one uncompressed tar: MANIFEST, SHA256SUMS, prefetch.sh, images-<arch>.tar.gz per platform,
#   hf-cache.tar, hf-cache.sha256, labs.tar.gz (`git archive HEAD labs`) and, with --with-ollama,
#   ollama.tar. The track-scoped volumes are removed afterwards.
#   --platforms linux/arm64,linux/amd64 (default: this machine's platform only) packs the images for
#   each platform listed, so one tarball serves Apple Silicon and x86 laptops. It pulls the other
#   platform's images too, and needs Docker's containerd image store (Docker Desktop and OrbStack
#   use it by default; check with `docker info -f '{{.DriverStatus}}'`). The HF cache is the same
#   on every platform. An image built locally (its pull failed) can only be packed for this machine.
#
# --load OUT.tar (attendee, offline): checks SHA256SUMS, picks the images for this machine's
#   platform and loads them (skipped when the same image ids are already present), creates the volumes and restores the cache into them
#   (checked file by file against hf-cache.sha256), then unpacks labs/ into DIR (default
#   ./ai-security-atlas; skipped when this script already runs from a clone's labs/_tools).
#   Without a clone, get the script first: tar -xf OUT.tar prefetch.sh && ./prefetch.sh --load OUT.tar
#
# ATLAS_HF_VOLUME / ATLAS_OLLAMA_VOLUME override the volume names in every mode (tests use throwaway
# names). This script never removes atlas-labs-hf-cache-v1 or atlas-labs-ollama-models-v1.
set -euo pipefail

SHARED_HF=atlas-labs-hf-cache-v1
SHARED_OLLAMA=atlas-labs-ollama-models-v1
WORKBENCH="${WORKBENCH_IMAGE:-docker.io/alevsk/atlas-workbench}:${WORKBENCH_TAG:-v5}"
PARTS="MANIFEST SHA256SUMS prefetch.sh hf-cache.tar hf-cache.sha256 labs.tar.gz"  # + images-<arch>.tar.gz
export COPYFILE_DISABLE=1  # no macOS ._ files inside tarballs

die() { echo "[!!] $*" >&2; exit 2; }
say() { echo "[prefetch] $*"; }
usage() { sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
abspath() { case "$1" in /*) echo "$1" ;; *) echo "$PWD/$1" ;; esac; }
sha256() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
fsize() { wc -c <"$1" | tr -d ' '; }
human() { awk -v b="$1" 'BEGIN { if (b >= 1e9) printf "%.2f GB", b / 1e9; else if (b >= 1e6) printf "%.0f MB", b / 1e6; else printf "%.0f kB", b / 1e3 }'; }
arch() { case "$1" in arm64 | aarch64) echo arm64 ;; x86_64 | amd64) echo amd64 ;; *) echo "$1" ;; esac; }
rm_volume() {  # only throwaway or track-scoped volumes, never the shared caches
  case "$1" in "$SHARED_HF" | "$SHARED_OLLAMA") die "refusing to remove $1" ;; esac
  docker volume rm "$1" >/dev/null && say "removed volume $1"
}
# tar flags that keep macOS extended attributes out of an archive (bsdtar); GNU tar needs none.
NOXATTR=""
if tar --version 2>/dev/null | grep -q bsdtar; then NOXATTR="--no-xattrs --no-mac-metadata"; fi

# ---------------------------------------------------------------- arguments
TRACK="" VARIANT="" NORUN="" SAVE="" LOAD="" INTO="" OLLAMA_MODELS="" PLATFORMS=""
while [ $# -gt 0 ]; do
  case "$1" in
    --variant) VARIANT=1 ;;
    --no-run) NORUN=1 ;;
    --save) [ $# -ge 2 ] || usage; SAVE=$(abspath "$2"); shift ;;
    --load) [ $# -ge 2 ] || usage; LOAD=$(abspath "$2"); shift ;;
    --into) [ $# -ge 2 ] || usage; INTO=$(abspath "$2"); shift ;;
    --with-ollama) [ $# -ge 2 ] || usage; OLLAMA_MODELS="$2"; shift ;;
    --platforms) [ $# -ge 2 ] || usage; PLATFORMS=$(echo "$2" | tr ',' ' '); shift ;;
    -h | --help) usage ;;
    -*) echo "unknown option $1" >&2; usage ;;
    *) [ -z "$TRACK" ] || usage; TRACK="$1" ;;
  esac
  shift
done
command -v docker >/dev/null || die "docker is not installed"

# ---------------------------------------------------------------- --load
if [ -n "$LOAD" ]; then
  [ -z "$TRACK$VARIANT$NORUN$SAVE$OLLAMA_MODELS$PLATFORMS" ] || die "--load takes only OUT.tar and --into DIR"
  [ -f "$LOAD" ] || die "no such file: $LOAD"
  HF_VOL=${ATLAS_HF_VOLUME:-$SHARED_HF}
  OLLAMA_VOL=${ATLAS_OLLAMA_VOLUME:-$SHARED_OLLAMA}
  STAGE=$(mktemp -d "${TMPDIR:-/tmp}/atlas-prefetch-load.XXXXXX")
  trap 'rm -rf "$STAGE"' EXIT
  say "unpacking $LOAD"
  tar -xf "$LOAD" -C "$STAGE"
  (cd "$STAGE" && sha256 -c SHA256SUMS) || die "SHA256SUMS does not match: the tarball is damaged, copy it again"
  have="linux/$(arch "$(uname -m)")"
  if [ -f "$STAGE/images.tar.gz" ]; then  # a tarball from before images-<arch>.tar.gz
    IMAGES_TGZ="$STAGE/images.tar.gz" want=$(sed -n 's/^platform: //p' "$STAGE/MANIFEST")
  else
    IMAGES_TGZ="$STAGE/images-$(arch "$(uname -m)").tar.gz" want=$(sed -n 's/^platforms: //p' "$STAGE/MANIFEST")
  fi
  case " $want " in *" $have "*) ;; *) die "this tarball holds images for $want, this machine is $have. Run _tools/prefetch.sh $(sed -n 's/^track: //p' "$STAGE/MANIFEST") online instead" ;; esac
  WORKBENCH=$(sed -n 's/^workbench: //p' "$STAGE/MANIFEST" | grep . || echo "$WORKBENCH")

  missing=0
  while read -r _ name id; do
    [ "$(docker image inspect --format '{{.Id}}' "$name" 2>/dev/null || true)" = "$id" ] || missing=1
  done < <(grep '^image: ' "$STAGE/MANIFEST")
  if [ "$missing" = 1 ]; then
    say "loading images"
    gzip -dc "$IMAGES_TGZ" | docker load
  else
    say "images already present with the same ids (docker load skipped)"
  fi

  docker volume create "$HF_VOL" >/dev/null && docker volume create "$OLLAMA_VOL" >/dev/null
  say "restoring the HF cache into volume $HF_VOL"
  docker run --rm -i --user 0 --entrypoint tar -v "$HF_VOL:/dst" "$WORKBENCH" -C /dst -xpf - <"$STAGE/hf-cache.tar"
  if [ -s "$STAGE/hf-cache.sha256" ]; then
    docker run --rm -i --user 0 --entrypoint sh -v "$HF_VOL:/dst:ro" "$WORKBENCH" \
      -c 'cd /dst && sha256sum -c --quiet -' <"$STAGE/hf-cache.sha256" || die "the restored cache in $HF_VOL differs from hf-cache.sha256"
    say "HF cache checked: $(wc -l <"$STAGE/hf-cache.sha256" | tr -d ' ') files match hf-cache.sha256"
  else
    say "the tarball holds an empty HF cache (saved with --no-run)"
  fi
  if [ -f "$STAGE/ollama.tar" ]; then
    say "restoring the Ollama models into volume $OLLAMA_VOL"
    docker run --rm -i --user 0 --entrypoint tar -v "$OLLAMA_VOL:/dst" "$WORKBENCH" -C /dst -xpf - <"$STAGE/ollama.tar"
  fi

  here=$(cd "$(dirname "$0")" && pwd)
  if [ -z "$INTO" ] && [ -f "$here/../compose.yaml" ] && [ "$(basename "$here")" = _tools ]; then
    say "running from a clone ($(dirname "$here")): labs.tar.gz not unpacked. The tarball is commit $(sed -n 's/^commit: //p' "$STAGE/MANIFEST")"
    LABS_DIR=$(dirname "$here")
  else
    INTO=${INTO:-$PWD/ai-security-atlas}
    [ ! -e "$INTO/labs" ] || die "$INTO/labs already exists; pass --into a new folder"
    mkdir -p "$INTO"
    tar -xzf "$STAGE/labs.tar.gz" -C "$INTO"
    LABS_DIR="$INTO/labs"
    say "labs unpacked into $LABS_DIR"
  fi
  echo
  echo "Done. Next, with no network needed:"
  echo "  cd $LABS_DIR && cp .env.example .env"
  echo "  (a track with no model backend, such as Track A: set LAB_BACKEND= in .env, empty)"
  echo "  then open the first lab of Track $(sed -n 's/^track: //p' "$STAGE/MANIFEST") in labs/README.md (Workshop tracks) and follow its Setup."
  exit 0
fi

# ---------------------------------------------------------------- prepare (and --save)
[ -n "$TRACK" ] || usage
[ -z "$INTO" ] || die "--into goes with --load"
[ -z "$PLATFORMS" ] || [ -n "$SAVE" ] || die "--platforms goes with --save"
cd "$(dirname "$0")/.."  # labs/
[ -f compose.yaml ] || die "run this from a clone: labs/_tools/prefetch.sh"
command -v python3 >/dev/null || die "python3 (>= 3.9) is needed on the host"
ROWS=$(python3 _tools/learning_path.py --track "$TRACK" ${VARIANT:+--variant}) || exit 2

if [ -n "$SAVE" ]; then
  HF_VOL=${ATLAS_HF_VOLUME:-atlas-labs-hf-cache-track-$TRACK}
  OLLAMA_VOL=${ATLAS_OLLAMA_VOLUME:-atlas-labs-ollama-track-$TRACK}
  for v in "$HF_VOL" "$OLLAMA_VOL"; do
    case "$v" in "$SHARED_HF" | "$SHARED_OLLAMA") die "--save fills a track-scoped volume, not the shared $v" ;; esac
    ! docker volume inspect "$v" >/dev/null 2>&1 || die "volume $v exists; remove it (docker volume rm $v) or set another name"
  done
  [ -n "$NORUN" ] && say "warning: --no-run with --save packs an empty HF cache"
  STAGE=$(mktemp -d "$(dirname "$SAVE")/.prefetch-save.XXXXXX")
  trap 'rm -rf "$STAGE"; for v in "$HF_VOL" "$OLLAMA_VOL"; do docker volume inspect "$v" >/dev/null 2>&1 && rm_volume "$v"; done' EXIT
else
  HF_VOL=${ATLAS_HF_VOLUME:-$SHARED_HF}
  OLLAMA_VOL=${ATLAS_OLLAMA_VOLUME:-$SHARED_OLLAMA}
fi
export ATLAS_HF_VOLUME="$HF_VOL" ATLAS_OLLAMA_VOLUME="$OLLAMA_VOL"
docker volume create "$HF_VOL" >/dev/null && docker volume create "$OLLAMA_VOL" >/dev/null
say "track $TRACK${VARIANT:+ + variant}; volumes $HF_VOL, $OLLAMA_VOL"

# 1. Images: every image of every profile set the track uses. "image<TAB>service-that-builds-it or -".
PROFILE_SETS=$(printf '%s\n' "$ROWS" | cut -f2 | sort -u)
[ -n "$OLLAMA_MODELS" ] && PROFILE_SETS=$(printf '%s\nollama\n' "$PROFILE_SETS")
IMAGES=$(for p in $PROFILE_SETS; do
  COMPOSE_PROFILES=$p docker compose config --format json | python3 -c '
import json, sys
for name, s in json.load(sys.stdin)["services"].items():
    print(s["image"], name if "build" in s else "-", sep="\t")'
done | sort -t "$(printf '\t')" -k1,1 -k2,2r | awk -F '\t' '!seen[$1]++')
while IFS="$(printf '\t')" read -r image svc; do
  if docker image inspect "$image" >/dev/null 2>&1; then
    say "image $image present"
  elif say "pulling $image" && docker pull "$image" </dev/null; then
    :
  elif [ "$svc" != - ]; then
    say "pull failed; building $image (service $svc) for this machine"
    COMPOSE_PROFILES=$(printf '%s\n' "$PROFILE_SETS" | paste -sd, -) docker compose build "$svc" </dev/null
  else
    die "could not pull $image"
  fi
done <<<"$IMAGES"

# 2. Run each lab once.
RESULTS="" FAILED=""
if [ -z "$NORUN" ]; then
  LOG=$(mktemp "${TMPDIR:-/tmp}/atlas-prefetch-run.XXXXXX")
  while IFS="$(printf '\t')" read -r lab _ backend; do
    if [ "$backend" = none ]; then
      flags="" be=""
    else
      flags="--quick" be="$backend"
    fi
    say "running $lab (backend ${backend}${flags:+, $flags})"
    rc=0
    env -u LAB_QUICK -u LAB_TRIALS LAB_BACKEND="$be" python3 _tools/verify.py $flags "$lab" </dev/null 2>&1 | tee "$LOG" || rc=$?
    secs=$(sed -n 's/^\[time\] total \([0-9]*\) s$/\1/p' "$LOG" | tail -1)
    if [ "$rc" = 0 ]; then status=pass; else status="FAIL(exit $rc)"; FAILED="$FAILED $lab"; fi
    RESULTS="${RESULTS}run: $lab $status ${secs:-?} s
"
  done <<<"$ROWS"
  rm -f "$LOG"
fi

# 3. Container-Ollama models (off by default).
if [ -n "$OLLAMA_MODELS" ]; then
  say "pulling $OLLAMA_MODELS into $OLLAMA_VOL"
  COMPOSE_PROJECT_NAME=atlas-labs-prefetch COMPOSE_PROFILES=ollama LAB_MODELS="$OLLAMA_MODELS" \
    docker compose run --rm -T models || FAILED="$FAILED ollama-models"
  COMPOSE_PROJECT_NAME=atlas-labs-prefetch COMPOSE_PROFILES=ollama docker compose down --remove-orphans
fi
if [ -n "$VARIANT" ]; then
  say "variant: on every laptop, start host Ollama and run: ollama pull qwen2.5:3b"
fi

if [ -n "$RESULTS" ]; then
  echo
  say "summary ([time] total of verify.py per lab, on this machine)"
  printf '%s' "$RESULTS" | sed 's/^run: /  /'
fi

# 4. --save
if [ -n "$SAVE" ]; then
  say "saving into $SAVE"
  native="linux/$(arch "$(uname -m)")"
  PLATFORMS=${PLATFORMS:-$native}
  image_names=$(printf '%s\n' "$IMAGES" | cut -f1)
  parts="$PARTS"
  for platform in $PLATFORMS; do
    case "$platform" in linux/amd64 | linux/arm64) ;; *) die "--platforms takes linux/amd64 and linux/arm64, not $platform" ;; esac
    if [ "$platform" != "$native" ]; then
      for i in $image_names; do
        say "pulling $i for $platform"
        docker pull --platform "$platform" "$i" </dev/null >/dev/null \
          || die "cannot pull $i for $platform (a locally built image packs for $native only)"
      done
    fi
    out="images-${platform#linux/}.tar.gz"
    say "saving the images for $platform into $out"
    # shellcheck disable=SC2086  # image names never contain spaces
    docker save --platform "$platform" $image_names | gzip >"$STAGE/$out" \
      || die "docker save --platform $platform failed (packing another platform needs the containerd image store)"
    parts="$parts $out"
  done
  docker run --rm --user 0 --entrypoint tar -v "$HF_VOL:/src:ro" "$WORKBENCH" -C /src -cf - . >"$STAGE/hf-cache.tar"
  docker run --rm --user 0 --entrypoint sh -v "$HF_VOL:/src:ro" "$WORKBENCH" \
    -c 'cd /src && find . -type f -print0 | sort -z | xargs -0 -r sha256sum' >"$STAGE/hf-cache.sha256"
  if [ -n "$OLLAMA_MODELS" ]; then
    docker run --rm --user 0 --entrypoint tar -v "$OLLAMA_VOL:/src:ro" "$WORKBENCH" -C /src -cf - . >"$STAGE/ollama.tar"
    parts="$parts ollama.tar"
  fi
  repo=$(git rev-parse --show-toplevel)
  git -C "$repo" archive --format=tar.gz -o "$STAGE/labs.tar.gz" HEAD labs
  cp _tools/prefetch.sh "$STAGE/prefetch.sh"
  {
    echo "track: $TRACK"
    echo "variant: ${VARIANT:+yes}${VARIANT:-no}"
    echo "commit: $(git -C "$repo" rev-parse HEAD)"
    if [ -n "$(git -C "$repo" status --porcelain -- labs)" ]; then
      echo "labs_tree: dirty (labs.tar.gz is the commit above; uncommitted changes are not in it)"
    else
      echo "labs_tree: clean"
    fi
    echo "created: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "platforms: $PLATFORMS"
    echo "workbench: $WORKBENCH"
    for i in $image_names; do echo "image: $i $(docker image inspect --format '{{.Id}}' "$i")"; done
    echo "hf_volume_filled: $HF_VOL"
    printf '%s' "$RESULTS"
    for f in $parts; do
      case "$f" in MANIFEST | SHA256SUMS) ;; *) echo "part: $f $(fsize "$STAGE/$f")" ;; esac
    done
  } >"$STAGE/MANIFEST"
  (cd "$STAGE" && sha256 $(echo "$parts" | sed 's/SHA256SUMS//') >SHA256SUMS)
  # shellcheck disable=SC2086
  (cd "$STAGE" && tar $NOXATTR -cf "$SAVE" $parts)
  say "parts:"
  for f in $parts; do printf '  %-16s %s\n' "$f" "$(human "$(fsize "$STAGE/$f")")"; done
  say "wrote $SAVE: $(human "$(fsize "$SAVE")") ($(fsize "$SAVE") bytes), images for $PLATFORMS"
fi

if [ -n "$FAILED" ]; then
  say "FAILED:$FAILED (see each lab's work/verify.log)"
  exit 1
fi
say "done"
