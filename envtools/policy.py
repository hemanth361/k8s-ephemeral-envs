"""Policy checks on `helm template` output: the guardrails every ephemeral env must keep."""

from collections.abc import Iterable

import yaml

WORKLOADS = {"Deployment", "Pod"}


def _pod_spec(doc: dict) -> dict:
    spec = doc.get("spec", {})
    return spec.get("template", {}).get("spec", {}) if doc["kind"] == "Deployment" else spec


def check(docs: Iterable[dict]) -> list[str]:
    docs = [d for d in docs if d]
    problems: list[str] = []
    if not any(d.get("kind") == "Deployment" for d in docs):
        problems.append("no Deployment rendered")
    for doc in docs:
        if doc.get("kind") not in WORKLOADS:
            continue
        where = f"{doc['kind']}/{doc.get('metadata', {}).get('name', '?')}"
        if not doc.get("metadata", {}).get("labels", {}).get("ephemeral/pr"):
            problems.append(f"{where}: missing ephemeral/pr label")
        pod = _pod_spec(doc)
        if pod.get("securityContext", {}).get("runAsNonRoot") is not True:
            problems.append(f"{where}: pod must set runAsNonRoot: true")
        if pod.get("automountServiceAccountToken") is not False:
            problems.append(f"{where}: must not automount a service-account token")
        for c in pod.get("containers", []):
            cw = f"{where}/{c.get('name', '?')}"
            image = c.get("image", "")
            tag = image.rsplit(":", 1)[1] if ":" in image.rsplit("/", 1)[-1] else ""
            if not tag or tag == "latest":
                problems.append(f"{cw}: image {image!r} must be pinned to a tag other than latest")
            if c.get("imagePullPolicy") == "Always":
                problems.append(f"{cw}: imagePullPolicy Always breaks images side-loaded into kind")
            limits = c.get("resources", {}).get("limits", {})
            requests = c.get("resources", {}).get("requests", {})
            for key in ("cpu", "memory"):
                if key not in limits or key not in requests:
                    problems.append(f"{cw}: resources.requests/limits.{key} required")
            sc = c.get("securityContext", {})
            if sc.get("allowPrivilegeEscalation") is not False:
                problems.append(f"{cw}: allowPrivilegeEscalation must be false")
            if sc.get("readOnlyRootFilesystem") is not True:
                problems.append(f"{cw}: readOnlyRootFilesystem must be true")
            if doc["kind"] == "Deployment":
                for probe in ("readinessProbe", "livenessProbe"):
                    if probe not in c:
                        problems.append(f"{cw}: {probe} required (helm --wait relies on readiness)")
    return problems


def check_text(text: str) -> list[str]:
    return check(yaml.safe_load_all(text))
