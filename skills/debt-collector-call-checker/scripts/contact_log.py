#!/usr/bin/env python3
"""Log debt collector contacts and check them against New York City's and the federal limits.

  contact_log.py add --collector "ABC Recovery" --channel call --result no-answer
  contact_log.py add --collector "ABC Recovery" --from me --channel email --result stop
  contact_log.py import calls.csv --collector "ABC Recovery" --number 800-555-0100
  contact_log.py report --nyc yes
  contact_log.py report dialer-log.csv --nyc yes --as-of 2027-01-14     (a business checking its own accounts)

Log columns: time, from (them or me), channel, collector, account, result, flags, note. The default file is
collector-log.csv. Not legal advice.
"""
import argparse
import collections
import csv
import datetime as dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collectorlib as L  # noqa: E402

LOG = "collector-log.csv"


def append(path, rows):
    new = not os.path.exists(path) or os.path.getsize(path) == 0
    if not new:
        with open(path, "rb") as fh:
            fh.seek(-1, os.SEEK_END)
            ends = fh.read(1) == b"\n"
        with open(path, encoding="utf-8-sig") as fh:
            header = next(csv.reader(fh), [])
        if [h.strip().lower() for h in header] != L.FIELDS:
            raise SystemExit("error: %s has other columns, so nothing was added. Use a new file with --log." % path)
    with open(path, "a", newline="", encoding="utf-8") as fh:
        if not new and not ends:
            fh.write("\n")
        w = csv.DictWriter(fh, L.FIELDS)
        if new:
            w.writeheader()
        w.writerows(rows)


def not_logged(path, rows, by_account):
    """The rows that aren't in the log yet, so importing a file twice doesn't double the count."""
    if not os.path.exists(path):
        return rows
    def key(c):
        return (c["time"], c["from"], L.same_name(c["collector"]), c["account"].lower() if by_account else "")
    seen = collections.Counter(key(dict(c, time=L.stamp(c))) for c in L.load_log(path)[0])
    new = []
    for r in rows:
        if seen[key(r)] > 0:
            seen[key(r)] -= 1
        else:
            new.append(r)
    return new


def digits(s):
    d = re.sub(r"\D", "", s or "")
    return d[-10:]


def seconds(row):
    """Talk time in seconds, or None when the file has no duration."""
    for names, unit in ((["minutes", "min", "mins", "duration (min)", "duration (minutes)"], 60),
                        (["duration", "duration (seconds)", "duration (s)", "length", "talk time", "call duration"], 1)):
        v = L.pick(row, names)
        if v:
            return unit * sum(int(x) * 60 ** i for i, x in enumerate(reversed(re.findall(r"\d+", v.split(".")[0]))))
    return None


ANDROID_TYPES = {"1": "incoming", "2": "outgoing", "3": "missed", "4": "voicemail", "5": "rejected", "6": "blocked"}


def import_calls(path, collector, numbers, account="", kept_by="me"):
    """Rows from a phone or dialer export. Returns (rows, skipped, problems)."""
    want = {digits(n) for n in numbers}
    rows, other, problems, undirected = [], 0, [], []
    for n, r in L.read_csv(path):
        src, dst = digits(r.get("from")), digits(r.get("to"))
        num = L.pick(r, ["number", "phone number", "phone", "caller", "from number", "address"]) or r.get("from") or r.get("to") or ""
        if want and not want & {digits(num), src, dst}:
            other += 1
            continue
        words = " ".join(ANDROID_TYPES.get(r.get(k, ""), r.get(k, "")) for k in
                         ("direction", "type", "call type", "status", "disposition", "result", "call result")).lower()
        outgoing, incoming = re.search(r"outgoing|outbound|dialed", words), re.search(r"incoming|inbound|received", words)
        if want & {src, dst} and src != dst:  # From and To columns settle it
            frm = "them" if src in want else "me"
        elif outgoing or incoming:
            frm = "me" if bool(outgoing) == (kept_by == "me") else "them"
        else:
            frm = "them"
            if not re.search(r"miss|reject|voicemail|block", words):
                undirected.append(str(n))
        try:
            t, timed = L.parse_time(L.when_of(r))
        except ValueError as e:
            problems.append("line %d: %s, so it was left out" % (n, e))
            continue
        secs = seconds(r)
        plain = re.sub(r"\b(outgoing|outbound|dialed|incoming|inbound|received|voice|call|completed)\b", " ", words).strip()
        res = L.result_of(plain) if plain else None
        if plain and res is None:
            res = "talked" if secs and kept_by == "me" else ""
            problems.append("line %d: check the result, I couldn't read %r" % (n, plain))
        elif not plain:
            res = "talked" if secs else "no-answer"
        ch = "voicemail" if res == "voicemail" else "text" if re.search(r"\b(sms|mms|text)\b", words) else "call"
        rows.append({"time": t.strftime("%Y-%m-%d %H:%M" if timed else "%Y-%m-%d"), "from": frm,
                     "channel": ch,
                     "collector": collector or r.get("collector") or ("us" if kept_by == "collector" else r.get("name") or num),
                     "account": account or L.account_of(r), "result": res, "flags": "",
                     "note": "imported" if secs is None else "imported, %ds" % secs})
    if undirected:
        problems.append("the direction: the file doesn't say who called on line%s %s%s, so they were logged as contacts from the "
                        "collector" % ("" if len(undirected) == 1 else "s", ", ".join(undirected[:10]),
                                       " and %d more" % (len(undirected) - 10) if len(undirected) > 10 else ""))
    return rows, other, problems


