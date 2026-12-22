#!/usr/bin/env python3
"""Write Colorado adverse outcome disclosures (due within 30 days of the decision) for rejections an AI tool
influenced: one person from the command line, or every rejected Colorado applicant in an ATS export.

  python3 adverse_letters.py answers.json --tool "Match Score" --person "Ana Ruiz" --decided 2027-01-12 \
      --role "Support Specialist" --decision "was not selected for a phone interview" \
      --reason "fewer than 2 years of customer support experience"
  python3 adverse_letters.py answers.json --ats candidates.csv --tool "Match Score"
  python3 adverse_letters.py answers.json --ats candidates.csv --today 2027-02-01   # flags overdue ones

The letters state the tool's role from your answers, and the reason only from you (--reason, or the export's
rejection reason column). A missing reason stays a [bracket]: never invent one. Not legal advice.
"""
import argparse
import csv
import io
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hiringlib import (read_text_any, write_keep_edits, DISCLAIMER, InputError, brackets, csv_safe, deadline, fill, load_answers,  # noqa: E402
                       md_table, md_to_html, parse_date, place_code, protect, read_ats, reading, today_arg,
                       unprotect, write_text)
from lawdata import LAWS, PLACE_LAWS  # noqa: E402

CO_START = parse_date(LAWS["CO"]["effective"])   # decisions on or after this date

OUT_WORDS = {"score": "produce a score", "rank": "rank applicants", "recommend": "recommend who should move "
             "forward", "classify": "classify applications", "filter": "screen applications against set "
             "criteria", "auto_reject": "automatically reject applications that didn't meet set criteria",
             "match": "produce a match score", "predict": "predict job performance",
             "video_analysis": "analyze your recorded video interview"}


def role_text(t):
    acts = [OUT_WORDS[o] for o in t["outputs"] if o in OUT_WORDS] or ["[what the tool did]"]
    data = ", ".join(t["data_used"]) if t["data_used"] else "[the specific information it reviewed]"
    who = {"none": "No person reviewed the result before the decision.",
           "glance": "A member of our hiring team saw this result and relied on it in making the decision.",
           "independent": "A member of our hiring team also reviewed your application and made the decision; the "
                          "tool's result was one input.",
           }.get(t["human_review"], "[Describe what people on our team did with the result.]")
    s = (f"We used an automated system, {t['name']}" + (f" from {t['vendor']}" if t["vendor"] else "") +
         f", to {' and '.join(acts)}, using this information about you: {data}. {who}")
    return protect(s)


def letter(emp, t, p):
    """p: person dict with name, role, decision, decided, reason, auto_denial, incomplete, effective."""
    due, *_ = deadline("CO", "adverse_disclosure", p["decided"])
    p = {k: protect(v) for k, v in p.items()}
    lines = [f"# About the decision on your {p['role'] or '[position]'} application", "",
             f"> DRAFT for legal review. Send by {due.isoformat()} (30 days after the decision on "
             f"{p['decided'].isoformat()}) through every channel you normally use with this person. {DISCLAIMER} "
             "Remove this box before sending.", "",
             f"Dear {p['name'] or '[name]'},", "",
             "## The decision", "",
             f"On {p['decided']:%B} {p['decided'].day}, {p['decided'].year}, "
             f"{{name}} decided that your application for {p['role'] or '[position]'} "
             f"{p['decision'] or 'will not move forward'}.", "",
             "## How automated technology was used", "", role_text(t)]
    if p.get("auto_denial"):
        lines.append(f"Your application was automatically denied because of this factor: {p['auto_denial']}.")
    elif "auto_reject" in t["outputs"]:
        lines.append("[If the system rejected this application on its own, say so and name the answer or criterion "
                     "that ended it (use --automatic-denial). If a person made the decision, delete this line.]")
    if p.get("incomplete"):
        lines.append("The system reviewed incomplete or insufficient information about you: "
                     f"{p['incomplete'] if isinstance(p['incomplete'], str) else '[what was missing]'}.")
    lines += ["", "The main reason for the decision: " + (p["reason"] or
              "[state the specific reason in your own words, e.g. the requirement not met]") + ".", "",
              "## Get more information", "",
              "You can ask us for more information about the technology and what it used: its name, version, "
              "developer, and the types, categories and sources of your personal data it considered. Go to "
              "{rights_url} or email {contact_email}. We will answer within 15 days. You don't need to prove "
              "your identity for this request.", "",
              "## Your rights", "",
              "- **Your personal data:** you can ask for instructions to get the personal data we used in this "
              "decision and to correct any that is factually wrong.",
              "- **Human review:** you can ask for a person to review and reconsider this decision, to the extent "
              "commercially reasonable. You can send any information you want the reviewer to consider. We will "
              "confirm within 10 days and respond within 45 days.", "",
              "Use the same link or email for all of these: {rights_url} or {contact_email}" +
              (", or call {phone}" if emp.get("phone") else "") + ". You can ask at any time, and you don't "
              "need to create an account. We will not retaliate against you for asking.", "",
              "Sincerely,", "", "{name}", ""]
    return "\n".join(lines), due


