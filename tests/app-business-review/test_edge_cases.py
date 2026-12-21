"""Edge cases found in review: each test builds a tiny repo in a temp folder.
Run: python3 -m unittest discover -s tests"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import warnings

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "skills", "app-business-review", "scripts")
sys.path.insert(0, SCRIPTS)

import cost_model  # noqa: E402
import license_audit  # noqa: E402
import privacy_sync  # noqa: E402
import scan_app  # noqa: E402

# load_policy refuses texts under 200 characters (an empty page): pads short test policies.
FILLER = ("This page explains what the app keeps about you, why it keeps it, who helps us run it, and how to reach us "
          "with questions. Please read it together with the terms of use, which also apply whenever you open the app.")
PRIVACY_INFO = """<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict><key>NSPrivacyTracking</key><false/>
<key>NSPrivacyAccessedAPITypes</key><array/><key>NSPrivacyCollectedDataTypes</key><array/></dict></plist>
"""


class TempRepo(unittest.TestCase):
    def tree(self, files):
        """Write {relative path: text or bytes} into a new temp folder and return its path."""
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        for rel, content in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb" if isinstance(content, bytes) else "w", encoding=None if isinstance(content, bytes) else "utf-8") as f:
                f.write(content)
        return root

    def findings(self, repo, policy=None):
        return privacy_sync.run(repo, [policy] if policy else None)["findings"]


class PolicyWording(TempRepo):
    def test_word_parts_curly_quotes_and_will_not(self):
        repo = self.tree({
            "package.json": '{"dependencies": {"twilio": "4", "react-native-fbsdk-next": "12", "unity-ads": "1"}}',
            "policy.md": "Last updated: Dec 1, 2026. Our iPhone app collects your email.\n"
                         "Please read our community guidelines. We store photo metadata.\n"
                         "We don’t share your personal information with anyone.\nWe will not sell your data.\n"
                         "Includes, but is not limited to, the data above. Contact admin@example.com.\n"})
        text = json.dumps(self.findings(repo, os.path.join(repo, "policy.md")))
        self.assertIn("Phone Number", text)            # "iPhone" is not "phone"
        self.assertIn("Meta (Facebook) SDK (Meta)", text)  # "metadata" is not "Meta"
        self.assertIn("Unity Ads (Unity)", text)       # "community" is not "Unity"
        self.assertIn("We don't share", text)          # curly apostrophe
        self.assertIn("We will not sell", text)
        self.assertIn("Legal entity name", text)       # "not limited to" is not "Ltd"

    def test_every_promise_in_a_bullet_list(self):
        repo = self.tree({
            "package.json": '{"dependencies": {"react-native-google-mobile-ads": "14", "@sentry/react-native": "5"}}',
            "policy.md": "# Privacy\n\n" + FILLER + "\n\n- We never sell your data\n- We never share your data with third parties\n- We do not track you\n"})
        whys = [f["fix"] for f in self.findings(repo, os.path.join(repo, "policy.md")) if f["finding"].startswith("Promise")]
        self.assertEqual(len(whys), 3)
        self.assertTrue(any("Sentry" in w for w in whys))  # the "share" reason names the receivers

    def test_policy_folder(self):
        repo = self.tree({
            "package.json": '{"dependencies": {"@sentry/react-native": "5"}}',
            "site/privacy/page.mdx": "# Privacy\nAcme LLC. Last updated 2026. We use Sentry for crash reports. Contact privacy@acme.com.\n" + FILLER,
            "pdf/privacy.pdf": b"%PDF-1.4"})
        text = json.dumps(self.findings(repo, os.path.join(repo, "site")))
        self.assertNotIn("Missing: Contact email", text)
        with self.assertRaises(SystemExit):  # a folder with nothing readable is an error, not an empty policy
            privacy_sync.load_policy([os.path.join(repo, "pdf")])


class Detection(TempRepo):
    def test_modern_package_names(self):
        self.assertEqual(scan_app.match_sdk("firebase")[0], "Firebase (check imported products)")
        self.assertEqual(scan_app.match_sdk("firebase-ios-sdk")[0], "Firebase (check imported products)")
        self.assertEqual(scan_app.match_sdk("facebook-ios-sdk")[0], "Meta (Facebook) SDK")
        repo = self.tree({
            "App.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/Package.resolved":
                '{"pins": [{"identity": "facebook-ios-sdk", "state": {"version": "17.0.0"}}], "version": 2}',
            "App/PrivacyInfo.xcprivacy": PRIVACY_INFO})
        must = [f["finding"] for f in self.findings(repo) if f["severity"] == "must"]
        self.assertTrue(any("NSPrivacyTracking is false" in m for m in must))

    def test_not_sdks(self):
        self.assertIsNone(scan_app.match_sdk("react-gauge-chart"))
        self.assertIsNone(scan_app.match_sdk("@mapbox/node-pre-gyp"))
        self.assertEqual(scan_app.match_sdk("mapbox-gl")[0], "Maps SDK")
        self.assertEqual(scan_app.match_sdk("groq-sdk")[0], "Groq API")
        repo = self.tree({"package.json": '{"dependencies": {"groq": "3"}}'})
        self.assertNotIn("Groq API", scan_app.scan(repo)["sdks"])  # Sanity's query package
        repo = self.tree({"requirements.txt": "groq==0.9\n"})
        self.assertIn("Groq API", scan_app.scan(repo)["sdks"])     # the Groq Python SDK

    def test_android_removed_permissions(self):
        repo = self.tree({"app/src/main/AndroidManifest.xml": """<manifest xmlns:android="http://schemas.android.com/apk/res/android" xmlns:tools="http://schemas.android.com/tools">
    <uses-permission android:name="com.google.android.gms.permission.AD_ID" tools:node="remove" />
    <uses-permission android:name="android.permission.ACCESS_BACKGROUND_LOCATION" tools:node="remove" />
    <uses-permission android:maxSdkVersion="32" android:name="android.permission.READ_EXTERNAL_STORAGE" />
