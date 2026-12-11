import pytest

from envtools import timings

HELM_TEST_LOG = """NAME: shop
Phase:          Succeeded
POD LOGS: shop-incluster-tests
........................x
=========================== short test summary info ============================
PASSED incluster/test_api.py::test_token_validates
XFAIL incluster/test_api.py::test_declined_payment_releases_reserved_stock - Known defect
29 passed, 1 xfailed in 1.37s
"""


def test_add_and_load_roundtrip(tmp_path):
    f = tmp_path / "t.jsonl"
    assert timings.add(f, "cluster_up", 100.0, 131.234) == 31.23
    timings.add(f, "deploy", 200.0, 212.5)
    assert timings.load(f) == [{"phase": "cluster_up", "seconds": 31.23}, {"phase": "deploy", "seconds": 12.5}]
    assert timings.load(tmp_path / "missing.jsonl") == []


def test_negative_duration_rejected(tmp_path):
    with pytest.raises(ValueError):
        timings.add(tmp_path / "t.jsonl", "x", 10.0, 9.0)


def test_pytest_counts_from_helm_test_log():
    assert timings.pytest_counts(HELM_TEST_LOG) == {"passed": 29, "xfailed": 1}
    assert timings.pytest_counts("1 failed, 2 passed, 3 errors in 0.1s") == {"failed": 1, "passed": 2, "errors": 3}
    assert timings.pytest_counts("no summary here") == {}


def test_summary_markdown_totals():
    md = timings.summary_markdown(
        [{"phase": "a", "seconds": 1.25}, {"phase": "b", "seconds": 2.0}], {"passed": 3}, "pr-1"
    )
    assert "`pr-1`" in md
    assert "| a | 1.2 |" in md or "| a | 1.3 |" in md
    assert "| **total** | **3.2** |" in md or "| **total** | **3.3** |" in md
    assert "In-cluster tests: 3 passed" in md


def test_cli_summary_gate(tmp_path, capsys):
    from envtools.__main__ import main

    log = tmp_path / "helm-test.log"
    log.write_text(HELM_TEST_LOG, encoding="utf-8")
    t = tmp_path / "t.jsonl"
    timings.add(t, "deploy", 0.0, 5.0)
    assert main(["summary", str(t), "--test-log", str(log), "--require-passed", "29"]) == 0
    assert main(["summary", str(t), "--test-log", str(log), "--require-passed", "30"]) == 1
    assert main(["summary", str(t), "--require-passed", "1"]) == 1  # no log = no proof
