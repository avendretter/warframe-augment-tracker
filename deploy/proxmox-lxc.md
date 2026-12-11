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

Open **http://&lt;container-IP&gt;:5050** (IP is on the CT summary).

---

## What runs inside the LXC

- **Python 3** + venv in `/opt/wf-augment-tracker`
- **Gunicorn** on port 5050
- **systemd** unit `wf-augment-tracker.service` (starts on boot)
- **Data** in `/var/lib/wf-augment-tracker` (SQLite)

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

3. Open **http://&lt;container-IP&gt;:5050**.

Useful commands (from Proxmox host or container console):

```bash
systemctl status wf-augment-tracker
journalctl -u wf-augment-tracker -f
systemctl restart wf-augment-tracker
```
