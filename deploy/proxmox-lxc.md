# Deploying to a Proxmox LXC

The native deployment uses Gunicorn and systemd, with application files in
`/opt/wf-augment-tracker`, user `wf-tracker`, and SQLite data in
`/var/lib/wf-augment-tracker`. Docker is not needed inside the container.

## Guided creation from the Proxmox host

Run as root on a Proxmox VE host with `pct`, `pveam`, `pvesm`, `pvesh`, git,
curl, and internet access. This path targets an amd64 host and a Debian 12 standard
LXC template. Configure template storage for container templates and disk
storage for container root directories. The bridge must exist; DHCP or a static
IPv4 address and gateway must provide the CT with DNS and internet access.
Ensure the selected CT ID, IP address and resources are available. The host
needs space for the template and CT disk. The script creates an unprivileged
CT with nesting disabled and starts it automatically on host boot.

Run the published installer in an interactive Proxmox shell:

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/avendretter/warframe-augment-tracker/main/ct/install.sh)"
```

This downloads the bootstrap script from `main`, clones the same branch into a
temporary directory, and starts the guided installer. It installs the commit
that was cloned. To select a different published branch, prefix the command
with `WF_TRACKER_BRANCH=branch-name`. The bootstrap URL remains on `main`.

The scripts are maintained in this repository and are inspired by
[Community Scripts for Proxmox VE](https://github.com/community-scripts/ProxmoxVE),
reviewed at commit [`d3e475ea0a7625210667b6c3d17bf00e51b06f4b`](https://github.com/community-scripts/ProxmoxVE/tree/d3e475ea0a7625210667b6c3d17bf00e51b06f4b).
Like that project, this setup separates host container creation from
installation inside the container. The community scripts currently use a
shared core engine and default to Debian 13 for Docker; this project's
independent installer calls Proxmox commands directly and targets Debian 12.
It is not a published Community Script and does not receive automatic changes
from the shared engine. Update this project with `deploy/update-lxc.sh` inside
the container. A weekly GitHub Actions workflow compares the
reviewed upstream Docker host and install scripts and the shared core build
function against pinned revisions. It opens one tracking issue if any change;
maintainers must review the changes and update the pins in
`.github/scripts/check-proxmox-upstream.py` and the review reference here. The
workflow also supports manual runs and does not apply upstream changes.
The script selects the newest available Debian 12 amd64 standard template
from `pveam`; packages come from its configured Debian repositories and Python
packages from PyPI. For a reproducible application revision instead of the latest branch commit,
check out a branch at the desired published commit, then run:

```bash
git clone https://github.com/avendretter/warframe-augment-tracker.git
cd warframe-augment-tracker
git checkout main
# Optional: git reset --hard <published-commit-on-main>
./ct/wf-augment-tracker.sh
```

The checkout's HTTPS origin, branch and exact commit are installed in the CT;
the commit must be reachable from that origin. Defaults are 1 core, 512 MiB
RAM, 4 GiB disk, `vmbr0`, DHCP, template storage `local`, and disk storage
`local-lvm`. The prompts let you change them. The script does not set a root
password or install an SSH server. Use the Proxmox console or `pct enter CTID`
to administer the CT. On failure it leaves the CT for inspection; remove a
failed CT manually only after reviewing its contents. It does not replace an
existing CT.

## Access and optional password

New installs listen on `127.0.0.1:5050` inside the CT. From your computer, use
an SSH tunnel after installing and configuring an SSH server in the CT:

```bash
ssh -L 5050:127.0.0.1:5050 user@CT_IP
```

Open `http://127.0.0.1:5050` locally. For remote access, an
authenticated HTTPS reverse proxy can run inside the CT and forward to
`127.0.0.1:5050`; secure its public endpoint and credentials separately.

Tracker login is optional and disabled by default. To enable it, create a
root-only environment file inside the CT and generate a private secret:

```bash
umask 077
printf 'TRACKER_ACCESS_SECRET=%s\n' "$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')" > /etc/wf-augment-tracker.env
chmod 600 /etc/wf-augment-tracker.env
systemctl restart wf-augment-tracker
```

Read the file privately to sign in. For an SSH tunnel to local HTTP, add
`TRACKER_COOKIE_SECURE=false` to that file and restart; leave the default secure
cookie enabled for HTTPS. Replace the secret and restart to invalidate sessions,
or remove it and restart to disable tracker login. Apply rate limiting at the
authenticated HTTPS proxy; the application does not throttle login attempts.
Never expose port 5050 directly to the internet.

## Updates and existing installations

For a git-based guided install, inside the CT as root:

```bash
/opt/wf-augment-tracker/deploy/update-lxc.sh
```

This fast-forwards the current branch, installs Python requirements and
restarts the service. It refuses tracked local changes and leaves the systemd
unit, `/etc/wf-augment-tracker.env`, and data directory untouched. If an update
fails, inspect the error and fix it before retrying. Review unit changes in the
repository and apply them deliberately: the update does not overwrite local
service configuration. Existing installations whose unit binds `0.0.0.0` keep
that setting until the administrator changes it. To adopt loopback and the
environment file, review and install the new unit, run `systemctl daemon-reload`
and restart. Preserve any local unit changes or use systemd overrides.

For older local-copy installations without `.git`, sync source from the Mac as
described in [AGENTS.md](../AGENTS.md), install dependencies and restart. Do
not overwrite the data directory or configuration. Alternatively, install in a
fresh empty Debian/Ubuntu CT using a checked-out copy:

```bash
git clone https://github.com/avendretter/warframe-augment-tracker.git /root/warframe-augment-tracker
/root/warframe-augment-tracker/install/wf-augment-tracker-install.sh
```

The older `deploy/setup-lxc.sh` and `deploy/build-lxc-image.sh` remain
alternative local-copy and image-building paths. The latter requires Docker on
the build machine. Its output is a rootfs template for `pct create`, not a
vzdump backup for `pct restore`. These paths are not in-place updates; do not
run the old setup script over an existing installation.

## Troubleshooting and recovery

```bash
pct status CTID
pct exec CTID -- systemctl status --no-pager wf-augment-tracker
pct exec CTID -- journalctl -u wf-augment-tracker -n 100 --no-pager
pct exec CTID -- ss -ltn
```

Check CT DNS, internet access, storage and template availability if creation
fails. If the service fails, check logs and the environment file's syntax and
permissions. If tracker login fails, verify the secret and cookie settings and
restart after changes. For a proxy or tunnel failure, verify it reaches the CT's
loopback listener. A failed update can leave source or dependencies partially
updated; inspect and retry after correcting the cause.

Before replacement or recovery, stop the service for a consistent SQLite copy,
then back up `/var/lib/wf-augment-tracker`, `/etc/wf-augment-tracker.env` if
present, and any local systemd overrides to secure storage. Save `pct config
CTID` and use a Proxmox vzdump backup for full-CT recovery. Restore data and
configuration into the new CT with appropriate ownership (`wf-tracker` for the
data directory, root-only permissions for secrets), then restart and verify the
service. A rootfs image is not a vzdump backup: recreate it with `pct create`,
not `pct restore`.

The host creation and recovery flow requires validation on a real Proxmox test
host; shell-level checks cannot demonstrate CT creation or network access.