def render(results, problems, nyc, original):
    n = sum(f["severity"] == "possible violation" for r in results for f in r["findings"])
    out = ["# Debt collector contact check", "", "**%s**" % (
        "%d possible violation%s found." % (n, "" if n == 1 else "s") if n else "No possible violations found in this log."), ""]
    if not nyc:
        out += ["Only the federal call limits were checked. New York City's stricter limits protect people who live in the city "
                "(--nyc yes).", ""]
    if original:
        out += ["The federal limits were skipped: they generally cover outside collectors, not the original creditor.", ""]
    for r in results:
        out += ["## %s%s" % (r["collector"], ", account " + r["account"] if r["account"] else ""), "",
                "%d contact%s from them, %s to %s." % (r["contacts"], "" if r["contacts"] == 1 else "s", r["first"], r["last"]), ""]
        if r["findings"]:
            out += ["| Result | Rule | What the log shows | When | Law |", "|---|---|---|---|---|"]
            for f in r["findings"]:
                out.append("| %s | %s | %s | %s | %s |" % (f["severity"], f["rule"], f["text"], "; ".join(f["times"][:10]), f["law"]))
            out.append("")
        if r["windows"]:
            out.append("Seven-day periods: " + "; ".join("%s to %s: %d of %d" % (w["start"], w["end"], w["count"], w["limit"])
                                                          for w in r["windows"][-6:]) + ".")
        if r["not_counted"]:
            out.append("Not counted: " + "; ".join("%s, %s" % (s["time"], s["why"]) for s in r["not_counted"][:10]) + ".")
        if r.get("opted_out"):
            out.append("Not by %s: opted out." % ", ".join(r["opted_out"]))
        if r.get("next_contact"):
            out.append("Next date the limits allow a message: %s; a call: %s." % (r["next_contact"], r["next_call"]))
        out.append("")
    if problems:
        out += ["## Rows I couldn't fully read", ""] + ["- " + p for p in problems] + [""]
    out.append("_%s_" % L.DISCLAIMER)
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="add one contact")
    a.add_argument("--collector", required=True)
    a.add_argument("--channel", required=True, choices=L.CHANNELS)
    a.add_argument("--from", dest="who", choices=["them", "me"], default="them")
    a.add_argument("--at", help="YYYY-MM-DD HH:MM; default now. Eastern Time")
    a.add_argument("--account", default="")
    a.add_argument("--result", default="", choices=L.RESULTS)
    a.add_argument("--flags", default="", help="any of: " + ", ".join(L.FLAGS))
    a.add_argument("--note", default="")
    a.add_argument("--log", default=LOG)
    i = sub.add_parser("import", help="add calls from a phone or dialer export (CSV)")
    i.add_argument("file")
    i.add_argument("--collector", default="")
    i.add_argument("--number", action="append", default=[], help="the collector's number; repeat for more")
    i.add_argument("--account", default="")
    i.add_argument("--kept-by", choices=["me", "collector"], default="me", help="whose phone system made the file")
    i.add_argument("--log", default=LOG)
    r = sub.add_parser("report", help="check the log")
    r.add_argument("file", nargs="?", default=LOG)
    r.add_argument("--nyc", choices=["yes", "no"], required=True, help="does the person who owes live in New York City?")
    r.add_argument("--original-creditor", choices=["yes", "no"], default="no", help="is it the company first owed the money?")
    r.add_argument("--as-of", help="YYYY-MM-DD, to show the next date a contact is allowed")
    r.add_argument("--json", action="store_true")
    o = ap.parse_args(argv)

    if o.cmd == "add":
        try:
            t, timed = L.parse_time(o.at) if o.at else (L.eastern(dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)), True)
        except ValueError as e:
            ap.error(str(e))
        bad = set(re.split(r"[\s;,|]+", o.flags.lower())) - set(L.FLAGS) - {""}
        if bad:
            ap.error("unknown flag: %s. Use: %s" % (", ".join(sorted(bad)), ", ".join(L.FLAGS)))
        append(o.log, [{"time": t.strftime("%Y-%m-%d %H:%M" if timed else "%Y-%m-%d"), "from": o.who, "channel": o.channel,
                        "collector": o.collector, "account": o.account, "result": o.result, "flags": o.flags, "note": o.note}])
        print("Added to %s." % o.log)
        return 0
    if not os.path.isfile(o.file):
        ap.error("no such file: " + o.file)
    if o.cmd == "import":
        if o.kept_by == "me" and not o.number:
            ap.error("give the collector's number with --number, or every call on the phone would be logged")
        rows, other, problems = import_calls(o.file, o.collector, o.number, o.account, o.kept_by)
        new = not_logged(o.log, rows, o.kept_by == "collector")
        if new:
            append(o.log, new)
        print("Added %d calls to %s. Skipped %d from other numbers and %d already in the log." %
              (len(new), o.log, other, len(rows) - len(new)))
        for p in problems:
            print("Check " + p)
        return 0 if rows else 1
    try:
        as_of = dt.date.fromisoformat(o.as_of) if o.as_of else None
    except ValueError:
        ap.error("--as-of must be YYYY-MM-DD")
    log, problems = L.load_log(o.file)
    if not log:
        ap.error("no readable contacts in %s. %s" % (o.file, " ".join(problems[:3])))
    results = L.analyze(log, o.nyc == "yes", o.original_creditor == "yes", as_of)
    print(json.dumps({"results": results, "problems": problems, "checked": L.CHECKED, "disclaimer": L.DISCLAIMER}, indent=2)
          if o.json else render(results, problems, o.nyc == "yes", o.original_creditor == "yes"))
    return 1 if any(f["severity"] == "possible violation" for x in results for f in x["findings"]) else 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
