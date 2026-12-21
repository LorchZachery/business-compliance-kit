"""False positives seen when scanning a large real Expo app (Bluesky social-app).
Run: python3 -m unittest discover -s tests"""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "skills", "app-business-review", "scripts"))

import scan_app  # noqa: E402


class RealAppFalsePositives(unittest.TestCase):
    def scan(self, files):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        for rel, body in files.items():
            path = os.path.join(d, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as fh:
                fh.write(body if isinstance(body, str) else json.dumps(body))
        return scan_app.scan(d)

    def test_sdk_names_match_on_word_boundaries(self):
        self.assertIsNone(scan_app.match_sdk("react-remove-scroll-bar"))
        self.assertEqual(scan_app.match_sdk("rollbar-react-native")[0], "Rollbar")
        self.assertEqual(scan_app.match_sdk("@react-native-firebase/analytics")[0], "Firebase Analytics")
        self.assertEqual(scan_app.match_sdk("RNSentry")[0], "Sentry")
        self.assertEqual(scan_app.match_sdk("GoogleMobileAds")[0], "Google AdMob / Ad ID")
        self.assertEqual(scan_app.match_sdk("api.openai.com")[0], "OpenAI API")

    def test_braintree_url_sanitizer_is_not_payments(self):
        r = self.scan({"package.json": {"dependencies": {"@braintree/sanitize-url": "7.0.0",
                                                         "react-remove-scroll-bar": "2.3.0"}}})
        text = json.dumps(r)
        self.assertNotIn("Braintree", text)
        self.assertNotIn("Rollbar", text)
        self.assertNotIn("payment_info", text)

    def test_seed_files_need_the_word_seed(self):
        r = self.scan({"src/useEditPostMutation.ts": "export {}\n", "supabase/seed.sql": "select 1;\n",
                       "src/db/userSeeder.ts": "export {}\n"})
        seeds = sorted(r["hygiene"]["seed_files"])
        self.assertEqual(seeds, [os.path.join("src", "db", "userSeeder.ts"), os.path.join("supabase", "seed.sql")])

    def test_tests_stories_and_licenses_are_not_launch_leads(self):
        r = self.scan({
            "__tests__/url.test.ts": "const u = 'http://other.com'\n",
            "src/Forms.stories.tsx": "const t = 'Lorem ipsum'\n",
            "server/format_test.go": "var u = \"http://a.example.org\"\n",
            "assets/fonts/OFL-NOTO.txt": "http://scripts.sil.org/OFL\n",
            "src/screen.tsx": "const t = 'Lorem ipsum'\nconst u = 'http://cdn.example.net/x'\n",
        })
        h = r["hygiene"]
        self.assertEqual([x.split(":")[0] for x in h["placeholder_text"]], [os.path.join("src", "screen.tsx")])
        self.assertEqual([x.split(":")[0] for x in h["cleartext_http"]], [os.path.join("src", "screen.tsx")])

    def test_usage_strings_read_from_expo_js_config(self):
        r = self.scan({"app.config.js": "module.exports = {ios: {infoPlist: {\n  NSCameraUsageDescription:\n"
                                        "    'Used for profile pictures and posts.',\n}}}\n"})
        keys = [(u["key"], u["text"]) for u in r["ios_usage_strings"]]
        self.assertEqual(keys, [("NSCameraUsageDescription", "Used for profile pictures and posts.")])
        self.assertTrue(any("dynamic config" in n for n in r["notes"]))


if __name__ == "__main__":
    unittest.main()