def slug(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]
    return s or "person"


from make_kit import DEC_COLS as LOG_COLS  # noqa: E402  (one column list for both scripts)
KIT_LOG = os.path.join("ai-hiring-kit", "logs", "decisions-log.csv")


def append_decisions(path, people, results):
    """Add rows to a decisions log without touching existing rows (they hold disclosure_sent marks and are
    Colorado's 3-year records). Skips a person + decision date already in the log. Returns rows added."""
    have, keep_header, enc, lead = set(), True, "utf-8", ""
    if os.path.exists(path) and os.path.getsize(path):
        text, enc = read_text_any(path)
        enc = "utf-8" if enc == "utf-8-sig" else enc
        for r in csv.DictReader(io.StringIO(text, newline="")):
            who = (r.get("email") or r.get("person") or "").strip().lstrip("'").lower()
            have.add((who, (r.get("decided") or "").strip()))
        keep_header = False
        if not text.endswith(("\n", "\r")):
            lead = "\n"  # Excel saves the last row with no line break
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    if keep_header:
        w.writerow(LOG_COLS)
    n = 0
    for pz, r in zip(people, results):
        who = (pz["email"] or pz["name"] or "").strip().lower()
        if (who, r["decided"]) in have:
            continue
        have.add((who, r["decided"]))
        w.writerow([csv_safe(x) for x in (pz["name"], pz["email"], pz["place"], pz["role"] or "",
                                          pz["decision"] or "not moving forward", r["decided"], pz["tool"]["name"],
                                          unprotect(role_text(pz["tool"])), pz["reason"] or "", r["due"], "", "", "")])
        n += 1
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    if n or keep_header:
        with open(path, "a", encoding=enc, errors="replace", newline="") as f:
            f.write(lead + buf.getvalue())
    return n


