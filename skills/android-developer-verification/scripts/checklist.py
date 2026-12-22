#!/usr/bin/env python3
"""Android developer verification registration checklist, per package name.

Combines a repo scan (scan_project.py --json) with signing-certificate fingerprints
(cert_fingerprint.py --json, or APK/AAB/certificate files given directly) and Google's published
rollout dates (rules.json, same folder) into:

  * which console to use (Play Console or Android Developer Console) and which account type fits;
  * per package name: which SHA-256 fingerprint(s) to register and why, and what is missing;
  * enforcement status by country as of a date (--as-of);
  * a ready-to-run Android Developer ID Status API check for each package and key.

Python 3.9+ standard library only. Not legal advice. Re-check Google's pages: the dates move.

Examples:
  python3 checklist.py --scan scan.json --certs certs.json
  python3 checklist.py --scan scan.json --artifact app-release.apk --developer individual --as-of 2027-02-01
  python3 checklist.py --scan scan.json --play-key AB:CD:... --countries BR,US,DE --json
"""
import argparse
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import cert_fingerprint  # noqa: E402

RULES_FILE = os.path.join(HERE, "rules.json")
STALE_DAYS = 30
PHASE1 = ("BR", "ID", "SG", "TH")
PARTICIPATING_CHANNELS = {"Google Play", "Samsung Galaxy Store", "HONOR App Market", "OPPO App Market",
                          "Transsion Palm Store", "vivo V-Appstore", "Xiaomi GetApps"}
OUTSIDE_PLAY_CHANNELS = {"F-Droid", "IzzyOnDroid", "GitHub releases (APK)", "Obtainium", "Accrescent",
                         "Samsung Galaxy Store", "Huawei AppGallery", "Amazon Appstore",
                         "Firebase App Distribution (testers)", "HONOR App Market", "OPPO App Market",
                         "Transsion Palm Store", "vivo V-Appstore", "Xiaomi GetApps"}
# Channels that say nothing certain about where the app ships (fastlane metadata is read by F-Droid and Play).
AMBIGUOUS_CHANNELS = {"fastlane store listing (F-Droid or Google Play: ask)", "F-Droid or Google Play"}
APP_SIGNING_PAGE = ("Play Console's App integrity / Play app signing page (menu names unverified: reportedly "
                    "'Test and release > App integrity' now, 'Release > Setup > App signing' in older layouts)")
# ISO 3166-1 alpha-2 country codes (officially assigned), plus XK (Kosovo, user-assigned but widely used).
ISO_COUNTRIES = set("""
AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ
CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR
GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO
JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR
MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO
RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV
TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW XK
""".split())
COUNTRY_HINTS = {"UK": "GB", "EL": "GR", "EN": "GB"}
STATUS_API = "https://androiddeveloperidstatus.googleapis.com/v1/packages/%s/packageRegistrationStatus:check"


def load_rules(path=RULES_FILE):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def parse_date(s):
    return datetime.date.fromisoformat(s)


# ---------------------------------------------------------------- Deadlines

def country_status(country, as_of, rules, uses_participating_store=True):
    """Return (state, text) for one ISO country code on a date.

    uses_participating_store: True, False, or None when the distribution channels are unknown.
    """
    c = country.upper()
    p1 = parse_date(rules["phases"][0]["start"])
    g = parse_date(rules["phases"][1]["start"])
    allsrc = parse_date(rules["phases"][2]["start"])
    stores = "the seven participating stores (Google Play, Galaxy Store, HONOR, OPPO, Transsion, vivo, Xiaomi)"
    if c in PHASE1:
        if uses_participating_store is None:
            if as_of < p1:
                return "upcoming", ("Distribution unknown: if you ship through any of %s, enforcement starts %s "
                                    "(days left: %d). Sideloads and other stores follow in the 2027 global "
                                    "rollout." % (stores, p1, (p1 - as_of).days))
            text = ("Distribution unknown: if you ship through any of %s, it is ENFORCED now (since %s)."
                    % (stores, p1))
            if as_of < allsrc:
                text += " Sideloads and other stores: expected with the 2027 global rollout (target %s)." % allsrc
            else:
                text += (" Other stores and sideloads: Google's target for full coverage was %s; confirm it is "
                         "live." % allsrc)
            return "enforced", text
        if as_of < p1:
            if uses_participating_store:
                return "upcoming", ("Enforcement starts %s for installs from %s. Days left: %d."
                                    % (p1, stores, (p1 - as_of).days))
            return "upcoming", ("From %s only installs from %s are checked; your channels are not among them. "
                                "Sideloads and other stores follow in the 2027 global rollout." % (p1, stores))
        if uses_participating_store:
            text = "ENFORCED since %s for installs and updates from %s." % (p1, stores)
        else:
            text = ("Enforced since %s for %s only; your channels are not among them yet." % (p1, stores))
        if as_of < allsrc:
            text += " Sideloads and other stores: expected with the 2027 global rollout (target %s)." % allsrc
        else:
            text += " Other stores and sideloads: Google's target for full coverage was %s; confirm it is live." % allsrc
        return "enforced", text
    if as_of < g:
        return "upcoming", ("Not enforced yet. Global rollout starts January 2027 with %s and spreads by country "
                            "over several months; Google's distributor guide targets %s for other stores. Google "
                            "has not published per-country dates. Days to January 2027: %d."
                            % (stores, allsrc, (g - as_of).days))
    if as_of < allsrc:
        return "rolling-out", ("Rollout in progress since January 2027 (participating stores first). Your country "
                               "may already be covered; Google has not published per-country dates. Other stores "
                               "and sideloads: target %s." % allsrc)
    return "expected", ("Expected in effect: Google's distributor guide targeted %s for other stores, with all "
                        "installation sources covered gradually by country. Treat it as required and confirm on "
                        "Google's pages." % allsrc)


