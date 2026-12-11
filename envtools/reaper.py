"""Delete ephemeral namespaces whose TTL has passed.

On a per-run kind cluster nothing outlives the runner, but the same chart and workflow can
target a shared cluster, where a cancelled run leaves a namespace behind. The reaper is the
backstop: it only touches namespaces labelled ephemeral=true with a parseable, expired
`ephemeral/expires-at`, and never a system namespace.
"""

import json
import subprocess
from collections.abc import Callable
from datetime import datetime, timezone

from .namespace import EPHEMERAL_LABEL, EXPIRES_ANNOTATION

PROTECTED = {"default", "kube-system", "kube-public", "kube-node-lease", "local-path-storage"}


def _parse(ts: str) -> datetime | None:
    try:
        return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def expired(namespace_list: dict, now: datetime) -> list[str]:
    out = []
    for item in namespace_list.get("items", []):
        meta = item.get("metadata", {})
        name = meta.get("name", "")
        if name in PROTECTED or name.startswith("kube-"):
            continue
        if meta.get("labels", {}).get(EPHEMERAL_LABEL) != "true":
            continue
        if item.get("status", {}).get("phase") == "Terminating":
            continue
        expires = _parse(meta.get("annotations", {}).get(EXPIRES_ANNOTATION))
        if expires is not None and expires <= now:
            out.append(name)
    return sorted(out)


Runner = Callable[..., subprocess.CompletedProcess]


def reap(
    kubectl: str = "kubectl", *, now: datetime | None = None, dry_run: bool = False, run: Runner = subprocess.run
) -> list[str]:
    listing = run(
        [kubectl, "get", "namespaces", "-l", f"{EPHEMERAL_LABEL}=true", "-o", "json"],
        check=True,
        capture_output=True,
        text=True,
    )
    victims = expired(json.loads(listing.stdout), now or datetime.now(timezone.utc))
    if not dry_run:
        for name in victims:
            run([kubectl, "delete", "namespace", name, "--wait=true", "--timeout=120s"], check=True)
    return victims
