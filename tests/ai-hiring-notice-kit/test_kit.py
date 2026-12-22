import contextlib
import datetime as dt
import io
import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SKILL = os.path.join(ROOT, "skills", "ai-hiring-notice-kit")
sys.path.insert(0, os.path.join(SKILL, "scripts"))

import adverse_letters  # noqa: E402
import check_tools  # noqa: E402
import deadlines  # noqa: E402
import hiringlib as H  # noqa: E402
import make_kit  # noqa: E402

FX = os.path.join(HERE, "fixtures")
SMALL = os.path.join(FX, "answers-small-employer.json")
MULTI = os.path.join(FX, "answers-multistate.json")
GH = os.path.join(FX, "greenhouse-export.csv")
LEVER = os.path.join(FX, "lever-semicolon.csv")
REQ = os.path.join(FX, "requests-log.csv")


def rd(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def wr(path, data):
    with open(path, "wb" if isinstance(data, bytes) else "w") as f:
        f.write(data)


def run(mod, argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = mod.main(argv)
    return code, out.getvalue(), err.getvalue()


def tool(**kw):
    base = {"name": "T", "outputs": ["score"], "human_review": "glance", "used_for": ["hiring"]}
    base.update(kw)
    ans, _ = H.load_answers({"employer": {"hires_in": ["CO", "CA", "IL", "NYC", "DE", "MD"], "ccpa_business": True},
                             "tools": [base]})
    return ans["tools"][0], ans["employer"]


class Readings(unittest.TestCase):
    def r(self, law, **kw):
        t, e = tool(**kw)
        x = H.reading(t, law, e, dt.date(2027, 1, 5))
        return x and x["reading"]

    def test_colorado(self):
        self.assertEqual(self.r("CO"), "likely covered")
        self.assertEqual(self.r("CO", outputs=["summarize"]), "likely not covered")
        self.assertEqual(self.r("CO", outputs=["draft", "schedule"]), "likely not covered")
        self.assertEqual(self.r("CO", human_review="independent"), "possibly covered")
        self.assertEqual(self.r("CO", outputs=["auto-reject"], human_review="independent"), "likely covered")
        self.assertEqual(self.r("CO", outputs=[]), "check")

    def test_california(self):
        self.assertEqual(self.r("CA"), "likely covered")
        self.assertEqual(self.r("CA", human_review="independent", reviewer_can_override=True), "likely not covered")
        t, e = tool()
        e["ccpa_business"] = False
        self.assertEqual(H.reading(t, "CA", e)["reading"], "likely not covered")
        e["ccpa_business"] = None
        self.assertEqual(H.reading(t, "CA", e)["reading"], "check")

    def test_nyc_audit_age(self):
        t, e = tool(bias_audit_date="2025-11-01")
        x = H.reading(t, "NYC", e, dt.date(2027, 1, 5))
        self.assertEqual(x["reading"], "likely covered")
        self.assertTrue(any("more than a year old" in w for w in x["why"]))
        self.assertEqual(self.r("NYC", used_for=["work_assignment"]), "likely not covered")

    def test_flag_only_laws(self):
        self.assertIsNone(self.r("IL-VIDEO"))
        # where the job is based is unknown here, so only "possibly"
        self.assertEqual(self.r("IL-VIDEO", video_interview_analysis=True), "possibly covered")
        self.assertIsNone(self.r("MD"))
        self.assertEqual(self.r("MD", facial_recognition="yes"), "possibly covered")
        self.assertIsNone(self.r("DE"))
        self.assertEqual(self.r("DE", vendor_report_outside_fcra=True), "possibly covered")

    def test_places_limit_laws(self):
        ans, _ = H.load_answers(SMALL)
        laws = {x["law"] for row in H.inventory(ans) for x in row["readings"]}
        self.assertEqual(laws, {"CO", "CA"})


class Inputs(unittest.TestCase):
    def test_answers_normalized(self):
        ans, w = H.load_answers(SMALL)
        self.assertEqual(ans["employer"]["hires_in"], ["CO", "CA"])
        ko = ans["tools"][1]
        self.assertEqual(ko["outputs"], ["auto_reject"])
        self.assertEqual(ko["used_for"], ["hiring"])
        self.assertEqual(w, [])

    def test_bad_answers(self):
        for bad in ["not json", json.dumps({"tools": []}), json.dumps({"employer": {}})]:
            with self.assertRaises(H.InputError):
                H.load_answers(bad)
        _, w = H.load_answers({"employer": {"hires_in": ["Atlantis"]}, "tools": [{"name": "X", "outputs": ["magic"]}]})
        self.assertTrue(any("Atlantis" in x for x in w))
        self.assertTrue(any("magic" in x for x in w))

    def test_place_codes(self):
        cases = {"Denver, CO": "CO", "Boulder, Colorado": "CO", "Fort Collins, CO 80521": "CO", "Brooklyn": "NYC",
                 "New York, NY": "NYC", "Albany, NY": "NY", "Chicago, IL": "IL", "colorado": "CO", "": "",
                 "Remote": "", "Los Angeles, CA, USA": "CA"}
        for k, v in cases.items():
            self.assertEqual(H.place_code(k), v, k)

    def test_greenhouse(self):
        rows, info = H.read_ats(GH)
        self.assertEqual(info["rejected"], 4)
        self.assertEqual(info["score_columns"], ["Match Score"])
        ana = rows[0]
        self.assertEqual((ana["name"], ana["place"], ana["decided"]), ("Ana Ruiz", "CO", dt.date(2027, 1, 12)))
        self.assertEqual(rows[3]["decided"], dt.date(2027, 1, 20))
        self.assertEqual(rows[4]["place"], "")

    def test_lever_semicolon(self):
        rows, info = H.read_ats(LEVER)
        self.assertEqual(info["delimiter"], ";")
        self.assertEqual([r["rejected"] for r in rows], [True, True, False])
        self.assertEqual([r["place"] for r in rows], ["CO", "NYC", "IL"])
        self.assertEqual(rows[0]["reason"], "Below minimum experience")

    def test_ats_errors(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.csv")
            wr(p, "Foo,Bar\n1,2\n")
            with self.assertRaises(H.InputError):
                H.read_ats(p)
            wr(p, b"PK\x03\x04junk")
            with self.assertRaises(H.InputError):
                H.read_ats(p)


class Dates(unittest.TestCase):
    def test_business_days(self):
        self.assertEqual(H.add_days(dt.date(2027, 1, 29), 15, "business"), dt.date(2027, 2, 19))  # Fri start
        self.assertEqual(H.add_days(dt.date(2027, 1, 12), 30), dt.date(2027, 2, 11))

    def test_deadlines_cli(self):
        code, out, _ = run(deadlines, [REQ, "--today", "2027-02-13"])
        self.assertEqual(code, 1)
        self.assertIn("2027-02-04 | OVERDUE | Ana Ruiz", out)
        self.assertIn("(extended 45 days)", out)       # R3 extension
        self.assertNotIn("Old", out)                     # closed request
        self.assertIn("2027-02-18 | due soon | Chloe Nguyen | CA", out)  # 15 business days from Thu 1/28
        code, out, _ = run(deadlines, ["--type", "human review", "--received", "2027-01-05", "--today", "2027-01-05",
                                       "--json"])
        res = json.loads(out)
        self.assertEqual([r["due"] for r in res["items"]], ["2027-01-15", "2027-02-19"])
        self.assertIn("Not legal advice", res["disclaimer"])
        code, _, err = run(deadlines, ["--type", "nonsense", "--received", "2027-01-05"])
        self.assertEqual(code, 2)


class Letters(unittest.TestCase):
    def test_batch(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, _ = run(adverse_letters, [SMALL, "--ats", GH, "--tool", "Match Score", "--output", d,
                                                 "--today", "2027-02-13", "--json"])
            self.assertEqual(code, 0)
            res = json.loads(out)
            people = {x["person"]: x for x in res["letters"]}
            self.assertEqual(set(people), {"Ana Ruiz", "Dev Patel"})  # CO rejections only
            self.assertEqual(people["Ana Ruiz"]["status"], "OVERDUE")
            self.assertEqual(people["Dev Patel"]["due"], "2027-02-19")
            dev = rd(os.path.join(d, people["Dev Patel"]["file"]))
            self.assertIn("[state the specific reason", dev)     # never invents a reason
            ana = rd(os.path.join(d, people["Ana Ruiz"]["file"]))
            self.assertIn("Lacks required license", ana)
            self.assertIn("Match Score from HireFlow ATS", ana)
            self.assertIn("15 days", ana)
            self.assertIn("human review", ana.lower())
            self.assertTrue(os.path.exists(os.path.join(d, "decisions-log.csv")))
            code, out, _ = run(adverse_letters, [SMALL, "--ats", GH, "--tool", "Match Score", "--output", d,
                                                 "--places", "CO,unknown", "--json"])
            self.assertEqual(len(json.loads(out)["letters"]), 3)

    def test_auto_reject_says_so(self):
        with tempfile.TemporaryDirectory() as d:
            run(adverse_letters, [SMALL, "--tool", "Knockout questions", "--person", "Ella Moore", "--decided",
                                  "2027-01-21", "--reason", "Not available weekends", "--output", d,
                                  "--automatic-denial", "Not available weekends"])
            txt = rd(os.path.join(d, "letters", "ella-moore.md"))
            self.assertIn("automatically denied because of this factor: Not available weekends", txt)
            self.assertIn("Send by 2027-02-20", txt)

    def test_tool_required_when_ambiguous(self):
        code, _, err = run(adverse_letters, [SMALL, "--decided", "2027-01-21"])
        self.assertEqual(code, 2)
        self.assertIn("--tool", err)


class Kit(unittest.TestCase):
    def test_small_employer(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, _ = run(make_kit, [SMALL, "--output", d, "--json"])
            res = json.loads(out)
            self.assertEqual(res["laws"], ["CO"])
            files = set(res["files"])
            self.assertIn("notices/colorado-point-of-interaction-notice.html", files)
            self.assertFalse(any("california" in f for f in files))
            co = rd(os.path.join(d, "notices/colorado-point-of-interaction-notice.md"))
            self.assertIn("Front Range Dental Group uses or will use", co)
            self.assertIn("No active Colorado dental hygienist license", co)
            self.assertNotIn("ChatGPT", co)   # not covered tool left out
            self.assertIn("English, Spanish", co)
            self.assertIn("DRAFT for legal review", co)
            html = rd(os.path.join(d, "notices/colorado-point-of-interaction-notice.html"))
            self.assertIn("<h1>", html)
            self.assertNotIn("{name}", co)

    def test_multistate(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, _ = run(make_kit, [MULTI, "--output", d, "--json", "--today", "2027-01-05"])
            res = json.loads(out)
            self.assertEqual(res["laws"], ["CO", "CA", "IL", "IL-VIDEO", "NYC", "DE", "MD"])
            proc = rd(os.path.join(d, "procedures/request-handling.md"))
            for s in ("Colorado steps", "California steps", "New York City steps", "Delaware steps"):
                self.assertIn(s, proc)
            nyc = rd(os.path.join(d, "notices/nyc-aedt-notice.md"))
            self.assertIn("2025-11-01", nyc)
            self.assertNotIn("Shift Planner", nyc)
            self.assertIn("notices/nyc-aedt-notice", res["to_fill"])
            code, out, _ = run(make_kit, [MULTI, "--output", d + "/only", "--only", "NYC", "--json"])
            self.assertEqual(json.loads(out)["laws"], ["NYC"])
            code, _, err = run(make_kit, [MULTI, "--output", d, "--only", "TX"])
            self.assertEqual(code, 2)


class Check(unittest.TestCase):
    def test_cli(self):
        code, out, _ = run(check_tools, [SMALL, "--ats", GH])
        self.assertEqual(code, 0)
        self.assertIn("| Knockout questions | Colorado SB 26-189 | likely covered |", out)
        self.assertIn("Not legal advice", out)
        self.assertIn("1 applicant with no readable location", out)
        code, out, _ = run(check_tools, ["--template"])
        json.loads(out)
        code, out, _ = run(check_tools, ["--laws"])
        self.assertIn("4 CCR 904-6", out)
        code, _, err = run(check_tools, [os.path.join(FX, "requests-log.csv")])
        self.assertEqual(code, 2)


class Docs(unittest.TestCase):
    def test_skill_md(self):
        s = rd(os.path.join(SKILL, "SKILL.md"))
        m = re.match(r"---\nname: (.+)\ndescription: (.+)\n", s)
        self.assertEqual(m.group(1), "ai-hiring-notice-kit")
        self.assertLessEqual(len(m.group(2)), 1024)
        self.assertNotRegex(m.group(2), "[<>]")
        for f in re.findall(r"scripts/(\w+\.py)", s):
            self.assertTrue(os.path.exists(os.path.join(SKILL, "scripts", f)), f)

    def test_versions_and_footer(self):
        v = json.loads(rd(os.path.join(ROOT, ".claude-plugin/plugin.json")))["version"]
        mk = json.loads(rd(os.path.join(ROOT, ".claude-plugin/marketplace.json")))["plugins"][0]["version"]
        s = rd(os.path.join(SKILL, "SKILL.md"))
        self.assertEqual(v, mk)
        self.assertIn(f'version: "{v}"', s)
        r = rd(os.path.join(ROOT, "README.md")).rstrip().splitlines()[-1]
        self.assertEqual(r, "<sub>Made by Lorch Labs LLC · [lorchlabs.com](https://lorchlabs.com) · "
                            "[admin@lorchlabs.com](mailto:admin@lorchlabs.com)</sub>")

    def test_laws_md_current(self):
        self.assertEqual(rd(os.path.join(SKILL, "references/laws.md")), check_tools.laws_md())



class RealInputRegressions(unittest.TestCase):
    """Findings from the real-input test round (2026-12-18)."""

    def ats(self, d, text, name="ats.csv"):
        path = os.path.join(d, name)
        wr(path, text)
        return path

    def test_not_rejected_rows_get_no_letter(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.ats(d, "Name,Status,Archive Reason,Location,Rejected At\n"
                            "Eve Park,Declined offer,,\"Denver, CO\",2027-01-10\n"
                            "Ivy Lo,Not rejected - moved to interview,,\"Denver, CO\",2027-01-10\n"
                            "Hal Ng,Archived,Hired,\"Denver, CO\",2027-01-10\n"
                            "Wes Oz,Archived,Withdrew,\"Denver, CO\",2027-01-10\n"
                            "Uma Ali,Archived,,\"Denver, CO\",2027-01-10\n"
                            "Ana Ruiz,Archived,Underqualified,\"Denver, CO\",2027-01-10\n")
            rows, info = H.read_ats(p)
            self.assertEqual([r["name"] for r in rows if r["rejected"]], ["Ana Ruiz"])
            self.assertEqual(info["unclear"], ["Uma Ali"])

    def test_disqualified_column_and_state_column(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.ats(d, "Name,Stage,Disqualified,Disqualified At,Location\n"
                            "Ana Ruiz,Applied,true,12/02/2027,Remote - CO\n"
                            "Bo Li,Applied,false,,\"Boulder, Colo.\"\n")
            rows, _ = H.read_ats(p)
            self.assertTrue(rows[0]["rejected"])
            self.assertFalse(rows[1]["rejected"])
            self.assertEqual([r["place"] for r in rows], ["CO", "CO"])
            p = self.ats(d, "Name,State,Rejection Reason,Rejected On\nAna Ruiz,CO,Too few years,2027-01-04\n"
                            "Bo Li,CO,,\n", "gh.csv")
            rows, info = H.read_ats(p)
            self.assertEqual(rows[0]["place"], "CO")
            self.assertTrue(rows[0]["rejected"])
            self.assertFalse(rows[1]["rejected"])
            p = self.ats(d, "Name,Location\nAna,\"Denver, CO\"\n", "nostatus.csv")
            _, info = H.read_ats(p)
            self.assertTrue(any("No status" in w for w in info["warnings"]))

    def test_places(self):
        self.assertEqual(H.place_code("Brooklyn Park, MN"), "MN")
        self.assertEqual(H.place_code("Manhattan, KS"), "KS")
        self.assertEqual(H.place_code("Brooklyn"), "NYC")
        self.assertEqual(H.place_code("New York, NY 10001"), "NYC")
        self.assertEqual(H.place_code("Remote - CO"), "CO")
        code, _, err = run(adverse_letters, [SMALL, "--tool", "Match Score", "--ats", GH, "--places", "CO,XX"])
        self.assertEqual(code, 2)
        self.assertIn("XX", err)

    def test_auto_reject_not_assumed(self):
        with tempfile.TemporaryDirectory() as d:
            run(adverse_letters, [SMALL, "--tool", "Knockout questions", "--person", "Eve Park", "--decided",
                                  "2027-01-21", "--output", d])
            txt = rd(os.path.join(d, "letters", "eve-park.md"))
            self.assertNotIn("was automatically denied", txt)
            self.assertIn("[If the system rejected this application on its own", txt)

    def test_colorado_start_date(self):
        code, _, err = run(adverse_letters, [SMALL, "--tool", "Match Score", "--person", "A", "--decided",
                                             "2026-12-01"])
        self.assertEqual(code, 2)
        self.assertIn("2027-01-01", err)
        code, _, err = run(deadlines, ["--type", "info", "--law", "CO", "--received", "2026-10-01"])
        self.assertEqual(code, 2)
        with tempfile.TemporaryDirectory() as d:
            p = self.ats(d, "Name,Status,Location,Rejected At,Rejection Reason\n"
                            "Old One,Rejected,\"Denver, CO\",2026-11-10,x\n"
                            "Future One,Rejected,\"Denver, CO\",2027-03-01,x\n")
            code, out, _ = run(adverse_letters, [SMALL, "--tool", "Match Score", "--ats", p, "--output", d,
                                                 "--today", "2027-01-05"])
            self.assertIn("before Colorado's rules start", out)
            self.assertIn("in the future", out)
            self.assertNotIn("old-one.md", out)

    def test_request_type_info_not_access(self):
        self.assertEqual(deadlines.norm_type("Request for more information about how my data was used"), "info")
        self.assertEqual(deadlines.norm_type("copy of my personal data"), "access")

    def test_long_brackets_reported(self):
        long = "[" + "x" * 200 + "]"
        self.assertEqual(H.brackets("a " + long), [long])

    def test_unknown_review_is_check(self):
        self.assertEqual(Readings.r(Readings(), "CO", human_review=None), "check")
        self.assertEqual(Readings.r(Readings(), "CA", human_review=None), "check")

    def test_exit_codes_and_disclaimers(self):
        code, out, _ = run(deadlines, [REQ, "--today", "2027-06-01", "--json"])
        self.assertEqual(code, 1)
        code, out, _ = run(deadlines, ["--type", "info", "--received", "2027-01-05", "--today", "2027-03-01"])
        self.assertEqual(code, 1)
        self.assertIn("OVERDUE", out)
        self.assertIn("Not legal advice", out)
        with tempfile.TemporaryDirectory() as d:
            code, out, _ = run(make_kit, [SMALL, "--output", d, "--json"])
            self.assertIn("Not legal advice", json.loads(out)["disclaimer"])
            self.assertIn("Not legal advice", rd(os.path.join(d, "vendor-questions.md")))
            self.assertIn("Not legal advice", rd(os.path.join(d, "logs", "human-review-record.md")))

    def test_nyc_notice_and_data_info(self):
        code, out, _ = run(deadlines, ["--type", "notice", "--law", "NYC", "--received", "2027-03-15",
                                       "--today", "2027-02-01", "--json"])
        self.assertEqual(json.loads(out)["items"][0]["due"], "2027-03-01")   # 10 business days before Mon 3/15
        code, out, _ = run(deadlines, ["--type", "data info", "--law", "NYC", "--received", "2027-03-01",
                                       "--today", "2027-03-01", "--json"])
        self.assertEqual(json.loads(out)["items"][0]["due"], "2027-03-31")

    def test_bias_audit_warnings(self):
        base = {"employer": {"hires_in": ["NYC"]}, "tools": [{"name": "T", "outputs": ["score"],
                                                             "bias_audit_date": "2028-05-01"}]}
        ans, w = H.load_answers(base, dt.date(2027, 1, 5))
        self.assertIsNone(ans["tools"][0]["bias_audit_date"])
        self.assertTrue(any("future" in x for x in w))
        base["tools"][0]["bias_audit_date"] = "2025-11-02"
        _, w = H.load_answers(base, dt.date(2027, 1, 5))
        self.assertTrue(any("more than a year old" in x for x in w))

    def test_reason_braces_kept_and_csv_safe(self):
        with tempfile.TemporaryDirectory() as d:
            run(adverse_letters, [SMALL, "--tool", "Match Score", "--person", "=HYPERLINK(1)", "--decided",
                                  "2027-01-21", "--reason", "asked for {phone} pay", "--output", d])
            files = os.listdir(os.path.join(d, "letters"))
            txt = rd(os.path.join(d, "letters", [f for f in files if f.endswith(".md")][0]))
            self.assertIn("asked for {phone} pay", txt)
            self.assertIn("'=HYPERLINK", rd(os.path.join(d, "decisions-log.csv")))

    def test_small_things(self):
        code, _, err = run(check_tools, ["nope.json"])
        self.assertIn("not found", err)
        self.assertEqual(adverse_letters.slug("Zoë Ñúñez"), "zoe-nunez")
        self.assertEqual(H.parse_date("Dec 3 2026"), dt.date(2026, 12, 3))
        self.assertEqual(H._norm_outputs(["risk score"])[0], ["score"])
        ans, _ = H.load_answers({"employer": {"name": None, "hires_in": ["CO"]}, "tools": [{"name": "T"}]})
        self.assertEqual(ans["employer"]["name"], "[Employer]")
        ans, _ = H.load_answers({"employer": {"hires_in": ["IL"], "jobs_in": ["TX"]},
                                 "tools": [{"name": "T", "outputs": ["video_analysis"],
                                            "video_interview_analysis": True}]})
        self.assertNotIn("IL-VIDEO", H.laws_in_play(ans))


class PonytailRegressions(unittest.TestCase):
    """Findings from the ponytail review and audit (2026-12-18)."""

    def test_rerunning_keeps_logs(self):
        with tempfile.TemporaryDirectory() as d:
            run(make_kit, [SMALL, "--output", d])
            log = os.path.join(d, "logs", "requests-log.csv")
            wr(log, rd(log) + "R1,Ana,ana@x.test,CO,info,2027-01-05,email,,Match Score,open,,,,\n")
            code, out, _ = run(make_kit, [SMALL, "--output", d])
            self.assertEqual(code, 0)
            self.assertIn("R1,Ana", rd(log))
            self.assertIn("Kept your existing", out)

    def test_letters_land_in_kit_log_without_duplicates(self):
        with tempfile.TemporaryDirectory() as d:
            kit = os.path.join(d, "ai-hiring-kit")
            run(make_kit, [SMALL, "--output", kit])
            log = os.path.join(kit, "logs", "decisions-log.csv")
            args = [SMALL, "--tool", "Match Score", "--person", "Ana Ruiz", "--email", "ana@x.test",
                    "--decided", "2027-01-05", "--output", os.path.join(d, "letters"), "--log", log]
            run(adverse_letters, args)
            text = rd(log).replace(",,,\n", ",2027-01-20,email,\n")   # mark it sent
            wr(log, text)
            run(adverse_letters, args)                                  # re-run: no duplicate, mark kept
            rows = rd(log).strip().splitlines()
            self.assertEqual(len(rows), 2, rows)
            self.assertIn("2027-01-20", rows[1])
            code, out, _ = run(deadlines, [log, "--today", "2027-03-01"])
            self.assertEqual(code, 0)       # sent, so not overdue
            run(adverse_letters, args[:8] + ["2027-01-07"] + args[9:])
            code, out, _ = run(deadlines, [log, "--today", "2027-03-01"])
            self.assertEqual(code, 1)       # the unsent one is overdue and the tracker sees it

    def test_default_log_is_the_kits(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = os.getcwd()
            os.chdir(d)
            try:
                run(make_kit, [SMALL])
                run(adverse_letters, [SMALL, "--tool", "Match Score", "--person", "Bo", "--decided", "2027-01-05"])
                self.assertIn("Bo,", rd(os.path.join("ai-hiring-kit", "logs", "decisions-log.csv")))
            finally:
                os.chdir(cwd)

    def test_rejection_words(self):
        for st in ("Headquarters review", "Declined by candidate", "Candidate turned down offer",
                   "Rejected by candidate", "Withdrawn"):
            self.assertEqual(H.rejection_state(st), "no", st)
        for st in ("DQ", "Rejected", "Declined - not qualified", "Not moving forward"):
            self.assertEqual(H.rejection_state(st), "yes", st)

    def test_weak_date_column_warns_and_reject_date_wins(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.csv")
            wr(p, "Name,Status,Last Activity,Location\nAna,Rejected,2027-01-20,\"Denver, CO\"\n")
            _, info = H.read_ats(p)
            self.assertTrue(any("can change after the decision" in w for w in info["warnings"]))
            wr(p, "Name,Status,Last Activity,Rejected On,Location\nAna,Rejected,2027-01-20,2027-01-05,CO\n")
            rows, info = H.read_ats(p)
            self.assertEqual(rows[0]["decided"], dt.date(2027, 1, 5))
            self.assertFalse(info["warnings"])

    def test_utc_timestamp_is_colorado_date(self):
        self.assertEqual(H.parse_date("2027-01-13T02:00:00Z"), dt.date(2027, 1, 12))
        self.assertEqual(H.parse_date("2027-01-13T02:00:00.000+00:00"), dt.date(2027, 1, 12))
        self.assertEqual(H.parse_date("2027-01-13T15:00:00-0700"), dt.date(2027, 1, 13))
        self.assertEqual(H.parse_date("2027-01-13T02:00:00"), dt.date(2027, 1, 13))   # no zone: as written

    def test_kit_keeps_braces_in_tool_text(self):
        ans = json.loads(rd(SMALL))
        ans["tools"][0]["name"] = "Score {phone} v2"
        with tempfile.TemporaryDirectory() as d:
            run(make_kit, ["--answers", json.dumps(ans), "--output", d])
            txt = rd(os.path.join(d, "notices", "colorado-point-of-interaction-notice.md"))
            self.assertIn("Score {phone} v2", txt)


class KitReviewRegressions(unittest.TestCase):
    """Kit ponytail review and audit, 2026-12-21."""
    ONE = [SMALL, "--tool", "Knockout questions", "--person", "Ella Moore", "--decided", "2027-01-21",
           "--reason", "Not available weekends"]

    def test_8_someone_else_hired_is_still_a_rejection(self):
        self.assertEqual(H.rejection_state("Rejected", "Another candidate was hired"), "yes")
        self.assertEqual(H.rejection_state("Archived", "Hired someone with more experience"), "yes")
        self.assertEqual(H.rejection_state("Hired", ""), "no")
        self.assertEqual(H.rejection_state("Archived", "Withdrew"), "no")

    def test_9_place_without_comma_and_remote_with_state_column(self):
        self.assertEqual(H.place_code("Denver CO"), "CO")
        self.assertEqual(H.place_code("Denver CO 80202"), "CO")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "ats.csv")
            wr(p, "Name,Email,Location,State,Status\nAl Diaz,al@example.com,Remote - US,CO,Rejected\n")
            rows, _ = H.read_ats(p)
        self.assertEqual(rows[0]["place"], "CO")

    def test_10_no_attribute_injection(self):
        out = H.md_to_html('[x](https://a.example/"onmouseover="alert(1))', "t")
        self.assertNotIn('"onmouseover="', out)
        self.assertIn("&quot;", out)

    def test_11_rerun_keeps_edited_letter(self):
        with tempfile.TemporaryDirectory() as d:
            run(adverse_letters, self.ONE + ["--output", d])
            path = os.path.join(d, "letters", "ella-moore.md")
            wr(path, rd(path) + "\nEdited by HR.\n")
            run(adverse_letters, self.ONE + ["--output", d])
            self.assertIn("Edited by HR.", rd(path))
            self.assertTrue(os.path.exists(os.path.join(d, "letters", "ella-moore.new.md")))

    def test_12_rerun_keeps_filled_review_record(self):
        with tempfile.TemporaryDirectory() as d:
            run(make_kit, [SMALL, "--output", d])
            rec = os.path.join(d, "logs", "human-review-record.md")
            wr(rec, "Filled in by HR\n")
            run(make_kit, [SMALL, "--output", d])
            self.assertEqual(rd(rec), "Filled in by HR\n")

    def test_13_log_append_no_newline_and_cp1252(self):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "decisions-log.csv")
            with open(log, "wb") as f:
                f.write((",".join(adverse_letters.LOG_COLS) + "\r\nJos\xe9 N\xfa\xf1ez,jose@example.com,CO")
                        .encode("cp1252"))
            code, _, _ = run(adverse_letters, self.ONE + ["--output", d, "--log", log])
            self.assertEqual(code, 0)
            with open(log, "rb") as f:
                raw = f.read().decode("cp1252")
            self.assertIn("Jos\xe9 N\xfa\xf1ez,jose@example.com,CO\n", raw)
            self.assertIn("Ella Moore", raw.splitlines()[-1])


class AuditFixes(unittest.TestCase):
    """Skill audit, 2026-12-21."""
    def test_folder_and_odd_encodings(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(H.InputError):
                H.load_answers(d)
            with self.assertRaises(H.InputError):
                deadlines.read_csv(d)
            with self.assertRaises(H.InputError):
                H.read_ats(d)
            with open(SMALL, encoding="utf-8") as f:
                small = f.read()
            for enc in ("utf-16", "cp1252"):
                p = os.path.join(d, enc + ".json")
                wr(p, small.encode(enc, "replace"))
                self.assertEqual(H.load_answers(p)[0], H.load_answers(SMALL)[0])
            p = os.path.join(d, "log.csv")
            wr(p, "person,request_type\nJos\u00e9,access,extra\n".encode("cp1252"))
            self.assertEqual("Jos\u00e9", deadlines.read_csv(p)[0]["person"])


if __name__ == "__main__":
    unittest.main()
