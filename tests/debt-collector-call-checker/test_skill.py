import contextlib
import datetime as dt
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SKILL = os.path.join(ROOT, "skills", "debt-collector-call-checker")
sys.path.insert(0, os.path.join(SKILL, "scripts"))

import collectorlib as L  # noqa: E402
import contact_log  # noqa: E402
import draft_complaint  # noqa: E402

FX = os.path.join(HERE, "fixtures")


def contact(when, channel="call", who="them", result="no-answer", flags=(), line=[1]):
    line[0] += 1
    t, timed = L.parse_time(when)
    return {"line": line[0], "time": t, "timed": timed, "from": who, "channel": channel, "result": result,
            "collector": "X", "account": "", "flags": set(flags), "note": ""}


def rules(contacts, **kw):
    r = L.analyze(contacts, **kw)[0]
    return [(f["severity"], f["rule"]) for f in r["findings"]]


def run(mod, *argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = mod.main(list(argv))
    return code, buf.getvalue()


OVER = ("possible violation", "more than 3 contacts in 7 days")
AFTER = ("possible violation", "contact after you responded")
TWO_PERIODS = ("check", "4 contacts in 7 days across two counting periods")


class CityRule(unittest.TestCase):
    def test_three_is_allowed_four_is_not(self):
        days = [contact("2027-02-0%d 10:00" % d) for d in (1, 2, 3, 7)]
        self.assertEqual(rules(days[:3]), [])
        self.assertEqual(rules(days), [OVER])

    def test_period_starts_at_first_contact_and_lasts_seven_days(self):
        self.assertEqual(rules([contact("2027-02-0%d 10:00" % d) for d in (1, 2, 3, 8)]), [])
        self.assertEqual(rules([contact("2027-02-0%d 10:00" % d) for d in (1, 6, 7, 8, 9)]), [TWO_PERIODS])

    def test_all_channels_count_together(self):
        log = [contact("2027-02-01 10:00"), contact("2027-02-02 10:00", "voicemail"),
               contact("2027-02-03 10:00", "text", flags=["consent"]), contact("2027-02-04 10:00", "email", flags=["consent"])]
        self.assertEqual(rules(log), [OVER])

    def test_not_counted(self):
        log = [contact("2027-02-01 10:00"), contact("2027-02-01 11:00", "letter"), contact("2027-02-02 10:00", result="not-connected"),
               contact("2027-02-03 10:00", flags=["court"]), contact("2027-02-03 11:00", flags=["requested"]),
               contact("2027-02-04 10:00", "email", flags=["consent-request"])]
        self.assertEqual(rules(log), [])
        self.assertEqual(len(L.analyze(log)[0]["not_counted"]), 5)

    def test_only_one_consent_request_is_free(self):
        log = [contact("2027-02-0%d 10:00" % d, "email", flags=["consent-request"]) for d in range(1, 6)]
        self.assertEqual(rules(log), [OVER])

    def test_any_contact_after_a_response(self):
        log = [contact("2027-02-01 10:00", "text", flags=["consent"]), contact("2027-02-01 12:00", "text", "me", "replied"),
               contact("2027-02-03 10:00", "text", flags=["consent"])]
        self.assertEqual(rules(log), [AFTER])

    def test_first_email_reply_is_free(self):
        log = [contact("2027-02-01 10:00", "email", flags=["consent"]), contact("2027-02-01 12:00", "email", "me", "replied"),
               contact("2027-02-01 13:00", "email", flags=["consent"])]
        self.assertEqual(rules(log), [])

    def test_accounts_are_separate(self):
        log = [contact("2027-02-0%d 10:00" % d) for d in (1, 2, 3, 4)]
        for c in log:
            c["account"] = "A"
        log[3]["account"] = "B"
        self.assertEqual([len(r["findings"]) for r in L.analyze(log)], [0, 0])

    def test_hours(self):
        bad = ("possible violation", "contact outside 8 a.m. to 9 p.m.")
        self.assertEqual(rules([contact("2027-02-01 07:59")]), [bad])
        self.assertEqual(rules([contact("2027-02-01 21:00")]), [bad])
        self.assertEqual(rules([contact("2027-02-01 20:59")]), [])
        self.assertEqual(rules([contact("2027-02-01")]), [])  # no time given

    def test_stop_and_channel_opt_out(self):
        log = [contact("2027-02-01 10:00", "email", "me", "stop"), contact("2027-02-10 10:00")]
        self.assertEqual(rules(log), [("possible violation", "contact after you told them to stop")])
        log = [contact("2027-02-01 10:00", "text", "me", "stop-channel"), contact("2027-02-10 10:00", "text", flags=["consent"])]
        self.assertEqual(rules(log), [("possible violation", "used a channel you told them not to use")])

    def test_consent_and_work(self):
        self.assertEqual(rules([contact("2027-02-01 10:00", "text")]), [("check", "electronic message without logged consent")])
        self.assertEqual(rules([contact("2027-02-01 10:00", flags=["work"])]),
                         [("possible violation", "work phone or email without written consent")])

    def test_before_2027_uses_the_old_rule(self):
        self.assertEqual(rules([contact("2026-12-0%d 10:00" % d) for d in (1, 2, 3)]),
                         [("check", "more than 2 contacts in 7 days (rule before 2027)")])


class FederalRule(unittest.TestCase):
    def test_eight_calls_in_seven_days(self):
        log = [contact("2027-02-0%d 1%d:00" % (d, h)) for d in (1, 2, 3, 4) for h in (0, 1)]
        self.assertEqual(rules(log, nyc=False), [("possible violation", "more than 7 calls in 7 days (federal)")])
        self.assertEqual(rules(log[:7], nyc=False), [])
        self.assertEqual(rules(log, nyc=False, original_creditor=True), [])

    def test_after_a_conversation(self):
        talk = contact("2027-02-01 10:00", result="talked")
        self.assertEqual(rules([talk, contact("2027-02-07 10:00")], nyc=False),
                         [("possible violation", "call within 7 days of a phone conversation (federal)")])
        self.assertEqual(rules([talk, contact("2027-02-08 10:00")], nyc=False), [])

    def test_texts_do_not_count(self):
        self.assertEqual(rules([contact("2027-02-01 1%d:0%d" % (h, m), "text") for h in range(5) for m in range(2)], nyc=False), [])


class NextDate(unittest.TestCase):
    def test_later_of_city_and_federal(self):
        log = [contact("2027-02-01 10:00"), contact("2027-02-05 10:00", result="talked")]
        r = L.analyze(log, as_of=dt.date(2027, 2, 6))[0]
        self.assertEqual((r["next_contact"], r["next_call"]), ("2027-02-08", "2027-02-12"))

    def test_open_and_stopped(self):
        r = L.analyze([contact("2027-02-01 10:00")], as_of=dt.date(2027, 2, 2))[0]
        self.assertEqual((r["next_contact"], r["next_call"]), ("2027-02-02", "2027-02-02"))
        r = L.analyze([contact("2027-02-01 10:00", "call", "me", "stop")], as_of=dt.date(2027, 2, 2))[0]
        self.assertTrue(r["next_call"].startswith("none"))


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = os.path.join(self.tmp.name, "log.csv")

    def test_fixture_report(self):
        code, out = run(contact_log, "report", os.path.join(FX, "consumer-log.csv"), "--nyc", "yes", "--json")
        r = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual(r["results"][0]["windows"][0]["count"], 5)
        self.assertEqual(len(r["problems"]), 1)
        self.assertIn("line 11", r["problems"][0])

    def test_import_reads_only_the_collectors_number(self):
        args = ["import", os.path.join(FX, "android-calls.csv"), "--collector", "X", "--number", "800-555-0100", "--log", self.log]
        self.assertIn("Added 5 calls", run(contact_log, *args)[1])
        log, problems = L.load_log(self.log)
        self.assertEqual([c["result"] for c in log], ["no-answer", "talked", "voicemail", "talked", "blocked"])
        self.assertEqual([c["from"] for c in log], ["them", "them", "them", "me", "them"])
        self.assertEqual(problems, [])

    def test_import_needs_a_number(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            contact_log.main(["import", os.path.join(FX, "android-calls.csv"), "--log", self.log])

    def test_add_then_report(self):
        for d in range(1, 5):
            run(contact_log, "add", "--collector", "Café Collect", "--channel", "call", "--at", "2027-02-0%d 10:00" % d, "--log", self.log)
        code, out = run(contact_log, "report", self.log, "--nyc", "yes")
        self.assertEqual(code, 1)
        self.assertIn("4 contacts from 2027-02-01 to 2027-02-07", out)

    def test_add_refuses_another_files_columns(self):
        with open(self.log, "w") as fh:
            fh.write("a,b\n1,2\n")
        with self.assertRaises(SystemExit):
            contact_log.main(["add", "--collector", "X", "--channel", "call", "--log", self.log])

    def test_times(self):
        for s in ("2027-01-05 13:15", "1/5/2027 1:15 PM", "2027-01-05 1:15 pm", "Jan 5, 2027 at 1:15 p.m.", "2027-01-05T13:15:00-05:00"):
            self.assertEqual(L.parse_time(s), (dt.datetime(2027, 1, 5, 13, 15), True), s)

    def test_complaint_is_first_person_and_complete(self):
        out = run(draft_complaint, os.path.join(FX, "consumer-log.csv"), "--collector", "abc recovery", "--account", "77", "--nyc", "yes")[1]
        body = out.split("```")[1].split("I have [")[0]  # the rest is placeholders for the user
        self.assertIn("after I talked", body)
        self.assertNotRegex(body, r"\byour? ")
        self.assertIn("a866-dcwpbp.nyc.gov", out)

    def test_complaint_without_violation_says_so(self):
        run(contact_log, "add", "--collector", "X", "--channel", "call", "--at", "2027-02-01 10:00", "--log", self.log)
        self.assertIn("shows no possible violation", run(draft_complaint, self.log, "--collector", "X", "--nyc", "yes")[1])


class RealExports(unittest.TestCase):
    """Round 1: exports with real column names that were misread (REAL-INPUT-ROUND-1.md)."""

    def rows(self, name, **kw):
        kw = dict({"collector": "X", "numbers": ["800-555-0100"]}, **kw)
        return contact_log.import_calls(os.path.join(FX, name), kw.pop("collector"), kw.pop("numbers"), **kw)

    def test_dialer_dispositions_and_accounts(self):
        rows, _, problems = self.rows("dialer.csv", numbers=[], kept_by="collector")
        self.assertEqual([r["result"] for r in rows][:7],
                         ["no-answer", "voicemail", "talked", "voicemail", "not-connected", "not-connected", "talked"])
        self.assertEqual((rows[0]["account"], rows[4]["account"], rows[6]["from"]), ("A-1", "B-2", "me"))
        self.assertEqual(rows[8]["channel"], "text")
        self.assertEqual(len(problems), 1)

    def test_dialer_without_direction_is_outbound_and_says_so(self):
        rows, _, problems = self.rows("dialer3.csv", numbers=[], kept_by="collector")
        self.assertEqual({r["from"] for r in rows}, {"them"})
        self.assertIn("doesn't say who called", " ".join(problems))

    def test_carrier_files(self):
        for name in ("carrier.csv", "carrier2.csv"):
            rows, _, _ = self.rows(name)
            self.assertEqual([(r["from"], r["result"]) for r in rows], [("them", "talked"), ("them", "talked"), ("me", "talked")], name)

    def test_android_numeric_types_and_epoch(self):
        rows, _, _ = self.rows("smsbackup.csv")
        self.assertEqual([(r["time"], r["from"], r["result"]) for r in rows],
                         [("2027-01-05 08:00", "them", "no-answer"), ("2027-01-06 08:00", "them", "talked"), ("2027-01-07 08:00", "me", "talked")])

    def test_hand_typed_log(self):
        log, problems = L.load_log(os.path.join(FX, "t_messy.csv"))
        self.assertEqual(len(problems), 1)  # "yesterday"
        self.assertEqual(len(L.analyze(log)), 1)  # ABC Recovery and ABC Recovery Inc. are one collector
        self.assertEqual(log[-1]["time"], dt.datetime(2027, 1, 8, 21, 30))  # 02:30 UTC the next day

    def test_eastern_time_around_the_clock_change(self):
        self.assertEqual(L.eastern(dt.datetime(2027, 3, 14, 6, 59)).hour, 1)
        self.assertEqual(L.eastern(dt.datetime(2027, 3, 14, 7, 0)).hour, 3)
        self.assertEqual(L.eastern(dt.datetime(2027, 11, 7, 6, 0)).hour, 1)

    def test_seven_days_over_new_year(self):
        r = L.analyze(L.load_log(os.path.join(FX, "t_span.csv"))[0], as_of=dt.date(2027, 1, 1))[0]
        self.assertEqual([f["rule"] for f in r["findings"]], ["seven days that cross January 1, 2027"])
        self.assertEqual(r["next_contact"], "2027-01-08")

    def test_my_unanswered_call_is_not_a_response(self):
        self.assertEqual(rules([contact("2027-01-05 10:00"), contact("2027-01-05 11:00", who="me"), contact("2027-01-06 10:00")]), [])

    def test_federal_skips_calls_with_consent(self):
        log = [contact("2027-02-0%d 1%d:00" % (d, h), flags=["consent"]) for d in (1, 2, 3, 4) for h in (0, 1)]
        self.assertEqual(rules(log, nyc=False), [])

    def test_opted_out_channel_is_shown_with_the_next_date(self):
        r = L.analyze([contact("2027-02-01 10:00", "text", "me", "stop-channel")], as_of=dt.date(2027, 2, 2))[0]
        self.assertEqual(r["opted_out"], ["text"])

    def test_exactly_eight(self):
        self.assertEqual(rules([contact("2027-02-01 08:00")]), [("check", "contact at exactly 8 a.m.")])


class ReviewRound1(unittest.TestCase):
    """Bugs a code review found on 2026-12-22, one test each."""

    def test_stop_without_account_covers_every_account(self):
        call = dict(contact("2027-02-10 10:00"), account="77")
        log = [contact("2027-02-01 10:00", "email", "me", "stop"), call]
        r = L.analyze(log, as_of=dt.date(2027, 2, 11))
        self.assertEqual([x["account"] for x in r], ["77"])
        self.assertEqual([f["rule"] for f in r[0]["findings"]], ["contact after you told them to stop"])
        self.assertTrue(r[0]["next_call"].startswith("none"))
        self.assertIn("after my stop request", draft_complaint.build(log, "X", True, account="77")["complaint"])

    def test_named_and_blank_accounts_are_pointed_out(self):
        log = [contact("2027-02-01 10:00"), dict(contact("2027-02-02 10:00"), account="77")]
        self.assertIn("contacts with no account number", [f["rule"] for r in L.analyze(log) for f in r["findings"]])

    def test_importing_twice_adds_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            args = ["import", os.path.join(FX, "android-calls.csv"), "--collector", "X", "--number", "8005550100", "--log", os.path.join(d, "l.csv")]
            run(contact_log, *args)
            self.assertIn("Added 0 calls", run(contact_log, *args)[1])
            self.assertEqual(len(L.load_log(args[-1])[0]), 5)

    def test_negative_words_are_not_conversations(self):
        for w in ("No Contact", "Not Contacted", "Unable to contact"):
            self.assertEqual(L.result_of(w), "no-answer", w)
        for w in ("Do Not Contact", "Wrong party contact"):
            self.assertIsNone(L.result_of(w), w)
        self.assertEqual(L.result_of("Right Party Contact"), "talked")

    def test_stop_outside_new_york_is_checked_under_federal_law(self):
        log = [contact("2027-02-01 10:00", "email", "me", "stop"), contact("2027-02-10 10:00")]
        self.assertEqual(rules(log, nyc=False), [("check", "contact after you told them to stop (federal)")])

    def test_letter_leaves_out_federal_law_for_an_original_creditor(self):
        log = [contact("2027-02-01 10:00")]
        for letter in ("limit", "stop"):
            text = draft_complaint.build(log, "X", True, original=True, letter=letter)["letter"]
            self.assertIn("6 RCNY", text)
            self.assertNotRegex(text, "CFR|U.S.C")

    def test_contact_right_after_a_stop_is_only_a_check(self):
        log = [contact("2027-02-01 10:00", "email", "me", "stop"), contact("2027-02-02 10:00"), contact("2027-02-03 10:00")]
        self.assertEqual([x for x in rules(log) if "stop" in x[1]],
                         [("possible violation", "contact after you told them to stop"), ("check", "contact after you told them to stop")])

    def test_blocked_calls_are_only_a_check(self):
        self.assertEqual(rules([contact("2027-02-01 07:00", result="blocked")]), [("check", "contact outside 8 a.m. to 9 p.m.")])
        log = [contact("2027-02-01 10:00", "email", "me", "stop"), contact("2027-02-10 10:00", result="not-connected")]
        self.assertEqual(rules(log), [("check", "contact after you told them to stop")])

    def test_add_without_a_time_uses_eastern(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "l.csv")
            run(contact_log, "add", "--collector", "X", "--channel", "call", "--log", p)
            now = L.eastern(dt.datetime.now(dt.timezone.utc).replace(tzinfo=None))
            self.assertLess(abs((now - L.load_log(p)[0][0]["time"]).total_seconds()), 130)


class Package(unittest.TestCase):
    def test_scripts_run_with_narrow_console(self):
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        for s in ("contact_log.py", "draft_complaint.py"):
            r = subprocess.run([sys.executable, os.path.join(SKILL, "scripts", s), "--help"], capture_output=True, env=env)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_versions_match(self):
        with open(os.path.join(ROOT, ".claude-plugin", "plugin.json")) as fh:
            v = json.load(fh)["version"]
        with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as fh:
            self.assertEqual(re.search(r'version: "(.*?)"', fh.read()).group(1), v)


if __name__ == "__main__":
    unittest.main()
