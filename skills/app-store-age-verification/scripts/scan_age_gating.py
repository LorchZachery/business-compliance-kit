#!/usr/bin/env python3
"""Scan an app repo for age gating, age-signal API usage, minimum OS/SDK versions and risky birthday handling.

Finds: platforms (iOS, Android, React Native/Expo, Flutter); deployment targets and min/target SDK;
Apple Declared Age Range / PermissionKit / Google Play Age Signals usage (including removed APIs);
birthday pickers, pre-filled birthdays, "are you 18" gates, age fields in schemas/migrations;
category hints (dating, gambling, chat, UGC, mature, kids, social). Every finding has file:line.

Python 3 standard library only. Read-only: it never changes the repo.

Examples:
  python3 scan_age_gating.py /path/to/app
  python3 scan_age_gating.py /path/to/app --format json > scan.json
"""
import argparse
import json
import os
import re
import sys

SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "Pods", "Carthage", "DerivedData", "build", ".build",
             ".gradle", ".dart_tool", ".pub-cache", "vendor", "dist", ".next", ".expo", "venv", ".venv",
             "__pycache__", ".idea", ".swiftpm", "coverage", ".yarn", "target", ".cxx", ".turbo", ".parcel-cache",
             ".svelte-kit", ".nuxt", ".output", ".cache", "intermediates", "generated", "xcuserdata",
             ".fvm", ".symlinks", "ephemeral"}
SKIP_FILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "Podfile.lock", "pubspec.lock",
              "Package.resolved", "gradle.lockfile", "Cargo.lock", "composer.lock"}
CODE_EXTS = {".swift", ".m", ".mm", ".h", ".kt", ".kts", ".java", ".gradle", ".js", ".jsx", ".ts", ".tsx",
             ".mjs", ".cjs", ".dart", ".py", ".rb", ".go", ".php", ".cs", ".sql", ".prisma", ".graphql", ".gql",
             ".json", ".yaml", ".yml", ".toml", ".xml", ".plist", ".entitlements", ".pbxproj", ".xcconfig",
             ".html", ".vue", ".svelte", ".strings", ".arb", ".properties"}
SCHEMA_EXTS = {".sql", ".prisma", ".graphql", ".gql"}
SCHEMA_PATH = re.compile(r"(?<![a-z])(migrations?|schemas?|models|entit(?:y|ies))(?![a-z])")
MAX_BYTES = 1_000_000

