#!/usr/bin/env python3
"""Which US app-store / age-assurance laws apply to an app, and what the developer must do.

Driven by laws.json (same folder), which mirrors references/laws.md.
Python 3 standard library only. Not legal advice: always re-verify status on the web.

Examples:
  python3 applicability.py --states TX,CA --audience adults_only --category dating --accounts
  python3 applicability.py --input answers.json --format json
"""
import argparse
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LAWS_FILE = os.path.join(HERE, "laws.json")
STALE_DAYS = 30
ADULT_CATEGORIES = {"dating", "gambling", "mature"}
SOCIAL_CATEGORIES = {"social", "chat", "ugc"}
DEFAULTS = {
    "states": ["ALL"],
    "countries": ["US"],
    "audience": "general",
    "categories": [],
    "platforms": ["ios", "android"],
    "has_accounts": False,
    "has_iap": False,
    "has_ads": False,
    "open_source": False,
    "processes_personal_data": True,
}
AUDIENCES = ("general", "kids", "teens", "adults_only")
CATEGORIES = ("dating", "gambling", "mature", "social", "chat", "ugc", "kids", "games", "education", "general")

BASE_DUTIES = [
    "Request the platform signal (Declared Age Range on iOS 26+, Play Age Signals on Android) at first launch and on later launches; Apple caches answers, so re-asking is cheap.",
    "Store only the age bracket, its source (store/OS/self-declared), and when you checked. Never store the raw birthdate you do not need.",
    "Fallback when no signal is available (older OS, no store account, web): a neutral birthday gate with no pre-filled date, and treat a declined/unknown answer as the most protective bracket where the law requires a signal.",
    "Audit log: record that a check happened, the bracket, the source and the time. No birthdates, IDs or free text.",
    "Update the privacy policy, App Store privacy label / age rating, and Google Play Data safety / content rating for the new age data.",
]

LAWYER_QUESTIONS = [
    "Which state laws apply to us given where we distribute and who our users are?",
    "What counts as a 'significant change' for our app, and what is our process to notify the stores before shipping one?",
    "How long may we keep the age bracket we derive from the store signal (Texas sec. 121.055(b) requires deleting store-provided data after verification)?",
    "Do we have 'clear and convincing' information about age (California and Colorado) anywhere in our data that would override the OS signal?",
    "Are we exempt anywhere (open-source license, no personal data processed)?",
    "Does calling the platform age API on every launch (cached, no new prompt) count as re-requesting age data under the Utah and Alabama once-a-year limit?",
    "When the store gives no signal for a user in a state that requires one, how long may we keep retrying with minor restrictions on before doing anything else?",
    "Are our store age rating and the rating of each in-app purchase accurate?",
]


def load_laws(path=LAWS_FILE):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def parse_date(s):
    return datetime.date.fromisoformat(s)


def split_list(value):
    return [v.strip() for v in value.split(",") if v.strip()]


def normalize(answers):
    unknown = sorted(set(answers) - set(DEFAULTS))
    if unknown:
        raise ValueError("unknown answer keys %s; use %s" % (unknown, ", ".join(DEFAULTS)))
    a = dict(DEFAULTS)
    a.update({k: v for k, v in answers.items() if v is not None})
    for key in ("states", "countries", "categories", "platforms"):
        if isinstance(a[key], str):
            a[key] = split_list(a[key])
        elif not isinstance(a[key], list):
            raise ValueError("%s must be a list or a comma-separated string" % key)
        a[key] = [str(v) for v in a[key]]
    a["states"] = [s.upper() for s in a["states"]]
    a["countries"] = [c.upper() for c in a["countries"]]
    a["categories"] = [c.lower() for c in a["categories"]]
    a["platforms"] = [p.lower() for p in a["platforms"]]
    if not a["states"] or not a["countries"]:
        raise ValueError("states and countries must not be empty")
    if set(a["categories"]) - set(CATEGORIES):
        raise ValueError("categories must be from %s, got %s" % (", ".join(CATEGORIES), a["categories"]))
    if any(not (c.isalpha() and len(c) == 2) for c in a["countries"] + [s for s in a["states"] if s != "ALL"]):
        raise ValueError("states and countries must be 2-letter codes (TX, US), got %s %s" % (a["states"], a["countries"]))
    if any(not isinstance(a[k], bool) for k in ("has_accounts", "has_iap", "has_ads", "open_source", "processes_personal_data")):
        raise ValueError("has_accounts, has_iap, has_ads, open_source and processes_personal_data must be true or false")
    if a["audience"] not in AUDIENCES:
        raise ValueError("audience must be one of %s, got %r" % (", ".join(AUDIENCES), a["audience"]))
    return a


