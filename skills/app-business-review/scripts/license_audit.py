#!/usr/bin/env python3
"""Audit open-source licenses of an app's dependencies and flag risky ones.

Usage:
  python3 license_audit.py <repo>          readable markdown
  python3 license_audit.py <repo> --json   machine-readable JSON

Reads licenses from what is on disk, offline:
  npm        package-lock.json "license" fields, else node_modules/<pkg>/package.json
             (pnpm: also node_modules/.pnpm/*/node_modules/<pkg>/package.json)
  Python     *.dist-info/METADATA in virtualenvs / site-packages
  CocoaPods  Pods/Target Support Files/*/*acknowledgements.plist
Gradle, Flutter (pub) and Swift Package Manager do not record licenses in files. They, and any
dependency that is not installed (not in node_modules, a virtualenv or Pods/), are listed as
"not checked" so the report can say so.

Flags AGPL, GPL, LGPL, SSPL, BUSL, Elastic, Commons Clause, non-commercial and unknown
licenses. Dev-only packages are downgraded because they do not ship, and so are GPL/LGPL Python
packages (Python runs on your server; GPL applies when you distribute code). Standard library only.
"""
import argparse
import glob
import json
import os
import plistlib
import re
import sys
from email.parser import HeaderParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scan_app import md_table, norm, regular_file, scan  # noqa: E402

PERMISSIVE = re.compile(r"\b(MIT|ISC|BSD|APACHE|0BSD|UNLICENSE|CC0|ZLIB|PYTHON|PSF|BLUEOAK|WTFPL|X11|BSL-1\.0|BOOST|HPND|PUBLIC DOMAIN)\b")
RULES = [  # (pattern, severity, why) checked in order on the upper-cased license string
    (r"AGPL|AFFERO", "high", "Network copyleft: serving it from your backend can oblige you to publish your source."),
    (r"SSPL|SERVER SIDE PUBLIC", "high", "SSPL: offering it as a service can oblige you to publish your whole service stack."),
    (r"BUSL|BSL-1\.1|BUSINESS SOURCE", "high", "Source-available, not open source: production or commercial use may be restricted."),
    (r"ELASTIC|ELV2|COMMONS CLAUSE|POLYFORM|SUSTAINABLE USE", "high", "Source-available terms restrict commercial or hosted use."),
    (r"\bNC\b|NON-?COMMERCIAL|CC-BY-NC", "high", "Non-commercial license: you cannot use it in a paid product."),
    (r"LGPL|LESSER GENERAL", "medium", "Weak copyleft: users must be able to relink; static linking (normal on iOS) needs care."),
    (r"GPL|GENERAL PUBLIC LICENSE", "high", "Strong copyleft: shipping it can oblige you to release your app's source under GPL; widely seen as incompatible with App Store terms."),
    (r"MPL|MOZILLA|EPL|ECLIPSE|CDDL|EUPL|OSL", "low", "File-level copyleft: changes to its files must stay open. Usually fine."),
    (r"CC-BY-SA|SHAREALIKE", "medium", "Share-alike: derived content must use the same license."),
    (r"SEE LICENSE|CUSTOM|PROPRIETARY|UNLICENSED|COPYRIGHT", "medium", "Custom or proprietary terms: read them before shipping."),
]
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "ok": 3}


def top_level(s, op):
    """Split an SPDX expression on op (" OR " / " AND ") outside parentheses."""
    parts, depth, start = [], 0, 0
    for i, ch in enumerate(s):
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if depth == 0 and s.startswith(op, i):
            parts.append(s[start:i])
            start = i + len(op)
    return parts + [s[start:]]


def classify(lic):
    s = (license_text(lic) or "").strip().upper()
    if not s or s in ("UNKNOWN", "NONE", "NOASSERTION"):
        return "medium", "No license found: you have no right to use it until you know the terms."
    # OR: you may pick the friendliest option; AND: every part applies, so the strictest counts
    for op, pick in ((" OR ", max), (" AND ", min)):
        parts = top_level(s, op)
        if len(parts) > 1:
            return pick((classify(p) for p in parts), key=lambda c: SEVERITY_ORDER[c[0]])
    if s.startswith("(") and s.endswith(")"):
        return classify(s[1:-1])
    if re.search(r"BSL-1\.0|BOOST", s):
        return "ok", ""
    for pat, sev, why in RULES:
        if re.search(pat, s):
            return sev, why
    if PERMISSIVE.search(s):
        return "ok", ""
    return "low", "Uncommon license: read it."


