import copy
from pathlib import Path

import pytest
import yaml

from envtools.policy import check, check_text

GOOD = (Path(__file__).parent / "fixtures" / "rendered-good.yaml").read_text(encoding="utf-8")


def docs():
    return [d for d in yaml.safe_load_all(GOOD) if d]


def deployment_container(ds):
    return next(d for d in ds if d["kind"] == "Deployment")["spec"]["template"]["spec"]["containers"][0]


def test_good_manifests_pass():
    assert check_text(GOOD) == []


@pytest.mark.parametrize(
    ("mutate", "expected"),
    [
        (lambda c, ds: c.update(image="shop-services:latest"), "pinned"),
        (lambda c, ds: c.update(image="shop-services"), "pinned"),
        (lambda c, ds: c.update(image="registry:5000/shop-services"), "pinned"),
        (lambda c, ds: c.update(imagePullPolicy="Always"), "imagePullPolicy"),
        (lambda c, ds: c.pop("readinessProbe"), "readinessProbe"),
        (lambda c, ds: c.pop("livenessProbe"), "livenessProbe"),
        (lambda c, ds: c["resources"]["limits"].pop("memory"), "limits.memory"),
        (lambda c, ds: c["resources"]["requests"].pop("cpu"), "requests/limits.cpu"),
        (lambda c, ds: c["securityContext"].update(allowPrivilegeEscalation=True), "allowPrivilegeEscalation"),
        (lambda c, ds: c["securityContext"].pop("readOnlyRootFilesystem"), "readOnlyRootFilesystem"),
        (lambda c, ds: ds[1]["spec"]["template"]["spec"]["securityContext"].pop("runAsNonRoot"), "runAsNonRoot"),
        (lambda c, ds: ds[1]["spec"]["template"]["spec"].pop("automountServiceAccountToken"), "service-account"),
        (lambda c, ds: ds[1]["metadata"]["labels"].clear(), "ephemeral/pr"),
    ],
)
def test_each_guardrail_catches_its_violation(mutate, expected):
    ds = copy.deepcopy(docs())
    mutate(deployment_container(ds), ds)
    problems = check(ds)
    assert len(problems) == 1, problems
    assert expected in problems[0]


def test_test_pod_is_held_to_the_same_security_rules():
    ds = copy.deepcopy(docs())
    ds[2]["spec"]["containers"][0]["securityContext"]["readOnlyRootFilesystem"] = False
    assert check(ds) == ["Pod/shop-incluster-tests/pytest: readOnlyRootFilesystem must be true"]


def test_no_deployment_is_a_violation():
    assert check([d for d in docs() if d["kind"] != "Deployment"]) == ["no Deployment rendered"]
