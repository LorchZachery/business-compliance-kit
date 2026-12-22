#!/usr/bin/env python3
"""Compute due dates for AI hiring requests and disclosures and flag what's overdue or due soon.

Reads the kit's logs (or any CSV with the same columns):
  requests-log.csv   request_id, person, law, request_type, received, status, extension_notice_sent, responded
  decisions-log.csv  person, decided, disclosure_due, disclosure_sent

  python3 deadlines.py logs/requests-log.csv logs/decisions-log.csv --today 2027-02-01
  python3 deadlines.py --type human_review --law CO --received 2027-01-05     # one date

  python3 deadlines.py --type notice --law NYC --received 2027-03-01         # NYC: notice due before first use

Request types: info (more information about the tool), access, correction, human_review, appeal, opt_out,
nyc_data, video_delete, notice (NYC: --received is the planned first-use date). Laws: CO, CA, NYC, IL-VIDEO, DE. Not legal advice; deadlines come from the rules'
words as of the date in lawdata.py, counted in calendar days unless the rule says business days
(weekends skipped, holidays not).
"""
import argparse
import csv
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hiringlib import (read_text_any, DISCLAIMER, LAWS, InputError, add_days, deadline, md_table, parse_date,  # noqa: E402
                       sub_business_days, today_arg)

CO_START = parse_date(LAWS["CO"]["effective"])

TYPE_ALIASES = [
    (r"human|review|reconsider", "human_review"),
    (r"opt.?out", "opt_out"),
    (r"appeal", "appeal"),
    (r"correct", "correction"),
    (r"nyc|retention|data.?type", "nyc_data"),
    (r"video|delete", "video_delete"),
    (r"instruction", "instructions"),
    (r"access|copy", "access"),
    (r"info|about the tool|explain|how .* used", "info"),
    (r"my data|personal data", "access"),
]
# (law, type) -> list of (deadline key, label, extendable)
RULES = {
    ("CO", "info"): [("info_request", "answer with tool name, version, developer, data", False)],
    ("CO", "instructions"): [("instructions_request", "send data access/correction instructions", False)],
    ("CO", "access"): [("data_access", "provide the personal data used", True)],
    ("CO", "correction"): [("data_correction", "act on the correction and respond", True)],
    ("CO", "human_review"): [("human_review_ack", "confirm receipt and explain the process", False),
                             ("human_review", "finish review and respond", True)],
    ("CA", "access"): [("access_ack", "confirm receipt", False), ("access_request", "respond", True)],
    ("CA", "opt_out"): [("opt_out_stop", "stop using the tool for them and tell vendors", False)],
    ("CA", "appeal"): [("appeal", "decide the appeal and respond", True)],
    ("NYC", "nyc_data"): [("data_request", "send data type, source and retention policy", False)],
    ("NYC", "info"): [("data_request", "send data type, source and retention policy", False)],
    ("NYC", "access"): [("data_request", "send data type, source and retention policy", False)],
    ("IL-VIDEO", "video_delete"): [("video_delete", "delete the video and copies", False)],
    ("DE", "access"): [("vendor_data_request", "vendor provides data, sources and recipients", False)],
}
CLOSED = ("done", "closed", "complete", "completed", "responded", "sent", "resolved")


def norm_type(s):
    low = (s or "").lower()
    for pat, k in TYPE_ALIASES:
        if re.search(pat, low):
            return k
    return low.strip()


def norm_law(s):
    up = (s or "").strip().upper().replace(" ", "")
    return {"COLORADO": "CO", "CALIFORNIA": "CA", "NEWYORKCITY": "NYC", "ILLINOIS": "IL-VIDEO", "IL": "IL-VIDEO",
            "DELAWARE": "DE"}.get(up, up)


def due_items(law, rtype, received, extended=False):
    items = []
    if law == "CO" and received < CO_START:
        return None   # before Colorado's rules apply
    for key, label, ext in RULES.get((law, rtype), []):
        due, n, unit, what = deadline(law, key, received)
        if extended and ext:
            due = add_days(due, 45)
            label += " (extended 45 days)"
        items.append({"what": label, "due": due, "rule": f"{n} {unit} days {what}"})
    return items


def read_csv(path):
    rows = list(csv.DictReader(io.StringIO(read_text_any(path)[0], newline="")))
    return [{(k or "").strip().lower().replace(" ", "_"): (v or "").strip() for k, v in r.items()
             if k is not None} for r in rows]