# ---------------------------------------------------------------- Inputs

def _error_result(path, e):
    msg = str(e) if isinstance(e, (cert_fingerprint.FormatError, OSError, ValueError)) else "%s: %s" % (
        type(e).__name__, e)
    return {"file": path, "kind": "unknown", "error": msg, "signers": [], "warnings": []}


def load_cert_results(paths, artifacts):
    """Results from cert_fingerprint.py JSON files ({"results": [...]}, a list, or one result) and from
    artifacts fingerprinted directly. A file that cannot be read becomes an error result; nothing raises."""
    results = []
    for p in paths or []:
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                items = data["results"] if isinstance(data.get("results"), list) else [data]
            elif isinstance(data, list):
                items = data
            else:
                raise ValueError("expected a JSON object or list")
            for item in items:
                if not isinstance(item, dict):
                    raise ValueError("expected cert_fingerprint.py results, found %s" % type(item).__name__)
                item.setdefault("file", p)
                item.setdefault("signers", [])
                item.setdefault("warnings", [])
                item["signers"] = [s for s in item["signers"] if isinstance(s, dict) and s.get("sha256")]
                results.append(item)
        except Exception as e:  # one bad --certs file must not stop the checklist
            results.append(_error_result(p, e))
    for a in artifacts or []:
        try:
            results.append(cert_fingerprint.inspect(a))
        except Exception as e:  # BadZipFile, struct.error, anything else: report, keep going
            results.append(_error_result(a, e))
    return results


def check_countries(codes):
    """(valid upper-case codes, warnings, errors). Shape errors are fatal; unknown two-letter codes are skipped
    with a warning (UK gets a hint to use GB)."""
    valid, warnings, errors = [], [], []
    for c in codes:
        u = c.strip().upper()
        if not (len(u) == 2 and u.isascii() and u.isalpha()):
            errors.append("`%s` is not a two-letter ISO 3166-1 alpha-2 country code (for example US, BR, GB)" % c)
        elif u not in ISO_COUNTRIES:
            hint = COUNTRY_HINTS.get(u)
            warnings.append("Country code `%s` is not an ISO 3166-1 alpha-2 code%s; it was skipped."
                            % (u, " (use %s for %s)" % (hint, "the United Kingdom" if hint == "GB" else "Greece")
                               if hint else ""))
        elif u not in valid:
            valid.append(u)
    return valid, warnings, errors


def norm_fp(fp):
    h = fp.replace(":", "").replace(" ", "").strip().upper()
    if len(h) != 64 or any(c not in "0123456789ABCDEF" for c in h):
        raise ValueError("not a SHA-256 fingerprint: %s" % fp)
    return ":".join(h[i:i + 2] for i in range(0, 64, 2))


def distribution_from_scan(scan):
    channels = set((scan or {}).get("channels", {})) - AMBIGUOUS_CHANNELS
    on_play = "Google Play" in channels
    outside = bool(channels & OUTSIDE_PLAY_CHANNELS)
    if on_play and outside:
        return "both"
    if on_play:
        return "play"
    if outside:
        return "outside"
    return "unknown"


# ---------------------------------------------------------------- Checklist

