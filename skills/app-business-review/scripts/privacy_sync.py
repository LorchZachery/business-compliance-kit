#!/usr/bin/env python3
"""Check that the privacy policy, PrivacyInfo.xcprivacy, the App Store privacy label and the
Google Play Data safety form all agree with what the code actually collects.

Usage:
  python3 privacy_sync.py <repo>                              manifest checks + draft store answers
  python3 privacy_sync.py <repo> --policy privacy.md          also compare the policy text
  python3 privacy_sync.py <repo> --policy site/legal/ --json  a folder of .md/.mdx/.txt/.html files

If the policy only exists online, save the page as .html or .txt first and pass that file.
Prints mismatches in both directions (code -> documents, documents -> code), risky promises in
the policy to verify, and draft App Store label and Play Data safety answers.

Standard library only. Drafts are a starting point: check each SDK vendor's own
"App Store privacy details" / "Data safety" guide and confirm with the code.
"""
import argparse
import html
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scan_app import md_table, scan  # noqa: E402

POLICY_WORDS = {
    "name": ["name"], "email": ["email", "e-mail"], "phone": ["phone"],
    "date_of_birth": ["birth", "your age"], "user_id": ["identifier", "user id", "account"],
    "device_id": ["device id", "device identifier", "advertising id", "identifier"],
    "precise_location": ["location"], "coarse_location": ["location", "ip address"],
    "photos_videos": ["photo", "image", "video"], "audio": ["audio", "voice", "microphone", "recording"],
    "contacts": ["contacts", "address book"], "calendar": ["calendar"], "messages": ["message", "chat"],
    "user_content": ["content", "upload", "post"], "customer_support": ["support", "contact us"],
    "health": ["health"], "fitness": ["fitness", "exercise", "steps", "workout"],
    "sensitive_info": ["sensitive", "orientation", "religio", "ethnic", "political"],
    "payment_info": ["payment", "card"], "purchase_history": ["purchase", "transaction", "subscription"],
    "product_interaction": ["usage", "interact", "analytics"], "advertising_data": ["advertis"],
    "installed_apps": ["installed app", "other apps"],
    "files_docs": ["file", "document"], "crash_data": ["crash", "diagnostic", "error report"],
    "performance_data": ["performance", "diagnostic"],
}
# Data types distinctive enough that a policy mentioning them while the code shows no sign is worth a look.
DISTINCTIVE = ["precise_location", "photos_videos", "audio", "contacts", "calendar", "health", "fitness",
               "sensitive_info", "payment_info", "messages"]
NEVER = r"\bwe (do not|don't|never|will not|will never|won't) "
PROMISES = [  # one pattern per kind: a sentence can make several promises
    (NEVER + r"sell\b", "sell"),
    (NEVER + r"(share|rent|disclose)\b|\bno third[- ]part(y|ies)\b", "share"),
    (NEVER + r"track\b", "track"),
    (NEVER + r"collect\b", "collect"),
    (r"\b(anonymous|anonymi[sz]ed|de-identified)\b", "anon"),
    (r"\b(delete|erase|purge)d?\b[^.]{0,80}\b(within|after)\s+\d+\s+(hours?|days?|weeks?|months?)\b", "retention"),
    (r"\bend-to-end encrypt", "e2e"),
]


def merged(inv, field):
    """Several inventory types can map to one store type (e.g. two kinds of 'Other User Content'): merge them."""
    out = {}
    for dt, e in sorted(inv.items()):
        m = out.setdefault(e[field], dict(e, sources=[], apple_purposes=[], play_purposes=[], tracking=False,
                                          shared=False, first_party=False, confirmed=False))
        m["sources"] = m["sources"] + e["sources"]
        for k in ("apple_purposes", "play_purposes"):
            m[k] = sorted(set(m[k]) | set(e[k]))
        for k in ("tracking", "shared", "first_party", "confirmed"):
            m[k] = m[k] or e[k]
    return out


def label(e):
    """Apple label name; '(possible)' when only name matching in code found it."""
    return e["apple_label"] + ("" if e["confirmed"] else " (possible)")


def has_accounts(r):
    return bool(r["signals"]["account_deletion"] or r["signals"]["sign_in_with_apple"]) or any(s["category"] in ("auth", "backend") for s in r["sdks"].values())


def tracking_sdks(r):
    return [s["name"] for s in r["sdks"].values() if s["category"] == "ads_attribution"]


