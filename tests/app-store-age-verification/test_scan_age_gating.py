import json
import os
import tempfile as tempfile
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "skills", "app-store-age-verification", "scripts")
FIXTURES = os.path.join(HERE, "fixtures")
sys.path.insert(0, SCRIPTS)

import scan_age_gating as scan  # noqa: E402


def run(name):
    return scan.scan(os.path.join(FIXTURES, name))


def kinds(result):
    return {f["kind"]: f for f in result["findings"]}


def hint_texts(result, priority):
    return " ".join(h["text"] for h in result["hints"] if h["priority"] == priority)


class IOSFixture(unittest.TestCase):
    def setUp(self):
        self.r = run("ios_swiftui")

    def test_platform_and_deployment_target(self):
        self.assertEqual(self.r["platforms"], ["ios"])
        target = [v for v in self.r["versions"] if v["setting"] == "IPHONEOS_DEPLOYMENT_TARGET"][0]
        self.assertEqual((target["value"], target["file"], target["line"]), ("17.0", os.path.join("AgeApp.xcodeproj", "project.pbxproj"), 7))

    def test_default_birthday_and_age_gate(self):
        k = kinds(self.r)
        self.assertEqual(k["default_birthday"]["line"], 4)
        self.assertIn("Are you 18", k["age_gate"]["text"])
        self.assertIn("privacy_url", k)

    def test_hints(self):
        self.assertIn("pre-filled", hint_texts(self.r, "must"))
        self.assertIn("No Apple Declared Age Range", hint_texts(self.r, "must"))
        self.assertIn("below 26", hint_texts(self.r, "should"))
        self.assertIn("dating", self.r["category_hints"])
        self.assertEqual(self.r["hints"][0]["priority"], "must")


class AndroidFixture(unittest.TestCase):
    def setUp(self):
        self.r = run("android_compose")

    def test_versions(self):
        v = {x["setting"]: x["value"] for x in self.r["versions"]}
        self.assertEqual((v["minSdk"], v["targetSdk"], v["compileSdk"], v["play age-signals"]), ("21", "35", "35", "0.0.3"))

    def test_findings(self):
        k = kinds(self.r)
        for kind in ("google_age_signal", "deprecated_google_api", "prefilled_date_picker", "age_field_schema"):
            self.assertIn(kind, k)
        self.assertTrue(k["age_field_schema"]["file"].endswith("001_users.sql"))

    def test_hints(self):
        must = hint_texts(self.r, "must")
        self.assertIn("removed after 0.0.3", must)
        self.assertIn("older than 0.0.4", must)
        self.assertIn("minSdk 21", hint_texts(self.r, "should"))
        self.assertNotIn("No Google Play Age Signals usage", must)


class CrossPlatformFixtures(unittest.TestCase):
    def test_expo(self):
        r = run("expo_rn")
        self.assertEqual(r["platforms"], ["expo", "react-native"])
        self.assertIn("expo-age-range", {d["name"] for d in r["dependencies"]})
        self.assertIn("default_birthday", kinds(r))
        self.assertIn("lowerBound 18", hint_texts(r, "should"))
        self.assertIn("15.1", hint_texts(r, "should"))
        self.assertIn("entitlement was not found", hint_texts(r, "must"))  # expo-age-range needs it too

    def test_flutter(self):
        r = run("flutter_app")
        self.assertIn("flutter", r["platforms"])
        self.assertIn("ios", r["platforms"])
        k = kinds(r)
        self.assertIn("apple_entitlement", k)
        self.assertIn("cross_platform_age_package", k)
        self.assertIn("prefilled_date_picker", k)
        self.assertNotIn("No Apple Declared Age Range", hint_texts(r, "must"))
        self.assertNotIn("entitlement", hint_texts(r, "must"))