def license_text(lic):
    """A license value as one SPDX-like string: lists (["MIT", "Apache-2.0"]) and {"type": ...} objects too."""
    if isinstance(lic, dict):
        lic = lic.get("type") or lic.get("name")
    if isinstance(lic, (list, tuple)):
        parts = [license_text(x) for x in lic]
        lic = " OR ".join(p for p in parts if p) or None
    return None if lic is None else str(lic)


def license_field(meta):
    lic = meta.get("license")
    if isinstance(lic, (dict, list)):
        lic = license_text(lic)
    if not lic and isinstance(meta.get("licenses"), list):
        lic = " OR ".join(str(x.get("type", x)) if isinstance(x, dict) else str(x) for x in meta["licenses"])
    return lic


def load_json(path, notes):
    try:
        with open(path, encoding="utf-8-sig", errors="ignore") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError) as e:  # e.g. merge-conflict markers in package-lock.json
        notes.append("could not parse %s: %s" % (path, e))
        return {}


def walk(root, skip=(".git",)):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip]
        yield dirpath, dirnames, filenames


def installed_node_modules(project_dir, root, notes):
    out, seen, top = [], set(), os.path.join(project_dir, "node_modules")
    # pnpm links only direct dependencies at the top; the rest live in node_modules/.pnpm/<pkg>@<version>/node_modules/
    dirs = [top] + sorted(glob.glob(os.path.join(top, ".pnpm", "*", "node_modules")))
    for nm, entry in [(nm, e) for nm in dirs if os.path.isdir(nm) for e in sorted(os.listdir(nm))]:
        pkgs = [os.path.join(nm, entry, e) for e in sorted(os.listdir(os.path.join(nm, entry)))] if entry.startswith("@") else [os.path.join(nm, entry)]
        for pkg in pkgs:
            pj = os.path.join(pkg, "package.json")
            if regular_file(pj):
                meta = load_json(pj, notes)
                key = (meta.get("name", os.path.basename(pkg)), meta.get("version", ""))
                if key not in seen:  # pnpm links the same package from several places
                    seen.add(key)
                    out.append({"ecosystem": "npm", "name": key[0], "version": key[1],
                                "license": license_field(meta), "dev": False, "source": os.path.relpath(pj, root)})
    return out


def npm_packages(root, notes):
    out = []
    for dirpath, dirnames, filenames in walk(root, (".git", "node_modules", "Pods", ".venv", "venv")):
        lock = os.path.join(dirpath, "package-lock.json")
        packages = (load_json(lock, notes).get("packages") or {}) if regular_file(lock) else {}
        for path, meta in packages.items():
            if "node_modules/" not in path or meta.get("link"):
                continue  # the project itself, or one of its own workspace packages
            lic = license_field(meta)
            pj = os.path.join(dirpath, path, "package.json")
            if lic is None and regular_file(pj):
                lic = license_field(load_json(pj, notes))
            out.append({"ecosystem": "npm", "name": path.split("node_modules/")[-1], "version": meta.get("version", ""),
                        "license": lic, "dev": bool(meta.get("dev")), "source": os.path.relpath(lock, root)})
        if not packages and "package.json" in filenames:  # no v2+ lockfile: read what is installed
            out += installed_node_modules(dirpath, root, notes)
    return out


def python_packages(root):
    out = []
    for dirpath, dirnames, filenames in walk(root, (".git", "node_modules", "Pods")):
        if dirpath.endswith(".dist-info") and regular_file(os.path.join(dirpath, "METADATA")):
            with open(os.path.join(dirpath, "METADATA"), encoding="utf-8", errors="ignore") as f:
                msg = HeaderParser().parse(f)
            lic = msg.get("License-Expression")
            if not lic:
                classifiers = [c.split("::")[-1].strip() for c in msg.get_all("Classifier") or [] if c.startswith("License ::") and c.count("::") >= 2]
                raw = (msg.get("License") or "").strip()  # sometimes the whole license text: its first line names it
                lic = " OR ".join(classifiers) or raw.split("\n")[0][:80]
            out.append({"ecosystem": "pypi", "name": msg.get("Name", os.path.basename(dirpath)), "version": msg.get("Version", ""),
                        "license": lic, "dev": False, "source": os.path.relpath(dirpath, root)})
    return out


