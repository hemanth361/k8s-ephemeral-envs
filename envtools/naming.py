"""Deterministic, collision-safe namespace names for pull requests and branches."""

import hashlib
import re

MAX_LEN = 63  # Kubernetes namespace names are DNS-1123 labels
DNS1123 = re.compile(r"[a-z0-9]([-a-z0-9]*[a-z0-9])?")
_INVALID = re.compile(r"[^a-z0-9]+")


def env_name(pr: int | str | None, ref: str = "") -> str:
    """`pr-<n>` for a pull request (stable across pushes, so `helm upgrade` reuses it);
    `br-<slug>` for a branch. Long slugs are cut and get a hash suffix so two long
    branch names with the same prefix never share a namespace."""
    if pr not in (None, ""):
        number = int(pr)
        if number <= 0:
            raise ValueError(f"PR number must be positive, got {pr!r}")
        return f"pr-{number}"
    slug = _INVALID.sub("-", ref.lower()).strip("-")
    if not slug:
        raise ValueError("need a PR number or a branch ref")
    name = f"br-{slug}"
    if len(name) > MAX_LEN:
        digest = hashlib.sha1(ref.encode()).hexdigest()[:6]
        name = f"{name[: MAX_LEN - 7].rstrip('-')}-{digest}"
    assert DNS1123.fullmatch(name) and len(name) <= MAX_LEN, name
    return name
