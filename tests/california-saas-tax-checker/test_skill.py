import contextlib
import csv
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
SKILL = os.path.join(ROOT, "skills", "california-saas-tax-checker")
sys.path.insert(0, os.path.join(SKILL, "scripts"))

import catax as C  # noqa: E402
import check_product  # noqa: E402
import check_sales  # noqa: E402

FX = os.path.join(HERE, "fixtures")


def run(mod, *argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = mod.main(list(argv))
    return code, buf.getvalue()


class Rules(unittest.TestCase):
    def test_taxed_and_not_taxed(self):
        for k in ("saas", "app", "api", "ai-tool", "plugin", "educational-game", "mandatory-support"):
            self.assertEqual(C.classify(k)["verdict"], C.TAXABLE, k)
        for k in ("game", "ebook", "audio", "video", "art", "crypto", "hosting", "custom-software", "human-service"):
            self.assertEqual(C.classify(k)["verdict"], C.NOT_TAXED, k)

    def test_media_undoes_content_exclusions_only(self):
        self.assertEqual(C.classify("game", "media")["verdict"], C.TAXABLE)
        self.assertEqual(C.classify("human-service", "media")["verdict"], C.NOT_TAXED)

    def test_free_is_not_taxed(self):
        self.assertEqual(C.classify("saas", price="free")["verdict"], C.NOT_TAXED)

    def test_access_date_decides(self):
        self.assertFalse(C.timing(dt.date(2026, 12, 31))[0])
        self.assertTrue(C.timing(dt.date(2027, 1, 1))[0])

    def test_channels(self):
        for name, want in (("Apple App Store", "marketplace"), ("google_play", "marketplace"), ("Paddle", "merchant-of-record"),
                           ("Stripe", "direct"), ("Stripe Managed Payments", "merchant-of-record"), ("", "unknown")):
            self.assertEqual(C.channel(name), want, name)

    def test_who_collects(self):
        self.assertEqual(C.duty(True, "Google Play")["who"], "the marketplace")
        self.assertEqual(C.duty(True, "stripe")["who"], "you")
        self.assertEqual(C.duty(False, "stripe", 500000)["who"], "not you, on these facts")
        self.assertEqual(C.duty(False, "stripe", 500000.01)["who"], "you")
        self.assertEqual(C.duty(False, "stripe", 10, presence=True)["who"], "you")
        self.assertEqual(C.duty(None, "stripe")["who"], "unknown")


class Product(unittest.TestCase):
    def test_json_example_tax(self):
        code, out = run(check_product, "saas", "--seller-in-ca", "yes", "--price", "$1,000", "--json")
        r = json.loads(out)
        self.assertEqual((code, r["example"]["tax_at_statewide_rate"]), (0, 72.5))

    def test_2026_term_has_no_tax_example(self):
        r = json.loads(run(check_product, "saas", "--access-start", "2026-12-15", "--price", "120", "--json")[1])
        self.assertFalse(r["taxed_this_term"])
        self.assertNotIn("example", r)

    def test_not_taxed_has_no_registration_step(self):
        self.assertNotIn("Register with CDTFA", run(check_product, "ebook", "--seller-in-ca", "yes")[1])

    def test_list_and_bad_kind(self):
        self.assertIn("| saas |", run(check_product, "--list")[1])
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            check_product.main(["toaster"])


class Sales(unittest.TestCase):
    def write(self, text, encoding="utf-8"):
        fd, p = tempfile.mkstemp(suffix=".csv")
        with os.fdopen(fd, "w", encoding=encoding, newline="") as fh:
            fh.write(text)
        self.addCleanup(os.remove, p)
        return p

    def analyze(self, text, **kw):
        return check_sales.analyze([self.write(text)], **kw)

    def test_stripe_fixture(self):
        r, rows = check_sales.analyze([os.path.join(FX, "stripe-payments.csv")],
                                      products=check_sales.load_products(os.path.join(FX, "products.csv")), seller_in_ca=True)
        self.assertEqual(r["years"]["2027"]["direct_taxable"], 1000.0)  # refund out, in-state shipping address counts
        self.assertEqual(r["years"]["2027"]["not_taxed"], 49.0)
        self.assertEqual(r["years"]["2026"]["direct_taxable"], 0)
        self.assertEqual(r["estimated_tax"], {"2027": 72.5})
        self.assertEqual(r["moved_customers"], 1)
        self.assertEqual((r["skipped"]["bad_status"], r["skipped"]["other_currency"]), (1, 1))
        self.assertEqual([x["line"] for x in rows], [4])

    def test_access_start_beats_payment_date(self):
        r, _ = self.analyze("date,access_start,amount,state\n2026-12-20,2027-01-02,100,CA\n2027-01-05,2026-12-28,100,CA\n",
                            kind="saas", seller_in_ca=True)
        self.assertEqual(r["years"]["2027"]["direct_taxable"], 100)
        self.assertEqual(r["years"]["2026"]["direct_taxable"], 0)

    def test_threshold_starts_after_the_crossing_sale(self):
        r, rows = self.analyze("date,amount,state\n2027-02-01,400000,CA\n2027-03-01,150000,CA\n2027-04-01,1000,CA\n",
                               kind="saas", seller_in_ca=False)
        self.assertEqual(r["crossed_on"], {"2027": "2027-03-01"})
        self.assertEqual(r["estimated_tax"], {"2027": 72.5})
        self.assertEqual(len(rows), 1)

    def test_under_threshold_owes_nothing(self):
        r, rows = self.analyze("date,amount,state\n2027-02-01,400,CA\n", kind="saas", seller_in_ca=False)
        self.assertEqual((r["estimated_tax"], rows), ({}, []))

    def test_marketplace_sales_count_toward_threshold_not_tax(self):
        r, _ = self.analyze("date,amount,state,channel\n2027-02-01,100,CA,Google Play\n", kind="app", seller_in_ca=True)
        self.assertEqual((r["years"]["2027"]["marketplace"], r["estimated_tax"]), (100, {}))
        self.assertEqual(r["years"]["2027"]["ca_digital"], 100)

    def test_ca_is_not_canada(self):
        r, _ = self.analyze("date,amount,state,zip,country\n2027-02-01,100,ON,M5V 2T6,CA\n2027-02-01,50,,90210,US\n", kind="saas",
                            seller_in_ca=True)
        self.assertEqual(r["years"]["2027"]["ca_sales"], 50)

    def test_semicolon_and_utf16_and_european_amounts(self):
        p = self.write("Date;Amount;State\n2027-01-05;1.234,50;California\n", "utf-16")
        r, _ = check_sales.analyze([p], kind="saas", seller_in_ca=True)
        self.assertEqual(r["years"]["2027"]["direct_taxable"], 1234.5)

    def test_unclassified_products_are_review_not_taxable(self):
        r, _ = self.analyze("date,amount,state,product\n2027-01-05,10,CA,Thing\n", seller_in_ca=True)
        self.assertEqual((r["years"]["2027"]["needs_review"], r["unknown_products"]), (10, {"Thing": 10}))

    def test_out_file_defuses_formulas(self):
        p = self.write("date,amount,state,product\n2027-01-05,10,CA,=1+1\n")
        out = p + ".out"
        self.addCleanup(os.remove, out)
        run(check_sales, p, "--kind", "saas", "--seller-in-ca", "yes", "--out", out)
        with open(out, encoding="utf-8") as fh:
            self.assertEqual(list(csv.DictReader(fh))[0]["product"], "'=1+1")

    def test_missing_columns_message(self):
        with self.assertRaisesRegex(SystemExit, "needs a date and an amount"):
            self.analyze("foo,bar\n1,2\n")


class RealExports(unittest.TestCase):
    """Round 1: exports with real column names that were misread or rejected (REAL-INPUT-ROUND-1.md)."""

    def go(self, name, **kw):
        kw.setdefault("seller_in_ca", True)
        kw.setdefault("kind", "saas")
        return check_sales.analyze([os.path.join(FX, name)], **kw)[0]

    def total(self, r, key="direct_taxable"):
        return r["years"]["2027"][key]

    def test_hand_made_sheet(self):
        r = self.go("hand.csv")
        self.assertEqual((self.total(r), r["estimated_tax"]), (2150.0, {"2027": 155.88}))
        self.assertEqual(r["skipped"]["other_currency"], 1)
        self.assertTrue(any("hand.csv line 19" in n for n in r["notes"]))  # the totals row

    def test_gumroad_with_refunds(self):
        r = self.go("gumroad.csv", products={"saas pro": "saas", "ebook": "ebook"}, kind=None)
        self.assertEqual((self.total(r, "marketplace"), self.total(r, "not_taxed")), (89.0, 15.0))
        self.assertEqual((r["duty"]["who"], r["estimated_tax"]), ("the merchant of record, normally", {}))
        self.assertIn("looks like a Gumroad export", " ".join(r["notes"]))
        self.assertEqual(self.total(self.go("gumroad.csv", products={"ebook": "ebook"}, sold_through="direct")), 89.0)

    def test_google_play_sales_without_the_tax(self):
        self.assertEqual(self.total(self.go("play_sales.csv"), "marketplace"), 17.0)

    def test_google_play_earnings_only_store_sales(self):
        r = self.go("play_earnings.csv", sold_through="Google Play")
        self.assertEqual(self.total(r, "marketplace"), 10.0)
        self.assertEqual(r["duty"]["who"], "the marketplace")
        self.assertNotIn("must register", check_sales.render(r))

    def test_crossing_then_refund(self):
        r = self.go("cross.csv", seller_in_ca=False)
        self.assertEqual(r["estimated_tax"], {"2027": 7322.5})
        self.assertEqual(r["duty"]["who"], "you")

    def test_access_date_format_and_unreadable_one(self):
        self.assertEqual(self.go("annual3.csv")["estimated_tax"], {"2027": 87.0})
        fd, p = tempfile.mkstemp(suffix=".csv")
        with os.fdopen(fd, "w") as fh:
            fh.write("date,access start,amount,state\n2026-12-15,soon,100,CA\n")
        self.addCleanup(os.remove, p)
        self.assertIn("line 2", " ".join(check_sales.analyze([p], kind="saas")[0]["notes"]))

    def test_title_line_and_app_store_connect(self):
        self.assertEqual(self.go("title.csv")["sales_read"], 1)
        with self.assertRaisesRegex(SystemExit, "no buyer state"):
            self.go("asc.tsv")

    def test_apple_pay_is_not_a_store(self):
        self.assertEqual(C.channel("Apple Pay"), "direct")


class ReviewRound1(unittest.TestCase):
    """Bugs a code review found on 2026-12-22, one test each."""
    write = Sales.write

    def direct(self, text, year="2027", **kw):
        r, _ = check_sales.analyze([self.write(text)], **dict({"kind": "saas", "seller_in_ca": True}, **kw))
        return r["years"][year]["direct_taxable"], r

    def test_refunded_status_without_a_refund_column(self):
        amount, r = self.direct("date,amount,state,status\n2027-01-05,100,CA,Refunded\n2027-01-06,50,CA,Partially refunded\n")
        self.assertEqual(amount, 50)
        self.assertIn("1 partly refunded", " ".join(r["notes"]))

    def test_out_never_overwrites_an_input(self):
        p = self.write("date,amount,state\n2027-01-05,100,CA\n")
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            check_sales.main([p, "--out", p])
        with open(p) as fh:
            self.assertIn("2027-01-05,100,CA", fh.read())

    def test_marketing_source_is_not_a_store(self):
        self.assertEqual(self.direct("date,amount,state,source\n2027-01-05,100,CA,google\n")[0], 100)
        self.assertEqual(C.channel("Google Ads"), "unknown")
        self.assertEqual(C.channel("Google"), "marketplace")

    def test_paid_price_beats_unit_price(self):
        self.assertEqual(self.direct("date,item price,sale price,state\n2027-01-05,10,50,CA\n")[0], 50)

    def test_sale_types_that_sound_like_fees(self):
        rows = "".join("2027-01-05,10,CA,%s\n" % t for t in ("Subscription fee", "Taxable", "Bank transfer", "Coffee",
                                                             "Stripe fee", "payout", "Tax", "Google fee refund"))
        self.assertEqual(self.direct("date,amount,state,type\n" + rows)[0], 40)

    def test_threshold_lasts_this_year_and_next(self):
        rows = "2027-03-01,600000,CA\n2028-03-01,1000,CA\n2029-03-01,1000,CA\n2030-03-01,1000,CA\n"
        r = self.direct("date,amount,state\n" + rows, seller_in_ca=False)[1]
        self.assertEqual(r["estimated_tax"], {"2028": 72.5})

    def test_tax_inside_a_total_is_taken_out(self):
        head = "date,total,tax,refund amount,state\n"
        self.assertAlmostEqual(self.direct(head + "2027-01-05,107.25,7.25,,CA\n")[0], 100)
        self.assertAlmostEqual(self.direct(head + "2027-01-05,107.25,7.25,107.25,CA\n")[0], 0)
        self.assertIn("tax column", " ".join(self.direct("date,amount,tax,state\n2027-01-05,100,7,CA\n")[1]["notes"]))


class Package(unittest.TestCase):
    def test_scripts_run_with_narrow_console(self):
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        for s in ("check_product.py", "check_sales.py"):
            r = subprocess.run([sys.executable, os.path.join(SKILL, "scripts", s), "--help"], capture_output=True, env=env)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_versions_match(self):
        with open(os.path.join(ROOT, ".claude-plugin", "plugin.json")) as fh:
            v = json.load(fh)["version"]
        with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as fh:
            self.assertEqual(re.search(r'version: "(.*?)"', fh.read()).group(1), v)


if __name__ == "__main__":
    unittest.main()
