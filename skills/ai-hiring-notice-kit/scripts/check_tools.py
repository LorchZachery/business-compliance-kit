#!/usr/bin/env python3
"""Read the employer's answers about its hiring tools (and optionally an ATS export) and print, per tool and
per law, how the rule's words read on that tool and what it asks the employer to do. Changes nothing.

  python3 check_tools.py answers.json
  python3 check_tools.py answers.json --ats candidates.csv
  python3 check_tools.py --template > answers.json
  python3 check_tools.py --laws            # what each law requires, dates and sources

Not legal advice: readings are for the employer and their lawyer, never a compliance verdict.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hiringlib import (DISCLAIMER, LAST_CHECKED, LAWS, TEMPLATE, InputError, inventory, load_answers,  # noqa: E402
                       md_table, read_ats, today_arg)


def laws_md():
    out = [f"# Hiring AI rules this kit covers (checked {LAST_CHECKED})", "", f"> {DISCLAIMER}", ""]
    out.append(md_table(["Law", "Who it reaches", "Since", "Status"],
                        [[v["short"], v["where"], v["effective"], v["status"]] for v in LAWS.values()]))
    for k, v in LAWS.items():
        out += ["", f"## {v['name']} ({k})", "", f"Citation: {v['citation']}", "", f"Covers: {v['covers']}", ""]
        out += [f"- {d}" for d in v["duties"]]
        out += ["", "Sources: " + ", ".join(v["sources"])]
    return "\n".join(out) + "\n"


def report(answers, warnings, ats=None, today=None):
    rows = inventory(answers, today)
    emp = answers["employer"]
    lines = [f"# AI hiring tool check for {emp.get('name')}", "", f"> {DISCLAIMER}", "",
             f"Places you hire: {', '.join(emp['hires_in']) or 'none given'}. Rules checked {LAST_CHECKED}.", ""]
    summary = []
    for r in rows:
        for x in r["readings"]:
            summary.append([r["tool"], x["law_name"], x["reading"]])
    if summary:
        lines += [md_table(["Tool", "Law", "Reading"], summary), ""]
    else:
        lines += ["None of the covered laws reach the places listed in hires_in.", ""]
    for r in rows:
        lines += [f"## {r['tool']}" + (f" ({r['vendor']})" if r["vendor"] else ""), "",
                  f"Outputs: {', '.join(r['outputs']) or 'unknown'}. Human review: {r['human_review']}.", ""]
        for x in r["readings"]:
            lines.append(f"**{x['law_name']}: {x['reading']}.** " + " ".join(x["why"]))
            lines += [f"- {t}" for t in x["todo"]]
            lines.append("")
    if ats:
        rows_a, info = ats
        lines += ["## Applicant export", "",
                  f"{info['rows']} rows, {info['rejected']} rejected by the employer. Columns used: " +
                  ", ".join(f"{k}={v}" for k, v in info["columns"].items()) + "."]
        places = {}
        for x in rows_a:
            places[x["place"] or "unknown"] = places.get(x["place"] or "unknown", 0) + 1
        lines.append("Where applicants are: " + ", ".join(f"{k} {v}" for k, v in sorted(places.items())) + ".")
        if info["score_columns"]:
            names = [t["name"].lower() for t in answers["tools"]]
            unexplained = [c for c in info["score_columns"] if not any(n.split()[0] in c.lower() for n in names)]
            lines.append("Score or match columns in the export: " + ", ".join(info["score_columns"]) + ".")
            if unexplained:
                lines.append("Not matched to a listed tool (ask which tool makes them): " + ", ".join(unexplained) + ".")
        missing = [p for p in places if p not in emp["hires_in"] and p not in ("unknown", "NY")
                   and p in ("CO", "CA", "IL", "NYC", "DE", "MD")]
        if missing:
            warnings.append("The export has applicants in " + ", ".join(missing) + " but hires_in doesn't list "
                            "them; add them and run again.")
        if places.get("unknown"):
            n = places["unknown"]
            warnings.append(f"{n} applicant{'s' if n != 1 else ''} with no readable location; Colorado and the others "
                            "depend on where the person lives.")
        lines.append("")
    if warnings:
        lines += ["## Warnings", ""] + [f"- {w}" for w in warnings] + [""]
    lines += ["## Next", "", "- `make_kit.py answers.json` writes the notices, request procedure and logs.",
              "- `adverse_letters.py` writes the 30-day Colorado disclosures for rejections.", ""]
    return "\n".join(lines), rows


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("answers", nargs="?", help="answers JSON file (employer + tools)")
    p.add_argument("--answers", dest="answers_opt", help="answers JSON file, or the JSON text itself")
    p.add_argument("--ats", help="applicant tracking export (CSV/TSV) to check locations and score columns")
    p.add_argument("--template", action="store_true", help="print a blank answers file")
    p.add_argument("--laws", action="store_true", help="print the rules this kit covers, with sources")
    p.add_argument("--today", help="date to check bias-audit age against (YYYY-MM-DD)")
    p.add_argument("--json", action="store_true", help="JSON output")
    a = p.parse_args(argv)
    answers_src = a.answers_opt or a.answers
    if a.template:
        print(json.dumps(TEMPLATE, indent=2))
        return 0
    if a.laws:
        print(json.dumps(LAWS, indent=1, default=list) if a.json else laws_md())
        return 0
    if not answers_src:
        p.error("give the answers file, or --template to start one")
    try:
        today = today_arg(a.today)
        answers, warnings = load_answers(answers_src, today)
        ats = read_ats(a.ats) if a.ats else None
        if ats:
            warnings = warnings + ats[1]["warnings"]
        md, rows = report(answers, warnings, ats, today)
    except InputError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps({"disclaimer": DISCLAIMER, "checked": LAST_CHECKED, "employer": answers["employer"],
                          "inventory": rows, "warnings": warnings,
                          "ats": ats[1] if ats else None}, indent=1, default=str))
    else:
        print(md)
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
