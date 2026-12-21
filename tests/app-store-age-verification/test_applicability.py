import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(HERE, "..", "skills", "app-store-age-verification")
SCRIPTS = os.path.join(SKILL, "scripts")
sys.path.insert(0, SCRIPTS)

import applicability as ap  # noqa: E402

LAWS = ap.load_laws()
VERIFIED = datetime.date.fromisoformat(LAWS["last_verified"])


def evaluate(as_of=VERIFIED, **answers):
    return ap.evaluate(answers, LAWS, as_of)


def ids(result):
    return {law["id"] for law in result["applicable"]}


class Applicability(unittest.TestCase):
    def test_nationwide_default_covers_every_law(self):
        r = evaluate()
        self.assertEqual(ids(r), {law["id"] for law in LAWS["laws"]})
        self.assertEqual(r["warnings"], [])
        self.assertTrue(r["questions_for_lawyer"])

    def test_texas_dating_app(self):
        r = evaluate(states=["tx"], audience="adults_only", categories=["dating"], has_accounts=True)
        self.assertEqual(ids(r), {"tx-sb2420"})
        tx = r["applicable"][0]
        self.assertEqual(tx["status"], "in_effect")
        self.assertIn("tx-no-tos-vs-minor", {d["id"] for d in tx["duties"]})
        self.assertNotIn("tx-iap-rating", {d["id"] for d in tx["duties"]})
        self.assertTrue(any("18+" in d for d in r["profile_duties"]))

    def test_iap_duty_only_with_iap(self):
        r = evaluate(states="TX", has_iap=True)
        self.assertIn("tx-iap-rating", {d["id"] for d in r["applicable"][0]["duties"]})

    def test_state_and_country_filters(self):
        r = evaluate(states=["NY"])
        self.assertEqual(ids(r), set())
        self.assertEqual(r["general_duties"], [])
        self.assertEqual(ids(evaluate(countries=["CA"])), set())  # Canada, not California

    def test_exemptions(self):
        r = evaluate(open_source=True)
        self.assertIn("ca-ab1043", ids(r))  # AB 1856 exempts open-source OSes and stores, not apps
        self.assertNotIn("co-sb26-051", ids(r))
        self.assertIn("tx-sb2420", ids(r))
        r = evaluate(processes_personal_data=False)
        self.assertIn("ca-ab1043", ids(r))
        self.assertNotIn("co-sb26-051", ids(r))

    def test_no_app_store(self):
        r = evaluate(platforms=[])
        self.assertEqual(ids(r), {"ca-ab1043", "co-sb26-051"})

    def test_36_web_only_is_not_told_ab1043_applies(self):
        self.assertEqual(ids(evaluate(platforms=["web"])), set())

    def test_dates_and_staleness(self):
        r = evaluate(as_of=datetime.date(2027, 6, 1), states=["UT", "CA"])
        statuses = {law["id"]: law["status"] for law in r["applicable"]}
        self.assertEqual(statuses["ut-sb142"], "effective_date_passed_reverify")
        self.assertEqual(statuses["ca-ab1043"], "effective_date_passed_reverify")
        self.assertTrue(any("last verified" in w for w in r["warnings"]))
        ut = evaluate(states=["UT"])["applicable"][0]
        self.assertEqual(ut["days_until_effective"], (datetime.date(2027, 5, 6) - VERIFIED).days)

    def test_bad_audience(self):
        with self.assertRaises(ValueError):
            evaluate(audience="everyone")

    def test_laws_md_mirrors_laws_json(self):
        with open(os.path.join(SKILL, "references", "laws.md"), encoding="utf-8") as f:
            md = f.read()
        self.assertIn("Last verified: %s" % LAWS["last_verified"], md)
        for law in LAWS["laws"]:
            self.assertRegex(md, r"`%s` \| [^|]+ \| %s \|" % (law["id"], law["effective"]), law["id"])

    def test_bad_answers_are_errors_not_a_clean_report(self):
        for bad in ({"states": "Texas,California"}, {"countries": "USA"}, {"open_source": "false"},
                    {"states": [48]}, {"states": 48}, {"states": ""}, {"countries": []},
                    {"category": "dating"}, {"accounts": True}, {"categories": "mature content"}, {"categories": ["adult"]}):
            with self.assertRaises(ValueError, msg=bad):
                evaluate(**bad)

    def test_readme_table_mirrors_laws_json(self):
        with open(os.path.join(HERE, "..", "README.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("Last verified **%s**" % LAWS["last_verified"], readme)
        for law in LAWS["laws"]:
            state = law["name"].split()[0]  # "Texas", "Utah", ...
            self.assertRegex(readme, r"(?m)^\| (\*\*)?%s\b.*\| %s \|" % (state, law["effective"]), law["id"])

    def test_web_only_is_not_an_app_store_app(self):
        r = evaluate(platforms=["web"])
        self.assertNotIn("tx-sb2420", ids(r))

    def test_markdown(self):
        md = ap.to_markdown(evaluate(states=["TX"]))
        self.assertIn("- [ ] ", md)
        self.assertIn("Not legal advice", md)


class CLI(unittest.TestCase):
    script = os.path.join(SCRIPTS, "applicability.py")

    def run_cli(self, *args):
        return subprocess.run([sys.executable, self.script] + list(args), capture_output=True, text=True)

    def test_input_file_and_flag_override(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"states": ["TX", "CA"], "audience": "teens"}, f)
        try:
            out = self.run_cli("--input", f.name, "--states", "CA", "--format", "json", "--as-of", LAWS["last_verified"])
        finally:
            os.unlink(f.name)
        self.assertEqual(out.returncode, 0, out.stderr)
        r = json.loads(out.stdout)
        self.assertEqual(ids(r), {"ca-ab1043"})
        self.assertEqual(r["inputs"]["audience"], "teens")

    def test_help_and_errors(self):
        self.assertEqual(self.run_cli("--help").returncode, 0)
        self.assertEqual(self.run_cli("--as-of", "not-a-date").returncode, 2)
        self.assertEqual(self.run_cli("--input", "/nonexistent.json").returncode, 2)


if __name__ == "__main__":
    unittest.main()
