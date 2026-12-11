"""Static checks that tie the chart, the image and the vendored services together.
(helm itself is not installed locally; CI runs helm lint + template + the policy check.)"""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CHART = ROOT / "charts" / "shop"


def values():
    return yaml.safe_load((CHART / "values.yaml").read_text(encoding="utf-8"))


def service_dirs():
    return {p.parent.name for p in (ROOT / "services").glob("*/app.py")}


def test_every_vendored_service_is_deployed_and_baked_into_the_image():
    dockerfile = (ROOT / "services" / "Dockerfile").read_text(encoding="utf-8")
    copied = set(re.findall(r"^COPY (\w+) /app/\1$", dockerfile, flags=re.M))
    assert service_dirs() == set(values()["services"]) == copied == {"auth", "catalog", "orders", "payments", "web"}


def test_downstream_urls_point_at_chart_services():
    v = values()
    for name, svc in v["services"].items():
        for key, url in (svc or {}).get("env", {}).items():
            if key.endswith("_URL"):
                host = re.fullmatch(r"http://([a-z]+):8000", url)
                assert host and host.group(1) in v["services"], f"{name}.{key}={url}"


def test_defaults_are_safe_for_kind():
    v = values()
    assert v["image"]["tag"] != "latest"
    assert v["image"]["pullPolicy"] != "Always"
    assert v["services"]["catalog"]["env"]["TEST_MODE"] == "1"
    assert yaml.safe_load((CHART / "Chart.yaml").read_text(encoding="utf-8"))["apiVersion"] == "v2"


def test_images_run_as_the_uid_the_chart_enforces():
    helpers = (CHART / "templates" / "_helpers.tpl").read_text(encoding="utf-8")
    uid = re.search(r"runAsUser: (\d+)", helpers).group(1)
    for dockerfile in (ROOT / "services" / "Dockerfile", ROOT / "incluster" / "Dockerfile"):
        text = dockerfile.read_text(encoding="utf-8")
        assert f"USER {uid}" in text and f"--uid {uid}" in text, dockerfile
