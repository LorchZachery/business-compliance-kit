"""Tests for the skill's scripts. Run: python3 -m unittest discover -s tests"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "skills", "app-business-review", "scripts")
ASSETS = os.path.join(HERE, "..", "skills", "app-business-review", "assets")
FIX = os.path.join(HERE, "fixtures")
sys.path.insert(0, SCRIPTS)

import cost_model  # noqa: E402
import license_audit  # noqa: E402
import privacy_sync  # noqa: E402
import scan_app  # noqa: E402


def run(script, *args):
    out = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + list(args),
                         capture_output=True, text=True, check=True)
    return out.stdout


class ScanExpo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = json.loads(run("scan_app.py", os.path.join(FIX, "expo_app"), "--json"))

    def test_platforms(self):
        for p in ("expo", "react-native", "ios", "android", "backend"):
            self.assertIn(p, self.r["platforms"])

    def test_sdks(self):
        for name in ("Firebase Analytics", "RevenueCat", "Sentry", "Supabase", "OpenAI API", "Stripe",
                     "Location library", "Camera / photo picker"):
            self.assertIn(name, self.r["sdks"])

    def test_usage_strings(self):
        flags = {u["key"]: u["vague"] for u in self.r["ios_usage_strings"]}
        self.assertTrue(flags["NSCameraUsageDescription"])
        self.assertFalse(flags["NSLocationWhenInUseUsageDescription"])
        self.assertTrue(flags["expo-image-picker: photosPermission"])

    def test_inventory(self):
        inv = self.r["inventory"]
        for dt in ("precise_location", "photos_videos", "contacts", "crash_data", "user_content", "purchase_history"):
            self.assertIn(dt, inv)
        self.assertFalse(inv["phone"]["confirmed"])  # code reference only

    def test_signals_and_hygiene(self):
        h = self.r["hygiene"]
        self.assertTrue(self.r["signals"]["account_deletion"])
        self.assertFalse(self.r["signals"]["restore_purchases"])
        self.assertIn("supabase/seed.sql", h["seed_files"])
        self.assertTrue(any("config.toml" in x for x in h["test_otp_or_phone"]))
        self.assertTrue(h["placeholder_text"])
        self.assertTrue(any("http://api.trailmeet.app" in x for x in h["cleartext_http"]))
        self.assertTrue(any("gmail.com" in x for x in h["free_mail_contacts"]))
        self.assertIn("https://trailmeet.app/privacy", self.r["public_page_urls"])

    def test_expo_manifest(self):
        self.assertEqual(len(self.r["privacy_manifests"]), 1)
        self.assertIn("NSPrivacyAccessedAPICategoryUserDefaults", self.r["privacy_manifests"][0]["accessed_apis"])

    def test_markdown_renders(self):
        md = run("scan_app.py", os.path.join(FIX, "expo_app"))
        self.assertIn("## Data inventory", md)
        self.assertIn("VAGUE", md)


class ScanNative(unittest.TestCase):
    def test_ios(self):
        r = scan_app.scan(os.path.join(FIX, "native_ios"))
        self.assertEqual(r["platforms"], ["ios"])
        self.assertEqual({"Google AdMob / Ad ID", "Firebase Analytics", "Sentry", "RevenueCat"}, set(r["sdks"]))
        self.assertEqual(set(r["required_reason_api_usage"]), {
            "NSPrivacyAccessedAPICategoryUserDefaults", "NSPrivacyAccessedAPICategorySystemBootTime",
            "NSPrivacyAccessedAPICategoryDiskSpace"})
        self.assertTrue(r["inventory"]["device_id"]["tracking"])

    def test_android(self):
        r = scan_app.scan(os.path.join(FIX, "android_app"))
        perms = {p["permission"]: p["note"] for p in r["android_permissions"]}
        self.assertIn("Restricted", perms["ACCESS_BACKGROUND_LOCATION"])
        self.assertIn("Restricted", perms["QUERY_ALL_PACKAGES"])
        self.assertIn("foreground service", perms["FOREGROUND_SERVICE_LOCATION"])
        self.assertIn("Google AdMob / Ad ID", r["sdks"])  # from libs.versions.toml
        self.assertIn("Firebase Crashlytics", r["sdks"])  # from build.gradle.kts
        self.assertTrue(any("usesCleartextTraffic" in x for x in r["hygiene"]["android_config"]))

    def test_vague(self):
        self.assertTrue(scan_app.vague("Needs camera"))
        self.assertTrue(scan_app.vague("This app needs access to your camera"))
        self.assertFalse(scan_app.vague("We use the camera so you can scan trail receipts."))

    def test_dependency_parsers(self):
        self.assertEqual(scan_app.deps_pubspec("dependencies:\n  flutter:\n    sdk: flutter\n  shared_preferences: ^2.0.0\ndev_dependencies:\n  test: any\n"),
                         [("shared_preferences", "^2.0.0", False), ("test", "any", True)])
        self.assertEqual(scan_app.deps_requirements("openai==1.0  # x\n-r base.txt\n"), [("openai", "==1.0", False)])


class PrivacySync(unittest.TestCase):
    def test_ios_manifest_gaps(self):
        out = privacy_sync.run(os.path.join(FIX, "native_ios"))
        must = [f["finding"] for f in out["findings"] if f["severity"] == "must"]
        self.assertTrue(any("DiskSpace" in m for m in must))
        self.assertTrue(any("SystemBootTime" in m for m in must))
        self.assertTrue(any("NSPrivacyTracking is false" in m for m in must))
        self.assertFalse(any("UserDefaults" in m for m in must))

    def test_policy_compare(self):
        repo = os.path.join(FIX, "expo_app")
        out = privacy_sync.run(repo, [os.path.join(repo, "legal", "privacy-policy.md")])
        text = json.dumps(out["findings"])
        self.assertIn("Photos or Videos", text)          # collected, not in policy
        self.assertIn("Sentry (Sentry)", text)           # processor not named
        self.assertIn("We never share", text)            # risky promise
        self.assertIn("Legal entity name", text)         # no LLC named
        self.assertIn("How to delete your account", text)
        self.assertIn("health", text)                    # policy says health, code doesn't
        rows = {row[0] for row in out["drafts"]["app_store_label"]}
        self.assertIn("Precise Location", rows)
        self.assertIn("Phone Number (possible)", rows)

    def test_cli_markdown(self):
        md = run("privacy_sync.py", os.path.join(FIX, "native_ios"))
        self.assertIn("## Draft App Store privacy label", md)
        self.assertIn("## Draft Google Play Data safety", md)


class Licenses(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(license_audit.classify("MIT")[0], "ok")
        self.assertEqual(license_audit.classify("(MIT OR GPL-3.0)")[0], "ok")
        self.assertEqual(license_audit.classify("LGPL-2.1-or-later")[0], "medium")
        self.assertEqual(license_audit.classify("GPL-3.0-only")[0], "high")
        self.assertEqual(license_audit.classify("BUSL-1.1")[0], "high")
        self.assertEqual(license_audit.classify("BSL-1.0")[0], "ok")
        self.assertEqual(license_audit.classify("Unlicense")[0], "ok")
        self.assertEqual(license_audit.classify("UNLICENSED")[0], "medium")
        self.assertEqual(license_audit.classify(None)[0], "medium")

    def test_expo(self):
        res = license_audit.audit(os.path.join(FIX, "expo_app"))
        sev = {p["name"]: p["severity"] for p in res["flagged"]}
        self.assertEqual(sev["some-gpl-lib"], "high")
        self.assertEqual(sev["strangelib"], "high")      # AGPL from .venv METADATA classifier
        self.assertEqual(sev["agpl-dev-tool"], "low")    # dev only
        self.assertEqual(sev["nolicense-pkg"], "medium")
        self.assertNotIn("dual-lib", sev)
        self.assertNotIn("openai", sev)

    def test_pods_and_unchecked(self):
        res = license_audit.audit(os.path.join(FIX, "native_ios"))
        self.assertEqual({p["name"] for p in res["flagged"]}, {"SomeGPLPod", "Google-Mobile-Ads-SDK"})
        self.assertIn("purchases-ios", res["not_checked"]["swiftpm"])
        res = license_audit.audit(os.path.join(FIX, "android_app"))
        self.assertEqual(len(res["not_checked"]["gradle"]), 2)


class Costs(unittest.TestCase):
    def test_math(self):
        cfg = {"target_gross_margin": 0.5, "store_fee": 0.0, "paying_ratio": 0.5, "user_tiers": [10, 1000],
               "services": [{"name": "db", "fixed": [[0, 0], [100, 50]]},
                            {"name": "api", "unit_price": 2.0, "per_user": 1, "free_units": 10}]}
        res = cost_model.model(cfg)
        self.assertEqual(res["totals"], [0.0, 50 + 990 * 2.0])
        self.assertAlmostEqual(res["cost_per_user"][1], 2.03)
        self.assertAlmostEqual(res["price_per_paying_user"][1], 2.03 / 0.5 / 0.5)

    def test_example_file(self):
        md = run("cost_model.py", os.path.join(ASSETS, "example-usage.json"))
        self.assertIn("**Total**", md)
        self.assertIn("1,000,000 users", md)

    def test_bad_input(self):
        bad = subprocess.run([sys.executable, os.path.join(SCRIPTS, "cost_model.py"), os.path.join(FIX, "nope.json")],
                             capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("error", bad.stderr)


class Help(unittest.TestCase):
    def test_every_script_has_help(self):
        for s in ("scan_app.py", "privacy_sync.py", "license_audit.py", "cost_model.py"):
            self.assertIn("usage:", run(s, "--help"))


if __name__ == "__main__":
    unittest.main()
