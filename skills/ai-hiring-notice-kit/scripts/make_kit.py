#!/usr/bin/env python3
"""Write the AI hiring notice kit from the employer's answers: the notices each law in play asks for, a
rights and requests page, the request-handling procedure with deadlines, vendor questions, and blank logs.

  python3 make_kit.py answers.json                      # -> ai-hiring-kit/ (markdown + HTML)
  python3 make_kit.py answers.json --output kit --only CO,NYC
  python3 make_kit.py answers.json --format md

Every document is a draft for the employer's lawyer to review. Anything the answers don't say is left as a
[bracket] to fill in; the summary lists them. Not legal advice.
"""
import argparse
import csv
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hiringlib import (write_keep_edits, DISCLAIMER, LAST_CHECKED, LAWS, InputError, brackets, fill, inventory,  # noqa: E402
                       laws_in_play, load_answers, md_table, md_to_html, protect, today_arg, unprotect,
                       write_text)

DRAFT = (f"> DRAFT for legal review. {DISCLAIMER} Remove this box before publishing.")

DECISION_WORDS = {"hiring": "hiring", "promotion": "promotions", "demotion": "demotions",
                  "discipline": "discipline", "termination": "terminations", "compensation": "pay",
                  "work_assignment": "work assignments", "training": "training selection",
                  "recruiting_ads": "job ad targeting"}
OUTPUT_WORDS = {"score": "a score", "rank": "a ranking", "recommend": "a recommendation",
                "classify": "a classification (such as qualified / not qualified)", "filter": "a pass/fail screen",
                "auto_reject": "an automatic rejection", "match": "a match score", "predict": "a prediction",
                "video_analysis": "an analysis of your recorded video interview",
                "summarize": "a summary", "draft": "drafted text", "schedule": "interview scheduling",
                "route": "routing", "translate": "a translation", "parse": "parsed application data",
                "organize": "organized information", "present": "a presentation of your information",
                "chat": "chat answers"}


def _words(items, table):
    ws = [table.get(i, i.replace("_", " ")) for i in items]
    if len(ws) <= 1:
        return "".join(ws)
    return ", ".join(ws[:-1]) + " and " + ws[-1]


def tool_paragraph(t):
    v = t["vendor"] or "[vendor]"
    data = ", ".join(t["data_used"]) or "[the information it uses]"
    uses = _words(t["used_for"], DECISION_WORDS)
    outs = _words(t["outputs"], OUTPUT_WORDS) or "[what it produces]"
    stage = t.get("stage") or "[stage of the process]"
    who = {"none": "No person reviews this before the decision.",
           "glance": "A person on our team sees this output when deciding.",
           "independent": "A person on our team reviews your application on their own and makes the decision.",
           }.get(t["human_review"], "[How people on our team use the output.]")
    s = (f"**{t['name']}** (made by {v}) is used for {uses}, at this step: {stage}. It uses this information: "
         f"{data}. It produces {outs}. {who}")
    if t["knockout_rules"]:
        s += " Answers that automatically end an application: " + "; ".join(t["knockout_rules"]) + "."
    return s


def notice_co(emp, tools):
    body = [f"# How {{name}} uses automated technology in employment decisions", "", DRAFT, "",
            f"{{name}} uses or will use the automated decision-making technology described below in decisions about "
            "you, such as whether you move forward in hiring. We are telling you before it is used.", ""]
    for t in tools:
        body += [tool_paragraph(t), ""]
    body += ["## Getting more information", "",
             "You can ask for more information about this technology at any time: its name, version, developer, "
             "and the types, categories and sources of personal data it uses. Use {rights_url} or email "
             "{contact_email}" + (" or call {phone}" if emp.get("phone") else "") + ".", "",
             "If a decision goes against you, we will send you within 30 days a plain-language explanation of the "
             "decision and the technology's role, and how to ask for your personal data, correct data that is "
             "wrong, and ask for a person to review the decision.", "",
             "We will not retaliate against you for asking.", "",
             "This notice is available in: {languages}. For an accessible format, contact {contact_email}.", ""]
    return "\n".join(body)


