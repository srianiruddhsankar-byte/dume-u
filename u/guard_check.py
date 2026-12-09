"""CI check (step 19): fail any U pull request that touches a protected path.

Run with ``python -m u.guard_check --base <base ref>``. It only judges branches
that start with ``u/`` (U's own branches); other PRs pass straight through.
"""

import argparse
import os
import subprocess
import sys

from u.safety import U_BRANCH_PREFIX, blocked_paths


def changed_files(base: str) -> list[str]:
    out = subprocess.run(
        ["git", "diff", "--name-only", f"{base}...HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [line for line in out.splitlines() if line.strip()]


def check(branch: str, files: list[str]) -> tuple[bool, str]:
    if not branch.startswith(U_BRANCH_PREFIX):
        return True, f"Not a U branch ({branch or 'unknown'}); nothing to check."
    blocked = blocked_paths(files)
    if blocked:
        return False, "U touched protected paths: " + ", ".join(blocked)
    return True, f"U branch {branch} touches no protected paths."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="Base ref, e.g. origin/main")
    parser.add_argument("--branch", default=os.environ.get("GITHUB_HEAD_REF", ""))
    args = parser.parse_args(argv)
    ok, message = check(args.branch, changed_files(args.base) if args.branch.startswith(U_BRANCH_PREFIX) else [])
    print(message)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