def law_status(law, as_of):
    effective = parse_date(law["effective"])
    status = law["status"]
    if status == "upcoming" and as_of >= effective:
        status = "effective_date_passed_reverify"
    return status, (effective - as_of).days


def check_law(law, a):
    """Return None if the law applies, else the reason it does not."""
    if "US" not in a["countries"]:
        return "app is not distributed in the US"
    if "ALL" not in a["states"] and law["state"] not in a["states"]:
        return "app is not distributed in %s" % law["state"]
    if law["model"] == "app_store" and not set(a["platforms"]) - {"web"}:
        return "app is not distributed through an app store"
    if law["model"] == "os_signal" and set(a["platforms"]) == {"web"}:
        return "website only: these laws reach applications installed on a device; confirm if you also ship an app"
    if "open_source" in law["exemptions"] and a["open_source"]:
        return "open-source exemption (confirm the license qualifies)"
    if "no_personal_data" in law["exemptions"] and not a["processes_personal_data"]:
        return "exemption for apps that process no personal data"
    return None


def profile_duties(a):
    cats = set(a["categories"])
    out = []
    if a["audience"] == "adults_only" or cats & ADULT_CATEGORIES:
        out.append("18+ app: block or restrict anyone the signal places under 18, and do not let a self-declared birthday override a minor signal. Set the store age rating to 18+.")
    if a["audience"] == "kids" or "kids" in cats:
        out.append("Kids audience: federal COPPA applies to under-13 users regardless of these state laws; follow Apple Kids Category and Google Play Families policy.")
    if a["audience"] == "teens" or cats & SOCIAL_CATEGORIES:
        out.append("Teen users or social features: set protective defaults for under-18 (for example limit messaging from unknown adults; Apple exposes a communicationLimits parental control). State social-media minor laws may also apply and are outside this skill.")
    if a["has_accounts"]:
        out.append("Accounts: re-check the signal at account creation and on launch, and tie the stored bracket to the account.")
    if a["has_iap"] or a["has_ads"]:
        out.append("Monetization: adding in-app purchases or ads can be a 'significant change' (Utah, Alabama) that needs store notice and parental consent for minors.")
    return out


def evaluate(answers, laws_doc=None, as_of=None):
    laws_doc = laws_doc or load_laws()
    as_of = as_of or datetime.date.today()
    a = normalize(answers)
    verified = parse_date(laws_doc["last_verified"])
    warnings = []
    if (as_of - verified).days > STALE_DAYS:
        warnings.append("Law data was last verified %s (%d days ago). Search the web for current status before advising." % (verified, (as_of - verified).days))
    applicable, not_applicable = [], []
    for law in laws_doc["laws"]:
        reason = check_law(law, a)
        if reason:
            not_applicable.append({"id": law["id"], "name": law["name"], "reason": reason})
            continue
        status, days = law_status(law, as_of)
        if status == "effective_date_passed_reverify":
            warnings.append("%s: effective date %s has passed since data was verified; re-verify." % (law["name"], law["effective"]))
        duties = [d for d in law["duties"] if d["when"] == "always" or a.get(d["when"])]
        applicable.append({
            "id": law["id"], "name": law["name"], "citation": law["citation"], "model": law["model"],
            "effective": law["effective"], "days_until_effective": max(days, 0), "status": status,
            "status_note": law["status_note"], "enforcement": law["enforcement"],
            "duties": duties, "sources": law["sources"],
        })
    return {
        "as_of": as_of.isoformat(),
        "law_data_last_verified": laws_doc["last_verified"],
        "warnings": warnings,
        "inputs": a,
        "applicable": applicable,
        "not_applicable": not_applicable,
        "general_duties": BASE_DUTIES if applicable else [],
        "profile_duties": profile_duties(a),
        "questions_for_lawyer": LAWYER_QUESTIONS if applicable else [],
        "disclaimer": "Not legal advice. Laws in this area are in active litigation; verify current status and consult a lawyer.",
    }


