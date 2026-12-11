"""Record how long each environment phase took and render a summary table."""

import json
import re
import time
from pathlib import Path

_COUNT = re.compile(r"(\d+) (passed|failed|skipped|xfailed|xpassed|errors?|deselected)")


def add(path: str | Path, phase: str, start: float, end: float | None = None) -> float:
    seconds = round((end if end is not None else time.time()) - start, 2)
    if seconds < 0:
        raise ValueError(f"phase {phase!r} ends before it starts")
    with Path(path).open("a", encoding="utf-8") as f:
        f.write(json.dumps({"phase": phase, "seconds": seconds}) + "\n")
    return seconds


def load(path: str | Path) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def pytest_counts(log: str) -> dict[str, int]:
    """Counts from the last pytest summary line, e.g. '24 passed, 6 skipped, 1 xfailed in 0.91s'."""
    lines = [ln for ln in log.splitlines() if _COUNT.search(ln) and re.search(r" in [\d.]+s", ln)]
    if not lines:
        return {}
    counts: dict[str, int] = {}
    for n, kind in _COUNT.findall(lines[-1]):
        counts["errors" if kind == "error" else kind] = int(n)
    return counts


def summary_markdown(records: list[dict], counts: dict[str, int], namespace: str = "") -> str:
    out = [
        "### Ephemeral environment" + (f" `{namespace}`" if namespace else ""),
        "",
        "| Phase | Seconds |",
        "|---|---:|",
    ]
    out += [f"| {r['phase']} | {r['seconds']:.1f} |" for r in records]
    out.append(f"| **total** | **{sum(r['seconds'] for r in records):.1f}** |")
    if counts:
        out += ["", "In-cluster tests: " + ", ".join(f"{v} {k}" for k, v in counts.items())]
    return "\n".join(out) + "\n"