# (kind, pattern, note). Each line is tested against every rule.
SIGNAL_RULES = [
    ("apple_age_signal", r"import\s+DeclaredAgeRange|\brequestAgeRange\b|\bAgeRangeService\b|\bisEligibleForAgeFeatures\b|\brequiredRegulatoryFeatures\b",
     "Apple Declared Age Range API"),
    ("apple_entitlement", r"com\.apple\.developer\.declared-age-range", "Declared Age Range entitlement"),
    ("apple_significant_change", r"\bSignificantAppUpdateTopic\b|\bAskCenter\b|showSignificantUpdateAcknowledg", "Significant-change consent / acknowledgment (PermissionKit / Declared Age Range)"),
    ("apple_rating_or_revocation", r"\bageRatingCode\b|RESCIND_CONSENT", "Age rating change check or consent-revocation handling"),
    ("deprecated_apple_api", r"\.(paymentChecked|governmentIDChecked|checkedByOtherMethod|guardianPaymentChecked|guardianGovernmentIDChecked|guardianCheckedByOtherMethod)\b|\bsignificantAppChangeApprovalRequired\b",
     "Deprecated: iOS 26.5 returns .confirmed instead; use requiredRegulatoryFeatures instead of significantAppChangeApprovalRequired"),
    ("google_age_signal", r"\bAgeSignalsManagerFactory\b|\bcheckAgeSignals\b|\brequestAgeSignalsAccess\b|\bgetApplicableAgeFeatures\b|\bFakeAgeSignalsManager\b",
     "Google Play Age Signals API"),
    ("deprecated_google_api", r"\buserStatus\(\)|\bAgeSignalsVerificationStatus\b|\bmostRecentApprovalDate\(\)",
     "Removed after Play Age Signals 0.0.3; migrate to 0.0.6 (ageRangeSource, significantChangeStatus)"),
    ("cross_platform_age_package", r"\bexpo-age-range\b|react-native-play-age-range-declaration|react-native-age-signals|\bage_range_signals\b|\brequestAgeRangeAsync\b",
     "Cross-platform age-signal package"),
    ("age_gate", r"(?i)\bare you (at least |over )?(13|16|18|21)\b|\bi am (at least |over )?(18|21)\b|\bi'm (at least |over )?(18|21)\b|\b(age_?gate|is_?adult|is_?minor|minimum_?age|min_?age)\b|\b(over|under) (13|18)\b|\b(18|21)\+",
     "Age gate / age check"),
]
BIRTH = re.compile(r"(?i)(birth_?day|birth_?date|date_?of_?birth|\bdob\b)")
# shortcut: only a date given as the initial value on the same line (`=`, `useState(`, `mutableStateOf(`, SQL DEFAULT,
# initialDate) counts; a default set on another line is missed. Ranges like `in: ...Date.now` and test data are not defaults.
DEFAULT_DATE = re.compile(r"(?:[^=!<>]=(?![=>])|\b(?:useState|mutableStateOf)(?:<[^>]*>)?\(|\bDEFAULT\s+)\s*(?:new\s+)?"
                          r"(?:Date\(\s*\)|Date\.now\b|\.now\b|(?:System\.)?currentTimeMillis\(\)|DateTime\.now\(\)|LocalDate\.now\(\)|Calendar\.getInstance\(\)"
                          r"|(?:Date|DateTime)\(\s*[\"']?(?:19|20)\d\d|LocalDate\.of\(\s*(?:19|20)\d\d|Date\(timeIntervalSince1970|[\"'](?:19|20)\d\d-\d\d-\d\d[\"'])"
                          r"|initialDate\s*[:=]\s*(?!null)", re.I)
PREFILLED_PICKER = re.compile(r"initialSelectedDateMillis\s*=\s*(?!null)|initialDate\s*:\s*DateTime\.now\(\)")
AGE_FIELD = re.compile(r"(?i)\b(birth_?date|birth_?day|date_?of_?birth|dob|age)\b")

CATEGORY_RULES = {
    "dating": r"(?i)\b(dating|matchmaking)\b",
    "gambling": r"(?i)\b(casino|slot machine|poker|blackjack|roulette|sportsbook|sports betting|wager\w*|place.?bet)\b",
    "chat": r"(?i)\bchat(room|view|screen|message|_room|s)?\b|direct.?message|\bsendMessage\b|\bmessaging\b",
    "ugc": r"(?i)\b(upload_?(photo|video|image|post)|create_?post|user.?generated|report_?content|block_?user)\b",
    "mature": r"(?i)\b(nsfw|explicit content|adult content|mature content)\b",
    "kids": r"(?i)\b(coppa|kids.?mode|parental.?gate|family.?link|kids category)\b",
    "social": r"(?i)\b(followers|friend_?request|news_?feed)\b",
}