def pick_tool(answers, name):
    tools = answers["tools"]
    if name:
        for t in tools:
            if t["name"].lower() == name.lower():
                return t
        raise InputError(f"No tool named '{name}' in the answers. Tools: " + ", ".join(t["name"] for t in tools))
    cov = [t for t in tools if (reading(t, "CO", answers["employer"]) or {}).get("reading") in
           ("likely covered", "possibly covered")]
    if len(cov) == 1:
        return cov[0]
    raise InputError("Say which tool influenced these decisions with --tool. Candidates: " +
                     ", ".join(t["name"] for t in (cov or tools)))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("answers", nargs="?", help="answers JSON file (employer + tools)")
    p.add_argument("--answers", dest="answers_opt", help="answers JSON file, or the JSON text itself")
    p.add_argument("--tool", help="the tool that influenced the decision (name from the answers)")
    p.add_argument("--ats", help="ATS export (CSV/TSV); letters for rejected Colorado applicants")
    p.add_argument("--person", help="applicant or employee name (single letter)")
    p.add_argument("--email", help="their email (single letter)")
    p.add_argument("--decided", help="decision date YYYY-MM-DD (single letter)")
    p.add_argument("--role", help="position")
    p.add_argument("--decision", help="what was decided, e.g. 'was not selected for an interview'")
    p.add_argument("--reason", help="the specific reason, in the employer's words")
    p.add_argument("--automatic-denial", dest="auto_denial", help="factor that automatically denied, if any")
    p.add_argument("--incomplete", help="what information was missing, if that caused the outcome")
    p.add_argument("--places", default="CO", help="ATS mode: which applicant places get letters (default CO; "
                                                  "add 'unknown' to include rows with no location)")
    p.add_argument("--output", default="adverse-disclosures", help="folder for the letters (default adverse-disclosures)")
    p.add_argument("--log", help="decisions log to add these decisions to (default: the kit's "
                                 "ai-hiring-kit/logs/decisions-log.csv if it exists, else OUTPUT/decisions-log.csv). "
                                 "Existing rows are kept; the same person + decision date is not added twice.")
    p.add_argument("--today", help="today's date for overdue checks (YYYY-MM-DD)")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    answers_src = a.answers_opt or a.answers
    if not answers_src:
        p.error("give the answers file (or --answers with the JSON)")
    try:
        today = today_arg(a.today)
        answers, warnings = load_answers(answers_src, today)
        emp = answers["employer"]
        tool = pick_tool(answers, a.tool)
        people = []
        if a.ats:
            rows, info = read_ats(a.ats)
            places = set()
            for x in a.places.split(","):
                x = x.strip()
                code = "UNKNOWN" if x.lower() == "unknown" else place_code(x)
                if code != "UNKNOWN" and code not in PLACE_LAWS:
                    raise InputError(f"Unknown place in --places: '{x}'. Use CO (the law these letters are for), "
                                     "other state codes, NYC, or 'unknown'.")
                places.add(code)
            warnings += info["warnings"]
            if "decided" not in info["columns"]:
                warnings.append("No decision-date column found in the export; give --decided for all rows.")
            for r in rows:
                if not r["rejected"]:
                    continue
                pl = r["place"] or "UNKNOWN"
                if pl not in places:
                    continue
                d = r["decided"] or parse_date(a.decided)
                if not d:
                    warnings.append(f"{r['name'] or r['email']}: no readable decision date ('{r['decided_raw']}'); "
                                    "skipped. Add --decided or fix the export.")
                    continue
                if d < CO_START:
                    warnings.append(f"{r['name'] or r['email']}: decided {d} — before Colorado's rules start on "
                                    f"{CO_START} (they cover decisions on or after it); skipped.")
                    continue
                if d > today:
                    warnings.append(f"{r['name'] or r['email']}: decision date {d} is in the future; check it.")
                if not r["reason"] and not a.reason:
                    warnings.append(f"{r['name'] or r['email']}: no rejection reason; the letter has a [bracket].")
                rt = tool
                if r["tool"]:
                    match = [t for t in answers["tools"] if t["name"].lower() == r["tool"].lower()]
                    if match:
                        rt = match[0]
                    else:
                        warnings.append(f"{r['name'] or r['email']}: tool '{r['tool']}' in the export isn't in the "
                                        f"answers; used {tool['name']}.")
                people.append({"tool": rt, "name": r["name"], "email": r["email"], "role": r["job"] or a.role,
                               "decision": a.decision, "decided": d, "reason": r["reason"] or a.reason,
                               "auto_denial": a.auto_denial, "incomplete": a.incomplete, "place": pl})
            if not people:
                warnings.append(f"No rejected applicants in {', '.join(sorted(places))} in the export "
                                f"({info['rejected']} rejected in total).")
        else:
            d = parse_date(a.decided)
            if not d:
                raise InputError("Give --decided YYYY-MM-DD (or --ats for a whole export).")
            if d < CO_START:
                raise InputError(f"Colorado's disclosure rules cover decisions on or after {CO_START}; {d} is "
                                 "earlier, so no disclosure is required by them.")
            if d > today:
                warnings.append(f"The decision date {d} is in the future; check it.")
            people.append({"tool": tool, "name": a.person, "email": a.email, "role": a.role, "decision": a.decision,
                           "decided": d, "reason": a.reason, "auto_denial": a.auto_denial,
                           "incomplete": a.incomplete, "place": "CO"})
    except InputError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    vals = dict(emp)
    out, used, results = a.output, set(), []
    for pz in people:
        md, due = letter(emp, pz["tool"], pz)
        md = unprotect(fill(md, vals))
        base = slug(pz["name"] or pz["email"])
        n, b = 2, base
        while b in used:
            b, n = f"{base}-{n}", n + 1
        used.add(b)
        md_path = write_keep_edits(os.path.join(out, "letters", b + ".md"), md)
        write_keep_edits(os.path.join(out, "letters", b + ".html"), md_to_html(md, "About the decision on your application"))
        if md_path.endswith(".new.md"):
            warnings.append(f"letters/{b}.md was already there with your edits; the new draft is letters/{b}.new.md")
        days_left = (due - today).days
        results.append({"tool": pz["tool"]["name"], "person": pz["name"], "email": pz["email"], "job": pz["role"] or "",
                        "decided": pz["decided"].isoformat(), "due": due.isoformat(), "days_left": days_left,
                        "status": "OVERDUE" if days_left < 0 else ("due soon" if days_left <= 7 else "ok"),
                        "file": "letters/" + os.path.basename(md_path), "to_fill": brackets(md), "place": pz["place"]})
    log = a.log or (KIT_LOG if os.path.exists(KIT_LOG) else os.path.join(out, "decisions-log.csv"))
    try:
        added = append_decisions(log, people, results) if results else 0
    except (OSError, csv.Error) as e:
        added = 0
        warnings.append(f"Couldn't add these decisions to {log} ({e}); add them by hand. The letters were written.")
    if a.json:
        print(json.dumps({"disclaimer": DISCLAIMER, "tool": tool["name"], "output": out, "log": log,
                          "log_rows_added": added, "letters": results,
                          "warnings": warnings}, indent=1))
        return 0
    print(f"# Colorado adverse outcome disclosures ({len(results)})\n\n> {DISCLAIMER}\n")
    if results:
        print(md_table(["Person", "Job", "Decided", "Send by", "Status", "File"],
                       [[r["person"] or r["email"], r["job"], r["decided"], r["due"], r["status"], r["file"]]
                        for r in results]))
        over = [r for r in results if r["status"] == "OVERDUE"]
        if over:
            print(f"\n**{len(over)} past the 30-day deadline.** Send them now and note why they were late.")
        fills = sorted({f for r in results for f in r["to_fill"]})
        if fills:
            print("\nStill to fill in: " + ", ".join(fills))
        print(f"\nLetters written to {out}/letters/. Added {added} row(s) to {log} (existing rows kept); "
              "mark disclosure_sent there when each is sent, and track it with deadlines.py.")
    if warnings:
        print("\n## Warnings\n\n" + "\n".join(f"- {x}" for x in warnings))
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