POLICY_ELEMENTS = [
    ("Legal entity name (e.g. 'Example LLC')", r"\b(llc|l\.l\.c|inc|ltd|corp|corporation|gmbh|pty)\b", "should", lambda r: True),
    ("Contact email or postal address", r"[\w.+-]+@[\w-]+\.[a-z]{2,}", "must", lambda r: True),
    ("Effective or last-updated date", r"effective|last updated|last modified|last revised", "should", lambda r: True),
    ("How to delete your account and data", r"delet\w*\s+(your|the|my)\s+(account|data|information)|account deletion|request (the )?deletion", "must", has_accounts),
    ("Children / minimum age statement", r"child|under (the age of )?1[3-8]|minimum age|coppa", "should", lambda r: True),
    ("User rights and how to use them", r"right to (access|know|delete|correct|opt)|you (may|can) (request|access|correct|delete)", "should", lambda r: True),
    ("Third parties / service providers", r"third[- ]part|service provider|processor|vendor|partner|we use \w+ to", "must", lambda r: bool(r["sdks"])),
    ("Data retention", r"retain|retention|keep your|stored for", "should", lambda r: True),
    ("Opt-out of sale/sharing (CCPA 'Do Not Sell or Share')", r"do not sell|do not share|opt[- ]out of (the )?(sale|sharing)|your privacy choices", "must", lambda r: bool(tracking_sdks(r))),
    ("Consumer health data notice (WA My Health My Data Act)", r"consumer health data|health data", "should", lambda r: bool({"health", "fitness"} & set(r["inventory"]))),
    ("AI / model provider disclosure", r"artificial intelligence|\bai\b|machine learning|language model|openai|anthropic|gemini", "should", lambda r: any(s["category"] == "llm_ai" for s in r["sdks"].values())),
]


def mentions(low, word, whole=False):
    """Match at a word start ("phone" is not "iphone"); whole=True also at a word end ("meta" is not "metadata")."""
    return re.search(r"\b" + re.escape(word) + (r"\b" if whole else ""), low)


def load_policy(paths):
    texts = []
    for p in paths:
        if os.path.isfile(p):
            with open(p, "rb") as fh:
                head = fh.read(2048)
            if head.startswith(b"%PDF") or b"\0" in head or p.lower().endswith((".pdf", ".docx", ".doc", ".pages")):
                raise SystemExit("error: %s is not a text file; save the policy as .txt, .md or .html "
                                 "(or paste its text) and try again" % p)
            files = [p]
        elif os.path.isdir(p):
            files = [os.path.join(d, f) for d, _, fs in os.walk(p) for f in sorted(fs)
                     if f.lower().endswith((".md", ".mdx", ".txt", ".html", ".htm"))]
            if not files:
                raise SystemExit("error: no .md/.mdx/.txt/.html files in " + p)
        else:
            raise SystemExit("error: policy path not found: " + p)
        for f in files:
            with open(f, encoding="utf-8", errors="ignore") as fh:
                raw = fh.read()
            if f.lower().endswith((".html", ".htm")):
                raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
                raw = html.unescape(re.sub(r"<[^>]+>", " ", raw))
            texts.append(raw)
    text = re.sub(r"\s+", " ", " ".join(texts)).replace("\u2019", "'").strip()  # curly apostrophe: don’t
    if len(text) < 200:  # no real policy is this short: usually a page that JavaScript fills in
        raise SystemExit("error: the policy text is only %d characters (a page built by JavaScript?). "
                         "Save the text a browser shows and pass that file." % len(text))
    return text


def finding(sev, area, title, evidence, fix):
    return {"severity": sev, "area": area, "finding": title, "evidence": evidence, "fix": fix}


def src_list(e, n=3):
    return "; ".join("%s (%s)" % (s["what"], s["evidence"]) for s in e["sources"][:n])