class TrickyRepos(unittest.TestCase):
    def make(self, files):
        import tempfile
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d)
        for rel, body in files.items():
            path = os.path.join(d, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(body if isinstance(body, bytes) else body.encode())
        return d

    def test_symlinks_and_vendor_dirs_are_not_read(self):
        outside = self.make({"secret.swift": "@State var birthday = Date()\n"})
        repo = self.make({"node_modules/x/a.swift": "@State var birthday = Date()\n", "App/Ok.swift": "let x = 1\n"})
        os.symlink(os.path.join(outside, "secret.swift"), os.path.join(repo, "App", "Link.swift"))
        self.assertNotIn("default_birthday", kinds(scan.scan(repo)))

    def test_default_birthday_in_viewmodels_and_dot_now(self):
        repo = self.make({"App/ViewModels/Signup.swift": "@Published var birthday = Date()\n",
                          "App/Identity/Profile.swift": "@State private var birthDate: Date = .now\n",
                          "App/Views/Age.swift": "@State private var birthday = Date.now\n"})
        r = scan.scan(repo)
        files = {f["file"] for f in r["findings"] if f["kind"] == "default_birthday"}
        self.assertEqual(len(files), 3, r["findings"])
        self.assertNotIn("age_field_schema", kinds(r))

    def test_utf16_strings_bom_package_json_and_version_catalog(self):
        repo = self.make({"Base.lproj/Localizable.strings": '"age" = "Are you 18 or older?";'.encode("utf-16"),
                          "package.json": b"\xef\xbb\xbf" + json.dumps({"dependencies": {"expo": "52"}}).encode(),
                          "gradle/libs.versions.toml": 'age-signals = { module = "com.google.android.play:age-signals", version = "0.0.3" }\n'})
        r = scan.scan(repo)
        self.assertIn("expo", r["platforms"])
        self.assertGreaterEqual(r["scanned_files"], 3)
        self.assertTrue(any(v["value"] == "0.0.3" for v in r["versions"]), r["versions"])

    def test_odd_package_json_does_not_crash(self):
        repo = self.make({"a/package.json": "null", "b/package.json": "[" * 200000, "App.swift": "import SwiftUI\nlet x = 1\n"})
        self.assertEqual(scan.scan(repo)["platforms"], ["ios"])

    def test_ranges_limits_and_test_data_are_not_default_birthdays(self):
        repo = self.make({
            "App/Gate.swift": '@State private var birthday: Date? = nil\nDatePicker("Birthday", selection: $b, in: ...Date.now)\n',
            "lib/gate.dart": "final birthday = await showDatePicker(context: c, firstDate: DateTime(1900), lastDate: DateTime.now());\n",
            "__tests__/user.test.ts": "const user = { id: 1, dob: '1990-01-01' };\n"})
        self.assertNotIn("default_birthday", kinds(scan.scan(repo)))

    def test_storing_a_bracket_is_not_flagged(self):
        repo = self.make({"server/migrations/002_age.sql": "ALTER TABLE users ADD COLUMN age_bracket TEXT NOT NULL;\n",
                          "App/Models/AgeCheck.swift": "enum AgeBracket: String, Codable { case under13, adult }\n"})
        self.assertNotIn("age_field_schema", kinds(scan.scan(repo)))

    def test_gradle_backend_is_not_android_and_swipes_are_not_dating(self):
        r = scan.scan(self.make({"backend/build.gradle.kts": 'plugins { id("org.springframework.boot") }\n',
                                 "src/Carousel.kt": "fun handleSwipeLeft() { next() }\n"}))
        self.assertNotIn("android", r["platforms"])
        self.assertNotIn("dating", r["category_hints"])

    def test_huge_pbxproj_is_skipped(self):
        repo = self.make({"X.xcodeproj/project.pbxproj": "IPHONEOS_DEPLOYMENT_TARGET = 17.0;\n" * 20})
        old = scan.MAX_BYTES
        scan.MAX_BYTES = 10  # cap is 50 * MAX_BYTES = 500 bytes; the file is 700
        try:
            self.assertEqual(scan.scan(repo)["versions"], [])
        finally:
            scan.MAX_BYTES = old


class Output(unittest.TestCase):
    def test_markdown_has_file_line(self):
        md = scan.to_markdown(run("ios_swiftui"))
        self.assertIn("`%s:4`" % os.path.join("AgeApp", "SignupView.swift"), md)
        self.assertIn("## Suggested priorities", md)

    def test_cap(self):
        r = scan.scan(os.path.join(FIXTURES, "android_compose"), max_per_kind=1)
        self.assertEqual(sum(1 for f in r["findings"] if f["kind"] == "google_age_signal"), 1)

    def test_cli(self):
        script = os.path.join(SCRIPTS, "scan_age_gating.py")
        out = subprocess.run([sys.executable, script, os.path.join(FIXTURES, "flutter_app"), "--format", "json"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("flutter", json.loads(out.stdout)["platforms"])
        self.assertEqual(subprocess.run([sys.executable, script, "--help"], capture_output=True).returncode, 0)
        self.assertEqual(subprocess.run([sys.executable, script, os.path.join(FIXTURES, "nope")], capture_output=True).returncode, 2)


class KitReview(unittest.TestCase):
    """Kit ponytail review and audit, 2026-12-21."""

    def make(self, files):
        d = tempfile.mkdtemp()
        for rel, text in files.items():
            p = os.path.join(d, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as f:
                f.write(text)
        return d

    def test_18_comment_mention_is_not_api_use(self):
        repo = self.make({"App/Gate.swift": "import SwiftUI\n// TODO: call requestAgeRange later\n"})
        self.assertNotIn("apple_declared_age_range", kinds(scan.scan(repo)))

    def test_19_and_32_toml_quotes_version_ref_and_properties(self):
        repo = self.make({
            "gradle/libs.versions.toml": '[versions]\nminSdk = "24"\nageSignals = "0.0.6"\n[libraries]\n'
                                         'age = { module = "com.google.android.play:age-signals", version.ref = "ageSignals" }\n',
            "gradle.properties": "targetSdk=35\n",
            "app/src/main/AndroidManifest.xml": "<manifest/>\n"})
        v = {(x["setting"], x["value"]) for x in scan.scan(repo)["versions"]}
        self.assertIn(("minSdk", "24"), v)
        self.assertIn(("play age-signals", "0.0.6"), v)
        self.assertIn(("targetSdk", "35"), v)

    def test_34_swift_without_ios_ui_is_not_ios(self):
        repo = self.make({"Sources/Tool/main.swift": "import Foundation\nprint(1)\n"})
        self.assertNotIn("ios", scan.scan(repo)["platforms"])

    def test_35_build_folders_skipped(self):
        repo = self.make({"target/x.js": "const isAdult = true\n", ".yarn/y.js": "const isAdult = true\n"})
        self.assertEqual(kinds(scan.scan(repo)), {})


if __name__ == "__main__":
    unittest.main()


class RealAppFalsePositives(unittest.TestCase):
    """Patterns seen when scanning a large real Expo app (Bluesky social-app)."""

    def scan_tree(self, files):
        import tempfile
        d = tempfile.mkdtemp()
        for rel, body in files.items():
            path = os.path.join(d, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as fh:
                fh.write(body)
        return scan.scan(d)

    def test_sdk_levels_only_from_build_files_and_not_comments(self):
        r = self.scan_tree({
            "src/haptics/android.ts": "/*\n * Constants added after our minSdk (21)\n */\nconst minSdk = 19\n",
            "android/app/build.gradle": "android {\n    // minSdk 16 was the old value\n    minSdk 26\n}\n",
        })
        sdks = [(v["file"], v["value"]) for v in r["versions"] if v["setting"] == "minSdk"]
        self.assertEqual(sdks, [(os.path.join("android", "app", "build.gradle"), "26")])
        self.assertNotIn("minSdk", hint_texts(r, "should"))

    def test_expo_js_config_target_wins_over_dependency_package(self):
        r = self.scan_tree({
            "app.config.js": "module.exports = {ios: {deploymentTarget: '16.4'}}\n",
            "modules/dep/ios/Package.swift": "platforms: [.iOS(.v15_1)]\n",
        })
        self.assertIn("iOS deployment target 16.4", hint_texts(r, "should"))

    def test_mature_labels_alone_are_not_called_adults_only(self):
        r = self.scan_tree({"src/labels.ts": "// hide nsfw posts unless opted in\nconst label = 'nsfw'\n"})
        text = hint_texts(r, "should")
        self.assertNotIn("likely an 18+ app", text)
        self.assertIn("mature content", text)

    def test_dating_still_flagged_adults_only(self):
        r = self.scan_tree({"src/App.tsx": "const mode = 'dating'\nconst label = 'nsfw'\n"})
        self.assertIn("dating, mature: likely an 18+ app", hint_texts(r, "should"))

    def test_commented_birthdate_in_schema_is_ignored(self):
        r = self.scan_tree({"src/storage/schema.ts": "  /**\n   * when this account's birthdate was last updated\n   */\n  lastSeen?: string\n"})
        self.assertNotIn("age_field_schema", kinds(r))