VERSION_RULES = [
    ("ios", "IPHONEOS_DEPLOYMENT_TARGET", re.compile(r"IPHONEOS_DEPLOYMENT_TARGET\s*=\s*\"?([\d.]+)")),
    ("ios", "Package.swift .iOS", re.compile(r"\.iOS\(\s*(?:\.v(\d+)(?:_(\d+))?|\"([\d.]+)\")\s*\)")),
    ("ios", "Podfile platform :ios", re.compile(r"platform\s+:ios\s*,\s*['\"]([\d.]+)['\"]")),
    ("ios", "Expo deploymentTarget", re.compile(r"""\bdeploymentTarget['"]?\s*:\s*['"]([\d.]+)['"]""")),
    ("android", "minSdk", re.compile(r'\bminSdk(?:Version)?"?\s*[=:(\s]\s*["\']?([\w.]+)')),
    ("android", "targetSdk", re.compile(r'\btargetSdk(?:Version)?"?\s*[=:(\s]\s*["\']?([\w.]+)')),
    ("android", "compileSdk", re.compile(r'\bcompileSdk(?:Version)?"?\s*[=:(\s]\s*["\']?([\w.]+)')),
    ("android", "play age-signals", re.compile(r"com\.google\.android\.play:age-signals:([\w.\-]+)")),
    ("android", "play age-signals", re.compile(r"module\s*=\s*\"com\.google\.android\.play:age-signals\"\s*,\s*version\s*=\s*\"([\w.\-]+)\"")),
    ("android", "play age-signals", re.compile(r"module\s*=\s*\"com\.google\.android\.play:age-signals\"\s*,\s*version\.ref\s*=\s*\"([\w.\-]+)\"")),
]
# Android SDK levels are only read from build and config files, never from app source or comments.
ANDROID_BUILD_FILE = re.compile(r"(\.gradle(\.kts)?|\.toml|\.properties|AndroidManifest\.xml|^app\.(json|config\.[jt]s))$")
COMMENT_LINE = re.compile(r"^\s*(//|/?\*|#|<!--)")
CATEGORY_RE = {k: re.compile(v) for k, v in CATEGORY_RULES.items()}
SIGNAL_RE = [(k, re.compile(p), n) for k, p, n in SIGNAL_RULES]


def iter_files(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".xcassets"))
        for name in sorted(filenames):
            if name in SKIP_FILES or os.path.islink(os.path.join(dirpath, name)) or name.endswith(".min.js"):
                continue
            yield os.path.join(dirpath, name)


def read_text(path):
    try:
        size = os.path.getsize(path) if os.path.isfile(path) else None
        if size is None or size > (50 * MAX_BYTES if path.endswith("project.pbxproj") else MAX_BYTES):
            return None
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return None
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):  # UTF-16 with BOM, common for Localizable.strings
        return data.decode("utf-16", errors="replace")
    if b"\0" in data[:2048]:
        return None
    return data.decode("utf-8-sig", errors="replace")


def version_tuple(v):
    parts = re.findall(r"\d+", v or "")
    return tuple(int(p) for p in parts) if parts else None


def detect_platforms(rel, name, text, platforms, deps):
    if name in ("project.pbxproj", "Podfile") or name.endswith(".entitlements") or \
            (name == "Package.swift" and ".iOS" in text) or \
            (name.endswith(".swift") and re.search(r"(?m)^\s*import\s+(UIKit|SwiftUI)\b", text)) or \
            (name == "Info.plist" and "UIApplication" in text):
        platforms.add("ios")
    if name == "AndroidManifest.xml" or (name in ("build.gradle", "build.gradle.kts") and re.search(r"(?m)^\s*android\s*\{", text)):
        platforms.add("android")
    if name == "package.json":
        try:
            pkg = json.loads(text)
        except (ValueError, RecursionError):
            return
        if not isinstance(pkg, dict):
            return
        all_deps = {}
        for key in ("dependencies", "devDependencies"):
            if isinstance(pkg.get(key), dict):
                all_deps.update(pkg[key])
        if "react-native" in all_deps:
            platforms.add("react-native")
        if "expo" in all_deps:
            platforms.add("expo")
        for dep in ("react-native", "expo", "expo-age-range", "react-native-play-age-range-declaration", "react-native-age-signals"):
            if dep in all_deps:
                deps.append({"name": dep, "version": all_deps[dep], "file": rel})
    if name == "pubspec.yaml" and re.search(r"(?m)^\s*sdk:\s*flutter\b", text):
        platforms.add("flutter")
        m = re.search(r"(?m)^\s*age_range_signals:\s*(\S+)", text)
        if m:
            deps.append({"name": "age_range_signals", "version": m.group(1), "file": rel})