def notice_ca(emp, tools):
    body = [f"# Pre-use Notice: automated decisionmaking technology at {{name}}", "", DRAFT, "",
            "We plan to use the automated decisionmaking technology (ADMT) below to make decisions about you. "
            "California law gives you rights about it.", "", "## What we use it for", ""]
    for t in tools:
        body += [tool_paragraph(t), "",
                 f"Specific purpose: [say exactly which decision, e.g. 'to decide which applicants for "
                 f"{t.get('stage') or 'this job'} move to a phone interview'].", ""]
    body += ["## How it works", "",
             "[Plain-language explanation of how the ADMT processes personal information, the categories of "
             "personal information that affect its output, the type of output, and how that output is used, "
             "including whether it is the only factor and what other factors are used.]", "",
             "## Your right to opt out, or to appeal", ""]
    exc = [t for t in tools if t.get("only_assesses_ability_to_do_job") and "hiring" in t["used_for"]]
    body += ["Choose ONE of these paragraphs for each tool and delete the others:", "",
             "- Opt-out: You can opt out of our use of ADMT. Use the link **Opt-out of Automated Decisionmaking "
             "Technology** at {rights_url}, or email {contact_email}. If you opt out, [describe the alternative "
             "process, e.g. a recruiter reviews your application without the tool].",
             "- Human appeal (section 7221(b)(1)): We don't offer an opt-out because you can appeal any decision to "
             "a person who can overturn it. To appeal, go to {rights_url} or email {contact_email} and tell us "
             "anything you want the reviewer to consider.",
             "- Hiring exception (section 7221(b)(2)): We don't offer an opt-out because we use this tool solely to "
             "assess your ability to perform the job, it works for that purpose, and it does not unlawfully "
             "discriminate." + (" (You said this may fit: " + ", ".join(t["name"] for t in exc) + ".)" if exc else ""),
             "", "## Your right to access information about our use of ADMT", "",
             "You can ask us how we used ADMT in a decision about you: the specific purpose, the logic, and the "
             "outcome. Ask at {rights_url} or email {contact_email}.", "",
             "We will not retaliate against you for exercising your CCPA rights.", ""]
    return "\n".join(body)


def notice_il(emp, tools):
    body = ["# Notice: use of artificial intelligence in employment decisions at {name}", "", DRAFT, "",
            "> Illinois' notice rules were proposed and then withdrawn in 2026; the statute still requires notice. "
            "This draft follows the withdrawn proposal as guidance.", "",
            "{name} uses artificial intelligence (AI), including generative AI, in the employment decisions below. "
            "This notice is for applicants and employees in Illinois.", ""]
    for t in tools:
        body += [tool_paragraph(t), ""]
    body += ["Positions or groups affected: [list positions, departments or all applicants].", "",
             "Questions: {contact_email}. To ask for a reasonable accommodation or another way to be evaluated, "
             "contact {contact_email}.", "",
             "We update this notice at least once a year and within 30 days of adopting or changing an AI tool.",
             "", "Where to post: the careers page and application, and the employee handbook or intranet.", ""]
    return "\n".join(body)


def notice_il_video(emp, tools):
    vids = [t for t in tools if t["video_interview_analysis"]]
    body = ["# Video interview: notice and consent", "", DRAFT, "",
            "{name} may use artificial intelligence to analyze the video interview you record for the position of "
            "[position], based in Illinois.", "", "## How the AI works", ""]
    for t in vids:
        body.append(f"{t['name']} ({t['vendor'] or '[vendor]'}): [explain how it works and the general types of "
                    "characteristics it uses to evaluate applicants].")
    body += ["", "We share your video only with people whose expertise or technology we need to evaluate you. You "
             "can ask us to delete your video at any time by emailing {contact_email}; we will delete it, and "
             "have anyone we shared it with delete it, within 30 days.", "",
             "## Consent", "", "☐ I have read this notice and consent to AI analysis of my video interview.", "",
             "Name: ____________________   Date: ____________", "",
             "If you don't consent, contact {contact_email} about another way to interview.", ""]
    return "\n".join(body)


