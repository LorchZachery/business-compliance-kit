import argparse
import contextlib
import csv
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
SKILL = os.path.join(ROOT, "skills", "1099-contractor-sorter")
sys.path.insert(0, os.path.join(SKILL, "scripts"))

import check_rules  # noqa: E402
import rules1099 as R  # noqa: E402
import sort_payments as S  # noqa: E402

FX = os.path.join(HERE, "fixtures")
QB = os.path.join(FX, "quickbooks-transaction-list-by-vendor.csv")
BANK = os.path.join(FX, "bank-export.csv")
PP = os.path.join(FX, "paypal-activity.csv")
VEND = os.path.join(FX, "vendors.csv")


def run(mod, argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            code = mod.main(argv)
        except SystemExit as e:
            code = e.code
    return code, buf.getvalue()


def sort(files, **kw):
    argv = list(files)
    for k, v in kw.items():
        argv += [f"--{k.replace('_', '-')}", str(v)]
    args = S.build_parser().parse_args(argv)
    return S.sort_payments(args.files, args)


def by_name(res):
    return {p["payee"]: p for p in res["payees"]}


def tmpcsv(text, name="x.csv"):
    d = tempfile.mkdtemp()
    p = os.path.join(d, name)
    with open(p, "w", newline="") as f:
        f.write(text)
    return p


class Rules(unittest.TestCase):
    def test_thresholds_by_year(self):
        self.assertEqual(R.federal_threshold("nec", 2025)[0], 600)
        self.assertEqual(R.federal_threshold("nec", 2026)[0], 2000)
        self.assertEqual(R.federal_threshold("royalty", 2026)[0], 10)
        self.assertEqual(R.federal_threshold("attorney_proceeds", 2026)[0], 600)
        thr, note = R.federal_threshold("nec", 2027)
        self.assertEqual(thr, 2000)
        self.assertIn("inflation", note)

    def test_due_dates_2026(self):
        d = {(x["form"], x["what"][:20]): x["due"] for x in R.due_dates(2026)}
        self.assertEqual(R.due_dates(2026)[0]["due"], dt.date(2027, 2, 1))  # Jan 31 2027 is a Sunday
        self.assertIn(dt.date(2027, 2, 16), d.values())  # Feb 15 2027 is Washington's Birthday
        self.assertIn(dt.date(2027, 3, 1), d.values())  # Feb 28 2027 is a Sunday
        self.assertIn(dt.date(2027, 3, 31), d.values())

    def test_due_dates_2025_shift(self):
        self.assertEqual(R.due_dates(2025)[0]["due"], dt.date(2026, 2, 2))  # Jan 31 2026 is a Saturday

    def test_states(self):
        self.assertEqual(R.state_rule("WI", 2026)["threshold"], 600)
        self.assertTrue(R.state_rule("wisconsin", 2026)["lower_than_federal"])
        self.assertEqual(R.state_rule("MS", 2026)["threshold"], 600)
        self.assertEqual(R.state_rule("NJ", 2026)["threshold"], 1000)
        self.assertEqual(R.state_rule("OK", 2026)["threshold"], 750)
        self.assertEqual(R.state_rule("AL", 2026)["threshold"], 1500)
        self.assertFalse(R.state_rule("AR", 2026)["lower_than_federal"])
        self.assertEqual(R.state_rule("CA", 2026)["threshold"], 2000)
        self.assertIsNone(R.state_rule("TX", 2026)["threshold"])
        self.assertIsNone(R.state_rule("ZZ", 2026))
        self.assertEqual(R.state_rule("CA", 2025)["threshold"], 600)

    def test_every_state_has_name_and_source(self):
        self.assertEqual(len(R.STATES), 51)
        for c, row in R.STATES.items():
            self.assertIn(c, R.STATE_NAMES)
            self.assertTrue(row[3])


class Parsing(unittest.TestCase):
    def test_amounts(self):
        self.assertEqual(S.parse_amount("$1,250.00"), 1250.0)
        self.assertEqual(S.parse_amount("(400.00)"), -400.0)
        self.assertEqual(S.parse_amount("- $50.00"), -50.0)
        self.assertEqual(S.parse_amount("-2,600.00"), -2600.0)
        self.assertEqual(S.parse_amount("1234,56"), 1234.56)
        self.assertIsNone(S.parse_amount(""))
        self.assertIsNone(S.parse_amount("n/a"))

    def test_dates(self):
        self.assertEqual(S.parse_date("03/15/2026"), dt.date(2026, 3, 15))
        self.assertEqual(S.parse_date("2026-03-15T10:00:00"), dt.date(2026, 3, 15))
        self.assertEqual(S.parse_date("2026-03-15 10:00:00 PM"), dt.date(2026, 3, 15))
        self.assertEqual(S.parse_date("Mar 15, 2026"), dt.date(2026, 3, 15))
        self.assertIsNone(S.parse_date("Total"))

    def test_methods(self):
        self.assertEqual(S.classify_method("Zelle"), "bank")
        self.assertEqual(S.classify_method("ZELLE TO BOB"), "bank")
        self.assertEqual(S.classify_method("Visa 1234"), "card")
        self.assertEqual(S.classify_method("Credit Card Expense"), "card")
        self.assertEqual(S.classify_method("PayPal"), "app")
        self.assertEqual(S.classify_method("Venmo friends and family"), "personal_app")
        self.assertEqual(S.classify_method("Check"), "bank")
        self.assertEqual(S.classify_method(""), "unknown")

    def test_kinds(self):
        self.assertEqual(S.classify_kind("Rent or lease"), "rent")
        self.assertEqual(S.classify_kind("Legal & professional fees"), "nec_legal")
        self.assertEqual(S.classify_kind("Office supplies"), "goods")
        self.assertEqual(S.classify_kind("Royalties"), "royalty")
        self.assertEqual(S.classify_kind("Contract labor"), "nec")

    def test_bank_payee_cleanup(self):
        self.assertEqual(S.clean_bank_payee("ZELLE TO BOB NGUYEN REF 88291"), "BOB NGUYEN")
        self.assertEqual(S.clean_bank_payee("CHECK 2051 LUIS ORTEGA"), "LUIS ORTEGA")
        self.assertEqual(S.clean_bank_payee("ONLINE TRANSFER TO DANA KIM WEB DEV 77812"), "DANA KIM WEB DEV")

    def test_payee_key_merges_suffixes(self):
        self.assertEqual(S.payee_key("Acme Design, LLC"), S.payee_key("ACME DESIGN"))
        self.assertEqual(S.payee_key("Smith and Rao"), S.payee_key("Smith & Rao"))


class Sorting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = sort([QB, BANK, PP], year=2026, payer_state="WI", vendors=VEND)
        cls.p = by_name(cls.res)

    def test_needs(self):
        needs = {n for n, p in self.p.items() if p["status"] == "needs"}
        self.assertEqual(needs, {"Mesa Property Group", "Jenna Torres Design", "Tom Reed", "Dana Kim",
                                 "Bob Nguyen"})

    def test_bill_rows_not_double_counted(self):
        self.assertAlmostEqual(self.p["Jenna Torres Design"]["total_reportable"], 2450.0)

    def test_rent_is_misc(self):
        f = self.p["Mesa Property Group"]["forms"]
        self.assertEqual([x["form"] for x in f], ["1099-MISC"])
        self.assertEqual(f[0]["kind"], "rent")

    def test_merges_bank_and_books(self):
        self.assertAlmostEqual(self.p["Bob Nguyen"]["total_reportable"], 2050.0)
        self.assertEqual(len(self.p["Bob Nguyen"]["sources"]), 2)

    def test_alias_from_vendor_file(self):
        self.assertAlmostEqual(self.p["Dana Kim"]["total_reportable"], 2100.0)
        self.assertEqual(self.p["Dana Kim"]["w9"], "missing")

    def test_corporation_exempt(self):
        self.assertEqual(self.p["Apex Web Solutions Inc."]["status"], "corp_exempt")

    def test_card_left_out(self):
        nw = self.p["Northwind Design LLC"]
        self.assertEqual(nw["status"], "left_out")
        self.assertEqual(nw["total_reportable"], 0)
        self.assertIn("card or payment app (reported on 1099-K by the processor)", nw["excluded"])

    def test_paypal_business_left_out_friends_family_counted(self):
        self.assertEqual(self.p["Priya Shah"]["total_reportable"], 0)
        self.assertAlmostEqual(self.p["Tom Reed"]["total_reportable"], 2200.0)
        self.assertTrue(any("friends and family" in f for f in self.p["Tom Reed"]["flags"]))

    def test_pending_left_out(self):
        self.assertNotIn("Ann Lee", self.p)
        self.assertIn("not completed (pending, refunded, cancelled)", self.res["left_out"])

    def test_prior_year_left_out(self):
        self.assertAlmostEqual(self.p["Carla Mendes"]["total_reportable"], 1700.0)

    def test_state_only_wisconsin(self):
        so = {n for n, p in self.p.items() if p["status"] == "state_only"}
        self.assertEqual(so, {"Smith & Rao LLP", "Carla Mendes", "Luis Ortega"})
        self.assertEqual(len(self.p["Smith & Rao LLP"]["state_filings"]), 1)

    def test_goods_left_out(self):
        self.assertEqual(self.p["Brightline Office Supply"]["total_reportable"], 0)

    def test_deposits_not_payees(self):
        self.assertFalse(any("Deposit" in n or n == "Customer A" for n in self.p))
        self.assertIn("money received (deposits, customer payments), not paid out", self.res["left_out"])

    def test_legal_flag(self):
        self.assertTrue(any("attorneys" in f for f in self.p["Smith & Rao LLP"]["flags"]))

    def test_no_state_without_payer_state(self):
        res = sort([QB], year=2026)
        self.assertFalse(any(p["status"] == "state_only" for p in res["payees"]))

    def test_2025_uses_600(self):
        res = sort([QB], year=2025)
        p = by_name(res)
        self.assertEqual(res["federal_threshold"], 600)
        self.assertEqual(p["Carla Mendes"]["status"], "needs")

    def test_default_year_is_most_common(self):
        self.assertEqual(sort([QB])["tax_year"], 2026)


class Formats(unittest.TestCase):
    def test_venmo(self):
        p = tmpcsv(",ID,Datetime,Type,Status,Note,From,To,Amount (total),Funding Source\n"
                   ",1,2026-04-01T10:00:00,Payment,Complete,lawn care,Me,Sam Ortiz,- $2500.00,Venmo balance\n"
                   ",2,2026-05-01T10:00:00,Payment,Complete,mowing,Me,Sam Ortiz,- $300.00,Bank\n", "venmo.csv")
        res = sort([p], year=2026)
        sam = by_name(res)["Sam Ortiz"]
        self.assertEqual(sam["total_reportable"], 0)
        self.assertEqual(sam["status"], "left_out")

    def test_generic_sheet_with_method(self):
        p = tmpcsv("Paid To,Date Paid,Amount,Payment Method,Description\n"
                   "Ravi Patel,1/5/2026,1500,Check,Bookkeeping\nRavi Patel,6/5/2026,600,ACH,Bookkeeping\n"
                   "Ravi Patel,7/5/2026,900,Amex,Bookkeeping\n")
        rp = by_name(sort([p], year=2026))["Ravi Patel"]
        self.assertEqual(rp["status"], "needs")
        self.assertAlmostEqual(rp["total_reportable"], 2100.0)

    def test_exactly_2000_needs(self):
        p = tmpcsv("Vendor,Date,Amount,Method\nEve Long,2026-02-02,2000.00,Check\n")
        self.assertEqual(by_name(sort([p], year=2026))["Eve Long"]["status"], "needs")

    def test_1999_under(self):
        p = tmpcsv("Vendor,Date,Amount,Method\nEve Long,2026-02-02,1999.99,Check\n")
        e = by_name(sort([p], year=2026))["Eve Long"]
        self.assertEqual(e["status"], "under")
        self.assertTrue(e["watch"])

    def test_name_corp_check_first(self):
        p = tmpcsv("Vendor,Date,Amount,Method\nPixel Works Inc,2026-02-02,5000,Check\n")
        self.assertEqual(by_name(sort([p], year=2026))["Pixel Works Inc"]["status"], "check_corp")

    def test_corp_law_firm_still_needs(self):
        p = tmpcsv("Vendor,Date,Amount,Method,Category\nLegal Eagles PC,2026-02-02,5000,Check,Legal fees\n")
        self.assertEqual(by_name(sort([p], year=2026))["Legal Eagles PC"]["status"], "needs")

    def test_refund_reduces_total(self):
        p = tmpcsv("Vendor,Date,Amount,Method\nKim Ng,2026-02-02,2500,Check\nKim Ng,2026-03-02,-600,Check\n")
        k = by_name(sort([p], year=2026))["Kim Ng"]
        self.assertAlmostEqual(k["total_reportable"], 1900.0)
        self.assertEqual(k["status"], "under")

    def test_semicolon_and_column_override(self):
        p = tmpcsv("Wer;Wann;Betrag\nLea Fox;2026-02-02;2500\n")
        code, out = run(S, [p, "--payee-col", "Wer", "--date-col", "Wann", "--amount-col", "Betrag", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["payees"][0]["status"], "needs")

    def test_missing_column_warns(self):
        p = tmpcsv("Foo,Bar\n1,2\n")
        res = sort([p])
        self.assertTrue(res["files"][0]["warnings"])

    def test_bad_column_override_errors(self):
        p = tmpcsv("Vendor,Date,Amount\nA,2026-01-01,5\n")
        code, _ = run(S, [p, "--payee-col", "Nope"])
        self.assertNotEqual(code, 0)

    def test_tin_masked(self):
        res = sort([QB], year=2026, vendors=VEND)
        out = json.dumps(S.to_jsonable(res))
        self.assertNotIn("123-45-6789", out)
        self.assertNotIn("123456789", out)
        self.assertEqual(by_name(res)["Jenna Torres Design"]["tin_last4"], "6789")


class Outputs(unittest.TestCase):
    def test_out_files(self):
        d = tempfile.mkdtemp()
        code, out = run(S, [QB, BANK, PP, "--vendors", VEND, "--payer-state", "WI", "--out", d])
        self.assertEqual(code, 0)
        for n in ("1099-report.md", "payees.csv", "filing-worksheet.csv", "w9-requests.md"):
            self.assertTrue(os.path.isfile(os.path.join(d, n)), n)
        rows = list(csv.DictReader(open(os.path.join(d, "filing-worksheet.csv"))))
        names = {r["Recipient name"] for r in rows}
        self.assertIn("Dana Kim", names)
        self.assertIn("Carla Mendes", names)
        self.assertNotIn("Apex Web Solutions Inc.", names)
        jenna = [r for r in rows if r["Recipient name"] == "Jenna Torres Design"][0]
        self.assertEqual(jenna["Recipient TIN (fill in from W-9)"], "***-**-6789")
        w9 = open(os.path.join(d, "w9-requests.md")).read()
        self.assertIn("Dana Kim", w9)
        self.assertNotIn("Jenna Torres", w9)
        report = open(os.path.join(d, "1099-report.md")).read()
        self.assertNotIn("123-45-6789", report)

    def test_markdown_sections(self):
        code, out = run(S, [QB, BANK, PP, "--vendors", VEND, "--payer-state", "WI"])
        for h in ("## Need a 1099", "## State 1099 only", "## Get a W-9 from", "## Left out", "## Due dates",
                  "Monday, February 1, 2027", "Not tax advice"):
            self.assertIn(h, out)

    def test_missing_file(self):
        code, _ = run(S, ["/nope.csv"])
        self.assertEqual(code, 2)

    def test_bad_state(self):
        code, _ = run(S, [QB, "--payer-state", "XX"])
        self.assertEqual(code, 2)


class CheckRules(unittest.TestCase):
    def test_payment_zelle_llc(self):
        code, out = run(check_rules, ["--json", "payment", "2400", "--method", "zelle", "--payee-type", "llc"])
        d = json.loads(out)
        self.assertEqual(d["verdict"], "needs a 1099-NEC")

    def test_payment_card(self):
        code, out = run(check_rules, ["payment", "5000", "--method", "visa", "--json"])
        self.assertEqual(json.loads(out)["verdict"], "no 1099-NEC from you")

    def test_payment_state_only(self):
        code, out = run(check_rules, ["payment", "1500", "--state", "WI", "--json"])
        self.assertIn("state 1099 only", json.loads(out)["verdict"])

    def test_payment_corp_legal(self):
        code, out = run(check_rules, ["payment", "5000", "--payee-type", "c-corp", "--legal", "--json"])
        self.assertEqual(json.loads(out)["verdict"], "needs a 1099-NEC")

    def test_states_list(self):
        code, out = run(check_rules, ["states", "--json"])
        low = {r["state"] for r in json.loads(out)["lower_than_federal"]}
        self.assertEqual(low, {"AL", "DC", "HI", "MS", "MT", "NJ", "OK", "WI"})

    def test_dates_markdown(self):
        code, out = run(check_rules, ["dates", "--year", "2026"])
        self.assertIn("Feb 1, 2027", out)

    def test_unknown_state(self):
        code, _ = run(check_rules, ["state", "ZZ"])
        self.assertNotEqual(code, 0)


class SkillFiles(unittest.TestCase):
    def test_frontmatter(self):
        s = open(os.path.join(SKILL, "SKILL.md")).read()
        m = re.search(r"^name: (.+)$", s, re.M)
        self.assertEqual(m.group(1).strip(), "1099-contractor-sorter")
        d = re.search(r"^description: (.+)$", s, re.M).group(1)
        self.assertLessEqual(len(d), 1024)
        self.assertNotRegex(d, r"[<>]")

    def test_versions_match(self):
        pj = json.load(open(os.path.join(ROOT, ".claude-plugin", "plugin.json")))
        mj = json.load(open(os.path.join(ROOT, ".claude-plugin", "marketplace.json")))
        s = open(os.path.join(SKILL, "SKILL.md")).read()
        v = re.search(r'version: "([\d.]+)"', s).group(1)
        self.assertEqual(pj["version"], v)
        self.assertEqual(mj["plugins"][0]["version"], v)

    def test_readme_footer(self):
        last = open(os.path.join(ROOT, "README.md")).read().strip().splitlines()[-1]
        self.assertEqual(last, "<sub>Made by Lorch Labs LLC · [lorchlabs.com](https://lorchlabs.com) · "
                               "[admin@lorchlabs.com](mailto:admin@lorchlabs.com)</sub>")

    def test_help(self):
        for mod in (S, check_rules):
            code, out = run(mod, ["--help"])
            self.assertEqual(code, 0)


RR = os.path.join(FX, "real-round-1")


class RealRound1(unittest.TestCase):
    """Regression tests for the real-input round 1 findings (tests/REAL-INPUT-ROUND-1.md)."""

    @classmethod
    def setUpClass(cls):
        files = ["qbo_transaction_list_by_vendor.csv", "Chase5678_Activity_20270102.CSV", "stmt.csv",
                 "Download.CSV", "VenmoStatement_2026.csv", "checks-and-cash-log.csv"]
        cls.res = sort([os.path.join(RR, f) for f in files], year=2026, payer_state="WI",
                       vendors=os.path.join(RR, "vendors_w9.csv"))
        cls.p = by_name(cls.res)

    def status(self, st):
        return {n: round(p["total_reportable"], 2) for n, p in self.p.items() if p["status"] == st}

    def test_hand_count(self):
        self.assertEqual(self.status("needs"), {"Lakeshore Properties LLC": 21600.0,
                                                "Smith & Associates Law, PC": 4500.0,
                                                "Kowalski Consulting LLC": 3000.0,
                                                "Jenna Torres Design LLC": 2000.0})
        self.assertEqual(self.status("check_corp"), {"Dave's Plumbing Co": 3050.0})
        self.assertEqual(self.status("state_only"), {"Marcus Lee": 1850.0, "Ana Ruiz": 1500.0,
                                                     "Tom Becker": 1300.0, "Priya Patel": 900.0})
        self.assertEqual(self.status("corp_exempt"), {"Acme Cleaning Services Inc": 5450.0})

    def test_bug1_card_codes_payroll_transfers_taxes(self):
        self.assertEqual(S.classify_method("DEBIT_CARD"), "card")
        for n in self.p:
            self.assertNotRegex(n.lower(), r"gusto|transfer|revenue|wire fee|sav")
        self.assertEqual(self.p.get("Sq *Mikes Handyman Milwaukee WI", {}).get("total_reportable", 0), 0)

    def test_bug2_books_and_bank_not_double_counted(self):
        self.assertFalse(any(n.lower().startswith("check") for n in self.p))
        self.assertIn("same payment already in your books (bank copy left out)", self.res["left_out"])
        self.assertEqual([c["check"] for c in self.res["unidentified_checks"]], ["2051"])

    def test_bug3_negative_bill_payment_counts(self):
        r = sort([os.path.join(RR, "qbo_transaction_list_by_vendor.csv")], year=2026)
        self.assertAlmostEqual(by_name(r)["Jenna Torres Design LLC"]["total_reportable"], 1200.0)

    def test_bug4_split_and_box_columns(self):
        lake = self.p["Lakeshore Properties LLC"]["forms"]
        self.assertEqual([f["kind"] for f in lake], ["rent"])
        r = sort([os.path.join(RR, "qbo_1099_transaction_detail.csv")], year=2026,
                 vendors=os.path.join(RR, "vendors_w9.csv"))
        p = by_name(r)
        self.assertEqual(p["Lakeshore Properties LLC"]["forms"][0]["kind"], "rent")
        self.assertEqual(p["Smith & Associates Law, PC"]["status"], "needs")

    def test_bug5_xero_debit_credit(self):
        r = by_name(sort([os.path.join(RR, "Account_Transactions.csv")], year=2026))
        self.assertNotIn("Corner Cafe", r)
        self.assertAlmostEqual(r["Marcus Lee"]["total_reportable"], 2500.0)
        self.assertEqual(r["Marcus Lee"]["status"], "needs")

    def test_bug6_bank_names_cleaned_and_merged(self):
        self.assertEqual(S.clean_bank_payee("Zelle payment to Marcus Lee JPM99B2K4X7Q"), "Marcus Lee")
        self.assertEqual(S.clean_bank_payee('Zelle payment to SMITH ASSOCIATES LAW for "retainer"; Conf# abc'),
                         "SMITH ASSOCIATES LAW")
        self.assertEqual(S.clean_bank_payee("Zelle payment from MARCUS LEE BACx9y8z7w6"), "MARCUS LEE")
        self.assertEqual(self.p["Marcus Lee"]["payments"], 3)  # two Zelles and the refund, one payee

    def test_bug7_no_account_numbers_in_outputs(self):
        d = tempfile.mkdtemp()
        files = ["qbo_transaction_list_by_vendor.csv", "Chase5678_Activity_20270102.CSV", "stmt.csv",
                 "Download.CSV", "VenmoStatement_2026.csv", "checks-and-cash-log.csv"]
        run(S, [os.path.join(RR, f) for f in files] + ["--vendors", os.path.join(RR, "vendors_w9.csv"),
                                                       "--payer-state", "WI", "--out", d])
        for n in os.listdir(d):
            with open(os.path.join(d, n)) as f:
                t = f.read()
            for secret in ("000123456789", "123-45-6789", "98-7654321", "987654321", "091000022"):
                self.assertNotIn(secret, t, n)

    def test_bug8_check_rules_corp_state_and_card_names(self):
        code, out = run(check_rules, ["payment", "1500", "--payee-type", "c-corp", "--state", "WI", "--json"])
        self.assertNotIn("state", json.loads(out)["verdict"])
        code, out = run(check_rules, ["payment", "3000", "--method", "chase ink", "--json"])
        self.assertEqual(json.loads(out)["method"], "card")
        code, out = run(check_rules, ["payment", "2400", "--rent", "--json"])
        self.assertIn("1099-MISC", json.loads(out)["verdict"])

    def test_bug9_invoice_report_refused(self):
        r = sort([os.path.join(RR, "Payable_Invoice_Detail.csv")])
        self.assertIn("invoices or bills, not payments", " ".join(r["files"][0]["warnings"]))

    def test_bug10_venmo_charge_and_paypal_withdrawal(self):
        self.assertTrue(any("1099-K" in k for k in self.p["Tom Becker"]["excluded"]) or
                        self.p["Tom Becker"]["total_reportable"] == 1300.0)
        self.assertFalse(any("withdraw" in n.lower() for n in self.p))
        self.assertTrue(any("personal account" in f for f in self.p["Jenna Torres Design LLC"]["flags"]))
        for f in self.res["files"]:
            if f["source"] in ("paypal", "venmo"):
                self.assertFalse(any("bank descriptions" in w for w in f["warnings"]))

    def test_bug11_ein_masked_as_ein(self):
        d = tempfile.mkdtemp()
        run(S, [os.path.join(RR, "qbo_1099_transaction_detail.csv"), "--year", "2026", "--vendors",
                os.path.join(RR, "vendors_w9.csv"), "--out", d])
        with open(os.path.join(d, "filing-worksheet.csv")) as f:
            t = f.read()
        self.assertIn("**-***4321", t)


class PonytailReview(unittest.TestCase):
    """Regression tests for the kit ponytail review and audit (2026-12-21)."""

    def test_1_corp_with_legal_fee_reports_only_the_legal_fee(self):
        f = tmpcsv("Vendor,Date,Amount,Method,Memo\nBig Firm Inc,2026-02-01,9000,Check,consulting\n"
                   "Big Firm Inc,2026-03-01,2500,Check,legal review\n")
        p = by_name(sort([f], year=2026))["Big Firm Inc"]
        self.assertEqual(p["total_reportable"], 2500.0)
        self.assertEqual([x["amount"] for x in p["forms"]], [2500.0])

    def test_2_check_number_match_needs_same_amount(self):
        books = tmpcsv("Vendor,Date,Amount,Method,Num\nAna Ruiz,2026-02-01,2500,Check,1050\n", "books.csv")
        bank = tmpcsv("Date,Description,Amount\n2026-02-03,CHECK 1050,-2500\n2026-04-03,CHECK 1050,-900\n",
                      "bank.csv")
        r = sort([books, bank], year=2026)
        self.assertEqual([abs(c["amount"]) for c in r["unidentified_checks"]], [900.0])

    def test_3_generic_word_does_not_merge_payees(self):
        self.assertFalse(S.same_payee_words({"kowalski", "consulting"}, {"rivera", "consulting"}))
        self.assertTrue(S.same_payee_words({"kowalski", "consulting"}, {"kowalski"}))

    def test_4_services_beat_goods_words(self):
        self.assertEqual(S.classify_kind("Contract labor", "software development"), "nec")
        self.assertEqual(S.classify_kind("", "parts and labor"), "nec")
        self.assertEqual(S.classify_kind("Office supplies", "printer paper"), "goods")

    def test_5_payee_named_distribution_kept_and_epayment_kept(self):
        f = tmpcsv("Vendor,Date,Amount,Method,Memo\nAcme Distribution LLC,2026-02-01,3000,ACH,delivery work\n"
                   "Lee Rivera,2026-02-01,2500,ACH,ACH EPAYMENT\nChase,2026-02-01,800,ACH,CHASE CREDIT CRD AUTOPAY\n")
        p = by_name(sort([f], year=2026))
        self.assertIn("Acme Distribution LLC", p)
        self.assertIn("Lee Rivera", p)
        self.assertNotIn("Chase", p)

    def test_6_chiropractor_is_medical(self):
        self.assertEqual(S.classify_kind("", "chiropractor visit"), "medical")

    def test_7_state_threshold_checks_misc_rent(self):
        f = tmpcsv("Vendor,Date,Amount,Method,Memo\nJo Landlord,2026-02-01,1200,Check,office rent\n")
        p = by_name(sort([f], year=2026, payer_state="WI"))["Jo Landlord"]
        self.assertEqual(p["status"], "state_only")

    def test_25_mississippi_must_exceed_600(self):
        ms = R.state_rule("MS", 2026)
        self.assertFalse(R.state_meets(ms, 600))
        self.assertTrue(R.state_meets(ms, 600.01))
        self.assertTrue(R.state_meets(R.state_rule("WI", 2026), 600))

    def test_26_and_european_amounts(self):
        self.assertEqual(S.parse_amount("$-100.00"), -100.0)
        self.assertEqual(S.parse_amount("-$100.00"), -100.0)
        self.assertEqual(S.parse_amount("(1,200.50)"), -1200.5)
        self.assertEqual(S.parse_amount("1.234,56"), 1234.56)
        self.assertEqual(S.parse_amount("1,234.56"), 1234.56)


if __name__ == "__main__":
    unittest.main()