def check_manifest(r, out):
    inv, manifests = r["inventory"], r["privacy_manifests"]
    if "ios" not in r["platforms"]:
        return
    declared_apis = {k for m in manifests for k in m["accessed_apis"]}
    if not manifests:
        out.append(finding("must", "PrivacyInfo.xcprivacy", "No app privacy manifest found", "searched the repo",
                           "Add PrivacyInfo.xcprivacy to the app target (Expo: expo.ios.privacyManifests in app.json) "
                           "with required-reason APIs and collected data types."))
    for cat, hit in sorted(r["required_reason_api_usage"].items()):
        if cat not in declared_apis:
            out.append(finding("must", "PrivacyInfo.xcprivacy", "Required-reason API not declared: " + cat,
                               "; ".join(hit["evidence"]),
                               "Declare it with an approved reason code (see references/privacy-and-store-labels.md); "
                               "App Store Connect rejects uploads without it."))
    cross_platform = {"react-native", "flutter"} & set(r["platforms"])
    for cat in [] if cross_platform else sorted(declared_apis - set(r["required_reason_api_usage"])):
        out.append(finding("nice", "PrivacyInfo.xcprivacy", "Declared but not seen in Swift/ObjC: " + cat,
                           "privacy manifest", "Fine if a framework or plugin uses it; otherwise remove it."))
    if manifests:
        declared = {c for m in manifests for c in m["collected"]}
        missing = [e for e in merged(inv, "manifest_key").values() if e["first_party"] and e["manifest_key"] not in declared]
        if missing:
            out.append(finding("should", "PrivacyInfo.xcprivacy",
                               "Collected by the app but not declared: " + ", ".join(label(e) for e in missing),
                               "; ".join("%s: %s" % (e["apple_label"], src_list(e, 1)) for e in missing),
                               "Add each NSPrivacyCollectedDataType that leaves the device (data an SDK collects for itself goes in the SDK's own manifest)."))
        for key in sorted(declared - {e["manifest_key"] for e in inv.values()}):
            out.append(finding("nice", "PrivacyInfo.xcprivacy", "Declared but no sign in code: " + key,
                               "privacy manifest", "Fine if collected server-side; otherwise remove it."))
    trackers = tracking_sdks(r)
    att_string = any("tracking" in u["key"].lower() for u in r["ios_usage_strings"])
    if trackers and manifests and not any(m["tracking"] for m in manifests):
        out.append(finding("must", "Tracking", "Ads/attribution SDK present but NSPrivacyTracking is false",
                           ", ".join(trackers), "Set NSPrivacyTracking true, list NSPrivacyTrackingDomains, and mark the label data 'Used to track you'."))
    if trackers and not (r["signals"]["att_prompt"] or att_string):
        out.append(finding("must", "Tracking", "Ads/attribution SDK without an App Tracking Transparency prompt",
                           ", ".join(trackers), "Add NSUserTrackingUsageDescription and request ATT before any tracking starts."))
    for m in manifests:
        if m["tracking"] and not m["tracking_domains"]:
            out.append(finding("should", "Tracking", "NSPrivacyTracking is true but NSPrivacyTrackingDomains is empty",
                               m["file"], "List the domains used for tracking so iOS can block them without consent."))


def check_policy(r, text, out):
    inv = r["inventory"]
    if text is None:
        out.append(finding("should", "Privacy policy", "No policy text compared", "--policy not given",
                           "Save the live policy as .html/.txt and re-run with --policy."))
        return
    low = text.lower()
    missing = merged({dt: e for dt, e in inv.items() if not any(mentions(low, w) for w in POLICY_WORDS[dt])}, "apple_label").values()
    if missing:
        out.append(finding("should", "Privacy policy", "Policy does not mention: " + ", ".join(label(e) for e in missing),
                           "; ".join("%s: %s" % (e["apple_label"], src_list(e, 1)) for e in missing),
                           "Add each to the 'what we collect' section with purpose and who receives it."))
    unnamed = [s for s in r["sdks"].values() if not s["vendor"].startswith("(") and s["category"] != "maps"
               and not mentions(low, s["vendor"].lower(), True) and not mentions(low, s["name"].split(" ")[0].lower(), True)]
    if unnamed:
        out.append(finding("should", "Privacy policy", "Policy does not name these processors: " +
                           ", ".join("%s (%s)" % (s["name"], s["vendor"]) for s in unnamed),
                           "; ".join("%s: %s" % (s["name"], s["evidence"][0]) for s in unnamed),
                           "Name each vendor (or at least its category), what it receives and why."))
    for dt in DISTINCTIVE:
        if dt not in inv and any(mentions(low, w) for w in POLICY_WORDS[dt]):
            out.append(finding("nice", "Privacy policy", "Policy mentions %s but the code shows no sign" % dt.replace("_", " "),
                               "policy text", "Confirm (server-side? removed feature?) and update the policy if stale."))
    third_parties = sorted({s["vendor"] for s in r["sdks"].values() if not s["vendor"].startswith("(")})
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        for pat, kind in PROMISES:
            if re.search(pat, sentence, re.I):
                sev, why = "should", "Verify this promise against the code."
                if kind == "share" and third_parties:
                    sev = "must" if tracking_sdks(r) else "should"
                    why = "The app sends data to: " + ", ".join(third_parties) + ". Reword (e.g. 'we share with service providers who process data for us')."
                if kind == "sell":
                    sev, why = ("must", "Ads/attribution SDKs can count as a 'sale' or 'share' under CCPA: " + ", ".join(tracking_sdks(r))) \
                        if tracking_sdks(r) else ("nice", "No ad/attribution SDKs detected; keep it that way or update this line.")
                if kind == "track" and tracking_sdks(r):
                    sev, why = "must", "Ads/attribution SDKs present: " + ", ".join(tracking_sdks(r))
                if kind == "anon" and "device_id" in inv:
                    why = "Device IDs or user IDs are collected, so data is not anonymous."
                out.append(finding(sev, "Privacy policy", "Promise to verify: \"%s\"" % sentence.strip()[:200], "policy text", why))
    for element, pat, sev, applies in POLICY_ELEMENTS:
        if applies(r) and not re.search(pat, low):
            out.append(finding(sev, "Privacy policy", "Missing: " + element, "policy text", "Add a section covering it."))