def notice_nyc(emp, tools, today):
    body = ["# Notice: automated employment decision tool (NYC Local Law 144)", "", DRAFT, "",
            "{name} uses an automated employment decision tool (AEDT) to assess candidates who live in New York "
            "City for the position(s) below. We post this at least 10 business days before using the tool.", ""]
    for t in tools:
        audit = t["bias_audit_date"].isoformat() if t["bias_audit_date"] else "[date]"
        body += [tool_paragraph(t), "",
                 f"- Job qualifications and characteristics it assesses: [list them for {t['name']}].",
                 f"- Most recent independent bias audit: {audit}. Summary of results: [link on our website].",
                 "- Distribution date of the tool: [date].", ""]
    body += ["You can ask for an alternative selection process or a reasonable accommodation, if available: "
             "{contact_email}.", "",
             "Information about the type and source of data we collect for the AEDT and our data retention policy "
             "is at [link], or ask in writing at {contact_email} and we will reply within 30 days.", ""]
    return "\n".join(body)


def waiver_md(emp, tools):
    return "\n".join(["# Consent to facial recognition in a job interview (Maryland)", "", DRAFT, "",
                      "{name} would like to use a facial recognition service to create a facial template during "
                      "your interview for [position].", "",
                      "By signing, I consent to the use of facial recognition during my interview, and I have read "
                      "this waiver.", "", "Applicant name: ____________________", "",
                      "Signature: ____________________   Date: ____________", ""])


def rights_page(emp, laws, tools):
    body = ["# Your rights about automated technology in our hiring", "", DRAFT, "",
            "{name} uses automated technology in some employment decisions. Use this page to ask questions or "
            "exercise your rights. You don't need an account, and you can send a request at any time.", "",
            "Send requests to {contact_email}" + (", call {phone}" if emp.get("phone") else "") +
            ", or write to {mailing_address}. [Add the link to your web form here.]", ""]
    if "CO" in laws:
        body += ["## If you live in Colorado", "",
                 "- **More information about the technology** used in a decision about you: its name, version, "
                 "developer, and the types, categories and sources of personal data it used. We answer within 15 "
                 "days. You don't have to prove who you are for this.",
                 "- **Your personal data:** ask for the personal data we used, or to correct data that is "
                 "factually wrong. We answer within 45 days (we may extend once by 45 days and will tell you why).",
                 "- **Human review:** ask a person to review and reconsider a decision that went against you. We "
                 "confirm within 10 days and finish within 45. You can send information you want the reviewer to "
                 "see, and you can ask for this at the same time as a data request.", ""]
    if "CA" in laws:
        body += ["## If you live in California", "",
                 "- **Opt out of automated decisionmaking technology** [or: appeal a decision to a person who can "
                 "overturn it]. [Link titled 'Opt-out of Automated Decisionmaking Technology'.]",
                 "- **Access:** ask how we used it in a decision about you. We confirm within 10 business days "
                 "and answer within 45 days.", ""]
    if "NYC" in laws:
        body += ["## If you live in New York City", "",
                 "- Ask for an alternative selection process or accommodation, or for information about the data "
                 "the tool uses and how long we keep it (answered within 30 days).", ""]
    if "DE" in laws:
        body += ["## If you live in Delaware", "",
                 "- If a screening vendor's report was used against you, you can ask that vendor for the personal "
                 "data it holds about you, its sources, and who received a report about you (answered within 30 "
                 "days), correct wrong data, and ask us for a human review of the decision.", ""]
    if "IL" in laws or "IL-VIDEO" in laws:
        body += ["## If you are in Illinois", "",
                 "- Ask questions about our AI notice or request an accommodation at {contact_email}.",
                 "- Ask us to delete a recorded video interview (within 30 days)." if "IL-VIDEO" in laws else "", ""]
    body += ["We will not retaliate against you for asking or for using these rights.", ""]
    return "\n".join(x for x in body if x is not None)


