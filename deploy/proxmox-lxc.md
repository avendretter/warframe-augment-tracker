# Deploying to Proxmox LXC (native, no Docker)

The app runs natively in the LXC: Python 3, a virtualenv, and a systemd service.

---

## Build an LXC image and upload to Proxmox

### 1. Build the image (on your Mac)

Requires Docker (only for the build):

```bash
cd /path/to/warframe-augment-tracker
chmod +x deploy/build-lxc-image.sh
./deploy/build-lxc-image.sh
```

Output: **`deploy/output/wf-augment-tracker-rootfs.tar.zst`** (first run can take several minutes).

### 2. Upload to Proxmox

Put the file in the template cache so it appears in the template list.

- **UI:** Datacenter → Storage → your storage (e.g. `local`) → **Content** → **Upload** (if available) → select the `.tar.zst` file.
- **Or from your Mac:**
  `scp deploy/output/wf-augment-tracker-rootfs.tar.zst root@YOUR_PROXMOX_IP:/var/lib/vz/template/cache/`

### 3. Create the container (Proxmox UI)

- **Create CT** → Hostname, root password.
- **Template:** Select **wf-augment-tracker-rootfs** (same storage as upload).
- Set CPU/RAM/disk (e.g. 1 core, 512 MiB, 4 GB), network (e.g. `vmbr0`, DHCP).
- Finish and **Start** the container.

Configure the access secret inside the container before starting the service, as described below. The service listens only on loopback.

---

## What runs inside the LXC

- **Python 3** + venv in `/opt/wf-augment-tracker`
- **Gunicorn** on port 5050
- **systemd** unit `wf-augment-tracker.service` (starts on boot)
- **Data** in `/var/lib/wf-augment-tracker` (SQLite)

---

## Configure access and migrate an existing installation

This update requires an access secret and a new systemd unit. Existing installations must install the updated unit and create the environment file before restarting. Inside the CT, as root:

```bash
umask 077
printf 'TRACKER_ACCESS_SECRET=%s\n' "$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')" > /etc/wf-augment-tracker.env
chmod 600 /etc/wf-augment-tracker.env
cp /opt/wf-augment-tracker/deploy/wf-augment-tracker.service /etc/systemd/system/
systemctl daemon-reload
systemctl restart wf-augment-tracker
```

Run the first two commands only when creating or deliberately rotating the secret. The setup script creates this file if absent; an image-based installation needs the commands above after the CT is created. Read the file privately to sign in. To recover access, replace the secret with a new randomly generated value and restart; all tracker sessions expire. Back up the environment file separately from the database if you need to preserve the same secret across container replacement.

The CT no longer accepts direct LAN connections on port 5050. For local access, SSH tunnel from your computer: `ssh -L 5050:127.0.0.1:5050 root@<CT-IP>`. For this HTTP tunnel only, add `TRACKER_COOKIE_SECURE=false` to the root-only environment file and restart, then open `http://localhost:5050`. For remote browser access use an HTTPS reverse proxy that can reach the CT's loopback interface (or a tunnel to it), keep the default secure cookie, and apply login rate limiting at the proxy. Do not expose the backend directly. The tracker secret protects the app in addition to the separate warframe.market login.

## Updating an existing container

Two approaches depending on how you want to update.

---

### Option A — image swap (rebuild rootfs, replace CT)

Use this path when you need to replace the container from a newly built rootfs image. The container filesystem is replaced, so back up the application data first.

**1. Build a new image on your Mac:**

```bash
./deploy/build-lxc-image.sh
# Output: deploy/output/wf-augment-tracker-rootfs.tar.zst
```

**2. Upload to Proxmox:**

```bash
scp deploy/output/wf-augment-tracker-rootfs.tar.zst \
  root@<PROXMOX-IP>:/var/lib/vz/template/cache/
```

**3. On the Proxmox host — backup DB, restore image, recover DB:**

```bash
VMID=<your-CT-id>   # e.g. 100

# Backup DB out of the running container
pct exec $VMID -- tar -czf /tmp/db-backup.tar.gz /var/lib/wf-augment-tracker/
pct pull $VMID /tmp/db-backup.tar.gz /tmp/db-backup.tar.gz

# Check storage name (value before the colon in the rootfs line)
pct config $VMID | grep rootfs
# e.g. "rootfs: local-lvm:vm-110-disk-0,size=8G" → storage is "local-lvm"

# Also save the full config so you can recreate it identically
pct config $VMID

# Stop and destroy the old container
pct stop $VMID
pct destroy $VMID

# Create fresh container from the new image
# Adapt --net0, --memory, --cores etc. to match your saved config above
pct create $VMID /var/lib/vz/template/cache/wf-augment-tracker-rootfs.tar.zst \
  --storage local-lvm \
  --hostname wf-augment-tracker \
  --memory 128 \
  --cores 1 \
  --net0 "name=eth0,bridge=vmbr0,firewall=1,ip=dhcp,type=veth" \
  --unprivileged 1 \
  --features nesting=1 \
  --swap 64

# Restore DB into the fresh container and start it
pct start $VMID
pct push $VMID /tmp/db-backup.tar.gz /tmp/db-backup.tar.gz
pct exec $VMID -- tar -xzf /tmp/db-backup.tar.gz -C /
pct exec $VMID -- systemctl restart wf-augment-tracker
pct exec $VMID -- systemctl status --no-pager wf-augment-tracker
```

> **Note:** `pct restore` expects a vzdump backup (with embedded CT config). The rootfs tarball produced by `build-lxc-image.sh` is a plain OS template — use `pct create` instead. Save your CT config (`pct config $VMID`) before destroying so you can recreate it with identical network/CPU/RAM settings.

---

### Option B — in-place update (git pull or rsync, no rebuild)

Use this for quick updates when you don't want to rebuild the full image.

**If the CT was installed from git:**

```bash
# Inside the CT (Proxmox console or SSH)
cd /opt/wf-augment-tracker
git pull

# Only if requirements.txt changed:
sudo -u wf-tracker venv/bin/pip install --no-cache-dir -r requirements.txt

systemctl restart wf-augment-tracker
```

**If the CT was installed from rsync (no git inside):**

Run from your Mac:

```bash
rsync -avz --exclude=.git --exclude=venv --exclude=__pycache__ --exclude="*.pyc" \
  /path/to/warframe-augment-tracker/ \
  root@<CT-IP>:/opt/wf-augment-tracker/

# Then inside the CT:
chown -R wf-tracker:wf-tracker /opt/wf-augment-tracker
sudo -u wf-tracker /opt/wf-augment-tracker/venv/bin/pip install \
  --no-cache-dir -r /opt/wf-augment-tracker/requirements.txt
systemctl restart wf-augment-tracker
```

---

## Alternative: install into an existing Debian/Ubuntu CT

If you already have an empty LXC (e.g. from a standard Debian template), you can install the app from inside the container:

1. Open the CT’s **Console** in Proxmox.
2. Run:

```bash
apt-get update && apt-get install -y git
git clone https://github.com/avendretter/warframe-augment-tracker.git /root/warframe-augment-tracker
cd /root/warframe-augment-tracker/deploy && chmod +x setup-lxc.sh && ./setup-lxc.sh /root/warframe-augment-tracker
```

3. Follow the access instructions below.

Useful commands (from Proxmox host or container console):

```bash
systemctl status wf-augment-tracker
journalctl -u wf-augment-tracker -f
systemctl restart wf-augment-tracker
```
