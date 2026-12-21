"""Tests for checklist.py and the rules.json timeline data."""
import contextlib
import datetime
import io
import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(HERE, "..", "skills", "android-developer-verification")
sys.path.insert(0, os.path.join(SKILL, "scripts"))
sys.path.insert(0, HERE)

import apk_builder  # noqa: E402
import checklist as cl  # noqa: E402

RULES = cl.load_rules()
D = datetime.date
with open(os.path.join(HERE, "fixtures", "release_rsa.der"), "rb") as f:
    RSA_DER = f.read()
with open(os.path.join(HERE, "fixtures", "android_debug.der"), "rb") as f:
    DEBUG_DER = f.read()
with open(os.path.join(HERE, "fixtures", "CERT.RSA"), "rb") as f:
    PKCS7 = f.read()
RSA_SHA256 = "90:02:EE:8A:9C:4D:BD:BE:08:FE:4D:D4:D8:10:31:15:0A:0D:E4:4F:41:97:EC:17:8B:90:8B:06:B7:DE:15:C7"
PLAY_KEY = "AA:" * 31 + "AA"


def scan(packages, channels=None, signing=None):
    return {"packages": packages, "channels": channels or {}, "signing_configs": signing or []}


def pkg(name, ships=True, unresolved=None):
    return {"package": name, "pattern": name or "<x>", "variants": ["release"], "modules": ["app/build.gradle"],
            "ships": ships, "unresolved": unresolved or [], "signing_configs": ["release"]}


class Deadlines(unittest.TestCase):
    def test_phase1_country_before_and_after(self):
        self.assertEqual(cl.country_status("BR", D(2026, 9, 29), RULES)[0], "upcoming")
        state, text = cl.country_status("br", D(2026, 9, 30), RULES)
        self.assertEqual(state, "enforced")
        self.assertIn("2026-09-30", text)

    def test_phase1_country_with_non_participating_channels(self):
        state, text = cl.country_status("ID", D(2026, 12, 17), RULES, uses_participating_store=False)
        self.assertEqual(state, "enforced")
        self.assertIn("not among them", text)

    def test_other_country_over_time(self):
        self.assertEqual(cl.country_status("US", D(2026, 12, 17), RULES)[0], "upcoming")
        self.assertEqual(cl.country_status("DE", D(2027, 1, 15), RULES)[0], "rolling-out")
        self.assertEqual(cl.country_status("JP", D(2027, 3, 1), RULES)[0], "expected")

    def test_stale_rules_warning(self):
        c = cl.build(scan([pkg("a.b")]), [], [], D(2027, 6, 1), ["US"], "outside", "individual", None, False, RULES)
        self.assertTrue(any("last verified" in w for w in c["warnings"]))
        c = cl.build(scan([pkg("a.b")]), [], [], D(2026, 12, 20), ["US"], "outside", "individual", None, False, RULES)
        self.assertFalse(any("last verified" in w for w in c["warnings"]))