def procedure(emp, laws):
    rows = []
    for lid in laws:
        for k, (n, unit, what) in LAWS[lid]["deadlines"].items():
            rows.append([LAWS[lid]["short"], k.replace("_", " "), f"{n} {unit} days" if k != "records" else "3 years",
                         what])
    body = ["# Handling AI hiring requests and decisions", "", DRAFT, "",
            "Owner: [name and role]. Backup: [name]. Inbox or form checked every business day by someone who can "
            "process requests.", "", "## Deadlines", "",
            md_table(["Law", "What", "Time", "Counted from"], rows) if rows else "No deadlines for the laws in play.",
            "", "Log every request in `logs/requests-log.csv` and run `deadlines.py logs/requests-log.csv` weekly.",
            ""]
    if "CO" in laws:
        body += ["## Colorado steps", "",
                 "1. Before use: publish the point-of-interaction notice next to the application and link the "
                 "rights page.",
                 "2. After each adverse decision the tool influenced (rejection, not selected for interview, no "
                 "promotion): send the adverse outcome disclosure within 30 days by every channel you normally "
                 "use with the person (`adverse_letters.py`). State the tool's role specifically, any automatic "
                 "denial factor, and if information was incomplete.",
                 "3. More-information requests: answer in 15 days with tool name, version, developer and the "
                 "types, categories and named sources of personal data. Only one response per decision is "
                 "required. Don't require identity checks for this.",
                 "4. Data access and correction: authenticate reasonably, answer in 45 days (one 45-day "
                 "extension, with reasons, sent inside the first 45). Opinions, predictions and scores are not "
                 "corrected. A denial gives the grounds and how to appeal.",
                 "5. Human review: confirm in 10 days and say how you'll handle it, finish in 45. The reviewer "
                 "needs the authority to approve, change or override, access to the tool's intended use, "
                 "limitations and inputs, and must consider what the person sent. If you decide review isn't "
                 "commercially reasonable, document the factors and tell the person why. Fill in "
                 "`logs/human-review-record.md` each time.",
                 "6. Keep all of it for at least 3 years.", ""]
    if "CA" in laws:
        body += ["## California steps", "",
                 "1. Pre-use Notice at or before collecting the information the tool will process.",
                 "2. Opt-outs: honor before processing; if received after processing started, stop within 15 "
                 "business days and tell vendors to stop. Don't ask again for 12 months.",
                 "3. Access requests: verify identity, confirm in 10 business days, answer in 45 days.",
                 "4. Risk assessment for each ADMT use (uses begun before 2027: by 2027-12-31).", ""]
    if "NYC" in laws:
        body += ["## New York City steps", "",
                 "1. Confirm the bias audit is less than a year old before each use; publish the summary.",
                 "2. Post the AEDT notice 10 business days before use (careers page or job posting).",
                 "3. Answer written data and retention requests within 30 days.", ""]
    if "DE" in laws:
        body += ["## Delaware steps", "",
                 "1. For screening vendors whose reports are not FCRA consumer reports: read the contract terms the "
                 "vendor must impose (amended DPDPA, from 2027-01-01).",
                 "2. When such a report leads to an adverse action against a Delaware resident: notify them, "
                 "describe the personal data relied on, tell them they can get information from the vendor, and "
                 "offer a human review.", ""]
    return "\n".join(body)


def vendor_questions(tools):
    body = ["# Questions for each AI hiring vendor", "", f"> {DISCLAIMER}", "",
            "Colorado requires developers to give deployers this documentation (C.R.S. 6-1-1702); ask every "
            "vendor for it in writing and keep the answers for 3 years.", ""]
    for t in tools:
        body += [f"## {t['name']} ({t['vendor'] or '[vendor]'})", "",
                 "- Intended uses and uses you shouldn't make of it.",
                 "- Exact product name and version number, and how you'll be told of material updates.",
                 "- Categories of training data, and the types, categories and named sources of personal data it "
                 "uses about applicants (including data brokers or social media).",
                 "- What it outputs (score, rank, recommendation, auto-reject) and the principal factors.",
                 "- Known limitations and instructions for human review.",
                 "- Latest bias audit or adverse impact testing, with date and auditor (NYC needs one within a "
                 "year).",
                 "- Whether it can rerun on corrected data for a reconsideration.",
                 "- Any reports it gives you that are not FCRA consumer reports (Delaware).", ""]
    return "\n".join(body)


