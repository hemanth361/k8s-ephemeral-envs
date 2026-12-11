"""Namespace manifest carrying the metadata the reaper and humans rely on."""

from datetime import datetime, timedelta, timezone

EPHEMERAL_LABEL = "ephemeral"
PR_LABEL = "ephemeral/pr"
SHA_ANNOTATION = "ephemeral/sha"
EXPIRES_ANNOTATION = "ephemeral/expires-at"


def iso(ts: datetime) -> str:
    return ts.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def namespace_manifest(
    name: str, *, pr: str | int | None, sha: str, ttl_hours: float, now: datetime | None = None
) -> dict:
    if ttl_hours <= 0:
        raise ValueError("ttl_hours must be positive")
    now = now or datetime.now(timezone.utc)
    return {
        "apiVersion": "v1",
        "kind": "Namespace",
        "metadata": {
            "name": name,
            "labels": {
                EPHEMERAL_LABEL: "true",
                PR_LABEL: str(pr) if pr not in (None, "") else "none",
                "app.kubernetes.io/managed-by": "k8s-ephemeral-envs",
            },
            "annotations": {
                SHA_ANNOTATION: sha,
                EXPIRES_ANNOTATION: iso(now + timedelta(hours=ttl_hours)),
            },
        },
    }