def to_markdown(r):
    lines = ["# Age-assurance law applicability", "",
             "As of %s. Law data last verified %s." % (r["as_of"], r["law_data_last_verified"]), ""]
    for w in r["warnings"]:
        lines.append("> **Warning:** %s" % w)
    if r["warnings"]:
        lines.append("")
    if r["applicable"]:
        lines += ["| Law | Status | Effective | Enforcement |", "|---|---|---|---|"]
        for law in r["applicable"]:
            lines.append("| %s | %s | %s | %s |" % (law["name"], law["status"], law["effective"], law["enforcement"]))
        lines.append("")
        for law in r["applicable"]:
            lines += ["## %s" % law["name"], "", "%s. %s" % (law["citation"].rstrip("."), law["status_note"]), ""]
            lines += ["- [ ] %s" % d["text"] for d in law["duties"]]
            lines += ["", "Sources: " + ", ".join("%s (%s)" % (s["url"], s["date"]) for s in law["sources"]), ""]
    else:
        lines += ["No law in the table applies to these answers.", ""]
    if r["general_duties"]:
        lines += ["## Every app covered by any of these laws", ""] + ["- [ ] %s" % d for d in r["general_duties"]] + [""]
    if r["profile_duties"]:
        lines += ["## Because of your audience and features", ""] + ["- [ ] %s" % d for d in r["profile_duties"]] + [""]
    if r["not_applicable"]:
        lines += ["## Not applicable", ""] + ["- %s: %s" % (n["name"], n["reason"]) for n in r["not_applicable"]] + [""]
    if r["questions_for_lawyer"]:
        lines += ["## Questions for a lawyer", ""] + ["- %s" % q for q in r["questions_for_lawyer"]] + [""]
    lines.append("_%s_" % r["disclaimer"])
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description="Which US app-store / age-assurance laws apply, and the developer duty checklist. Not legal advice.")
    p.add_argument("--input", help="JSON file with answers (keys: states, countries, audience, categories, platforms, has_accounts, has_iap, has_ads, open_source, processes_personal_data). Flags override it.")
    p.add_argument("--states", help="Comma-separated US state codes, or ALL (default ALL).")
    p.add_argument("--countries", help="Comma-separated country codes (default US).")
    p.add_argument("--audience", choices=AUDIENCES, help="Intended audience (default general).")
    p.add_argument("--category", dest="categories", help="Comma-separated: %s." % ", ".join(CATEGORIES))
    p.add_argument("--platforms", help="Comma-separated: ios, android (default both). Empty string means no app store.")
    p.add_argument("--accounts", dest="has_accounts", action="store_true", default=None, help="App has user accounts.")
    p.add_argument("--iap", dest="has_iap", action="store_true", default=None, help="App sells in-app purchases.")
    p.add_argument("--ads", dest="has_ads", action="store_true", default=None, help="App shows ads.")
    p.add_argument("--open-source", dest="open_source", action="store_true", default=None, help="App is distributed under an open-source license.")
    p.add_argument("--no-personal-data", dest="processes_personal_data", action="store_false", default=None, help="App processes no personal data.")
    p.add_argument("--as-of", help="Date to evaluate (YYYY-MM-DD, default today).")
    p.add_argument("--format", choices=("markdown", "json"), default="markdown")
    args = p.parse_args(argv)

    answers = {}
    if args.input:
        try:
            with open(args.input, encoding="utf-8") as f:
                answers = json.load(f)
        except (OSError, ValueError) as e:
            p.error("cannot read --input: %s" % e)
        if not isinstance(answers, dict):
            p.error("--input must contain a JSON object")
    for key in ("states", "countries", "audience", "categories", "platforms", "has_accounts", "has_iap", "has_ads", "open_source", "processes_personal_data"):
        value = getattr(args, key)
        if value is not None:
            answers[key] = value
    try:
        as_of = parse_date(args.as_of) if args.as_of else None
        result = evaluate(answers, as_of=as_of)
    except ValueError as e:
        p.error(str(e))
    print(json.dumps(result, indent=2) if args.format == "json" else to_markdown(result))
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