REQ_COLS = ["request_id", "person", "email", "law", "request_type", "received", "channel", "decision_date",
            "tool", "status", "extension_notice_sent", "responded", "handled_by", "notes"]
DEC_COLS = ["person", "email", "location", "job", "decision", "decided", "tool", "tool_role", "reason",
            "disclosure_due", "disclosure_sent", "channel", "notes"]


def review_record():
    return "\n".join(["# Human review record (keep 3 years)", "", f"> {DISCLAIMER}", "",
                      "- Request ID: ", "- Person and decision reviewed: ", "- Received: ", "- Confirmed (within 10 days): ",
                      "- Reviewer name, role, authority to override, relevant training: ",
                      "- Review started / finished (timestamps): ",
                      "- Evidence reviewed (including what the person sent): ",
                      "- Reviewer had the tool's intended use, limitations, inputs and principal factors: yes / no",
                      "- Type of review (full review / rerun on corrected data / other): ",
                      "- Outcome: approved / modified / overrode the decision",
                      "- Written reasons specific to this person's evidence (not the tool's general logic): ",
                      "- If not commercially reasonable: factors and evidence relied on: ",
                      "- Extension used? Reasons, and was the outcome stayed: ",
                      "- Response sent (date, channel): ", ""])


def csv_text(cols):
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerow(cols)
    return buf.getvalue()


def _protect_tool(t):
    """Braces in the user's own words (tool names, knockout rules) must not be read as {placeholders}."""
    return {k: (protect(v) if isinstance(v, str) else [protect(x) for x in v] if isinstance(v, list) else v)
            for k, v in t.items()}


