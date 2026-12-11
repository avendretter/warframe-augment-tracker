#!/usr/bin/env bash
# Update a git-based native installation without touching system configuration or data.
set -Eeuo pipefail
trap 'echo "Update failed at line $LINENO; inspect the error and service status." >&2' ERR
[[ $EUID -eq 0 ]] || { echo 'Run as root inside the container.' >&2; exit 1; }
APP=/opt/wf-augment-tracker
[[ -d $APP/.git && -x $APP/venv/bin/pip ]] || { echo 'Expected a git-based installation and virtualenv in /opt/wf-augment-tracker. See the guide for rsync installations.' >&2; exit 1; }
runuser -u wf-tracker -- git -C "$APP" diff --quiet
runuser -u wf-tracker -- git -C "$APP" diff --cached --quiet
runuser -u wf-tracker -- git -C "$APP" pull --ff-only
runuser -u wf-tracker -- "$APP/venv/bin/pip" install --no-cache-dir -r "$APP/requirements.txt"
systemctl restart wf-augment-tracker
systemctl --no-pager --full status wf-augment-tracker