def key_entries(pkg, certs, play_keys, distribution):
    keys = []
    for r in certs:
        if r.get("package") and r["package"] != pkg:
            continue
        if pkg is not None and not r.get("package") and r.get("kind") not in ("certificate", "pkcs7"):
            continue
        for s in r.get("signers", []):
            e = {"sha256": s["sha256"], "sha256_hex": s.get("sha256_hex", s["sha256"].replace(":", "").lower()),
                 "from": r["file"], "subject": s.get("subject")}
            if s.get("is_debug_certificate"):
                e.update(role="Android debug key", register="no",
                         why="Debug keys are for ADB installs on your own devices. Ship release builds instead.")
            elif r.get("kind") == "aab":
                e.update(role="upload key (app bundle signer)", register="only if it also signs APKs you ship",
                         why="With Play App Signing, Play installs are signed with the app signing key, not this one.")
            elif r.get("source_stamp"):
                e.update(role="Play app signing key (APK delivered by Google Play)",
                         register="Play registers it automatically; confirm in Play Console",
                         why="This APK carries Play's source stamp.")
            elif r.get("likely_upload_key"):
                e.update(role="upload key (likely: signature file named after an `upload` alias)",
                         register="only if it also signs APKs you ship",
                         why="With Play App Signing, Play installs are signed with the app signing key, not this one.")
            elif r.get("kind") in ("certificate", "pkcs7"):
                e.update(role="certificate you supplied", register="yes, if it signs this app",
                         why="A certificate file does not say which package it signs.")
            else:
                e.update(role="release signing key (from the APK)", register="yes",
                         why="Devices see this certificate for this build.")
            keys.append(e)
    for scope, fp in play_keys:
        if scope and scope != pkg:
            continue
        keys.append({"sha256": fp, "sha256_hex": fp.replace(":", "").lower(), "from": "--play-key",
                     "role": "Play app signing key (from Play Console)",
                     "register": "Play registers it automatically; confirm in Play Console",
                     "why": "Play-delivered installs are signed with this key."})
    seen, out = set(), []
    for k in keys:
        if (k["sha256"], k["role"]) not in seen:
            seen.add((k["sha256"], k["role"]))
            out.append(k)
    return out


NOT_PUBLIC_CHANNELS = {"Firebase App Distribution (testers)"} | AMBIGUOUS_CHANNELS
LIMITED_CONDITIONS = ("Limited distribution is for students, hobbyists, learners and personal use with no "
                      "commercial intent, on up to 50 devices whose users accept your invitation (QR code or link). "
                      "You can upgrade to full distribution later, not the reverse.")


