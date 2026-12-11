#!/usr/bin/env bash
# Run from a checked-out revision of this repository on the Proxmox host.
set -Eeuo pipefail
trap 'echo "Setup failed at line $LINENO. Any created CT was left in place for inspection." >&2' ERR
[[ $EUID -eq 0 ]] || { echo 'Run as root on the Proxmox host.' >&2; exit 1; }
for cmd in pct pveam pvesm pvesh git; do command -v "$cmd" >/dev/null || { echo "Missing $cmd" >&2; exit 1; }; done
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
REV=$(git -C "$ROOT" rev-parse HEAD)
BRANCH=$(git -C "$ROOT" symbolic-ref --quiet --short HEAD) || { echo 'Check out a branch before running this script.' >&2; exit 1; }
URL=$(git -C "$ROOT" remote get-url origin)
[[ "$URL" == https://* ]] || { echo 'Origin must be an HTTPS URL reachable from the container.' >&2; exit 1; }
echo "Installing $URL branch $BRANCH at $REV"
read -r -p "CT ID [$(pvesh get /cluster/nextid)]: " CTID
CTID=${CTID:-$(pvesh get /cluster/nextid)}
read -r -p 'Hostname [wf-augment-tracker]: ' HOSTNAME_CT
HOSTNAME_CT=${HOSTNAME_CT:-wf-augment-tracker}
read -r -p 'Template storage [local]: ' TEMPLATE_STORAGE
TEMPLATE_STORAGE=${TEMPLATE_STORAGE:-local}
read -r -p 'Root disk storage [local-lvm]: ' STORAGE
STORAGE=${STORAGE:-local-lvm}
read -r -p 'Disk size in GiB [4]: ' DISK
DISK=${DISK:-4}
read -r -p 'Memory in MiB [512]: ' MEMORY
MEMORY=${MEMORY:-512}
read -r -p 'CPU cores [1]: ' CORES
CORES=${CORES:-1}
read -r -p 'Network bridge [vmbr0]: ' BRIDGE
BRIDGE=${BRIDGE:-vmbr0}
read -r -p 'IPv4 setting (dhcp or CIDR) [dhcp]: ' IP
IP=${IP:-dhcp}
GATEWAY=''
if [[ $IP != dhcp ]]; then read -r -p 'IPv4 gateway: ' GATEWAY; [[ -n $GATEWAY ]] || { echo 'Gateway required for static IPv4.' >&2; exit 1; }; fi
NET="name=eth0,bridge=$BRIDGE,ip=$IP"
[[ -z $GATEWAY ]] || NET+=",gw=$GATEWAY"
read -r -p "Create unprivileged CT $CTID? [y/N] " CONFIRM
[[ $CONFIRM == [yY] ]] || exit 0
pveam update
TEMPLATE=$(pveam available --section system | awk '$2 ~ /^debian-12-standard_.*_amd64\.tar\.zst$/ {print $2}' | sort -V | tail -n 1)
[[ -n $TEMPLATE ]] || { echo 'No Debian 12 amd64 template found.' >&2; exit 1; }
if ! pvesm list "$TEMPLATE_STORAGE" --content vztmpl | awk '{print $1}' | grep -Fxq "$TEMPLATE_STORAGE:vztmpl/$TEMPLATE"; then
  pveam download "$TEMPLATE_STORAGE" "$TEMPLATE"
fi
pct create "$CTID" "$TEMPLATE_STORAGE:vztmpl/$TEMPLATE" --hostname "$HOSTNAME_CT" --storage "$STORAGE" --rootfs "$STORAGE:$DISK" --memory "$MEMORY" --swap 512 --cores "$CORES" --net0 "$NET" --unprivileged 1 --onboot 1
pct start "$CTID"
pct push "$CTID" "$ROOT/install/wf-augment-tracker-install.sh" /tmp/wf-tracker-install.sh
pct exec "$CTID" -- bash /tmp/wf-tracker-install.sh "$URL" "$BRANCH" "$REV"
pct exec "$CTID" -- rm /tmp/wf-tracker-install.sh
echo "CT $CTID is ready. Access the loopback service through an SSH tunnel or authenticated HTTPS proxy; see deploy/proxmox-lxc.md."