class Packages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def apk(self, name, package, der, **kw):
        path = os.path.join(self.tmp.name, name)
        with open(path, "wb") as f:
            f.write(apk_builder.build_apk(package, v2_certs=[der], **kw))
        return path

    def run_build(self, s, artifacts=(), play_keys=(), distribution="auto", developer="unknown", devices=None):
        certs = cl.load_cert_results([], list(artifacts))
        return cl.build(s, certs, list(play_keys), D(2026, 12, 17), ["BR", "US"], distribution, developer,
                        devices, False, RULES)

    def test_release_apk_key_is_registered(self):
        c = self.run_build(scan([pkg("com.acme.app"), pkg("com.acme.app.debug", ships=False)],
                                {"GitHub releases (APK)": ["x"]}),
                           [self.apk("r.apk", "com.acme.app", RSA_DER)])
        self.assertEqual(c["distribution"], "outside")
        self.assertEqual(c["account"]["console"], "Android Developer Console")
        self.assertEqual([p["package"] for p in c["packages"]], ["com.acme.app"])
        k = c["packages"][0]["keys"][0]
        self.assertEqual((k["sha256"], k["register"]), (RSA_SHA256, "yes"))
        self.assertIn(RSA_SHA256.replace(":", "").lower(), c["packages"][0]["status_checks"][0])
        self.assertNotIn("AIza", json.dumps(c))  # no API key is ever embedded

    def test_debug_key_never_registered(self):
        c = self.run_build(scan([pkg("com.acme.app")]), [self.apk("d.apk", "com.acme.app", DEBUG_DER)],
                           distribution="outside")
        k = c["packages"][0]["keys"][0]
        self.assertEqual(k["register"], "no")
        self.assertTrue(any("No release signing certificate" in g for g in c["packages"][0]["gaps"]))

    def test_play_upload_key_gap_and_play_key(self):
        aab = os.path.join(self.tmp.name, "a.aab")
        with open(aab, "wb") as f:
            f.write(apk_builder.build_aab("com.acme.play", PKCS7))
        s = scan([pkg("com.acme.play")], {"Google Play": ["plugin"]})
        c = self.run_build(s, [aab])
        self.assertEqual(c["account"]["console"], "Google Play Console")
        self.assertTrue(any("Only the upload key" in g for g in c["packages"][0]["gaps"]))
        c = self.run_build(s, [aab], play_keys=[PLAY_KEY])
        self.assertFalse(any("Only the upload key" in g for g in c["packages"][0]["gaps"]))
        roles = [k["role"] for k in c["packages"][0]["keys"]]
        self.assertTrue(any(r.startswith("Play app signing") for r in roles))

    def test_both_channels_and_fdroid_gaps(self):
        s = scan([pkg("org.fdroid.app")], {"Google Play": ["x"], "F-Droid": ["y"]})
        c = self.run_build(s, [self.apk("r.apk", "org.fdroid.app", RSA_DER)])
        self.assertEqual(c["distribution"], "both")
        gaps = " ".join(c["packages"][0]["gaps"])
        self.assertIn("register that key too", gaps)
        self.assertIn("F-Droid", gaps)

    def test_unresolved_package(self):
        c = self.run_build(scan([pkg(None, unresolved=["applicationId = System.getenv(\"X\")"])]),
                           distribution="outside")
        self.assertTrue(c["packages"][0]["gaps"][0].startswith("Package name not resolved"))

    def test_artifact_without_scan_and_unmatched(self):
        c = self.run_build(scan([pkg("com.one")]), [self.apk("o.apk", "com.other", RSA_DER)], distribution="outside")
        self.assertEqual(c["unmatched_artifacts"][0]["package"], "com.other")
        self.assertIn("com.other", [p["package"] for p in c["packages"]])

    def test_source_stamp_means_play_key(self):
        c = self.run_build(scan([pkg("com.p")]), [self.apk("p.apk", "com.p", RSA_DER, stamp=True)],
                           distribution="play")
        self.assertTrue(c["packages"][0]["keys"][0]["role"].startswith("Play app signing"))

    def test_hobbyist_limits(self):
        c = self.run_build(scan([pkg("me.toy")]), distribution="outside", developer="hobbyist", devices=10)
        self.assertEqual(c["account"]["account"], "Limited distribution")
        self.assertEqual(c["account"]["notes"], [])
        c = self.run_build(scan([pkg("me.toy")], {"F-Droid": ["x"]}), distribution="outside",
                           developer="hobbyist", devices=500)
        notes = " ".join(c["account"]["notes"])
        self.assertIn("50-device limit", notes)
        self.assertIn("F-Droid", notes)

    def test_organization_and_unknown_developer(self):
        c = self.run_build(scan([pkg("com.org")]), distribution="outside", developer="organization")
        self.assertIn("D-U-N-S", c["account"]["identity"])
        c = self.run_build(scan([pkg("com.org")]), distribution="outside")
        self.assertEqual(set(c["account"]["options"]), {"organization", "individual", "hobbyist"})

    def test_committed_secret_warning_passes_through_without_value(self):
        s = scan([pkg("com.x")], signing=[{"warnings": ["storePassword is a plain-text literal committed in "
                                                         "app/build.gradle:9 (value not shown)."]}])
        c = self.run_build(s, distribution="outside")
        self.assertTrue(any("Signing secret exposure" in w for w in c["warnings"]))