def build(answers, out_dir, only=None, fmt=("md", "html"), today=None):
    answers = dict(answers, tools=[_protect_tool(t) for t in answers["tools"]])
    emp = answers["employer"]
    laws = laws_in_play(answers, today)
    if only:
        laws = [x for x in laws if x in only]
    rows = inventory(answers, today)
    covered = {lid: [] for lid in laws}
    for t, r in zip(answers["tools"], rows):
        for x in r["readings"]:
            if x["law"] in covered and x["reading"] != "likely not covered":
                covered[x["law"]].append(t)
    vals = dict(emp)
    vals["languages"] = ", ".join(emp.get("languages") or ["English"])
    docs = {}
    if "CO" in laws:
        docs["notices/colorado-point-of-interaction-notice"] = notice_co(emp, covered["CO"])
    if "CA" in laws:
        docs["notices/california-pre-use-notice"] = notice_ca(emp, covered["CA"])
    if "IL" in laws:
        docs["notices/illinois-ai-notice"] = notice_il(emp, covered["IL"])
    if "IL-VIDEO" in laws:
        docs["notices/illinois-video-interview-consent"] = notice_il_video(emp, covered["IL-VIDEO"])
    if "NYC" in laws:
        docs["notices/nyc-aedt-notice"] = notice_nyc(emp, covered["NYC"], today)
    if "MD" in laws:
        docs["notices/maryland-facial-recognition-waiver"] = waiver_md(emp, covered["MD"])
    if laws:
        docs["rights-and-requests-page"] = rights_page(emp, laws, answers["tools"])
        docs["procedures/request-handling"] = procedure(emp, laws)
        docs["vendor-questions"] = vendor_questions([t for t in answers["tools"]
                                                     if any(t in v for v in covered.values())])
    if "CO" in laws:
        docs["logs/human-review-record"] = review_record()
    written, fills, kept = [], {}, []
    for name, md in docs.items():
        text = unprotect(fill(md, vals))
        fills[name] = brackets(text)
        if "md" in fmt:
            path = os.path.join(out_dir, name + ".md")
            if name.startswith("logs/") and os.path.exists(path) and os.path.getsize(path):
                kept.append(name + ".md")  # a filled-in record: never overwrite
            else:
                path = write_keep_edits(path, text)
            written.append(os.path.relpath(path, out_dir).replace(os.sep, "/"))
        if "html" in fmt and not name.startswith("logs/"):
            title = text.splitlines()[0].lstrip("# ").strip()
            path = write_keep_edits(os.path.join(out_dir, name + ".html"), md_to_html(text, title))
            written.append(os.path.relpath(path, out_dir).replace(os.sep, "/"))
    if laws:
        # The logs are the employer's records (3 years in Colorado): never overwrite one that exists.
        for name, cols in (("logs/requests-log.csv", REQ_COLS), ("logs/decisions-log.csv", DEC_COLS)):
            path = os.path.join(out_dir, name)
            if os.path.exists(path) and os.path.getsize(path):
                kept.append(name)
            else:
                write_text(path, csv_text(cols))
            written.append(name)
    idx = ["# AI hiring notice kit for " + str(emp.get("name")), "", f"> {DISCLAIMER}", "",
           f"Rules checked {LAST_CHECKED}. Laws in play: " + (", ".join(LAWS[x]["short"] for x in laws) or "none") + ".",
           "", "## Files", ""] + [f"- {w}" for w in written]
    todo = {n: f for n, f in fills.items() if f}
    if todo:
        idx += ["", "## Still to fill in", ""] + [f"- {n}: " + ", ".join(f) for n, f in todo.items()]
    idx += ["", "Have counsel review every file before publishing or sending.", ""]
    write_text(os.path.join(out_dir, "README.md"), "\n".join(idx))
    return {"output": out_dir, "laws": laws, "files": ["README.md"] + written, "to_fill": todo, "logs_kept": kept}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("answers", nargs="?", help="answers JSON file (employer + tools)")
    p.add_argument("--answers", dest="answers_opt", help="answers JSON file, or the JSON text itself")
    p.add_argument("--output", default="ai-hiring-kit", help="folder to write (default ai-hiring-kit)")
    p.add_argument("--only", help="comma list of laws: CO, CA, IL, IL-VIDEO, NYC, DE, MD")
    p.add_argument("--format", default="md,html", help="md, html or md,html (default)")
    p.add_argument("--today", help="date to check bias-audit age against (YYYY-MM-DD)")
    p.add_argument("--json", action="store_true", help="JSON summary")
    a = p.parse_args(argv)
    answers_src = a.answers_opt or a.answers
    if not answers_src:
        p.error("give the answers file (or --answers with the JSON)")
    try:
        answers, warnings = load_answers(answers_src, today_arg(a.today))
        only = [x.strip().upper() for x in a.only.split(",")] if a.only else None
        if only:
            bad = [x for x in only if x not in LAWS]
            if bad:
                raise InputError("Unknown law in --only: " + ", ".join(bad) + ". Use " + ", ".join(LAWS) + ".")
        fmt = tuple(x.strip() for x in a.format.split(","))
        res = build(answers, a.output, only, fmt, today_arg(a.today))
    except InputError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    langs = [x for x in answers["employer"]["languages"] if x.lower() != "english"]
    if langs:
        warnings.append("The notices say they are available in " + ", ".join(langs) + ", but the kit writes "
                        "English only: have each document translated before posting.")
    res["warnings"] = warnings
    res["disclaimer"] = DISCLAIMER
    if a.json:
        print(json.dumps(res, indent=1))
        return 0
    print(f"# Kit written to {res['output']}/\n\n> {DISCLAIMER}\n")
    print("Laws in play: " + (", ".join(LAWS[x]["short"] for x in res["laws"]) or "none (nothing written but README)"))
    print("\n" + "\n".join(f"- {f}" for f in res["files"]))
    if res["logs_kept"]:
        print("\nKept your existing " + ", ".join(res["logs_kept"]) + " (not overwritten).")
    if res["to_fill"]:
        print("\n## Still to fill in\n")
        for n, f in res["to_fill"].items():
            print(f"- {n}: " + ", ".join(f))
    if warnings:
        print("\n## Warnings\n\n" + "\n".join(f"- {w}" for w in warnings))
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
