#!/usr/bin/env python3
"""Turn a collector contact log into complaint text for New York City or the CFPB, and a letter to the collector.

  draft_complaint.py collector-log.csv --collector "ABC Recovery" --nyc yes
  draft_complaint.py collector-log.csv --collector "ABC Recovery" --nyc no --letter stop
Fill in the [brackets] yourself. Nothing is sent. Not legal advice.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collectorlib as L  # noqa: E402

DCWP = "https://a866-dcwpbp.nyc.gov/consumer-complaint/file-complaint (or call 311)"
CFPB = "https://www.consumerfinance.gov/complaint/"


def first_person(text):
    """Findings speak to the user ('you'); the complaint is in the user's voice."""
    text = re.sub(r" They get a reasonable time to act on it[^.]*\.| The day you talked is day 1\.", "", text)
    return re.sub(r"\byour\b", "my", re.sub(r"\byou\b", "I", text))


def build(log, collector, nyc, original=False, letter="limit", name=None, account=None):
    theirs = [c for c in log if L.same_name(c["collector"]) == L.same_name(collector)]
    # a stop request with no account number covers every account
    mine = [c for c in theirs if not account or c["account"].lower() == account.lower()
            or (not c["account"] and c["from"] == "me" and c["result"] in ("stop", "stop-channel"))]
    if not any(c["from"] == "them" for c in mine):
        mine = []
    if not mine:
        raise ValueError("no contacts from %r in the log for that account. Collectors there: %s" % (collector, ", ".join(sorted({c["collector"] for c in log}))))
    results = L.analyze(mine, nyc, original)
    found = [f for r in results for f in r["findings"] if f["severity"] == "possible violation"]
    acct = account or ", ".join(sorted({c["account"] for c in mine if c["account"]})) or "[account or reference number]"
    lines = ["- %s: %s%s%s" % (L.stamp(c), "I contacted them by " + c["channel"] if c["from"] == "me" else c["channel"] + " from them",
                               ", " + c["result"] if c["result"] and c["result"] != c["channel"] else "",
                               " (%s)" % c["note"] if c["note"] and not c["note"].startswith("imported") else "") for c in mine]
    body = ["%s has been contacting me about a debt (%s)." % (mine[0]["collector"], acct)]
    if nyc:
        body.append("I live in New York City.")
    if found:
        body += ["", "What went over the limits:"] + ["- %s (%s): %s" % (f["times"][0], f["law"], first_person(f["text"])) for f in found]
    body += ["", "Every contact I logged:"] + lines + ["", "I have [call log screenshots, voicemails, texts, emails] to back this up.",
                                                        "I would like [what you want, such as: the contacts to stop]."]
    rules = " and ".join((["6 RCNY 5-77(b)"] if nyc else []) + ([] if original else ["12 CFR 1006.14(b)"]))
    stops = " and ".join((["6 RCNY 5-77(b)(4)"] if nyc else []) + ([] if original else ["15 U.S.C. 1692c(c)"]))
    ask = {"limit": "Please keep all contact about this account within the limits in %s." % rules if rules else
                    "Please contact me less often about this account.",
           "stop": "Stop contacting me about this debt%s." % (", under " + stops if stops else "")}[letter]
    note = ["[Date]", "", "To: %s, [address]" % mine[0]["collector"], "Re: %s" % acct, "", ask, "",
            "My log shows %d contacts from you between %s and %s." % (sum(c["from"] == "them" for c in mine), L.stamp(mine[0]), L.stamp(mine[-1])),
            "This letter is not an agreement that I owe this debt.", "", name or "[Your name and mailing address]"]
    steps = (["File with New York City (DCWP): " + DCWP] if nyc else []) + ["File with the CFPB, which sends it to the company: " + CFPB]
    steps += ["Attach the log and screenshots. Keep the originals.",
              "Send the letter by certified mail and keep a copy." if letter == "limit" else
              "Stopping contact doesn't erase the debt. They can still sue or report it, so never ignore court papers. Send it by certified mail."]
    return {"collector": mine[0]["collector"], "findings": found, "steps": steps, "complaint": "\n".join(body), "letter": "\n".join(note),
            "disclaimer": L.DISCLAIMER}


def render(r):
    out = ["# Complaint draft: %s" % r["collector"], ""]
    if not r["findings"]:
        out += ["**The log shows no possible violation.** You can still complain about conduct, but don't claim a limit was broken.", ""]
    out += ["## Where to send it", ""] + ["%d. %s" % (i, s) for i, s in enumerate(r["steps"], 1)]
    out += ["", "## Complaint text", "", "```", r["complaint"], "```", "", "## Letter to the collector", "", "```", r["letter"], "```",
            "", "_%s_" % r["disclaimer"]]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log")
    ap.add_argument("--collector", required=True)
    ap.add_argument("--account")
    ap.add_argument("--nyc", choices=["yes", "no"], required=True)
    ap.add_argument("--original-creditor", choices=["yes", "no"], default="no")
    ap.add_argument("--letter", choices=["limit", "stop"], default="limit")
    ap.add_argument("--name", help="your name and address for the letter (stays on your computer)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if not os.path.isfile(a.log):
        ap.error("no such file: " + a.log)
    log, problems = L.load_log(a.log)
    try:
        r = build(log, a.collector, a.nyc == "yes", a.original_creditor == "yes", a.letter, a.name, a.account)
    except ValueError as e:
        ap.error(str(e))
    r["problems"] = problems
    print(json.dumps(r, indent=2) if a.json else render(r))
    for p in problems:
        print("Not read, " + p, file=sys.stderr)
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