def scan(repo, max_per_kind=25):
    root = os.path.abspath(repo)
    platforms, deps, versions, findings = set(), [], [], []
    categories = {k: {"count": 0, "examples": []} for k in CATEGORY_RULES}
    privacy = []
    scanned = 0
    for path in iter_files(root):
        rel = os.path.relpath(path, root)
        name = os.path.basename(path)
        ext = os.path.splitext(name)[1].lower()
        if "privacy" in name.lower() and ext in (".md", ".html", ".txt"):
            privacy.append({"kind": "privacy_file", "file": rel, "line": 1, "text": name, "note": "Privacy policy"})
        if ext not in CODE_EXTS and name not in ("Podfile",):
            continue
        text = read_text(path)
        if text is None:
            continue
        scanned += 1
        detect_platforms(rel, name, text, platforms, deps)
        is_schema = ext in SCHEMA_EXTS or SCHEMA_PATH.search(rel.lower())
        for lineno, line in enumerate(text.splitlines(), 1):
            if len(line) > 2000:
                continue
            snippet = line.strip()[:160]

            def add(kind, note):
                findings.append({"kind": kind, "file": rel, "line": lineno, "text": snippet, "note": note})

            for platform, setting, rx in VERSION_RULES:
                if COMMENT_LINE.match(line) or (setting.endswith("Sdk") and not ANDROID_BUILD_FILE.search(name)):
                    continue
                m = rx.search(line)
                if m:
                    value = ".".join(g for g in m.groups() if g) if setting == "Package.swift .iOS" else m.group(1)
                    if "version.ref" in m.group(0):
                        ref = re.search(r"(?m)^\s*" + re.escape(value) + r"\s*=\s*[\"']([\w.\-]+)[\"']", text)
                        value = ref.group(1) if ref else value
                    versions.append({"platform": platform, "setting": setting, "value": value, "file": rel, "line": lineno})
            for kind, rx, note in SIGNAL_RE:
                if rx.search(line) and not COMMENT_LINE.match(line):  # a mention in a comment is not API use
                    add(kind, note)
            if BIRTH.search(line) and DEFAULT_DATE.search(line):
                add("default_birthday", "Birthday appears pre-filled or defaulted; start empty so users must choose")
            elif is_schema and AGE_FIELD.search(line) and not COMMENT_LINE.match(line):
                add("age_field_schema", "Age or birthdate stored in a schema/migration/model")
            elif BIRTH.search(line):
                add("birthdate_input", "Birthdate handling")
            elif PREFILLED_PICKER.search(line):
                add("prefilled_date_picker", "Date picker starts with a value; if it collects a birthday, start empty")
            if "privacy" in line.lower() and re.search(r"https?://\S*privacy", line, re.I):
                privacy.append({"kind": "privacy_url", "file": rel, "line": lineno, "text": snippet, "note": "Privacy policy URL"})
            for cat, rx in CATEGORY_RE.items():
                if rx.search(line):
                    c = categories[cat]
                    c["count"] += 1
                    if len(c["examples"]) < 3:
                        c["examples"].append("%s:%d" % (rel, lineno))
    findings += privacy
    result = {
        "repo": repo,
        "scanned_files": scanned,
        "platforms": sorted(platforms),
        "versions": versions,
        "dependencies": deps,
        "findings": findings,
        "category_hints": {k: v for k, v in categories.items() if v["count"]},
    }
    result["hints"] = make_hints(result)
    result["findings"] = cap(findings, max_per_kind)
    return result


def cap(findings, max_per_kind):
    seen, out = {}, []
    for f in findings:
        seen[f["kind"]] = seen.get(f["kind"], 0) + 1
        if seen[f["kind"]] <= max_per_kind:
            out.append(f)
    return out


