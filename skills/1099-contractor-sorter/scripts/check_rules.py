#!/usr/bin/env python3
"""Look up the 1099 rules without a payments file: thresholds, due dates, one payment, or a state's rule.

Examples:
  python3 check_rules.py threshold --year 2026
  python3 check_rules.py dates --year 2026
  python3 check_rules.py state WI --year 2026
  python3 check_rules.py states --year 2026          (all states with a lower threshold)
  python3 check_rules.py payment 2400 --year 2026 --method zelle --payee-type llc --state WI
Not tax advice.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rules1099 as R  # noqa: E402
from sort_payments import classify_method, md_table, money, short_date  # noqa: E402


def cmd_threshold(a):
    rows = []
    for k, row in R.FEDERAL.items():
        thr, note = R.federal_threshold(k, a.year)
        rows.append({"box": row["label"], "form": R.FORM_OF[k], "threshold": thr, "note": note})
    return {"year": a.year, "thresholds": rows, "rules_checked": R.RULES_CHECKED}, \
        f"# 1099 thresholds for payments made in {a.year}\n\n" + md_table(
            ["Form and box", "Per payee, per year"], [[r["box"], money(r["threshold"])] for r in rows]) + \
        ("\n\n" + rows[0]["note"] if rows[0]["note"] else "") + \
        "\n\nCard and payment-app payments (PayPal, Venmo, Stripe) go on 1099-K from the processor instead." \
        f"\n\nRules checked {R.RULES_CHECKED}. Not tax advice.\n"


def cmd_dates(a):
    ds = R.due_dates(a.year)
    out = [dict(d, statutory=d["statutory"].isoformat(), due=d["due"].isoformat()) for d in ds]
    md = f"# 1099 due dates for {a.year} payments\n\n" + md_table(
        ["Form", "What", "Due", "Note"], [[d["form"], d["what"], short_date(d["due"]), d["note"] or "-"]
                                          for d in out])
    moved = [d for d in out if d["due"] != d["statutory"]]
    if moved:
        md += "\n\nMoved to the next business day (weekend or federal holiday): " + ", ".join(
            f"{short_date(d['statutory'])} to {short_date(d['due'])}" for d in moved[:1])
    return {"year": a.year, "due_dates": out}, md + "\n"


def cmd_state(a):
    r = R.state_rule(a.state, a.year)
    if not r:
        raise SystemExit(f"error: unknown state '{a.state}'")
    thr = money(r["threshold"]) if r["threshold"] else "n/a"
    md = (f"# {r['name']} 1099 rule for {a.year} payments\n\n- Filing: {r['filing_text']}\n- Threshold: {thr}"
          + (" (lower than the federal figure)" if r["lower_than_federal"] else "")
          + f"\n- Source: {r['source']}" + ("" if r["official_source"] else " (secondary source, check the "
                                                                              "state's site)")
          + "\n\nWhich state you file with usually depends on where the payee lives or did the work, and where "
            "your business is. Not tax advice.\n")
    return r, md


def cmd_states(a):
    rows = [R.state_rule(c, a.year) for c in sorted(R.STATES)]
    low = [r for r in rows if r["lower_than_federal"]]
    md = f"# States with a lower 1099 threshold for {a.year} payments\n\n" + md_table(
        ["State", "Threshold", "Source"],
        [[r["name"], money(r["threshold"]), r["source"] + ("" if r["official_source"] else " (verify)")]
         for r in low]) + "\n"
    if a.all:
        md += "\n## All states\n\n" + md_table(["State", "Filing", "Threshold"], [
            [r["name"], r["filing_text"], money(r["threshold"]) if r["threshold"] else "-"] for r in rows]) + "\n"
    return {"year": a.year, "lower_than_federal": low, "all": rows if a.all else None}, md


def cmd_payment(a):
    method = classify_method(a.method or "")
    fed, note = R.federal_threshold("nec", a.year)
    reasons = []
    verdict = "needs a 1099-NEC" if a.amount >= fed else "under the federal threshold"
    if method in ("card", "app"):
        verdict = "no 1099-NEC from you"
        reasons.append("paid by card or payment app: the processor reports it on Form 1099-K")
    pt = (a.payee_type or "").lower()
    if a.rent:
        fed, note = R.federal_threshold("rent", a.year)
        verdict = "needs a 1099-MISC (box 1, rents)" if a.amount >= fed else "under the federal threshold"
        if method in ("card", "app"):
            verdict = "no 1099-MISC from you"
    elif a.medical and a.amount >= fed and method not in ("card", "app"):
        verdict = "needs a 1099-MISC (box 6, medical)"
    corp = pt in ("c-corp", "s-corp", "corporation", "corp", "c corporation", "s corporation")
    if corp:
        if a.legal or a.medical:
            reasons.append("corporation, but attorney fees and medical payments are still reported")
        else:
            if verdict.startswith("needs"):
                verdict = "usually no 1099 (corporation)"
            reasons.append("payments to C and S corporations are generally exempt")
    if pt == "llc":
        reasons.append("LLC: needs a 1099 unless its W-9 says it is taxed as a corporation")
    st = R.state_rule(a.state, a.year) if a.state else None
    if st and st["lower_than_federal"] and R.state_meets(st, a.amount) and a.amount < fed and \
            method not in ("card", "app") and not (corp and not (a.legal or a.medical)):
        reasons.append(f"{st['name']} wants its own 1099 at {money(st['threshold'])} ({st['source']})")
        verdict = f"state 1099 only ({st['name']})"
    md = (f"# {money(a.amount)} paid in {a.year}\n\n**{verdict}** (federal threshold {money(fed)}).\n\n"
          + "".join(f"- {r}\n" for r in reasons) + (f"\n{note}\n" if note else "")
          + "\nThe threshold is per payee for the whole year: add every payment to this person. Not tax advice.\n")
    return {"amount": a.amount, "year": a.year, "method": method, "verdict": verdict, "reasons": reasons,
            "federal_threshold": fed}, md


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true", help="print JSON")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("threshold", "dates", "states", "state", "payment"):
        p = sub.add_parser(name)
        p.add_argument("--year", type=int, default=2026, help="year the payments were made (default 2026)")
        p.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="print JSON")
        if name == "state":
            p.add_argument("state_pos", nargs="?", metavar="STATE", help="two-letter code or name")
            p.add_argument("--state", help="same as STATE")
        if name == "states":
            p.add_argument("--all", action="store_true", help="also list every state")
        if name == "payment":
            p.add_argument("amount_pos", nargs="?", type=float, metavar="AMOUNT",
                           help="total paid to this payee in the year")
            p.add_argument("--amount", type=float, help="same as AMOUNT")
            p.add_argument("--method", help="check, ach, zelle, cash, card, paypal, venmo...")
            p.add_argument("--payee-type", help="individual, llc, partnership, c-corp, s-corp")
            p.add_argument("--state", help="your or the payee's state")
            p.add_argument("--legal", action="store_true", help="attorney fees")
            p.add_argument("--medical", action="store_true", help="medical or health care payments")
            p.add_argument("--rent", action="store_true", help="rent (1099-MISC box 1)")
    a = ap.parse_args(argv)
    if a.cmd == "state":
        a.state = a.state or a.state_pos
        if not a.state:
            ap.error("state: give a state, e.g. WI")
    if a.cmd == "payment":
        a.amount = a.amount if a.amount is not None else a.amount_pos
        if a.amount is None:
            ap.error("payment: give the amount paid, e.g. 2400")
    data, md = {"threshold": cmd_threshold, "dates": cmd_dates, "state": cmd_state, "states": cmd_states,
                "payment": cmd_payment}[a.cmd](a)
    if a.json:
        print(json.dumps(data, indent=2, default=str))
    else:
        sys.stdout.write(md)
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