def account_advice(distribution, developer, devices, channels):
    """Console and account type, following references/account-types.md ("Choosing")."""
    public = sorted(set(channels) - NOT_PUBLIC_CHANNELS)
    if distribution in ("play", "both"):
        return {
            "console": "Google Play Console",
            "account": "Your existing Play Console account (individual or organization).",
            "fee": "No new fee.",
            "identity": "Play's existing identity verification counts for most developers. Check Developer "
                        "account > Settings in Play Console.",
            "notes": ["Most Play apps were registered automatically; check the Android developer verification page "
                      "in Play Console for any app marked not registered.",
                      "Register apps and keys you ship outside Play in Play Console too (no second console needed)."],
        }
    options = {
        "organization": {"console": "Android Developer Console", "account": "Full distribution, organization",
                         "fee": "$25", "identity": "D-U-N-S number (free from Dun & Bradstreet, can take up to 28 "
                         "days), website verified in Google Search Console, official organization documents, "
                         "email and phone verified by one-time password."},
        "individual": {"console": "Android Developer Console", "account": "Full distribution, individual",
                       "fee": "$25", "identity": "Government-issued photo ID and proof of address, email and phone "
                       "verified by one-time password."},
        "hobbyist": {"console": "Android Developer Console", "account": "Limited distribution",
                     "fee": "Free", "identity": "Google Account with 2-Step Verification, a Google payments profile "
                     "(legal name and address) and a contact email. No government ID.",
                     "limit": "Up to 50 devices whose users accept your invitation (QR code or link), for students, "
                              "hobbyists, learners and personal use with no commercial intent. You can upgrade to "
                              "full distribution later, not the reverse."},
    }
    # Why limited distribution is not enough (account-types.md, "Choosing" step 2 and the 50-device limit)
    full_needed = []
    if public:
        full_needed.append("You distribute through %s, which anyone can install from. Limited distribution only "
                           "covers up to 50 invited devices, so a public channel needs full distribution (or users "
                           "who enable the advanced flow)." % ", ".join(public))
    if devices is not None and devices > 50:
        full_needed.append("%d devices is over the 50-device limit of limited distribution; use full distribution."
                           % devices)
    small_private = devices is not None and devices <= 50 and not public
    if developer in ("organization", "individual"):
        advice = dict(options[developer])
        advice["notes"] = []
        if small_private:
            advice["notes"].append("With %d devices and no public channel found, a free limited distribution "
                                   "account is also an option if its conditions fit. %s" % (devices, LIMITED_CONDITIONS))
        return advice
    if developer == "hobbyist" and not full_needed:
        advice = dict(options["hobbyist"])
        advice["notes"] = []
        if not small_private:
            advice["notes"].append("This assumes the app goes only to people you invite (50 devices at most). If "
                                   "anyone can download it (a website, GitHub releases, F-Droid, another store), you "
                                   "need Full distribution, individual ($25) instead. Pass --devices N to confirm.")
        return advice
    if full_needed:
        advice = {"console": "Android Developer Console",
                  "account": "Full distribution (individual, or organization if you publish as a company)",
                  "fee": "$25", "identity": "Individual: %s Organization: %s" % (
                      options["individual"]["identity"], options["organization"]["identity"]),
                  "notes": full_needed + ["Limited distribution is not enough here. %s" % LIMITED_CONDITIONS]}
        if developer == "hobbyist":
            advice["account"] = "Full distribution, individual (limited distribution is not enough)"
            advice["identity"] = options["individual"]["identity"]
        else:
            advice["options"] = {k: options[k] for k in ("individual", "organization")}
            advice["notes"].append("Pass --developer organization|individual for a single recommendation.")
        return advice
    notes = []
    if small_private:
        notes.append("With %d devices and no public channel found, limited distribution fits if its conditions do "
                     "(confirm the app is not also published somewhere public). %s" % (devices, LIMITED_CONDITIONS))
    else:
        notes.append("Full distribution if the app goes to the public (a website, GitHub releases, F-Droid, another "
                     "store) or to more than 50 devices. %s" % LIMITED_CONDITIONS)
    notes.append("Pass --developer organization|individual|hobbyist%s for a single recommendation."
                 % (" and --devices N" if devices is None else ""))
    return {"console": "Android Developer Console", "account": "Choose one",
            "fee": "$25 for full distribution; limited distribution is free",
            "identity": "Depends on the account type.",
            "options": options,
            "notes": notes}


def _committed_secrets(scan):
    """Password-like keys committed in properties files: 'file:line `KEY`' (never values)."""
    out = []
    for sec in (scan or {}).get("secrets", []):
        if not isinstance(sec, dict) or not sec.get("file"):
            continue
        if sec.get("tracked_in_git") or (sec.get("tracked_in_git") is None
                                          and os.path.basename(sec["file"]) != "local.properties"):
            out.append("`%s:%s` `%s`%s" % (sec["file"], sec.get("line"), sec.get("key"),
                                           "" if sec.get("tracked_in_git") else " (git status unknown)"))
    return out


