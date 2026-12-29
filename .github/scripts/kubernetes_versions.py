"""Compare Hawkfield's Kubernetes version with the targets in clincha#670.

Prints a Markdown report. Exits 0 when on target, 2 when a target is missed.
"""

import json
import os
import re
import ssl
import sys
import urllib.request
from datetime import UTC, date, datetime
from pathlib import Path

API_SERVER = "https://10.1.2.101:6443"
UPGRADE_DAYS = 30
SUPPORT_DAYS = 60


def fetch(url, **kwargs):
    headers = {"User-Agent": "kubernetes-version-check"}
    if url.startswith("https://api.github.com/") and os.environ.get("GH_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GH_TOKEN']}"
    request = urllib.request.Request(url, headers=headers)  # noqa: S310
    with urllib.request.urlopen(request, timeout=30, **kwargs) as response:  # noqa: S310
        return response.read().decode()


def parse(version):
    return tuple(int(part) for part in version.lstrip("v").split("."))


def text(version):
    return ".".join(str(part) for part in version)


def pinned(path, pattern):
    return parse(re.search(pattern, Path(path).read_text(), re.S).group(1))


def running_version():
    # Anonymous and read-only, and the cluster CA is not known here.
    context = ssl._create_unverified_context()  # noqa: S323
    return parse(
        json.loads(fetch(f"{API_SERVER}/version", context=context))["gitVersion"]
    )


def kubespray_releases():
    releases = json.loads(
        fetch(
            "https://api.github.com/repos/kubernetes-sigs/kubespray/releases?per_page=100"
        )
    )
    today = datetime.now(UTC).date()
    return {
        parse(r["tag_name"]): (today - date.fromisoformat(r["published_at"][:10])).days
        for r in releases
        if not r["prerelease"] and re.fullmatch(r"v\d+\.\d+\.\d+", r["tag_name"])
    }


def supported_versions(kubespray):
    checksums = fetch(
        "https://raw.githubusercontent.com/kubernetes-sigs/kubespray/"
        f"v{text(kubespray)}/roles/kubespray_defaults/vars/main/checksums.yml"
    )
    kubelet = re.search(
        r"^kubelet_checksums:\n(.*?)(?=^\S)", checksums, re.S | re.M
    ).group(1)
    return {parse(v) for v in re.findall(r"^\s+(\d+\.\d+\.\d+):", kubelet, re.M)}


def main():
    running = running_version()
    pin = pinned(
        "Ansible/inventory/group_vars/hawkfield.yml", r'kube_version: "([\d.]+)"'
    )
    kubespray = pinned(
        "Ansible/galaxy-requirements.yml", r"/kubespray\".*?version: (v[\d.]+)"
    )
    releases = kubespray_releases()
    problems = []

    if running != pin:
        problems.append(
            f"The cluster runs {text(running)}, but the repo pins {text(pin)}."
        )

    line = [v for v in releases if v[:2] == kubespray[:2]]
    newest_in_line = max([*line, kubespray])
    patch = max(v for v in supported_versions(newest_in_line) if v[:2] == pin[:2])
    age = releases.get(newest_in_line, 0)
    if patch > pin and age > UPGRADE_DAYS:
        problems.append(
            f"Patch {text(patch)} has been available in Kubespray {text(newest_in_line)} for {age} days."
        )

    next_line = [v for v in releases if v[:2] == (kubespray[0], kubespray[1] + 1)]
    age = releases[min(next_line)] if next_line else 0
    if age > UPGRADE_DAYS:
        problems.append(
            f"Kubespray {text(max(next_line))} is the next minor, first released {age} days ago."
        )

    cycles = {
        c["cycle"]: c
        for c in json.loads(fetch("https://endoflife.date/api/kubernetes.json"))
    }
    end = date.fromisoformat(cycles[text(running[:2])]["eol"])
    left = (end - datetime.now(UTC).date()).days
    if left < SUPPORT_DAYS:
        problems.append(
            f"Kubernetes {text(running[:2])} loses support on {end}, in {left} days."
        )

    latest = max(cycles.values(), key=lambda c: parse(c["cycle"]))["latest"]
    print("| | Version |\n|---|---|")
    print(f"| Running | {text(running)} |")
    print(f"| Pinned | {text(pin)} |")
    print(f"| Newest patch Kubespray {text(newest_in_line)} supports | {text(patch)} |")
    print(f"| Newest Kubernetes | {latest} |")
    print(f"| Pinned Kubespray | {text(kubespray)} |")
    print(f"| Newest Kubespray | {text(max(releases))} |")
    print(f"| Support for {text(running[:2])} ends | {end} ({left} days) |\n")
    if not problems:
        print("Everything is within target.")
        return 0
    print("**Targets missed:**\n")
    print("\n".join(f"- {problem}" for problem in problems))
    print(
        "\nTo upgrade, follow the [runbook](https://github.com/clincha-org/clincha/blob/master/"
        "Documentation/runbooks/kubernetes-upgrade.md). This issue is updated weekly and closes itself."
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
