#!/usr/bin/env bash
# Run this script inside a Proxmox LXC container (Debian/Ubuntu) to install
# and run the Warframe Augment Tracker as a systemd service.
# Usage: sudo ./setup-lxc.sh [REPO_URL_OR_PATH]
#   REPO_URL_OR_PATH: git clone URL or path to local repo (default: this repo's origin)

set -e

APP_DIR=/opt/wf-augment-tracker
SERVICE_USER=wf-tracker
SERVICE_GROUP=wf-tracker

# Default: clone from same repo if we're inside it, else use GitHub
if [[ -n "$1" ]]; then
  SOURCE="$1"
else
  if git rev-parse --git-dir &>/dev/null; then
    SOURCE=$(git remote get-url origin 2>/dev/null || true)
  fi
  [[ -z "$SOURCE" ]] && SOURCE="https://github.com/avendretter/warframe-augment-tracker.git"
fi

echo "=== Installing system dependencies ==="
apt-get update
apt-get install -y python3 python3-pip python3-venv git rsync

echo "=== Creating service user ==="
if ! getent group "$SERVICE_GROUP" >/dev/null; then
  groupadd --system "$SERVICE_GROUP"
fi
if ! getent passwd "$SERVICE_USER" >/dev/null; then
  useradd --system --no-create-home --gid "$SERVICE_GROUP" "$SERVICE_USER"
fi

echo "=== Deploying application to $APP_DIR ==="
if [[ -d "$SOURCE" ]]; then
  rsync -a --exclude=.git --exclude=venv --exclude=__pycache__ --exclude="*.pyc" \
    "$SOURCE/" "$APP_DIR/"
else
  rm -rf "$APP_DIR"
  git clone --depth 1 "$SOURCE" "$APP_DIR"
fi

echo "=== Creating virtualenv and installing dependencies ==="
chown -R "$SERVICE_USER:$SERVICE_GROUP" "$APP_DIR"
sudo -u "$SERVICE_USER" python3 -m venv "$APP_DIR/venv"
sudo -u "$SERVICE_USER" "$APP_DIR/venv/bin/pip" install --no-cache-dir -r "$APP_DIR/requirements.txt"

echo "=== Configuring tracker access ==="
if [[ ! -e /etc/wf-augment-tracker.env ]]; then
  umask 077
  printf 'TRACKER_ACCESS_SECRET=%s\n' "$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')" > /etc/wf-augment-tracker.env
fi
chmod 600 /etc/wf-augment-tracker.env

echo "=== Installing systemd service ==="
cp "$APP_DIR/deploy/wf-augment-tracker.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable wf-augment-tracker
systemctl restart wf-augment-tracker

echo "=== Done ==="
systemctl status --no-pager wf-augment-tracker
echo "Tracker is listening on 127.0.0.1:5050. Read /etc/wf-augment-tracker.env for the access secret. Use 'systemctl status wf-augment-tracker' to check logs."
