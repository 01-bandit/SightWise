#!/usr/bin/env bash
# Copy the SightWise code from the laptop to the Pi (push), or bring a folder back (pull).
#
#   ./tools/deploy.sh             push code to the Pi
#   ./tools/deploy.sh --dry-run   show what a push would copy, copy nothing
#   ./tools/deploy.sh pull docs   copy the Pi's docs/ folder back to the laptop
#
# The Pi address comes from SW_PI, e.g.  export SW_PI=bandit@192.168.1.42
set -euo pipefail

PI="${SW_PI:-bandit@SightWise.local}"
REMOTE_DIR="sightwise"
REPO="$(cd "$(dirname "$0")/.." && pwd)"

EXCLUDES=(
  # data/: only the voice clips are pushed; the Pi keeps its own maps (big, built there).
  --include 'data/'
  --include 'data/clips/***'
  --exclude 'data/*'
  --exclude 'reflex/build*/'
  --exclude 'report/'
  --exclude 'venv/'
  --exclude '__pycache__/'
  --exclude '*.pyc'
  --exclude '.git/'
  --exclude 'cache/'
  --exclude 'cad/'
  --exclude 'plans/'
)

if [[ "${1:-}" == "pull" ]]; then
  folder="${2:?usage: deploy.sh pull <folder>}"
  rsync -avh "$PI:$REMOTE_DIR/$folder/" "$REPO/$folder/"
  exit 0
fi

DRY=()
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY=(--dry-run)
fi

rsync -avh "${DRY[@]}" "${EXCLUDES[@]}" "$REPO/" "$PI:$REMOTE_DIR/"