def draft_labels(r):
    inv = r["inventory"]
    identify = r["signals"]["sdk_identify"]
    apple, play = [], []
    for _, e in sorted(merged(inv, "apple_label").items()):
        if e["first_party"] and has_accounts(r):
            linked = "Yes"
        elif identify:
            linked = "Check: an SDK identify call exists (%s)" % identify[0].split(" ")[0]
        else:
            linked = "No (unless you attach a user ID)"
        apple.append([label(e), linked, "Yes" if e["tracking"] else "No",
                      ", ".join(e["apple_purposes"]), src_list(e, 2)])
    for name, e in sorted(merged(inv, "play").items()):
        play.append([name + ("" if e["confirmed"] else " (possible)"), "Yes",
                     "Yes" if e["shared"] else "No (service providers only) - verify",
                     ", ".join(e["play_purposes"]), "verify"])
    h, deletion = r["hygiene"], r["signals"]["account_deletion"]
    cleartext = h["cleartext_http"] or any("usesCleartextTraffic" in x for x in h["android_config"])
    security = {
        "Data encrypted in transit": "Not yet: remove the http:// URLs and usesCleartextTraffic first" if cleartext else "Yes",
        "Users can request deletion": ("Deletion code found at %s: confirm the in-app path works and add your web deletion page URL"
                                       % deletion[0].split(" ")[0]) if deletion else "Add an in-app path and a web deletion page first",
    }
    return {"app_store_label": apple, "play_data_safety": play, "play_security": security}


def run(repo, policy_paths=None):
    r = scan(repo)
    text = load_policy(policy_paths) if policy_paths else None
    findings = []
    check_manifest(r, findings)
    check_policy(r, text, findings)
    order = {"must": 0, "should": 1, "nice": 2}
    findings.sort(key=lambda f: order[f["severity"]])
    return {"repo": r["repo"], "platforms": r["platforms"], "findings": findings, "drafts": draft_labels(r)}


def render(out):
    f = out["findings"]
    count = {s: sum(1 for x in f if x["severity"] == s) for s in ("must", "should", "nice")}
    d = out["drafts"]
    lines = ["# Privacy sync: " + os.path.basename(out["repo"].rstrip("/")), "",
             "Must fix: %(must)d | Should fix: %(should)d | Nice to have: %(nice)d" % count, "",
             "## Mismatches", "",
             md_table(["Severity", "Area", "Finding", "Evidence", "Fix"],
                      [[x["severity"], x["area"], x["finding"], x["evidence"], x["fix"]] for x in f]),
             "## Draft App Store privacy label", "",
             "_Data Not Collected_ only if this table is empty.\n" if not d["app_store_label"] else "",
             md_table(["Data type", "Linked to user", "Used to track", "Purposes", "Why we think so"], d["app_store_label"]),
             "## Draft Google Play Data safety", "",
             md_table(["Data type", "Collected", "Shared", "Purposes", "Optional?"], d["play_data_safety"]),
             "Security section:", ""]
    lines += ["- %s: %s" % kv for kv in d["play_security"].items()]
    lines += ["", "Drafts only: confirm each row in code and against each SDK vendor's disclosure guide."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo", help="path to the app's repository")
    ap.add_argument("--policy", nargs="+", help="privacy policy file(s) or folder (.md, .txt, .html)")
    ap.add_argument("--json", action="store_true", help="print JSON instead of markdown")
    args = ap.parse_args(argv)
    out = run(args.repo, args.policy)
    print(json.dumps(out, indent=2) if args.json else render(out))


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