class Cli(unittest.TestCase):
    def test_markdown_json_and_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            sp = os.path.join(tmp, "scan.json")
            with open(sp, "w") as f:
                json.dump(scan([pkg("com.cli")], {"Google Play": ["x"]}), f)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cl.main(["--scan", sp, "--as-of", "2026-12-17", "--play-key", PLAY_KEY.lower().replace(":", "")])
            md = out.getvalue()
            self.assertIn("# Android developer verification checklist (as of 2026-12-17)", md)
            self.assertIn("Not legal advice", md)
            self.assertIn(PLAY_KEY, md)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cl.main(["--scan", sp, "--json", "--countries", "TH"])
            self.assertEqual(json.loads(out.getvalue())["deadlines"][0]["country"], "TH")
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                cl.main(["--scan", sp, "--play-key", "not-a-fingerprint"])
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                cl.main([])


class RulesMatchReference(unittest.TestCase):
    """rules.json and references/rules-and-timeline.md must be updated together."""

    def test_dates_and_verified_date_appear_in_reference(self):
        with open(os.path.join(SKILL, "references", "rules-and-timeline.md"), encoding="utf-8") as f:
            ref = f.read()
        self.assertIn("Last verified: %s" % RULES["last_verified"], ref)
        for phase in RULES["phases"]:
            self.assertIn(phase["start"][:7], ref)
        self.assertIn(str(RULES["accounts"]["adc_limited"]["device_limit"]), ref)
        for s in RULES["participating_stores"]:
            self.assertIn(s.split(" (")[0], ref)
        for src in {u for ph in RULES["phases"] for u in ph["sources"]}:
            self.assertIn(src, ref)

    def test_phases_are_ordered_iso_dates(self):
        starts = [datetime.date.fromisoformat(p["start"]) for p in RULES["phases"]]
        self.assertEqual(starts, sorted(starts))
        self.assertTrue(re.match(r"^\d{4}-\d{2}-\d{2}$", RULES["last_verified"]))


