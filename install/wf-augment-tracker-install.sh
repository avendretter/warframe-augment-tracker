#!/usr/bin/env bash
set -Eeuo pipefail
trap 'echo "Installation failed at line $LINENO" >&2' ERR
[[ $EUID -eq 0 ]] || { echo 'Run as root inside the container.' >&2; exit 1; }
URL=${1:-https://github.com/avendretter/warframe-augment-tracker.git}
BRANCH=${2:-main}
REV=${3:-}
APP=/opt/wf-augment-tracker
[[ ! -e $APP ]] || { echo "$APP already exists; use the update script instead." >&2; exit 1; }
apt-get update
apt-get install -y ca-certificates git python3 python3-venv python3-pip
getent group wf-tracker >/dev/null || groupadd --system wf-tracker
getent passwd wf-tracker >/dev/null || useradd --system --no-create-home --gid wf-tracker wf-tracker
mkdir -p "$APP"
chown wf-tracker:wf-tracker "$APP"
runuser -u wf-tracker -- git clone --branch "$BRANCH" -- "$URL" "$APP"
if [[ -n $REV ]]; then runuser -u wf-tracker -- git -C "$APP" reset --hard "$REV"; fi
runuser -u wf-tracker -- python3 -m venv "$APP/venv"
runuser -u wf-tracker -- "$APP/venv/bin/pip" install --no-cache-dir -r "$APP/requirements.txt"
install -m 644 "$APP/deploy/wf-augment-tracker.service" /etc/systemd/system/wf-augment-tracker.service
systemctl daemon-reload
systemctl enable --now wf-augment-tracker
systemctl --no-pager --full status wf-augment-tracker