def pod_packages(root, notes):
    out = []
    for dirpath, dirnames, filenames in walk(root, (".git", "node_modules")):
        for fn in filenames:
            if fn.endswith("acknowledgements.plist") and regular_file(os.path.join(dirpath, fn)):
                try:
                    with open(os.path.join(dirpath, fn), "rb") as f:
                        data = plistlib.load(f)
                except Exception as e:  # malformed plist
                    notes.append("could not parse %s: %s" % (os.path.join(dirpath, fn), e))
                    continue
                for item in data.get("PreferenceSpecifiers", [])[1:-1]:  # first = header, last = footer
                    out.append({"ecosystem": "cocoapods", "name": item.get("Title", "?"), "version": "",
                                "license": item.get("License"), "dev": False, "source": os.path.relpath(os.path.join(dirpath, fn), root)})
    return out


def audit(repo):
    if not os.path.isdir(repo):
        raise SystemExit("error: not a directory: " + repo)
    notes = []
    pkgs = npm_packages(repo, notes) + python_packages(repo) + pod_packages(repo, notes)
    for p in pkgs:
        sev, why = classify(p["license"])
        if p["dev"] and sev != "ok":
            sev, why = "low", "Dev-only (not shipped). " + why
        elif p["ecosystem"] == "pypi" and why.startswith(("Strong copyleft", "Weak copyleft")):
            sev, why = "low", "Server-side Python: GPL and LGPL apply when you distribute the code, not when you run it on your server. Check it only if you ship it to users."
        p["severity"], p["why"] = sev, why
    unchecked, have = {}, {(p["ecosystem"], norm(p["name"])) for p in pkgs}
    for d in scan(repo, deps_only=True)["dependencies"]:
        name = d["name"].split("/")[0] if d["ecosystem"] == "cocoapods" else d["name"]  # Firebase/Analytics is the Firebase pod
        if (d["ecosystem"], norm(name)) not in have:  # e.g. requirements.txt but no virtualenv, Podfile.lock but no Pods/
            unchecked.setdefault(d["ecosystem"], []).append(d["name"])
    counts = {}
    for p in pkgs:
        key = p["license"] or "UNKNOWN"
        counts[key] = counts.get(key, 0) + 1
    flagged = sorted((p for p in pkgs if p["severity"] != "ok"), key=lambda p: (SEVERITY_ORDER[p["severity"]], p["name"]))
    return {"repo": os.path.abspath(repo), "checked": len(pkgs), "license_counts": counts,
            "flagged": flagged, "not_checked": unchecked, "notes": notes}


def render(res):
    hint = {"gradle": "use a Gradle license-report plugin or check each library's repo",
            "pub": "check each package on pub.dev", "swiftpm": "check each package's LICENSE file"}
    lines = ["# License audit: " + os.path.basename(res["repo"].rstrip("/")), "",
             "Packages with a known license source: %d | Flagged: %d" % (res["checked"], len(res["flagged"])), "",
             "## Flagged", "",
             md_table(["Severity", "Package", "Version", "License", "Dev only", "Why"],
                      [[p["severity"], p["name"], p["version"], p["license"] or "(none)", "yes" if p["dev"] else "", p["why"]] for p in res["flagged"]]),
             "## License counts", "",
             md_table(["License", "Packages"], sorted(res["license_counts"].items(), key=lambda kv: -kv[1])[:20])]
    if res["not_checked"]:
        lines += ["## Not checked (no license data on disk)", ""]
        lines += ["- %s: %d packages (%s): %s" % (eco, len(n), hint.get(eco, "install dependencies and re-run"), ", ".join(sorted(n)[:10]) + (" ..." if len(n) > 10 else ""))
                  for eco, n in res["not_checked"].items()]
    if res["notes"]:
        lines += ["", "## Notes", ""] + ["- " + n for n in res["notes"]]
    if not res["checked"]:
        lines += ["", "No license data found. Install the project's dependencies with its package manager (npm, pip or CocoaPods) and re-run."]
    lines += ["", "Also check: an in-app open-source notices/acknowledgements screen (most licenses require attribution)."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo", help="path to the app's repository")
    ap.add_argument("--json", action="store_true", help="print JSON instead of markdown")
    args = ap.parse_args(argv)
    res = audit(args.repo)
    print(json.dumps(res, indent=2) if args.json else render(res))


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