def make_hints(r):
    kinds = {}
    for f in r["findings"]:
        kinds.setdefault(f["kind"], []).append("%s:%d" % (f["file"], f["line"]))
    vers = {}
    for v in r["versions"]:
        vers.setdefault(v["setting"], []).append(v)
    plats = set(r["platforms"])
    hints = []

    def hint(priority, text, evidence=()):
        hints.append({"priority": priority, "text": text, "evidence": list(evidence)[:5]})

    ios = plats & {"ios", "react-native", "expo", "flutter"}
    android = plats & {"android", "react-native", "expo", "flutter"}
    if "default_birthday" in kinds:
        hint("must", "Birthday is pre-filled or defaulted. A default date lets users tap through as an adult; start the picker empty.", kinds["default_birthday"])
    for k, msg in (("deprecated_google_api", "Uses Play Age Signals fields removed after 0.0.3 (userStatus etc.). Upgrade to 0.0.6 and read ageLower/ageUpper/ageRangeSource/significantChangeStatus."),
                   ("deprecated_apple_api", "Uses deprecated Declared Age Range values. Handle .confirmed (iOS 26.5) and use requiredRegulatoryFeatures.")):
        if k in kinds:
            hint("must", msg, kinds[k])
    if ios and "apple_age_signal" not in kinds and "cross_platform_age_package" not in kinds:
        hint("must", "No Apple Declared Age Range usage found. Texas requires using store age data now; Utah, Louisiana and Alabama follow in 2027.")
    if android and "google_age_signal" not in kinds and "cross_platform_age_package" not in kinds:
        hint("must", "No Google Play Age Signals usage found.")
    callers = kinds.get("apple_age_signal", []) + (kinds.get("cross_platform_age_package", []) if ios else [])
    if callers and "apple_entitlement" not in kinds:
        hint("must", "Declared Age Range is called but the com.apple.developer.declared-age-range entitlement was not found; requests will fail.", callers)
    if ios and "apple_significant_change" not in kinds:
        hint("should", "No significant-change handling found (PermissionKit SignificantAppUpdateTopic / showSignificantUpdateAcknowledgment). Needed before shipping a significant change to Texas minors.")
    if ios and "apple_rating_or_revocation" not in kinds:
        hint("should", "No RESCIND_CONSENT (App Store Server Notifications) or AppStore.ageRatingCode handling found.")
    # The app's own target first; a Swift package's minimum (often a dependency) last.
    for v in vers.get("Expo deploymentTarget", []) + vers.get("Podfile platform :ios", []) + vers.get("IPHONEOS_DEPLOYMENT_TARGET", []) + vers.get("Package.swift .iOS", []):
        t = version_tuple(v["value"])
        if t and t < (26,):
            hint("should", "iOS deployment target %s is below 26: wrap Declared Age Range in `if #available(iOS 26.0, *)` (26.2+ for eligibility, 26.4+ for regulatory features) and keep a fallback gate." % v["value"],
                 ["%s:%d" % (v["file"], v["line"])])
            break
    for v in vers.get("minSdk", []):
        t = version_tuple(v["value"])
        if t and t < (24,):
            hint("should", "minSdk %s is below 24; the age-signals 0.0.6 AAR declares minSdkVersion 24, so the manifest merge fails. Raise minSdk to 24." % v["value"], ["%s:%d" % (v["file"], v["line"])])
            break
    for v in vers.get("play age-signals", []):
        t = version_tuple(v["value"])
        if t and t < (0, 0, 4):
            hint("must", "com.google.android.play:age-signals:%s is older than 0.0.4; current is 0.0.6 (verify)." % v["value"], ["%s:%d" % (v["file"], v["line"])])
    if "expo-age-range" in {d["name"] for d in r["dependencies"]}:
        hint("should", "expo-age-range returns lowerBound 18 on iOS below 26 and on web. Check Platform/OS version before trusting an adult result.")
    if "age_field_schema" in kinds:
        hint("should", "Age or birthdate stored in a data model (server or device). Prefer storing only the age bracket, its source and check time.", kinds["age_field_schema"])
    if "birthdate_input" in kinds and "apple_age_signal" not in kinds and "google_age_signal" not in kinds and "cross_platform_age_package" not in kinds:
        hint("should", "Self-declared birthday is the only age check found. Use it only as a fallback when no platform signal is available.", kinds["birthdate_input"])
    adult = [c for c in ("dating", "gambling") if c in r["category_hints"]]
    if "mature" in r["category_hints"] and not adult:
        hint("should", "Code mentions mature content. If that content is the app's main purpose it may need an 18+ rating; if it is filtered or labeled user content, rate the app for its general audience. Confirm the store age rating and run applicability.py with the matching --audience.",
             r["category_hints"]["mature"]["examples"])
    if adult:
        adult += ["mature"] if "mature" in r["category_hints"] else []
        hint("should", "Code mentions %s: likely an 18+ app. Run applicability.py with --audience adults_only and confirm the store age rating." % ", ".join(adult),
             [e for c in adult for e in r["category_hints"][c]["examples"]])
    if not any(f["kind"].startswith("privacy") for f in r["findings"]):
        hint("nice", "No privacy policy file or URL found in the repo. Make sure the hosted policy mentions age data.")
    order = {"must": 0, "should": 1, "nice": 2}
    return sorted(hints, key=lambda h: order[h["priority"]])


