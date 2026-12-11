"""CLI: python -m envtools <name|namespace|reap|policy|timing|summary> ..."""

import argparse
import json
import sys
from pathlib import Path

from . import namespace, naming, policy, reaper, timings


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="envtools")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("name", help="print the namespace name for a PR or branch")
    s.add_argument("--pr", default="")
    s.add_argument("--ref", default="")

    s = sub.add_parser("namespace", help="print a Namespace manifest (JSON) for kubectl apply -f -")
    s.add_argument("name")
    s.add_argument("--pr", default="")
    s.add_argument("--sha", required=True)
    s.add_argument("--ttl-hours", type=float, default=6)

    s = sub.add_parser("reap", help="delete ephemeral namespaces past their TTL")
    s.add_argument("--kubectl", default="kubectl")
    s.add_argument("--dry-run", action="store_true")

    s = sub.add_parser("policy", help="check rendered manifests; exit 1 on violations")
    s.add_argument("manifests")

    s = sub.add_parser("timing", help="append a phase duration to a JSONL file")
    s.add_argument("file")
    s.add_argument("phase")
    s.add_argument("start", type=float, help="epoch seconds when the phase began")

    s = sub.add_parser("summary", help="markdown table of phases and in-cluster test counts")
    s.add_argument("file")
    s.add_argument("--test-log", default="")
    s.add_argument("--namespace", default="")
    s.add_argument("--require-passed", type=int, default=0, help="exit 1 if fewer tests passed")

    a = p.parse_args(argv)
    if a.cmd == "name":
        print(naming.env_name(a.pr or None, a.ref))
    elif a.cmd == "namespace":
        print(json.dumps(namespace.namespace_manifest(a.name, pr=a.pr, sha=a.sha, ttl_hours=a.ttl_hours)))
    elif a.cmd == "reap":
        victims = reaper.reap(a.kubectl, dry_run=a.dry_run)
        print(("would delete: " if a.dry_run else "deleted: ") + (", ".join(victims) or "nothing"))
    elif a.cmd == "policy":
        problems = policy.check_text(Path(a.manifests).read_text(encoding="utf-8"))
        for problem in problems:
            print(f"POLICY: {problem}")
        print(f"{len(problems)} policy violation(s)")
        return 1 if problems else 0
    elif a.cmd == "timing":
        print(f"{a.phase}: {timings.add(a.file, a.phase, a.start):.2f}s")
    elif a.cmd == "summary":
        log_path = Path(a.test_log) if a.test_log else None
        log = log_path.read_text(encoding="utf-8", errors="replace") if log_path and log_path.exists() else ""
        counts = timings.pytest_counts(log)
        sys.stdout.write(timings.summary_markdown(timings.load(a.file), counts, a.namespace))
        if counts.get("passed", 0) < a.require_passed:
            print(
                f"\nexpected at least {a.require_passed} passed tests, got {counts.get('passed', 0)}", file=sys.stderr
            )
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
