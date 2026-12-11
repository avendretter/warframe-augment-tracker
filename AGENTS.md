# Agent guide

## Deployment

Production is deployed as a native systemd service in a Debian/Ubuntu Proxmox
LXC — not as Docker. The application lives at `/opt/wf-augment-tracker`, runs
as the `wf-tracker` user, and listens on port `5050` through Gunicorn. SQLite
data is stored separately at `/var/lib/wf-augment-tracker`.

The canonical deployment guide is [deploy/proxmox-lxc.md](deploy/proxmox-lxc.md).
Use it for creating a container or recovering from an image replacement.

### Routine update

For ordinary source changes, update the existing LXC in place. Do not replace
the container or its `/var/lib/wf-augment-tracker` directory.

If the container has a git checkout, run inside the LXC:

```bash
cd /opt/wf-augment-tracker
git pull
# Run only when requirements.txt changed:
sudo -u wf-tracker venv/bin/pip install --no-cache-dir -r requirements.txt
systemctl restart wf-augment-tracker
systemctl status --no-pager wf-augment-tracker
```

If it was deployed from a local checkout rather than git, sync from the Mac:

```bash
rsync -avz --exclude=.git --exclude=venv --exclude=__pycache__ --exclude='*.pyc' \
  /path/to/warframe-augment-tracker/ root@<CT-IP>:/opt/wf-augment-tracker/
```

Then run inside the LXC:

```bash
chown -R wf-tracker:wf-tracker /opt/wf-augment-tracker
sudo -u wf-tracker /opt/wf-augment-tracker/venv/bin/pip install --no-cache-dir \
  -r /opt/wf-augment-tracker/requirements.txt
systemctl restart wf-augment-tracker
systemctl status --no-pager wf-augment-tracker
```

### Service operations

```bash
systemctl status wf-augment-tracker
journalctl -u wf-augment-tracker -f
systemctl restart wf-augment-tracker
```

### Rebuild / replacement

Use `./deploy/build-lxc-image.sh` on the Mac only when a fresh rootfs image is
needed. Before replacing a container, back up `/var/lib/wf-augment-tracker`.
The generated archive is an LXC rootfs template: recreate the CT with
`pct create`; do not use `pct restore`.

### Docker

`docker compose up -d --build` is supported for local or alternate deployments.
It persists data in `./data`; it is not the primary Proxmox deployment path.