def signing_findings(scan):
    """(warnings, notes, gaps by package) about committed keystores and passwords. Never prints values."""
    warnings, notes, gaps = [], [], {}
    scan = scan or {}
    scs = [sc for sc in scan.get("signing_configs", []) if isinstance(sc, dict)]
    secrets = _committed_secrets(scan)
    if secrets:
        warnings.append("Committed passwords (values not shown): %s. Move them to environment variables or an "
                        "untracked file. Removing them from the current files does not remove them from git "
                        "history." % ", ".join(secrets))
    exposed_files = set()
    for sc in scs:
        if sc.get("debug_only_standard"):
            continue
        exposed = sc.get("key_exposed") or (sc.get("store_file_tracked_in_git") and sc.get("password_committed"))
        for w in sc.get("warnings", []):
            if "KEY EXPOSED" in w or (exposed and "plain-text" in w):
                continue  # restated below, with the builds the key signs
            if "plain-text" in w or "committed" in w or "literal default" in w:
                warnings.append("Signing secret exposure: %s" % w)
        if not exposed:
            continue
        ks = sc.get("store_file_resolved")
        exposed_files.add(ks)
        where = ", ".join(sc.get("password_committed_at") or []) or "in the repo"
        warnings.append("KEY EXPOSED: the keystore `%s` (signing config `%s`, `%s:%s`) is committed to git and its "
                        "password is committed too (%s; values not shown). Anyone with this repo can sign APKs with "
                        "this key. Do not register it; sign the builds you ship with a new key kept out of the repo "
                        "and register that one." % (ks, sc.get("name"), sc.get("file"), sc.get("line"), where))
        users = sc.get("used_by_shipping", [])
        maybe = users and set(users) <= set(sc.get("used_by_shipping_conditionally", []))
        for pkg in sc.get("shipping_packages", []):
            gaps.setdefault(pkg, []).append(
                "Shipped builds (%s) %s signed with `%s`, a keystore committed to git together with its password%s. "
                "Registering that key ties this package name to a key anyone with the repo can use. Do not register "
                "it: sign these builds with a new private key and register that key instead."
                % (", ".join(users) or "signing config `%s`" % sc.get("name"), "may be" if maybe else "are", ks,
                   " (the signing config is chosen at build time)" if maybe else ""))
    debug_keystores = []
    for sc in scs:
        if sc.get("debug_only_standard") and sc.get("store_file_resolved"):
            debug_keystores.append(sc["store_file_resolved"])
    for k in scan.get("keystores", []):
        if not isinstance(k, dict) or not k.get("file"):
            continue
        if k.get("is_debug_keystore"):
            debug_keystores.append(k["file"])
        elif k.get("tracked_in_git") and k["file"] not in exposed_files:
            linked = any(sc.get("store_file_resolved") == k["file"] for sc in scs)
            if secrets and not linked:
                warnings.append("KEY LIKELY EXPOSED: the keystore `%s` is committed to git, and password-like keys "
                                "are committed too (%s). If one of them is its password, anyone with this repo can "
                                "sign with this key: do not register it, and move to a new key."
                                % (k["file"], ", ".join(secrets)))
            elif not linked:
                warnings.append("The keystore `%s` is committed to git. Keep its passwords out of the repo; if they "
                                "were ever committed, treat the key as exposed and do not register it." % k["file"])
    debug_keystores = sorted(set(debug_keystores))
    if debug_keystores:
        notes.append("Debug keystores in the repo: %s. Debug keys are for ADB installs; this is normal, just never "
                     "register their keys." % ", ".join("`%s`" % f for f in debug_keystores))
    return warnings, notes, gaps


