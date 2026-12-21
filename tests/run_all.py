#!/usr/bin/env python3
"""Run every part's tests, unchanged, plus the kit's own packaging tests.

Each part's tests expect their own repo layout (skills/<name>/, tests/, README.md, .claude-plugin/). For each part
this builds that layout in a temporary folder from the kit's skills/<name>, tests/<name> and parts/<name>, runs
`python3 -m unittest discover` there, and reports the totals.

  python3 tests/run_all.py              all parts
  python3 tests/run_all.py talk-to-a-human 1099-contractor-sorter
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)


def parts():
    with open(os.path.join(KIT, "PARTS.json")) as fh:
        return list(json.load(fh))


def run_part(part):
    tmp = tempfile.mkdtemp(prefix=f"kit-{part}-")
    try:
        root = os.path.join(tmp, part)
        os.makedirs(os.path.join(root, "skills"))
        shutil.copytree(os.path.join(KIT, "skills", part), os.path.join(root, "skills", part))
        shutil.copytree(os.path.join(HERE, part), os.path.join(root, "tests"))
        shutil.copytree(os.path.join(KIT, "parts", part, ".claude-plugin"), os.path.join(root, ".claude-plugin"))
        shutil.copy2(os.path.join(KIT, "parts", part, "README.md"), os.path.join(root, "README.md"))
        r = subprocess.run([sys.executable, "-W", "ignore", "-m", "unittest", "discover", "-s", "tests"],
                           cwd=root, capture_output=True, text=True)
        out = r.stdout + r.stderr
        ran = re.search(r"Ran (\d+) test", out)
        return r.returncode == 0, int(ran.group(1)) if ran else 0, out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    names = (argv if argv is not None else sys.argv[1:]) or parts()
    total, bad = 0, []
    for p in names:
        ok, n, out = run_part(p)
        total += n
        print(f"{'ok  ' if ok else 'FAIL'} {p}: {n} tests")
        if not ok:
            bad.append(p)
            print(out[-3000:])
    kit = subprocess.run([sys.executable, "-W", "ignore", "-m", "unittest", "test_kit"], cwd=HERE,
                         capture_output=True, text=True)
    m = re.search(r"Ran (\d+) test", kit.stdout + kit.stderr)
    print(f"{'ok  ' if kit.returncode == 0 else 'FAIL'} kit packaging: {m.group(1) if m else 0} tests")
    if kit.returncode:
        bad.append("kit")
        print((kit.stdout + kit.stderr)[-3000:])
    print(f"{total + (int(m.group(1)) if m else 0)} tests, " + ("all passed" if not bad else "failed: " + ", ".join(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
