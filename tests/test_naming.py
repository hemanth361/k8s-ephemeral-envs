import pytest

from envtools.naming import DNS1123, MAX_LEN, env_name


def test_pr_name_is_stable_across_pushes():
    assert env_name(42, "feature/x") == env_name("42", "other") == "pr-42"


@pytest.mark.parametrize("bad", [0, -3, "abc"])
def test_invalid_pr_rejected(bad):
    with pytest.raises(ValueError):
        env_name(bad)


@pytest.mark.parametrize(
    ("ref", "expected"),
    [("main", "br-main"), ("Feature/JIRA-12_add Login", "br-feature-jira-12-add-login"), ("--x--", "br-x")],
)
def test_branch_slug(ref, expected):
    assert env_name(None, ref) == expected


def test_empty_inputs_rejected():
    with pytest.raises(ValueError):
        env_name(None, "///")


def test_long_branch_names_are_cut_and_disambiguated():
    a = env_name(None, "feature/" + "a" * 80 + "-one")
    b = env_name(None, "feature/" + "a" * 80 + "-two")
    assert a != b
    for name in (a, b):
        assert len(name) <= MAX_LEN
        assert DNS1123.fullmatch(name)