def build(scan, certs, play_keys, as_of, countries, distribution, developer, devices, include_debug, rules):
    channels = (scan or {}).get("channels", {})
    # play_keys: (package or None, sha256) pairs; a bare fingerprint applies to every package
    play_keys = [k if isinstance(k, tuple) else (None, k) for k in (play_keys or [])]
    if distribution == "auto":
        distribution = distribution_from_scan(scan)
    if distribution == "unknown":
        uses_participating = True if set(channels) & PARTICIPATING_CHANNELS else None
    else:
        uses_participating = bool(set(channels) & PARTICIPATING_CHANNELS) or distribution in ("play", "both")
    out = {
        "tool": "checklist.py",
        "as_of": as_of.isoformat(),
        "rules_last_verified": rules["last_verified"],
        "distribution": distribution,
        "warnings": [],
        "notes": [],
        "deadlines": [],
        "account": account_advice(distribution, developer, devices, channels),
        "packages": [],
        "unassigned_keys": [],
        "unmatched_artifacts": [],
    }
    age = (as_of - parse_date(rules["last_verified"])).days
    if age > STALE_DAYS:
        out["warnings"].append("The rollout data was last verified on %s, %d days before %s. Re-check "
                               "developer.android.com/developer-verification before relying on these dates."
                               % (rules["last_verified"], age, as_of))
    if set(channels) & AMBIGUOUS_CHANNELS:
        out["warnings"].append("The repo has a fastlane/metadata/android store listing, which both F-Droid and "
                               "Google Play read. It was not counted as either; ask where users get the app.")
    if distribution == "unknown":
        out["warnings"].append("No distribution channel is known. Ask where users get the app "
                               "(--distribution play|outside|both). Until then, the country table assumes you "
                               "might ship through a participating store.")
    for r in certs:
        if r.get("error"):
            out["warnings"].append("%s: not fingerprinted (%s)." % (r.get("file"), r["error"]))
    for c in countries:
        state, text = country_status(c, as_of, rules, uses_participating)
        out["deadlines"].append({"country": c.upper(), "state": state, "status": text})

    pkgs = []
    for p in (scan or {}).get("packages", []):
        if p["ships"] or include_debug:
            pkgs.append(p)
    sign_warnings, sign_notes, sign_gaps = signing_findings(scan)
    known = {p["package"] for p in pkgs if p["package"]}
    for r in certs:
        if r.get("package") and r["package"] not in known:
            if scan:
                out["unmatched_artifacts"].append({"file": r["file"], "package": r["package"]})
            pkgs.append({"package": r["package"], "pattern": r["package"], "variants": ["(from %s)" % r["file"]],
                         "modules": [], "ships": True, "unresolved": [], "signing_configs": []})
            known.add(r["package"])
    unassigned = [r for r in certs if not r.get("package") and not r.get("error") and r.get("signers")]
    for r in unassigned:
        for k in key_entries(None, [r], [], distribution):
            out["unassigned_keys"].append(dict(k, package="unassigned"))
        if r.get("kind") in ("apk", "aab"):
            out["warnings"].append("%s: package name not read, so its key is listed as unassigned." % r["file"])

    for p in pkgs:
        name = p["package"]
        ships = bool(p.get("ships"))
        entry = {"package": name, "pattern": p["pattern"], "ships": ships,
                 "variants": (p.get("shipping_variants") or p["variants"]) if ships else [],
                 "not_shipped": list(p.get("not_shipped_variants") or ([] if ships else p["variants"])),
                 "keys": [], "gaps": [], "status_checks": []}
        if not name:
            entry["gaps"].append("Package name not resolved (%s). Build the release variant and read it from the "
                                 "APK with cert_fingerprint.py." % "; ".join(p["unresolved"]))
            if p.get("candidates"):
                entry["gaps"].append("Possible package names, none confirmed: %s."
                                     % ", ".join("`%s`" % c for c in p["candidates"]))
            out["packages"].append(entry)
            continue
        entry["keys"] = key_entries(name, [r for r in certs if r.get("package") == name], play_keys, distribution)
        to_register = [k for k in entry["keys"] if k["register"] != "no"]
        if not to_register:
            if distribution in ("play", "both"):
                entry["gaps"].append("No key for this package yet. Copy the app signing key's SHA-256 from %s "
                                     "and pass it with --play-key, and run cert_fingerprint.py on any APK you ship "
                                     "outside Play." % APP_SIGNING_PAGE)
            else:
                entry["gaps"].append("No release signing certificate yet. Build a signed release APK and run "
                                     "cert_fingerprint.py on it, or run the keytool command from the scan.")
        if any(k["role"].startswith("upload key") for k in entry["keys"]) and not any(
                k["role"].startswith("Play app signing") for k in entry["keys"]):
            others = sorted({k["role"] for k in entry["keys"] if not k["role"].startswith("upload key")})
            if others:
                entry["gaps"].append("Play's app signing key is not known yet (you supplied the upload key and: %s). "
                                     "Devices that install from Play see the app signing key; copy its SHA-256 from "
                                     "%s and pass it with --play-key." % ("; ".join(others), APP_SIGNING_PAGE))
            else:
                entry["gaps"].append("Only the upload key is known. Devices that install from Play see the app signing "
                                     "key; get its SHA-256 from Play Console.")
        elif distribution in ("play", "both") and to_register and not any(
                k["role"].startswith("Play app signing") for k in entry["keys"]):
            entry["gaps"].append("Play's app signing key is not known yet (you supplied: %s). If Play App Signing is "
                                 "on, Play installs are signed with it; copy its SHA-256 from %s and pass it with "
                                 "--play-key." % ("; ".join(sorted({k["role"] for k in to_register})),
                                                  APP_SIGNING_PAGE))
        if distribution == "both":
            entry["gaps"].append("You ship on and outside Play. If the APKs outside Play are signed with a key other "
                                 "than Play's app signing key, register that key too (Play Console > Android developer "
                                 "verification > Add key). Users cannot update across different keys.")
        if "F-Droid" in channels and distribution != "play":
            entry["gaps"].append("F-Droid builds are usually signed with F-Droid's key unless the app uses "
                                 "reproducible builds that ship your signature. Download the APK F-Droid serves, run "
                                 "cert_fingerprint.py on it, and register that key (Google's open-source registration "
                                 "guide covers the adi-registration.properties proof).")
        for w in p.get("warnings", []):
            entry["gaps"].append(w)
        if "debug" in (p.get("signing_configs") or []):
            entry["gaps"].insert(0, "Shipped builds (%s) use the `debug` signing config in Gradle. A debug key is "
                                 "different on every machine and must never be registered. Sign these builds with "
                                 "your release key (or confirm your CI replaces the signing config) and register "
                                 "that key." % ", ".join(entry["variants"]) if entry["variants"] else
                                 "Shipped builds use the `debug` signing config in Gradle; sign them with a release "
                                 "key and register that key.")
        for g in sign_gaps.get(name, []):
            entry["gaps"].insert(0, g)
        for k in to_register:
            entry["status_checks"].append(
                'curl -s "%s?certificateFingerprint=%s" -H "X-Goog-Api-Key: $ADI_STATUS_API_KEY"'
                % (STATUS_API % name, k["sha256_hex"]))
        if not to_register:
            entry["status_checks"].append('curl -s "%s" -H "X-Goog-Api-Key: $ADI_STATUS_API_KEY"' % (STATUS_API % name))
        out["packages"].append(entry)
    if out["unassigned_keys"]:
        out["warnings"].append("%d key(s) have no package name (certificate files, or APKs whose manifest was not "
                               "read). They are listed under Unassigned keys; register each only under the package "
                               "names it signs." % len(out["unassigned_keys"]))
    shipped = [e["package"] for e in out["packages"] if e["ships"] and e["package"]]
    if len(shipped) > 1 and any(scope is None for scope, _ in play_keys):
        out["warnings"].append("One --play-key was applied to all %d shipped packages, but each Play app has its own "
                               "app signing key. Pass it as PACKAGE=SHA256 (for example --play-key %s=AB:CD:...) "
                               "so each key is listed only under its own app." % (len(shipped), shipped[0]))
    out["warnings"] = sign_warnings + out["warnings"]
    out["notes"].extend(sign_notes)
    return out


