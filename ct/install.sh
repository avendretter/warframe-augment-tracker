#!/usr/bin/env bash
# Bootstrap the guided installer from a published branch of this repository.
set -Eeuo pipefail
[[ $EUID -eq 0 ]] || { echo 'Run as root on the Proxmox host.' >&2; exit 1; }
command -v git >/dev/null || { echo 'Git is required on the Proxmox host.' >&2; exit 1; }
[[ -t 0 ]] || { echo 'Run this command in an interactive terminal.' >&2; exit 1; }
BRANCH=${WF_TRACKER_BRANCH:-main}
WORKDIR=$(mktemp -d)
trap 'rm -rf "$WORKDIR"' EXIT
REPO=https://github.com/avendretter/warframe-augment-tracker.git
printf 'Downloading installer from %s (branch %s)...\n' "$REPO" "$BRANCH"
git clone --quiet --single-branch --branch "$BRANCH" -- "$REPO" "$WORKDIR/repo"
bash "$WORKDIR/repo/ct/wf-augment-tracker.sh"
