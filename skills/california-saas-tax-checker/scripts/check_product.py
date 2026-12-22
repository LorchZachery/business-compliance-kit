#!/usr/bin/env python3
"""Is my app, SaaS or download taxed in California from January 1, 2027 (SB 122), and who collects the tax?

Answers five questions: what you sell, how it is delivered, when access starts, where you sell it, and where you are.

Examples:
  check_product.py saas --seller-in-ca no --ca-sales 42000 --sold-through stripe
  check_product.py app --sold-through "Apple App Store" --seller-in-ca yes
  check_product.py saas --access-start 2026-12-15 --price 120
  check_product.py --list
Not tax advice.
"""
import argparse
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catax as C  # noqa: E402

YN = {"yes": True, "no": False, "unknown": None}


def money(s):
    try:
        v = float(str(s).replace("$", "").replace(",", ""))
    except ValueError:
        raise argparse.ArgumentTypeError("%r isn't an amount" % s)
    if v < 0 or v != v or v == float("inf"):
        raise argparse.ArgumentTypeError("%r isn't an amount" % s)
    return v


def day(s):
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        raise argparse.ArgumentTypeError("%r isn't a date; use YYYY-MM-DD" % s)


def build(a):
    p = C.classify(a.kind, a.delivery, a.charge)
    r = {"product": p, "checked": C.CHECKED}
    caught = True
    if a.access_start:
        caught, r["timing"] = C.timing(a.access_start)
        r["taxed_this_term"] = caught and p["verdict"] != C.NOT_TAXED
    d = r["duty"] = C.duty(YN[a.seller_in_ca], a.sold_through or "direct", a.ca_sales, a.presence == "yes")
    r["assumed_direct"] = not a.sold_through
    steps = []
    if p["verdict"] == C.NOT_TAXED:
        steps.append("Keep a note of why: %s (%s). Check each other product you sell on its own." % (p["label"], p["law"]))
    elif d["channel"] == "marketplace":
        steps.append("Confirm in your store account that it collects California tax on your app from January 1, 2027, "
                     "and check whether your price shows tax separately.")
        steps.append("List any sales you make outside the store (website, invoices). Those are yours to handle.")
    elif d["channel"] == "merchant-of-record":
        steps.append("Ask the provider in writing whether it is the seller of record and collects California tax.")
    else:
        if d["who"] == "you":
            kind = "a seller's permit" if YN[a.seller_in_ca] else "a Certificate of Registration - Use Tax"
            steps.append("Register with CDTFA for %s. It is free: %s" % (kind, C.REGISTER))
        elif d["who"] == "unknown":
            steps.append("Find out: where you are based, and your California sales this year and last year.")
        else:
            steps.append("Track California sales by calendar year with check_sales.py. If they pass $500,000, register "
                         "and start collecting right after that sale.")
        steps.append("Record each customer's address. A California address given at checkout decides that the sale is "
                     "here; billing comes first, then shipping, card, mailing.")
        if d["who"] == "you":
            steps.append("Turn on California tax in your billing system, using the customer's address for the rate: "
                         "%.2f%% statewide plus local district tax. Look up rates at %s" % (C.MIN_RATE * 100, C.RATES))
        steps.append("Business customers using it in several states can give you an MPU certificate (CDTFA-230-MPU); "
                     "for use only outside California, CDTFA-230-DPO. Resellers give a resale certificate.")
    if p["verdict"] in (C.REVIEW, C.PARTLY):
        steps.append("Show each part on its own invoice line, and ask CDTFA in writing if the split isn't clear.")
    r["steps"] = steps
    if a.price is not None and p["verdict"] == C.TAXABLE and caught:
        r["example"] = {"price": a.price, "tax_at_statewide_rate": round(a.price * C.MIN_RATE + 1e-9, 2)}
    r["disclaimer"] = C.DISCLAIMER
    return r


def render(r):
    p, d = r["product"], r["duty"]
    out = ["# California digital products tax: %s" % p["label"], "",
           "**%s** from January 1, 2027. %s (%s)" % (p["verdict"].capitalize(), p["why"], p["law"]), ""]
    if r.get("timing") and p["verdict"] != C.NOT_TAXED:
        out += [r["timing"], ""]
    if p["verdict"] != C.NOT_TAXED:
        out += ["**Who collects it: %s.** Register with CDTFA: %s. %s (%s)" % (d["who"], d["register"], d["why"], d["law"])]
        if r["assumed_direct"]:
            out.append("This assumes you sell directly. Sales through an app store are the store's to collect.")
        out.append("")
    if r.get("example"):
        e = r["example"]
        out += ["Example: on $%s, the statewide rate adds at least $%s. Local district tax can add more."
                % (format(e["price"], ",.2f"), format(e["tax_at_statewide_rate"], ",.2f")), ""]
    out += ["## Next steps", ""] + ["%d. %s" % (i, s) for i, s in enumerate(r["steps"], 1)]
    out += ["", "State guide: " + C.GUIDE, "", "_%s_" % r["disclaimer"]]
    return "\n".join(out)


def listing():
    out = ["# What the tax does to each kind of product", "", "| Kind | What it is | Result | Law |", "|---|---|---|---|"]
    out += ["| %s | %s | %s | %s |" % (k, v[0], v[1], v[3]) for k, v in C.KINDS.items()]
    return "\n".join(out + ["", "_%s_" % C.DISCLAIMER])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind_pos", nargs="?", metavar="KIND", help="what you sell; see --list")
    ap.add_argument("--kind", help="same as KIND")
    ap.add_argument("--list", action="store_true", help="show every kind and its result")
    ap.add_argument("--delivery", choices=["remote", "download", "media"], default="remote", help="media = disc, USB drive")
    ap.add_argument("--charge", choices=["paid", "free"], default="paid")
    ap.add_argument("--access-start", type=day, help="date the customer's access or renewal starts, YYYY-MM-DD")
    ap.add_argument("--sold-through", help="Apple App Store, Google Play, Stripe, Paddle, own website...")
    ap.add_argument("--seller-in-ca", choices=list(YN), default="unknown", help="are you based in California?")
    ap.add_argument("--presence", choices=["yes", "no"], default="no",
                    help="out-of-state seller with an office, staff or owned/leased equipment in California")
    ap.add_argument("--ca-sales", type=money, help="California sales this or last calendar year, whichever is higher")
    ap.add_argument("--price", type=money, help="price, for a tax example")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.list:
        print(json.dumps({k: dict(zip(("label", "verdict", "why", "law"), v)) for k, v in C.KINDS.items()}, indent=2)
              if a.json else listing())
        return 0
    a.kind = (a.kind or a.kind_pos or "").strip().lower()
    if a.kind not in C.KINDS:
        ap.error("say what you sell: " + ", ".join(C.KINDS))
    r = build(a)
    print(json.dumps(r, indent=2) if a.json else render(r))
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