# ---------------------------------------------------------------- Output

def render_markdown(c, rules):
    L = ["# Android developer verification checklist (as of %s)" % c["as_of"], "",
         "> Not legal advice. Rollout dates come from Google's developer.android.com pages, last verified %s. "
         "Google changes them; re-check before you rely on them." % c["rules_last_verified"], ""]
    for w in c["warnings"]:
        L.append("- **Warning:** %s" % w)
    for n in c.get("notes", []):
        L.append("- Note: %s" % n)
    if c["warnings"] or c.get("notes"):
        L.append("")
    L += ["## Enforcement status by country", "", "| Country | State | What applies |", "|---|---|---|"]
    for d in c["deadlines"]:
        L.append("| %s | %s | %s |" % (d["country"], d["state"], d["status"]))
    L += ["", "Applies to certified Android devices on Android 8 (API 26) or higher. ADB installs never need "
              "registration. Users can still install unregistered apps after enabling the advanced flow.", ""]
    a = c["account"]
    L += ["## Account (distribution: %s)" % c["distribution"], "",
          "- **Console:** %s" % a["console"], "- **Account type:** %s" % a["account"],
          "- **Fee:** %s" % a["fee"], "- **Identity:** %s" % a["identity"]]
    if a.get("limit"):
        L.append("- **Limit:** %s" % a["limit"])
    for k, o in (a.get("options") or {}).items():
        L.append("- Option `%s`: %s, %s. %s%s" % (k, o["account"], o["fee"], o["identity"],
                                                 (" " + o["limit"]) if o.get("limit") else ""))
    for n in a.get("notes", []):
        L.append("- %s" % n)
    L += ["", "## Package names", ""]
    if not c["packages"]:
        L.append("No package names. Run scan_project.py on the repo or pass --artifact with a release APK.")
    for p in c["packages"]:
        L += ["### `%s`" % (p["package"] or p["pattern"]), ""]
        if p["variants"]:
            L.append("Ships as: %s" % ", ".join(p["variants"]))
        if p.get("not_shipped"):
            L.append("Not shipped (debug, benchmark or test builds; ADB installs need no registration)%s: %s"
                     % ("" if p["variants"] else ", listed because of --include-debug", ", ".join(p["not_shipped"])))
        L.append("")
        if p["keys"]:
            L += ["| SHA-256 | Role | Register? | From |", "|---|---|---|---|"]
            for k in p["keys"]:
                L.append("| `%s` | %s | %s | `%s` |" % (k["sha256"], k["role"], k["register"], k["from"]))
            L.append("")
        if p["gaps"]:
            L += ["Gaps:", ""] + ["- [ ] %s" % g for g in p["gaps"]] + [""]
        if p["status_checks"]:
            L += ["Check registration (Android Developer ID Status API; needs an API key from a Google Cloud "
                  "project with the API enabled):", "", "```bash"] + p["status_checks"] + ["```", ""]
    if c.get("unassigned_keys"):
        L += ["## Unassigned keys (package unknown)", "",
              "These fingerprints came from files that do not name a package. Register each one only under the "
              "package names it actually signs.", "", "| SHA-256 | Role | From |", "|---|---|---|"]
        for k in c["unassigned_keys"]:
            L.append("| `%s` | %s | `%s` |" % (k["sha256"], k["role"], k["from"]))
        L.append("")
    if c["unmatched_artifacts"]:
        L += ["Artifacts whose package name the scan did not find (added above):", ""]
        L += ["- `%s`: `%s`" % (u["file"], u["package"]) for u in c["unmatched_artifacts"]] + [""]
    L += ["## Register and test", "",
          "1. Sign in to %s and complete identity verification." % c["account"]["console"],
          "2. For each package name above: Register package name, then Add key with the SHA-256 marked "
          "\"yes\". For a package name already installed on devices, the console gives a snippet: put it in "
          "`assets/adi-registration.properties`, sign an APK with the same key and upload it.",
          "3. Wait for the status to read Registered (you get an email).",
          "4. Test on a certified phone running Android 8 or later: install the release build the way users do "
          "(store or downloaded APK, not ADB) and check that no unverified-developer warning appears.",
          "5. Re-run the Status API check after every new signing key or new package name.", ""]
    return "\n".join(L)