def check(paths, today):
    out, warnings = [], []
    for path in paths:
        rows = read_csv(path)
        if not rows:
            warnings.append(f"{os.path.basename(path)}: no rows.")
            continue
        cols = set(rows[0])
        if "decided" in cols and ("disclosure_sent" in cols or "disclosure_due" in cols):
            for r in rows:
                d = parse_date(r.get("decided"))
                if not d:
                    warnings.append(f"{r.get('person') or '?'}: unreadable decided date '{r.get('decided')}'.")
                    continue
                if d < CO_START:
                    warnings.append(f"{r.get('person') or '?'}: decided {d}, before Colorado's rules start "
                                    f"({CO_START}); no disclosure deadline.")
                    continue
                if r.get("disclosure_sent"):
                    continue
                due, *_ = deadline("CO", "adverse_disclosure", d)
                out.append({"who": r.get("person") or r.get("email"), "law": "CO", "type": "adverse disclosure",
                            "what": "send the adverse outcome disclosure", "start": d, "due": due})
        elif "request_type" in cols and "received" in cols:
            for r in rows:
                if (r.get("status") or "").lower() in CLOSED or r.get("responded"):
                    continue
                rec = parse_date(r.get("received"))
                law, rtype = norm_law(r.get("law")), norm_type(r.get("request_type"))
                if not rec:
                    warnings.append(f"{r.get('request_id') or r.get('person') or '?'}: unreadable received date.")
                    continue
                items = due_items(law, rtype, rec, (r.get("extension_notice_sent") or "").lower() in
                                  ("yes", "y", "true", "1", "sent"))
                if items is None:
                    warnings.append(f"{r.get('request_id') or r.get('person') or '?'}: received {rec}, before "
                                    f"Colorado's rules start ({CO_START}); no deadline under them.")
                    continue
                if not items:
                    warnings.append(f"{r.get('request_id') or r.get('person') or '?'}: no deadline known for "
                                    f"law '{r.get('law')}' and type '{r.get('request_type')}'.")
                for it in items:
                    out.append({"who": r.get("person") or r.get("request_id"), "law": law, "type": rtype,
                                "what": it["what"], "start": rec, "due": it["due"]})
        else:
            raise InputError(f"{os.path.basename(path)}: not a requests log (needs request_type, received) or a "
                             "decisions log (needs decided).")
    for x in out:
        x["days_left"] = (x["due"] - today).days
        x["status"] = "OVERDUE" if x["days_left"] < 0 else ("due soon" if x["days_left"] <= 7 else "ok")
    out.sort(key=lambda x: x["due"])
    return out, warnings


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("logs", nargs="*", help="requests-log.csv and/or decisions-log.csv")
    p.add_argument("--type", help="one request: type (info, access, correction, human_review, appeal, opt_out, ...)")
    p.add_argument("--law", default="CO", help="one request: law (default CO)")
    p.add_argument("--received", help="one request: date received, or decision date for --type adverse")
    p.add_argument("--extended", action="store_true", help="one request: extension notice was sent")
    p.add_argument("--today", help="today's date (YYYY-MM-DD)")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    try:
        today = today_arg(a.today)
        if a.type:
            rec = parse_date(a.received)
            if not rec:
                raise InputError("Give --received YYYY-MM-DD.")
            law = norm_law(a.law)
            if law not in LAWS:
                raise InputError(f"Unknown law '{a.law}'.")
            if law == "CO" and rec < CO_START:
                raise InputError(f"Colorado's rules apply from {CO_START}; {rec} is earlier, so they set no deadline.")
            if a.type.lower().startswith("adverse"):
                due, n, unit, what = deadline("CO", "adverse_disclosure", rec)
                items = [{"what": "send the adverse outcome disclosure", "due": due, "rule": f"{n} {unit} days {what}"}]
            elif a.type.lower().startswith("notice"):
                if law != "NYC":
                    raise InputError("--type notice computes NYC's notice lead time; use --law NYC.")
                n, unit, what = LAWS["NYC"]["deadlines"]["notice_before_use"]
                items = [{"what": f"notify NYC candidates before first use on {rec}",
                          "due": sub_business_days(rec, n), "rule": f"{n} {unit} days {what}"}]
            else:
                items = due_items(law, norm_type(a.type), rec, a.extended)
                if not items:
                    raise InputError(f"No deadline known for {law} {a.type}. Known: " +
                                     ", ".join(f"{k[0]} {k[1]}" for k in RULES))
            res = []
            for i in items:
                left = (i["due"] - today).days
                res.append({"what": i["what"], "due": i["due"].isoformat(), "rule": i["rule"], "days_left": left,
                            "status": "OVERDUE" if left < 0 else ("due soon" if left <= 7 else "ok")})
            if a.json:
                print(json.dumps({"today": today.isoformat(), "items": res, "disclaimer": DISCLAIMER}, indent=1))
            else:
                print(f"> {DISCLAIMER}\n")
                print(md_table(["What", "Due", "Status", "Rule", "Days left"],
                               [[r["what"], r["due"], r["status"], r["rule"], r["days_left"]] for r in res]))
            return 1 if any(r["status"] == "OVERDUE" for r in res) else 0
        if not a.logs:
            p.error("give a log CSV, or --type and --received for one request")
        items, warnings = check(a.logs, today)
    except InputError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps({"today": today.isoformat(), "items": items, "warnings": warnings,
                          "disclaimer": DISCLAIMER}, indent=1, default=str))
        return 1 if any(x["status"] == "OVERDUE" for x in items) else 0
    over = [x for x in items if x["status"] == "OVERDUE"]
    print(f"# AI hiring deadlines as of {today}\n\n> {DISCLAIMER}\n")
    print(f"{len(items)} open items, {len(over)} overdue, "
          f"{sum(1 for x in items if x['status'] == 'due soon')} due within 7 days.\n")
    if items:
        print(md_table(["Due", "Status", "Who", "Law", "What", "Since"],
                       [[x["due"], x["status"], x["who"], x["law"], x["what"], x["start"]] for x in items]))
    if warnings:
        print("\n## Warnings\n\n" + "\n".join(f"- {w}" for w in warnings))
    return 1 if over else 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