class ReviewRegressions(unittest.TestCase):
    """Regression tests for the independent review (finding numbers in test names)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def path(self, name, data):
        p = os.path.join(self.tmp.name, name)
        with open(p, "wb" if isinstance(data, bytes) else "w") as f:
            f.write(data)
        return p

    def test_06_08_bad_artifacts_become_warnings_not_crashes(self):
        certs = cl.load_cert_results([], [
            self.path("bad.aab", b"not a zip"),
            self.path("r.apk", apk_builder.build_apk("com.x", v1_rsa=b"\x30\x80" * 5000)),
            self.path("trunc.apk", apk_builder.build_apk("com.x", v2_certs=[RSA_DER])[:-30]),
        ])
        c = cl.build(scan([pkg("com.x")]), certs, [], D(2026, 12, 17), ["US"], "outside", "individual", None,
                     False, RULES)
        warn = " ".join(c["warnings"])
        self.assertIn("bad.aab: not fingerprinted", warn)
        self.assertIn("trunc.apk: not fingerprinted", warn)

    def test_08_list_shaped_certs_json_and_unassigned_keys(self):
        lst = [{"file": "x.apk", "kind": "apk", "signers": [{"sha256": RSA_SHA256}], "warnings": []},
               {"file": "y.apk", "kind": "apk", "package": "com.y", "signers": [], "warnings": []}]
        certs = cl.load_cert_results([self.path("list.json", json.dumps(lst)),
                                      self.path("junk.json", "[1, 2]"), self.path("broken.json", "{")], [])
        c = cl.build(scan([pkg("com.y")]), certs, [], D(2026, 12, 17), ["US"], "outside", "individual", None,
                     False, RULES)
        self.assertEqual([k["sha256"] for k in c["unassigned_keys"]], [RSA_SHA256])
        self.assertEqual(c["unassigned_keys"][0]["package"], "unassigned")
        warn = " ".join(c["warnings"])
        self.assertIn("junk.json: not fingerprinted", warn)
        self.assertIn("broken.json: not fingerprinted", warn)
        self.assertIn("x.apk: package name not read", warn)
        y = [p for p in c["packages"] if p["package"] == "com.y"][0]
        self.assertEqual(y["keys"], [])  # unassigned keys are not attached to every package
        md = cl.render_markdown(c, RULES)
        self.assertIn("Unassigned keys", md)
        self.assertIn(RSA_SHA256, md)

    def test_08_certificate_file_is_unassigned(self):
        der = self.path("c.der", RSA_DER)
        c = cl.build(scan([pkg("com.a"), pkg("com.b")]), cl.load_cert_results([], [der]), [], D(2026, 12, 17),
                     ["US"], "outside", "individual", None, False, RULES)
        self.assertEqual(len(c["unassigned_keys"]), 1)
        self.assertTrue(all(p["keys"] == [] for p in c["packages"]))

    def test_10_unknown_distribution_wording(self):
        state, text = cl.country_status("BR", D(2026, 12, 17), RULES, None)
        self.assertEqual(state, "enforced")
        self.assertIn("Distribution unknown", text)
        self.assertIn("ENFORCED now", text)
        state, text = cl.country_status("BR", D(2026, 9, 1), RULES, None)
        self.assertEqual(state, "upcoming")
        c = cl.build(scan([pkg("com.a")]), [], [], D(2026, 12, 17), ["BR"], "auto", "unknown", None, False, RULES)
        self.assertEqual(c["distribution"], "unknown")
        self.assertIn("Distribution unknown", c["deadlines"][0]["status"])

    def test_10_other_participating_store_counts(self):
        c = cl.build(scan([pkg("com.a")], {"Xiaomi GetApps": ["x"]}), [], [], D(2026, 12, 17), ["BR"], "auto",
                     "unknown", None, False, RULES)
        self.assertEqual(c["distribution"], "outside")
        self.assertTrue(c["deadlines"][0]["status"].startswith("ENFORCED since"))

    def test_11_fastlane_only_is_not_outside_play(self):
        for name in ("fastlane store listing (F-Droid or Google Play: ask)", "F-Droid or Google Play"):
            s = scan([pkg("com.a")], {name: ["fastlane/metadata/android store listing (x)"]})
            self.assertEqual(cl.distribution_from_scan(s), "unknown")
            c = cl.build(s, [], [], D(2026, 12, 17), ["BR"], "auto", "unknown", None, False, RULES)
            self.assertTrue(any("fastlane" in w and "ask" in w for w in c["warnings"]))
            self.assertFalse(any("F-Droid builds" in g for g in c["packages"][0]["gaps"]))

    def test_15_menu_name_marked_unverified(self):
        c = cl.build(scan([pkg("com.a")], {"Google Play": ["x"]}), [], [], D(2026, 12, 17), ["US"], "auto",
                     "unknown", None, False, RULES)
        gaps = " ".join(c["packages"][0]["gaps"])
        self.assertIn("unverified", gaps)
        self.assertNotIn("Console (Test and release > App integrity)", gaps)

    def test_candidates_from_conditional_scan_are_shown(self):
        p = pkg(None, unresolved=["applicationIdSuffix set only when `if (x)`"])
        p["candidates"] = ["com.a", "com.a.t"]
        c = cl.build(scan([p]), [], [], D(2026, 12, 17), ["US"], "outside", "unknown", None, False, RULES)
        self.assertIn("`com.a.t`", " ".join(c["packages"][0]["gaps"]))


class AcceptanceRegressions(unittest.TestCase):
    """Regression tests for the acceptance-testing bug list (bug numbers in test names)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def build(self, s, certs=(), distribution="outside", developer="unknown", devices=None, countries=("US",)):
        return cl.build(s, list(certs), [], D(2026, 12, 17), list(countries), distribution, developer, devices,
                        False, RULES)

    @staticmethod
    def exposed_scan():
        s = scan([pkg("dev.conf")], {"GitHub releases (APK)": ["x"]})
        s["secrets"] = [{"file": "gradle.properties", "line": 3, "key": "RELEASE_STORE_PASSWORD",
                         "value": "(present, not shown)", "tracked_in_git": True},
                        {"file": "local.properties", "line": 1, "key": "pwd", "value": "(present, not shown)",
                         "tracked_in_git": False}]
        s["keystores"] = [{"file": "app/confetti.keystore", "tracked_in_git": True, "is_debug_keystore": False},
                          {"file": "keystores/debug.keystore", "tracked_in_git": True, "is_debug_keystore": True},
                          {"file": "keystores/debug-bwa.keystore", "tracked_in_git": True,
                           "is_debug_keystore": True}]
        s["signing_configs"] = [
            {"name": "githubRelease", "file": "app/build.gradle.kts", "line": 18, "module": "app/build.gradle.kts",
             "store_file_resolved": "app/confetti.keystore", "store_file_tracked_in_git": True,
             "password_committed": True, "password_committed_at": ["app/build.gradle.kts:20"], "key_exposed": True,
             "used_by_shipping": ["githubRelease"], "used_by_shipping_conditionally": [],
             "shipping_packages": ["dev.conf"],
             "warnings": ["storePassword is a plain-text literal committed in app/build.gradle.kts:20 (value not "
                          "shown).", "KEY EXPOSED: the keystore ..."]},
            {"name": "debugBwa", "file": "app/build.gradle.kts", "line": 12, "module": "app/build.gradle.kts",
             "store_file_resolved": "keystores/debug-bwa.keystore", "store_file_tracked_in_git": True,
             "password_committed": True, "debug_only_standard": True, "used_by_shipping": [], "warnings": []},
        ]
        return s

    def test_bug01_committed_password_and_exposed_key_are_surfaced(self):
        c = self.build(self.exposed_scan())
        warn = " ".join(c["warnings"])
        self.assertIn("`gradle.properties:3` `RELEASE_STORE_PASSWORD`", warn)
        self.assertNotIn("local.properties", warn)  # untracked
        self.assertIn("KEY EXPOSED: the keystore `app/confetti.keystore`", warn)
        self.assertIn("Do not register it", warn)
        self.assertNotIn("rotate it if passwords were ever committed", warn)
        md = cl.render_markdown(c, RULES)
        self.assertIn("RELEASE_STORE_PASSWORD", md)
        self.assertNotIn("(present, not shown)", md)

    def test_bug01_unlinked_committed_keystore_with_committed_password(self):
        s = scan([pkg("com.k")])
        s["secrets"] = [{"file": "gradle.properties", "line": 3, "key": "RELEASE_STORE_PASSWORD",
                         "tracked_in_git": True}]
        s["keystores"] = [{"file": "release.jks", "tracked_in_git": True, "is_debug_keystore": False}]
        warn = " ".join(self.build(s)["warnings"])
        self.assertIn("KEY LIKELY EXPOSED: the keystore `release.jks`", warn)
        self.assertIn("`gradle.properties:3` `RELEASE_STORE_PASSWORD`", warn)

    def test_bug04_shipped_build_with_exposed_key_and_debug_keystores_note(self):
        c = self.build(self.exposed_scan())
        gaps = " ".join(c["packages"][0]["gaps"])
        self.assertIn("Shipped builds (githubRelease) are signed with `app/confetti.keystore`", gaps)
        self.assertIn("a key anyone with the repo can use", gaps)
        notes = " ".join(c["notes"])
        self.assertIn("`keystores/debug-bwa.keystore`", notes)
        self.assertIn("`keystores/debug.keystore`", notes)
        warn = " ".join(c["warnings"])
        self.assertNotIn("debug.keystore", warn)
        self.assertNotIn("debug-bwa", warn)
        self.assertIn("- Note: Debug keystores", cl.render_markdown(c, RULES))

    def test_bug05_public_channel_means_full_distribution(self):
        fd = scan([pkg("me.toy")], {"F-Droid": ["x"]})
        c = self.build(fd)
        self.assertNotEqual(c["account"]["account"], "Choose one")
        self.assertIn("Full distribution", c["account"]["account"])
        self.assertEqual(set(c["account"]["options"]), {"individual", "organization"})
        notes = " ".join(c["account"]["notes"])
        self.assertIn("F-Droid", notes)
        self.assertIn("no commercial intent", notes)
        c = self.build(fd, developer="hobbyist", devices=10)
        self.assertTrue(c["account"]["account"].startswith("Full distribution"))
        # --devices without --developer
        c = self.build(scan([pkg("me.toy")]), devices=80)
        self.assertTrue(c["account"]["account"].startswith("Full distribution"))
        self.assertIn("80 devices", " ".join(c["account"]["notes"]))
        c = self.build(scan([pkg("me.toy")]), devices=20)
        self.assertEqual(c["account"]["account"], "Choose one")
        self.assertIn("hobbyist", c["account"]["options"])
        self.assertIn("limited distribution fits", " ".join(c["account"]["notes"]))
        c = self.build(scan([pkg("me.toy")]), developer="hobbyist", devices=500)
        self.assertTrue(c["account"]["account"].startswith("Full distribution"))
        md = cl.render_markdown(c, RULES)
        self.assertIn("**Account type:** Full distribution", md)
        # limited distribution's conditions come from the references
        with open(os.path.join(SKILL, "references", "account-types.md"), encoding="utf-8") as f:
            self.assertIn("no commercial intent", f.read())

    def test_bug06_play_signing_gap_matches_what_was_supplied(self):
        aab = os.path.join(self.tmp.name, "a.aab")
        with open(aab, "wb") as f:
            f.write(apk_builder.build_aab("com.acme.play", PKCS7))
        apk = os.path.join(self.tmp.name, "r.apk")
        with open(apk, "wb") as f:
            f.write(apk_builder.build_apk("com.acme.play", v2_certs=[RSA_DER]))
        s = scan([pkg("com.acme.play")], {"Google Play": ["x"], "GitHub releases (APK)": ["y"]})
        c = self.build(s, cl.load_cert_results([], [aab, apk]), distribution="auto")
        gaps = " ".join(c["packages"][0]["gaps"])
        self.assertNotIn("Only the upload key is known", gaps)
        self.assertIn("Play's app signing key is not known yet", gaps)
        self.assertIn("release signing key (from the APK)", gaps)
        c = self.build(s, cl.load_cert_results([], [apk]), distribution="auto")
        self.assertIn("Play's app signing key is not known yet", " ".join(c["packages"][0]["gaps"]))

    def test_bug07_markdown_scan_gives_clear_error(self):
        md = os.path.join(self.tmp.name, "scan.md")
        with open(md, "w") as f:
            f.write("# Android developer verification scan: `x`\n\nScanned ...\n")
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = cl.main(["--scan", md])
        self.assertEqual(code, 1)
        self.assertIn("markdown", err.getvalue())
        self.assertIn("--json", err.getvalue())
        other = os.path.join(self.tmp.name, "other.json")
        with open(other, "w") as f:
            f.write('{"results": []}')
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cl.main(["--scan", other]), 1)
        self.assertIn("not scan_project.py output", err.getvalue())
        with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as f:
            step1 = f.read().split("### 1. Scan the repo")[1].split("### 2.")[0]
        self.assertIn("--json > scan.json", step1)
        self.assertIn("refuses the markdown", step1)

    def test_bug09_ships_as_lists_only_shipping_variants(self):
        p = pkg("com.ship")
        p.update(variants=["debug", "release", "benchmark"], shipping_variants=["release"],
                 not_shipped_variants=["debug (debug build type)", "benchmark (benchmark or test build type)"])
        c = self.build(scan([p]))
        self.assertEqual(c["packages"][0]["variants"], ["release"])
        md = cl.render_markdown(c, RULES)
        self.assertIn("Ships as: release\n", md)
        self.assertIn("Not shipped (debug, benchmark or test builds", md)
        self.assertIn("benchmark (benchmark or test build type)", md)

    def test_bug11_country_codes_are_validated(self):
        valid, warnings, errors = cl.check_countries(["br", "XX", "UK", "gb", "GB"])
        self.assertEqual(valid, ["BR", "GB"])
        self.assertEqual(errors, [])
        self.assertTrue(any("`XX`" in w for w in warnings))
        self.assertTrue(any("`UK`" in w and "use GB" in w for w in warnings))
        self.assertEqual(len(cl.ISO_COUNTRIES), 250)  # 249 assigned codes plus XK
        sp = os.path.join(self.tmp.name, "scan.json")
        with open(sp, "w") as f:
            json.dump(scan([pkg("com.c")]), f)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cl.main(["--scan", sp, "--json", "--countries", "XX,UK,DE"])
        data = json.loads(out.getvalue())
        self.assertEqual([d["country"] for d in data["deadlines"]], ["DE"])
        self.assertTrue(any("use GB" in w for w in data["warnings"]))
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            cl.main(["--scan", sp, "--countries", "USA"])

    def test_bug12_upload_rsa_is_listed_as_upload_key(self):
        path = os.path.join(self.tmp.name, "UPLOAD.RSA")
        with open(path, "wb") as f:
            f.write(PKCS7)
        c = self.build(scan([pkg("com.u")]), cl.load_cert_results([], [path]))
        self.assertTrue(c["unassigned_keys"][0]["role"].startswith("upload key"))