def load_scan(path):
    """The JSON scan_project.py --json wrote. Raises ValueError with a clear message for anything else (for
    example the markdown report)."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    hint = ("Rerun it with --json and save that: python3 scan_project.py /path/to/app --json > scan.json")
    try:
        scan = json.loads(text)
    except ValueError:
        what = "a markdown report" if text.lstrip().startswith("#") else "not JSON"
        raise ValueError("%s is %s, not the JSON output of scan_project.py. %s" % (path, what, hint))
    if not isinstance(scan, dict) or not isinstance(scan.get("packages"), list):
        raise ValueError("%s is JSON but not scan_project.py output (no \"packages\" list). %s" % (path, hint))
    return scan


def main(argv=None):
    p = argparse.ArgumentParser(
        description="Per-package Android developer verification checklist: which SHA-256 to register, which "
                    "console and account type, gaps, and enforcement status by country as of a date.")
    p.add_argument("--scan", help="JSON from scan_project.py --json")
    p.add_argument("--certs", action="append", default=[], help="JSON from cert_fingerprint.py --json (repeatable)")
    p.add_argument("--artifact", action="append", default=[],
                   help="APK, AAB or certificate file to fingerprint directly (repeatable)")
    p.add_argument("--play-key", action="append", default=[],
                   help="SHA-256 of the Play app signing key from Play Console (repeatable). Each Play app has its "
                        "own key: write PACKAGE=SHA256 when the repo ships more than one package")
    p.add_argument("--as-of", default=datetime.date.today().isoformat(), help="Date YYYY-MM-DD (default today)")
    p.add_argument("--countries", default="BR,ID,SG,TH,US",
                   help="Comma-separated ISO country codes where users are (default BR,ID,SG,TH,US)")
    p.add_argument("--distribution", choices=("auto", "play", "outside", "both"), default="auto",
                   help="Where the app is distributed (default: inferred from the scan)")
    p.add_argument("--developer", choices=("organization", "individual", "hobbyist", "unknown"), default="unknown")
    p.add_argument("--devices", type=int,
                   help="How many devices the app goes to (over 50 needs full distribution; 50 or fewer with no "
                        "public channel can use limited distribution)")
    p.add_argument("--include-debug", action="store_true", help="Also list debug-only package names")
    p.add_argument("--json", action="store_true", help="Output JSON instead of markdown")
    p.add_argument("--format", choices=("markdown", "json"), help="Same as --json when set to json")
    args = p.parse_args(argv)
    try:
        as_of = parse_date(args.as_of)
        play_keys = []
        for k in args.play_key:
            scope, _, fp = k.rpartition("=")
            play_keys.append((scope.strip() or None, norm_fp(fp)))
    except ValueError as e:
        p.error(str(e))
    countries, country_warnings, country_errors = check_countries(
        [c for c in args.countries.split(",") if c.strip()])
    if country_errors:
        p.error("; ".join(country_errors))
    scan = None
    if args.scan:
        try:
            scan = load_scan(args.scan)
        except (OSError, ValueError) as e:
            sys.stderr.write("checklist.py: error: %s\n" % e)
            return 1
    if (not scan and not args.certs and not args.artifact and args.developer == "unknown"
            and args.distribution == "auto"):
        p.error("give --scan, --certs or --artifact, or at least --developer and --distribution for account and "
                "deadline advice without a project")
    rules = load_rules()
    certs = load_cert_results(args.certs, args.artifact)
    result = build(scan, certs, play_keys, as_of, countries, args.distribution, args.developer, args.devices,
                   args.include_debug, rules)
    result["warnings"].extend(country_warnings)
    if args.json or args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        sys.stdout.write(render_markdown(result, rules))
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