def to_markdown(r):
    out = ["# Age-gating scan", "", "Repo: `%s` (%d files scanned)" % (r["repo"], r["scanned_files"]), "",
           "Platforms: %s" % (", ".join(r["platforms"]) or "none detected"), ""]
    if r["versions"] or r["dependencies"]:
        out += ["| Platform | Setting | Value | Where |", "|---|---|---|---|"]
        out += ["| %s | %s | %s | %s:%d |" % (v["platform"], v["setting"], v["value"], v["file"], v["line"]) for v in r["versions"]]
        out += ["| package | %s | %s | %s |" % (d["name"], d["version"], d["file"]) for d in r["dependencies"]]
        out.append("")
    if r["hints"]:
        out += ["## Suggested priorities", ""]
        for h in r["hints"]:
            ev = (" (" + ", ".join(h["evidence"]) + ")") if h["evidence"] else ""
            out.append("- **%s**: %s%s" % (h["priority"].upper(), h["text"], ev))
        out.append("")
    by_kind = {}
    for f in r["findings"]:
        by_kind.setdefault(f["kind"], []).append(f)
    if by_kind:
        out += ["## Findings", ""]
        for kind, items in by_kind.items():
            out += ["### %s (%s)" % (kind, items[0]["note"]), ""]
            out += ["- `%s:%d` %s" % (f["file"], f["line"], f["text"].replace("`", "'")) for f in items]
            out.append("")
    if r["category_hints"]:
        out += ["## App category hints", "", "| Category | Matches | Examples |", "|---|---|---|"]
        out += ["| %s | %d | %s |" % (k, v["count"], ", ".join(v["examples"])) for k, v in r["category_hints"].items()]
        out.append("")
    out.append("_Pattern matching only: confirm each finding by reading the code._")
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description="Scan an app repo for age gates, age-signal APIs, min OS/SDK versions and birthday handling.")
    p.add_argument("repo", help="Path to the app repository")
    p.add_argument("--format", choices=("markdown", "json"), default="markdown")
    p.add_argument("--max-per-kind", type=int, default=25, help="Max findings listed per kind (default 25)")
    args = p.parse_args(argv)
    if not os.path.isdir(args.repo):
        p.error("not a directory: %s" % args.repo)
    result = scan(args.repo, args.max_per_kind)
    print(json.dumps(result, indent=2) if args.format == "json" else to_markdown(result))
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
