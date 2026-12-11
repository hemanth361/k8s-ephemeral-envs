import json
import subprocess
from datetime import datetime, timedelta, timezone

import pytest

from envtools.namespace import EXPIRES_ANNOTATION, namespace_manifest
from envtools.reaper import expired, reap

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)


def ns(name, *, expires=None, ephemeral=True, phase="Active"):
    meta = {"name": name, "labels": {"ephemeral": "true"} if ephemeral else {}, "annotations": {}}
    if expires is not None:
        meta["annotations"][EXPIRES_ANNOTATION] = expires
    return {"metadata": meta, "status": {"phase": phase}}


def test_manifest_carries_ttl_pr_and_sha():
    m = namespace_manifest("pr-7", pr=7, sha="abc123", ttl_hours=6, now=NOW)
    assert m["metadata"]["labels"]["ephemeral"] == "true"
    assert m["metadata"]["labels"]["ephemeral/pr"] == "7"
    assert m["metadata"]["annotations"]["ephemeral/sha"] == "abc123"
    assert m["metadata"]["annotations"][EXPIRES_ANNOTATION] == "2026-12-11T18:00:00Z"


def test_manifest_for_branch_has_no_pr_and_rejects_bad_ttl():
    assert (
        namespace_manifest("br-main", pr="", sha="a", ttl_hours=1, now=NOW)["metadata"]["labels"]["ephemeral/pr"]
        == "none"
    )
    with pytest.raises(ValueError):
        namespace_manifest("x", pr=1, sha="a", ttl_hours=0)


def test_expired_selects_only_safe_targets():
    listing = {
        "items": [
            ns("pr-1", expires="2026-12-11T11:59:59Z"),  # expired -> reap
            ns("pr-2", expires="2026-12-11T12:00:00Z"),  # expires exactly now -> reap
            ns("pr-3", expires="2026-12-11T13:00:00Z"),  # still alive
            ns("pr-4"),  # no TTL: never guess
            ns("pr-5", expires="not-a-date"),  # unparseable: never guess
            ns("team-db", expires="2020-01-01T00:00:00Z", ephemeral=False),  # not ours
            ns("kube-system", expires="2020-01-01T00:00:00Z"),  # protected even if mislabelled
            ns("default", expires="2020-01-01T00:00:00Z"),
            ns("pr-6", expires="2020-01-01T00:00:00Z", phase="Terminating"),  # already going
        ]
    }
    assert expired(listing, NOW) == ["pr-1", "pr-2"]


class FakeKubectl:
    def __init__(self, listing):
        self.listing = listing
        self.calls = []

    def __call__(self, argv, **kwargs):
        self.calls.append(argv)
        out = json.dumps(self.listing) if argv[1] == "get" else ""
        return subprocess.CompletedProcess(argv, 0, stdout=out, stderr="")


def test_reap_deletes_expired_and_dry_run_deletes_nothing():
    listing = {"items": [ns("pr-1", expires="2026-12-11T00:00:00Z"), ns("pr-2", expires="2027-01-01T00:00:00Z")]}
    fake = FakeKubectl(listing)
    assert reap(now=NOW, dry_run=True, run=fake) == ["pr-1"]
    assert [c[1] for c in fake.calls] == ["get"]

    fake = FakeKubectl(listing)
    assert reap(now=NOW, run=fake) == ["pr-1"]
    assert fake.calls[1][:4] == ["kubectl", "delete", "namespace", "pr-1"]
    assert len(fake.calls) == 2


def test_ttl_roundtrip_manifest_to_reaper():
    m = namespace_manifest("pr-9", pr=9, sha="s", ttl_hours=2, now=NOW)
    listing = {"items": [{**m, "status": {"phase": "Active"}}]}
    assert expired(listing, NOW + timedelta(hours=1)) == []
    assert expired(listing, NOW + timedelta(hours=2)) == ["pr-9"]
