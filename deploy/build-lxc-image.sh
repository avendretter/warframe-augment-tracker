#!/usr/bin/env bash
# Build an LXC rootfs tarball (Proxmox-compatible) with the app pre-installed.
# Run from the repo root:  ./deploy/build-lxc-image.sh
# Requires Docker. Output: deploy/output/wf-augment-tracker-rootfs.tar.zst
# Then upload that file to Proxmox and create a CT from it.

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
OUTPUT_DIR="$SCRIPT_DIR/output"

mkdir -p "$OUTPUT_DIR"

# Build for amd64 so the image runs on typical Proxmox (x86). Set PLATFORM=linux/arm64 if your Proxmox is ARM.
PLATFORM="${PLATFORM:-linux/amd64}"
echo "Building LXC rootfs for $PLATFORM (runs in Docker, may take a few minutes)..."
docker run --rm \
  --platform "$PLATFORM" \
  --privileged \
  -v "$REPO_ROOT:/repo:ro" \
  -v "$OUTPUT_DIR:/output" \
  -e "REPO_ROOT=/repo" \
  -e "OUTPUT_DIR=/output" \
  debian:12-slim \
  bash -c '
    set -e
    apt-get update && apt-get install -y debootstrap zstd tar
    ROOTFS=/rootfs
    mkdir -p "$ROOTFS"
    debootstrap --include=systemd,python3,python3-venv,python3-pip,git,ca-certificates bookworm "$ROOTFS" http://deb.debian.org/debian
    mount -t proc none "$ROOTFS/proc"
    mount -t sysfs none "$ROOTFS/sys"
    mount -o bind /dev "$ROOTFS/dev"
    mount -t devpts none "$ROOTFS/dev/pts"
    mkdir -p "$ROOTFS/repo"
    mount -o bind /repo "$ROOTFS/repo"
    chroot "$ROOTFS" /bin/bash -c "
      set -e
      apt-get update
      groupadd --system wf-tracker || true
      useradd --system --no-create-home --gid wf-tracker wf-tracker || true
      mkdir -p /opt/wf-augment-tracker
      cp -a /repo/tracker /repo/wsgi.py /repo/requirements.txt /opt/wf-augment-tracker/
      cp -a /repo/deploy/wf-augment-tracker.service /etc/systemd/system/
      chown -R wf-tracker:wf-tracker /opt/wf-augment-tracker
      su -s /bin/bash wf-tracker -c \"python3 -m venv /opt/wf-augment-tracker/venv && /opt/wf-augment-tracker/venv/bin/pip install --no-cache-dir -r /opt/wf-augment-tracker/requirements.txt\"
      systemctl enable wf-augment-tracker
    "
    umount "$ROOTFS/repo" 2>/dev/null || true
    umount "$ROOTFS/dev/pts" "$ROOTFS/dev" "$ROOTFS/sys" "$ROOTFS/proc" 2>/dev/null || true
    (cd "$ROOTFS" && tar -caf /output/wf-augment-tracker-rootfs.tar.zst .)
  '

echo "Done. Image: $OUTPUT_DIR/wf-augment-tracker-rootfs.tar.zst"
echo "Next: upload this file to Proxmox and create a CT from it (see deploy/proxmox-lxc.md)."