</manifest>"""})
        r = scan_app.scan(repo)
        self.assertEqual([p["permission"] for p in r["android_permissions"]], ["READ_EXTERNAL_STORAGE"])
        self.assertNotIn("device_id", r["inventory"])

    def test_xcode_build_setting_usage_strings(self):
        repo = self.tree({"Trails.xcodeproj/project.pbxproj": """
            INFOPLIST_KEY_NSCameraUsageDescription = "Needs camera";
            INFOPLIST_KEY_NSLocationWhenInUseUsageDescription = "We use your location to show nearby trails.";
            INFOPLIST_KEY_NSCameraUsageDescription = "Needs camera";
        """})
        strings = {u["key"]: u["vague"] for u in scan_app.scan(repo)["ios_usage_strings"]}
        self.assertEqual(strings, {"NSCameraUsageDescription": True, "NSLocationWhenInUseUsageDescription": False})

    def test_file_timestamp_needs_a_file_api(self):
        key = "NSPrivacyAccessedAPICategoryFileTimestamp"
        repo = self.tree({"Note.swift": "struct Note { var creationDate: Date; var modificationDate: Date }\nlet t = asset.creationDate\n"})
        self.assertNotIn(key, scan_app.scan(repo)["required_reason_api_usage"])
        repo = self.tree({"Files.swift": "let d = attrs[.creationDate] as? Date\n"})
        self.assertIn(key, scan_app.scan(repo)["required_reason_api_usage"])

    def test_vendored_framework_manifest_is_not_the_apps(self):
        repo = self.tree({
            "App/PrivacyInfo.xcprivacy": PRIVACY_INFO,
            "App/Store.swift": "let d = UserDefaults.standard\n",
            "Vendor/AdSDK.xcframework/ios-arm64/AdSDK.framework/PrivacyInfo.xcprivacy": PRIVACY_INFO.replace(
                "<key>NSPrivacyAccessedAPITypes</key><array/>",
                "<key>NSPrivacyAccessedAPITypes</key><array><dict><key>NSPrivacyAccessedAPIType</key>"
                "<string>NSPrivacyAccessedAPICategoryUserDefaults</string></dict></array>")})
        must = [f["finding"] for f in self.findings(repo) if f["severity"] == "must"]
        self.assertIn("Required-reason API not declared: NSPrivacyAccessedAPICategoryUserDefaults", must)

    def test_bom_and_odd_app_json(self):
        repo = self.tree({"package.json": b'\xef\xbb\xbf{"dependencies": {"@sentry/react-native": "5"}}',
                          "public/locales/en/app.json": '{"ios": "Get it on iOS"}', "other/app.json": "[]"})
        r = scan_app.scan(repo)
        self.assertIn("Sentry", r["sdks"])
        self.assertEqual(len([n for n in r["notes"] if "app.json" in n]), 2)

    def test_emails_capped_and_env_files_skipped(self):
        repo = self.tree({"dump.sql": "".join("insert into users values ('jane%d@gmail.com');\n" % i for i in range(50)),
                          "prod.env": "OWNER=owner@gmail.com\n"})
        r = scan_app.scan(repo)
        self.assertEqual(len(r["hygiene"]["free_mail_contacts"]), 10)
        self.assertNotIn("contact_emails", r)
        self.assertFalse(any("owner@gmail.com" in x for x in r["hygiene"]["free_mail_contacts"]))


class Speed(TempRepo):
    def test_line_of_is_fast_and_right(self):
        text = ("a" * 60 + "\n") * 25000  # 1.5 MB
        self.assertEqual([scan_app.line_of(text, p) for p in (0, 60, 61, len(text))], [1, 1, 2, 25001])
        start = time.time()
        for pos in range(0, len(text), 75):  # 20,000 matches in one big file
            scan_app.line_of(text, pos)
        self.assertLess(time.time() - start, 1.0)

    def test_deps_only(self):
        repo = self.tree({"package.json": '{"dependencies": {"openai": "4"}}', "src/a.ts": "const email = user.email;\n"})
        r = scan_app.scan(repo, deps_only=True)
        self.assertEqual([d["name"] for d in r["dependencies"]], ["openai"])
        self.assertEqual(r["pii_signals"], {})


class Safety(TempRepo):
    def test_symlink_out_of_repo_is_not_read(self):
        outside = self.tree({"private.txt": "owner: secret.person@gmail.com\nhttp://internal.corp.example2.com/admin\n"})
        repo = self.tree({"package.json": "{}"})
        os.symlink(os.path.join(outside, "private.txt"), os.path.join(repo, "config.txt"))
        out = json.dumps(scan_app.scan(repo))
        self.assertNotIn("secret.person", out)
        self.assertNotIn("internal.corp", out)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "needs FIFOs")
    def test_fifo_does_not_hang(self):
        repo = self.tree({"package.json": "{}", ".venv/lib/x-1.0.dist-info/RECORD": ""})
        os.mkfifo(os.path.join(repo, "notes.txt"))  # reading it would block forever, like a symlink to /dev/zero
        os.mkfifo(os.path.join(repo, ".venv/lib/x-1.0.dist-info/METADATA"))
        for script in ("scan_app.py", "license_audit.py"):
            subprocess.run([sys.executable, os.path.join(SCRIPTS, script), repo], capture_output=True, timeout=30, check=True)


class LicenseGaps(TempRepo):
    def test_uninstalled_ecosystems_are_listed(self):
        repo = self.tree({
            "package-lock.json": '{"lockfileVersion": 3, "packages": {"": {}, "node_modules/react": {"version": "18", "license": "MIT"}}}',
            "server/requirements.txt": "PyMuPDF==1.24\n",
            "ios/Podfile.lock": "PODS:\n  - SomeGPLPod (1.0)\n\nDEPENDENCIES:\n  - SomeGPLPod\n"})
        res = license_audit.audit(repo)
        self.assertEqual(res["not_checked"], {"pypi": ["PyMuPDF"], "cocoapods": ["SomeGPLPod"]})
        self.assertIn("## Not checked", license_audit.render(res))

    def test_workspace_packages_are_yours(self):
        repo = self.tree({"package-lock.json": json.dumps({"lockfileVersion": 3, "packages": {
            "": {"workspaces": ["packages/*"]}, "packages/mobile": {"name": "mobile", "version": "1.0.0"},
            "node_modules/mobile": {"resolved": "packages/mobile", "link": True},
            "node_modules/react": {"version": "18", "license": "MIT"}}})})
        res = license_audit.audit(repo)
        self.assertEqual((res["checked"], res["flagged"]), (1, []))

    def test_broken_lockfile_is_noted(self):
        repo = self.tree({"package.json": '{"dependencies": {"react": "18"}}',
                          "package-lock.json": '{\n<<<<<<< HEAD\n  "lockfileVersion": 3\n=======\n>>>>>>> main\n}\n'})
        res = license_audit.audit(repo)
        self.assertTrue(any("package-lock.json" in n for n in res["notes"]))


class CostInput(TempRepo):
    def test_bad_input_is_a_clear_error(self):
        for cfg in ({"user_tiers": [0, 100], "services": [{"name": "x", "fixed": 5}]},
                    {"user_tiers": [100, "10k"], "services": [{"name": "x", "fixed": 5}]},
                    {"services": [{"name": "x", "fixed": [[0, "25"]]}]},
                    {"services": [{"name": "x", "fixed": [5]}]},
                    {"target_gross_margin": "70%", "services": [{"name": "x"}]}):
            path = os.path.join(self.tree({"u.json": json.dumps(cfg)}), "u.json")
            with self.assertRaises(SystemExit, msg=cfg):
                cost_model.load(path)

    def test_no_currency_field(self):
        self.assertNotIn("currency", cost_model.model({"services": [{"name": "db", "fixed": 25}]}))


def venv_package(name, version, *headers):
    """A .venv METADATA file: {path: text}."""
    return {"server/.venv/lib/python3.12/site-packages/%s-%s.dist-info/METADATA" % (name, version):
            "Metadata-Version: 2.1\nName: %s\nVersion: %s\n%s\n" % (name, version, "\n".join(headers))}


class SecondReview(TempRepo):
    def test_lockfile_and_dev_only_packages_are_not_sdks(self):
        lock = {"lockfileVersion": 3, "packages": {"": {}, **{"node_modules/" + n: {"version": "1.0.0"} for n in (
            "firebase", "@firebase/ai", "@firebase/crashlytics", "@firebase/messaging", "@supabase/supabase-js", "@supabase/auth-js")}}}
        repo = self.tree({"package.json": json.dumps({"dependencies": {"firebase": "12", "@supabase/supabase-js": "2"},
                                                      "devDependencies": {"@datadog/datadog-ci": "2", "@sentry/cli": "2"}}),
                          "package-lock.json": json.dumps(lock)})
        self.assertEqual(set(scan_app.scan(repo)["sdks"]), {"Firebase (check imported products)", "Supabase"})

    def test_code_only_data_reaches_policy_and_manifest_checks(self):
        repo = self.tree({"ios/Podfile": "", "ios/App/PrivacyInfo.xcprivacy": PRIVACY_INFO,
                          "src/login.ts": "export const login = (phone) => supabase.auth.signInWithOtp({ phone });\n",
                          "policy.md": FILLER + " Acme LLC collects your email. Contact privacy@acme.com."})
        found = {f["area"]: f["finding"] for f in self.findings(repo, os.path.join(repo, "policy.md")) if "not" in f["finding"]}
        self.assertIn("Phone Number (possible)", found["Privacy policy"])          # OTP login: phone number
        self.assertIn("Phone Number (possible)", found["PrivacyInfo.xcprivacy"])

    def test_sign_in_with_apple_means_accounts(self):
        self.assertTrue(privacy_sync.has_accounts({"signals": {"account_deletion": [], "sign_in_with_apple": ["App/Login.swift:2"]}, "sdks": {}}))
        self.assertFalse(privacy_sync.has_accounts({"signals": {"account_deletion": [], "sign_in_with_apple": []}, "sdks": {}}))
        repo = self.tree({"App/Login.swift": "import AuthenticationServices\nlet p = ASAuthorizationAppleIDProvider()\n",
                          "App/Info.plist": '<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict>'
                                            "<key>NSPhotoLibraryUsageDescription</key><string>We use your photos so you can upload a profile picture.</string></dict></plist>\n",
                          "App/PrivacyInfo.xcprivacy": PRIVACY_INFO, "policy.md": FILLER + " Acme LLC. Contact privacy@acme.com."})
        out = privacy_sync.run(repo, [os.path.join(repo, "policy.md")])
        self.assertIn("Missing: How to delete your account and data", [f["finding"] for f in out["findings"] if f["severity"] == "must"])
        self.assertEqual({row[0]: row[1] for row in out["drafts"]["app_store_label"]}["Photos or Videos"], "Yes")  # linked

    def test_play_security_answers_need_evidence(self):
        repo = self.tree({"package.json": '{"dependencies": {"@supabase/supabase-js": "2"}}',
                          "scripts/cleanup.ts": "await supabase.auth.admin.deleteUser(staleId)\n",
                          "app/src/main/AndroidManifest.xml": '<manifest>\n<application android:usesCleartextTraffic="true" />\n</manifest>\n'})
        sec = privacy_sync.run(repo)["drafts"]["play_security"]
        self.assertTrue(sec["Data encrypted in transit"].startswith("Not yet"))
        self.assertIn("scripts/cleanup.ts:1", sec["Users can request deletion"])
        self.assertNotIn("Yes", sec["Users can request deletion"])
        sec = privacy_sync.run(self.tree({"package.json": "{}"}))["drafts"]["play_security"]
        self.assertEqual(sec["Data encrypted in transit"], "Yes")
        self.assertTrue(sec["Users can request deletion"].startswith("Add an in-app path"))

    def test_pnpm_dependencies_of_dependencies_are_checked(self):
        pnpm = "node_modules/.pnpm/"
        repo = self.tree({"package.json": '{"dependencies": {"pdf-thing": "1"}}', "pnpm-lock.yaml": "lockfileVersion: '9.0'\n",
                          pnpm + "pdf-thing@1.0.0/node_modules/pdf-thing/package.json": '{"name": "pdf-thing", "version": "1.0.0", "license": "MIT"}',
                          pnpm + "gpl-core@2.0.0/node_modules/gpl-core/package.json": '{"name": "gpl-core", "version": "2.0.0", "license": "GPL-3.0-only"}'})
        os.symlink(".pnpm/pdf-thing@1.0.0/node_modules/pdf-thing", os.path.join(repo, "node_modules/pdf-thing"))
        os.symlink("../../gpl-core@2.0.0/node_modules/gpl-core", os.path.join(repo, pnpm + "pdf-thing@1.0.0/node_modules/gpl-core"))
        res = license_audit.audit(repo)
        self.assertEqual(res["checked"], 2)  # each package once, though pnpm links it from two places
        self.assertEqual([(p["name"], p["severity"]) for p in res["flagged"]], [("gpl-core", "high")])

    def test_partly_installed_ecosystem_lists_the_missing_packages(self):
        repo = self.tree({"server/requirements.txt": "fastapi==0.115\nstripe\n",
                          **venv_package("fastapi", "0.115.0", "Classifier: License :: OSI Approved :: MIT License")})
        self.assertEqual(license_audit.audit(repo)["not_checked"], {"pypi": ["stripe"]})

    def test_nearly_empty_policy_is_an_error(self):
        repo = self.tree({"spa.html": '<!doctype html><html><head><title>Privacy</title><script src="/assets/index.js"></script></head>'
                                      '<body><div id="root"></div><noscript>You need to enable JavaScript to run this app.</noscript></body></html>'})
        with self.assertRaises(SystemExit):
            privacy_sync.load_policy([os.path.join(repo, "spa.html")])

    def test_android_comments_and_debug_manifest_are_not_shipped(self):
        repo = self.tree({
            "app/src/main/AndroidManifest.xml": '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
                '  <uses-permission android:name="android.permission.INTERNET" />\n'
                "  <!-- Contacts import was removed in 2.0\n"
                '  <uses-permission android:name="android.permission.READ_CONTACTS" />\n  -->\n'
                '  <application android:usesCleartextTraffic="true" />\n</manifest>\n',
            "app/src/debug/AndroidManifest.xml": '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
                '  <uses-permission android:name="android.permission.SYSTEM_ALERT_WINDOW" />\n'
                '  <application android:usesCleartextTraffic="true" />\n</manifest>\n'})
        r = scan_app.scan(repo)
        self.assertEqual([p["permission"] for p in r["android_permissions"]], ["INTERNET"])
        self.assertEqual(r["hygiene"]["android_config"], ["app/src/main/AndroidManifest.xml:6 usesCleartextTraffic=true"])

    def test_server_side_python_gpl_is_low(self):
        repo = self.tree({**venv_package("pylint", "3.3.0", "Classifier: License :: OSI Approved :: GNU General Public License v2 (GPLv2)"),
                          **venv_package("agpl-lib", "1.0", "License-Expression: AGPL-3.0-only")})
        self.assertEqual({p["name"]: p["severity"] for p in license_audit.audit(repo)["flagged"]}, {"agpl-lib": "high", "pylint": "low"})

    def test_pyproject(self):
        repo = self.tree({"api/pyproject.toml": '[project]\nname = "api"\ndependencies = ["openai>=1.50", "stripe"]\n'
                                                '[tool.poetry.dependencies]\npython = "^3.11"\nsentry-sdk = "^2"\n'})
        with warnings.catch_warnings():
            warnings.simplefilter("error")  # positional re.split maxsplit is deprecated
            r = scan_app.scan(repo)
        if sys.version_info >= (3, 11):
            self.assertEqual({"OpenAI API", "Stripe", "Sentry"}, set(r["sdks"]))
        else:  # no tomllib: the output must say the file was not read
            self.assertTrue(any("api/pyproject.toml" in n and "3.11" in n for n in r["notes"]))

    def test_email_regex_is_linear(self):
        text = "a." * 75000  # 150 KB with a word boundary every character: took ~15 s before the fix
        start = time.time()
        list(scan_app.EMAIL_RE.finditer(text))
        self.assertLess(time.time() - start, 3.0)
        self.assertEqual(scan_app.EMAIL_RE.search("mail jane.doe+x@mail.example.co.uk now").group(0), "jane.doe+x@mail.example.co.uk")

    def test_license_expressions_and_full_text_headers(self):
        self.assertEqual(license_audit.classify("(MIT OR Apache-2.0) AND GPL-3.0-only")[0], "high")
        self.assertEqual(license_audit.classify("MIT OR (Apache-2.0 AND GPL-3.0-only)")[0], "ok")
        self.assertEqual(license_audit.classify("(MIT OR GPL-3.0)")[0], "ok")
        repo = self.tree(venv_package("six", "1.16.0", "License: MIT License\n        \n        Copyright (c) 2010-2020 Benjamin Peterson\n"
                                                       "        \n        Permission is hereby granted, free of charge, to any person"))
        res = license_audit.audit(repo)
        self.assertEqual((res["checked"], res["flagged"]), (1, []))

    def test_swiftpm_v1_facebook_pin(self):
        repo = self.tree({"App.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/Package.resolved": json.dumps(
            {"object": {"pins": [{"package": "Facebook", "repositoryURL": "https://github.com/facebook/facebook-ios-sdk",
                                  "state": {"version": "14.1.0"}}]}, "version": 1}),
            "App/PrivacyInfo.xcprivacy": PRIVACY_INFO})
        must = [f["finding"] for f in self.findings(repo) if f["severity"] == "must"]
        self.assertIn("Ads/attribution SDK present but NSPrivacyTracking is false", must)

    def test_policy_words_cover_every_data_type(self):
        self.assertEqual(set(scan_app.DATA_TYPES), set(privacy_sync.POLICY_WORDS))


class KitReview(TempRepo):
    """Kit ponytail review and audit, 2026-12-21."""

    def test_22_gradle_version_variable(self):
        deps = scan_app.deps_gradle('implementation "com.google.android.gms:play-services-ads:$adsVersion"\n'
                                    "implementation 'com.facebook.android:audience-network-sdk:${fb}'\n")
        names = {d[0]: d[1] for d in deps}
        self.assertEqual(names.get("com.google.android.gms:play-services-ads"), "")
        self.assertIn("com.facebook.android:audience-network-sdk", names)

    def test_23_urls_and_emails_redacted(self):
        self.assertEqual(scan_app.redact_url("https://bob:hunter2@api.example.com/v1?token=abc&page=2"),
                         "https://***@api.example.com/v1?token=***&page=2")
        self.assertEqual(scan_app.mask_email("jane.doe@gmail.com"), "j***@gmail.com")
        repo = self.tree({"src/api.js": 'fetch("http://u:p4ss@api.stripe.com/x?api_key=sk_live_123")\n',
                          "db/seed.sql": "INSERT INTO users VALUES ('jane.doe@gmail.com');\n"})
        out = json.dumps(scan_app.scan(repo))
        for secret in ("p4ss", "sk_live_123", "jane.doe@gmail.com"):
            self.assertNotIn(secret, out)

    def test_24_license_list_does_not_crash(self):
        self.assertEqual(license_audit.classify(["MIT", "Apache-2.0"])[0], license_audit.classify("MIT")[0])
        self.assertEqual(license_audit.license_field({"license": ["MIT", {"type": "ISC"}]}), "MIT OR ISC")

    def test_45_pdf_policy_is_refused(self):
        repo = self.tree({"policy.pdf": b"%PDF-1.7 binary"})
        with self.assertRaises(SystemExit):
            privacy_sync.load_policy([os.path.join(repo, "policy.pdf")])

    def test_cost_service_not_an_object(self):
        path = os.path.join(self.tree({"u.json": json.dumps({"services": ["db"]})}), "u.json")
        with self.assertRaises(SystemExit):
            cost_model.load(path)


if __name__ == "__main__":
    unittest.main()