if __name__ == "__main__":
    unittest.main()


class Round2Fixes(unittest.TestCase):
    """Fixes from the second round of testing (2026-12-17)."""

    def build(self, s, **kw):
        args = dict(certs=[], play_keys=[], as_of=datetime.date(2026, 12, 17), countries=["BR", "US"],
                    distribution="auto", developer="unknown", devices=None, include_debug=False,
                    rules=cl.load_rules())
        args.update(kw)
        return cl.build(s, **args)

    def test_release_signed_with_debug_config_is_a_gap(self):
        p = pkg("com.acme.debugsigned")
        p["signing_configs"] = ["debug"]
        c = self.build(scan([p], {"Google Play": ["plugin"]}))
        self.assertTrue(any("`debug` signing config" in g for g in c["packages"][0]["gaps"]))

    def test_play_key_scoped_to_one_package(self):
        s = scan([pkg("com.acme.one"), pkg("com.acme.two")], {"Google Play": ["plugin"]})
        c = self.build(s, play_keys=[("com.acme.one", PLAY_KEY)])
        keys = {e["package"]: [k["from"] for k in e["keys"]] for e in c["packages"]}
        self.assertIn("--play-key", keys["com.acme.one"])
        self.assertNotIn("--play-key", keys["com.acme.two"])
        c = self.build(s, play_keys=[PLAY_KEY])
        self.assertTrue(any("each Play app has its own" in w for w in c["warnings"]))

    def test_play_only_drops_fdroid_gap(self):
        s = scan([pkg("com.acme.fd")], {"F-Droid": ["metadata"]})
        c = self.build(s, distribution="play")
        self.assertFalse(any("F-Droid builds" in g for g in c["packages"][0]["gaps"]))
