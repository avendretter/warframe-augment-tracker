#!/usr/bin/env python3
"""Compare reviewed community script files and open one tracking issue if needed."""

import argparse
import json
import os
import subprocess
import tempfile

# After reviewing changes, update the appropriate commit and the deployment guide.
SOURCES = {
    "community-scripts/ProxmoxVE": {
        "revision": "d3e475ea0a7625210667b6c3d17bf00e51b06f4b",
        "files": ["ct/docker.sh", "install/docker-install.sh"],
    },
    "community-scripts/core": {
        "revision": "12d3081e45f10ab2cf0d257d16c3e1c6ec0d3854",
        "files": ["core/build.func"],
    },
}
ISSUE_TITLE = "Review upstream Proxmox community script changes"


def gh(*args):
    return subprocess.run(["gh", *args], check=True, text=True, capture_output=True).stdout


def file_sha(repo, path, ref):
    return json.loads(gh("api", f"repos/{repo}/contents/{path}?ref={ref}"))["sha"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-only", action="store_true", help="Report changes without creating an issue")
    args = parser.parse_args()
    changes = []
    for repo, source in SOURCES.items():
        current = json.loads(gh("api", f"repos/{repo}/commits/main"))["sha"]
        reviewed = source["revision"]
        for path in source["files"]:
            if file_sha(repo, path, reviewed) != file_sha(repo, path, current):
                changes.append(f"- [{repo}: {path}](https://github.com/{repo}/compare/{reviewed}...{current}) (reviewed `{reviewed[:12]}`, current `{current[:12]}`)")
    if not changes:
        print("No changes to monitored upstream files since the recorded review.")
        return
    body = ("The scheduled upstream check found changes in the following reference files:\n\n"
            + "\n".join(changes)
            + "\n\nReview whether these changes affect our independent installer. "
            "After review, update the pinned revisions in `.github/scripts/check-proxmox-upstream.py` "
            "and the reviewed revision in `deploy/proxmox-lxc.md`, then close this issue. "
            "The checker only compares these files; it does not apply upstream changes.\n")
    print(body)
    if args.check_only:
        return
    issues = json.loads(gh("issue", "list", "--repo", os.environ["GITHUB_REPOSITORY"],
                           "--state", "open", "--limit", "100", "--search", f'{ISSUE_TITLE} in:title',
                           "--json", "title,url"))
    existing = next((issue for issue in issues if issue["title"] == ISSUE_TITLE), None)
    if existing:
        print(f"Tracking issue already open: {existing['url']}")
        return
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8") as body_file:
        body_file.write(body)
        body_file.flush()
        print(gh("issue", "create", "--repo", os.environ["GITHUB_REPOSITORY"],
                 "--title", ISSUE_TITLE, "--body-file", body_file.name))


if __name__ == "__main__":
    main()
