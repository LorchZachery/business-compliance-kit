"""Shared code for the AI hiring notice kit: answers file, readings per law, deadlines, ATS exports, output."""
import csv
import datetime as dt
import html
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lawdata import (ADMIN_OUTPUTS, DISCLAIMER, HUMAN_REVIEW, INFERENCE_OUTPUTS, LAST_CHECKED, LAWS,  # noqa: E402
                     NYC_PLACES, OUTPUT_ALIASES, PLACE_LAWS, STATE_NAMES)

LB, RB = "\ue000", "\ue001"   # stand-ins that keep braces in the user's own words from template filling


def protect(v):
    return v.replace("{", LB).replace("}", RB) if isinstance(v, str) else v


def unprotect(s):
    return s.replace(LB, "{").replace(RB, "}")


def csv_safe(v):
    """Stop spreadsheet apps from running a cell as a formula."""
    v = "" if v is None else str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


BRACKET = re.compile(r"\[[^\]\n]{1,400}\]")


class InputError(Exception):
    """A problem with the user's files that they can fix."""


# ------------------------------------------------------------------ answers file

TEMPLATE = {
    "employer": {
        "name": "[Employer legal or trade name]",
        "website": "[https://example.com]",
        "careers_url": "[https://example.com/careers]",
        "rights_url": "[https://example.com/ai-hiring-rights]",
        "contact_email": "[ai-requests@example.com]",
        "phone": "[toll-free or HR phone, optional]",
        "mailing_address": "[street, city, state ZIP]",
        "hires_in": ["CO", "CA", "IL", "NYC"],
        "ccpa_business": None,
        "online_only": False,
        "languages": ["English"],
    },
    "tools": [
        {
            "name": "[Product name, e.g. the ATS's AI match score]",
            "vendor": "[Developer or vendor]",
            "version": "",
            "used_for": ["hiring"],
            "stage": "[e.g. resume screening before phone screen]",
            "outputs": ["score"],
            "auto_reject": False,
            "knockout_rules": [],
            "human_review": "glance",
            "reviewer_can_override": True,
            "data_used": ["resume", "application answers"],
            "data_sources": ["the applicant"],
            "video_interview_analysis": False,
            "facial_recognition": False,
            "vendor_report_outside_fcra": False,
            "fcra_consumer_report": False,
            "bias_audit_date": None,
            "only_assesses_ability_to_do_job": None,
            "in_use_since": None,
        }
    ],
}


US_STATE_CODES = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ "
                     "NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split())


def place_code(value):
    """'Colorado', 'co', 'Denver, CO' -> 'CO'; 'New York, NY' / 'Brooklyn' -> 'NYC'; unknown -> ''."""
    if value is None:
        return ""
    s = str(value).strip()
    if not s:
        return ""
    low = re.sub(r"\s+", " ", s.lower().replace(".", ""))
    # "Brooklyn Park, MN" or "Manhattan, KS": a trailing state code other than NY wins over a borough name.
    tail = re.search(r"(?:,|\s-|^remote)\s*([a-z]{2}|colo|calif|ill|del|md)(?:\s+\d{5}(?:-\d{4})?)?\s*"
                     r"(?:,\s*(?:us|usa|united states))?\s*$", low)
    abbr = {"colo": "CO", "calif": "CA", "ill": "IL", "del": "DE", "md": "MD"}
    tail_code = (abbr.get(tail.group(1)) or tail.group(1).upper()) if tail else ""
    if not tail_code:
        # "Denver CO" with no comma: a trailing word that is a US state code
        sp = re.search(r"\s([a-z]{2})(?:\s+\d{5}(?:-\d{4})?)?$", low)
        if sp and sp.group(1).upper() in US_STATE_CODES:
            tail_code = sp.group(1).upper()
    if tail_code and tail_code not in US_STATE_CODES and tail_code != "NYC":
        tail_code = ""  # "Remote - US", "London, UK": no US state
    if tail_code and tail_code != "NY":
        return tail_code
    if low in NYC_PLACES or re.search(r"\b(brooklyn|manhattan|queens|bronx|staten island|new york city|nyc)\b",
                                      low) or re.search(r"\bnew york,? ny\b", low):
        return "NYC"
    if low in STATE_NAMES:
        return STATE_NAMES[low]
    if tail_code:
        return tail_code
    up = s.upper()
    if up in PLACE_LAWS or up in {"NY"}:
        return up
    m = re.search(r",\s*([A-Za-z]{2})(?:\s+\d{5}(?:-\d{4})?)?\s*(?:,\s*(?:US|USA|United States))?\s*$", s)
    if m:
        return m.group(1).upper()
    for name, code in STATE_NAMES.items():
        if re.search(r"\b" + re.escape(name) + r"\b", low):
            return code
    m = re.fullmatch(r"([A-Za-z]{2})", s)
    return m.group(1).upper() if m else ""


def _norm_outputs(values):
    out, unknown = [], []
    if isinstance(values, str):
        values = re.split(r"[,;/]| and ", values)
    for v in values or []:
        k = re.sub(r"[\s-]+", "_", str(v).strip().lower())
        if not k:
            continue
        k = OUTPUT_ALIASES.get(k, k)
        if k in INFERENCE_OUTPUTS or k in ADMIN_OUTPUTS:
            if k not in out:
                out.append(k)
        else:
            unknown.append(str(v))
    return out, unknown


def _as_list(v):
    if v is None:
        return []
    if isinstance(v, str):
        return [x.strip() for x in re.split(r"[,;]", v) if x.strip()]
    return [str(x).strip() for x in v if str(x).strip()]


def _as_bool(v):
    if isinstance(v, bool) or v is None:
        return v
    s = str(v).strip().lower()
    if s in {"yes", "y", "true", "1"}:
        return True
    if s in {"no", "n", "false", "0"}:
        return False
    return None


def load_answers(path_or_text, today=None):
    """Read the answers JSON (path or text). Returns (answers, warnings)."""
    if isinstance(path_or_text, dict):
        raw = path_or_text
    else:
        text = path_or_text
        if os.path.exists(str(path_or_text)):
            text = read_text_any(path_or_text)[0]
        elif re.search(r"\.(json|txt)$", str(text).strip(), re.I) and not str(text).lstrip().startswith("{"):
            raise InputError(f"Answers file not found: {text}")
        try:
            raw = json.loads(text)
        except ValueError as e:
            raise InputError(f"The answers file is not valid JSON ({e}). Start from `check_tools.py --template`.")
    if not isinstance(raw, dict) or not isinstance(raw.get("tools"), list):
        raise InputError("The answers file needs an \"employer\" object and a \"tools\" list "
                         "(see `check_tools.py --template`).")
    warnings = []
    emp = dict(raw.get("employer") or {})
    hires = []
    for p in _as_list(emp.get("hires_in")):
        code = place_code(p)
        if code and code not in hires:
            hires.append(code)
        elif not code:
            warnings.append(f"Unrecognized place in hires_in: '{p}'. Use state codes (CO, CA, IL, DE, MD) or NYC.")
    emp["hires_in"] = hires
    jobs = []
    for p in _as_list(emp.get("jobs_in")):
        code = place_code(p)
        if code and code not in jobs:
            jobs.append(code)
        elif not code:
            warnings.append(f"Unrecognized place in jobs_in: '{p}'.")
    emp["jobs_in"] = jobs or None
    emp["ccpa_business"] = _as_bool(emp.get("ccpa_business"))
    emp["online_only"] = bool(_as_bool(emp.get("online_only")))
    emp["languages"] = _as_list(emp.get("languages")) or ["English"]
    if not str(emp.get("name") or "").strip():
        emp["name"] = "[Employer]"
    tools = []
    for i, t in enumerate(raw["tools"], 1):
        if not isinstance(t, dict):
            raise InputError(f"Tool {i} is not an object.")
        t = dict(t)
        name = str(t.get("name") or "").strip()
        if not name:
            raise InputError(f"Tool {i} has no name.")
        outs, unknown = _norm_outputs(t.get("outputs") or t.get("output"))
        for u in unknown:
            warnings.append(f"{name}: unknown output '{u}'. Use score, rank, recommend, classify, filter, "
                            "auto_reject, match, predict, video_analysis, or summarize, draft, schedule, "
                            "route, translate, parse, chat.")
        if _as_bool(t.get("auto_reject")) and "auto_reject" not in outs:
            outs.append("auto_reject")
        if _as_bool(t.get("video_interview_analysis")) and "video_analysis" not in outs:
            outs.append("video_analysis")
        if not outs:
            warnings.append(f"{name}: no outputs given; treated as unknown (ask what the tool produces).")
        t["outputs"] = outs
        hr = str(t.get("human_review") or "").strip().lower()
        if hr not in HUMAN_REVIEW:
            if hr:
                warnings.append(f"{name}: human_review '{hr}' not recognized; use none, glance or independent.")
            hr = "unknown"
        t["human_review"] = hr
        t["used_for"] = [u.lower().replace(" ", "_") for u in _as_list(t.get("used_for"))] or ["hiring"]
        for k in ("data_used", "data_sources", "knockout_rules"):
            t[k] = _as_list(t.get(k))
        for k in ("auto_reject", "reviewer_can_override", "video_interview_analysis", "facial_recognition",
                  "vendor_report_outside_fcra", "fcra_consumer_report", "only_assesses_ability_to_do_job"):
            t[k] = _as_bool(t.get(k))
        t["name"] = name
        t["vendor"] = str(t.get("vendor") or "").strip()
        t["version"] = str(t.get("version") or "").strip()
        bad = t.get("bias_audit_date")
        t["bias_audit_date"] = parse_date(bad) if bad else None
        if bad and not t["bias_audit_date"]:
            warnings.append(f"{name}: bias_audit_date '{bad}' is not a date (use YYYY-MM-DD).")
        elif t["bias_audit_date"]:
            age = ((today or dt.date.today()) - t["bias_audit_date"]).days
            if age < 0:
                warnings.append(f"{name}: bias_audit_date {t['bias_audit_date']} is in the future; "
                                "use the date the audit was done.")
                t["bias_audit_date"] = None
            elif age > 365:
                warnings.append(f"{name}: the bias audit dated {t['bias_audit_date']} is more than a year old; "
                                "NYC needs one within a year before use.")
        tools.append(t)
    if not tools:
        raise InputError("The answers file lists no tools. Add every AI or automated tool in your hiring.")
    if not hires:
        warnings.append("employer.hires_in is empty: say where applicants and employees live (CO, CA, IL, NYC, "
                        "DE, MD). Readings below assume none of these places.")
    return {"employer": emp, "tools": tools}, warnings


# ------------------------------------------------------------------ readings

JOB_PLACE_LAWS = {"IL-VIDEO": "IL", "MD": "MD"}   # these follow where the job is based, not where people live


def law_applies_to_places(law_id, places, jobs_in=None):
    if law_id in JOB_PLACE_LAWS and jobs_in is not None:
        return JOB_PLACE_LAWS[law_id] in jobs_in
    return any(law_id in PLACE_LAWS.get(p, []) for p in places)


def _inference(t):
    return [o for o in t["outputs"] if o in INFERENCE_OUTPUTS]


OUT_NOUN = {"score": "score", "rank": "ranking", "recommend": "recommendation", "classify": "classification",
            "filter": "pass/fail screen", "auto_reject": "automatic rejection", "match": "match score",
            "predict": "prediction", "video_analysis": "video interview analysis"}


def out_nouns(outs):
    ws = [OUT_NOUN.get(o, o.replace("_", " ")) for o in outs]
    return ws[0] if len(ws) == 1 else ", ".join(ws[:-1]) + " or " + ws[-1]


def reading(tool, law_id, employer, today=None):
    """Return {'law','reading','why','todo'} for one tool under one law, or None if the law can't reach it.

    reading is one of: likely covered, possibly covered, likely not covered, check.
    These are readings of the rule's words for the user's counsel, never a compliance verdict."""
    t, emp = tool, employer
    inf = _inference(t)
    admin_only = bool(t["outputs"]) and not inf
    why, todo = [], []
    if law_id == "CO":
        if admin_only:
            return _r(law_id, "likely not covered", [
                "It only does this: " + ", ".join(t["outputs"]) + ". Tools used solely to summarize, organize, translate, "
                "draft, route or present information for human review are not ADMT (C.R.S. 6-1-1701(2)(b)(II))."],
                ["Write down that the tool produces no score, rank or recommendation, and re-check if that changes."])
        if not t["outputs"]:
            return _r(law_id, "check", ["What the tool outputs is unknown."],
                      ["Find out if it scores, ranks, recommends, classifies or filters applicants."])
        why.append("It produces a " + out_nouns(inf) + " about the person, which Rule 6.2 presumes materially "
                   "influences the decision when the decision maker sees it, it screens applicants, or it decides "
                   "alone.")
        if "auto_reject" in t["outputs"] or t["human_review"] == "none":
            why.append("It can reject or decide without a person, so the presumption can't be rebutted by human review.")
            r = "likely covered"
        elif t["human_review"] == "independent":
            why.append("You say a person reviews independently; that can rebut the presumption only with evidence "
                       "of their independent review, time, authority and expertise (Rule 6.2(A)(3)).")
            r = "possibly covered"
            todo.append("Keep evidence of each independent review, or treat the tool as covered.")
        elif t["human_review"] == "unknown":
            why.append("Who reviews the output, and how, is unknown. A person seeing the output and going with it "
                       "does not rebut the presumption; only independent review can.")
            r = "check"
            todo.append("Find out whether a person reviews each result independently before deciding.")
        else:
            why.append("A person seeing the output and going with it does not rebut the presumption.")
            r = "likely covered"
        todo += ["Post the point-of-interaction notice where people apply (or are evaluated).",
                 "Send an adverse outcome disclosure within 30 days of each rejection the tool influenced.",
                 "Set up the request link and inbox; answer info requests in 15 days, data requests in 45, human "
                 "review in 10/45 days.",
                 "Get from the vendor: tool name, version, intended uses, data categories and sources, limitations.",
                 "Keep records 3 years."]
        if t["fcra_consumer_report"]:
            todo.append("Your FCRA adverse action notice can carry the Colorado content (Rule 7.7).")
        return _r(law_id, r, why, todo)
    if law_id == "CA":
        if emp.get("ccpa_business") is False:
            return _r(law_id, "likely not covered", ["You say you are not a CCPA 'business'."],
                      ["Re-check the CCPA thresholds each year (revenue, 100,000 consumers, selling data)."])
        if admin_only:
            return _r(law_id, "likely not covered", ["It does not make or substantially make the decision."], [])
        pre = []
        if emp.get("ccpa_business") is None:
            pre.append("Whether you are a CCPA 'business' is unknown (revenue over $26,625,000 as adjusted in "
                       "2025, or the other CCPA tests).")
        if t["human_review"] == "independent" and t["reviewer_can_override"] is not False and \
                "auto_reject" not in t["outputs"]:
            return _r(law_id, "likely not covered" if not pre else "check", pre + [
                "With human involvement as defined in 7001(e)(1) (a reviewer who understands the output, reviews "
                "it with the other relevant information and can change the decision), the tool does not "
                "'substantially replace' human decisionmaking."],
                ["Document the reviewer's training, what they review, and that they can change the decision."])
        why = pre + ["Its " + (out_nouns(inf) if inf else "output") + " is used to decide without human involvement as "
                     "defined in 7001(e)(1)" + (" (it can reject on its own)." if "auto_reject" in t["outputs"]
                                                else ".")]
        todo = ["Give a Pre-use Notice before collecting the information the tool processes.",
                "Offer an opt-out (two methods, one an online form), or rely on the human appeal exception or the "
                "hiring ability-to-perform exception and name it in the notice.",
                "Answer ADMT access requests (confirm in 10 business days, answer in 45 days).",
                "Do the risk assessment (by 2027-12-31 for uses started before 2027)."]
        if t["only_assesses_ability_to_do_job"] and "hiring" in t["used_for"]:
            todo.append("You may rely on the hiring exception (7221(b)(2)) only if the tool works for its "
                        "purpose and does not unlawfully discriminate; keep the evidence.")
        if t["human_review"] == "unknown" and "auto_reject" not in t["outputs"]:
            why[-1] = ("Whether a person reviews its " + (out_nouns(inf) if inf else "output") + " with the power to "
                       "change the decision (human involvement, 7001(e)(1)) is unknown.")
            pre.append("unknown review")
        return _r(law_id, "check" if pre else "likely covered", why, todo)
    if law_id == "IL":
        uses = set(t["used_for"])
        if t["outputs"] and set(t["outputs"]) <= {"draft"} and not (uses - {"recruiting_ads", "hiring"}):
            return _r(law_id, "possibly covered", [
                "Generative AI is AI under the Act, but drafting job ads or questions doesn't analyze people."],
                ["Note that it only drafts content; give notice if it ever reads applications."])
        r = "likely covered" if (inf or "summarize" in t["outputs"]) else "possibly covered"
        return _r(law_id, r, [
            "AI (including generative AI) used for " + ", ".join(t["used_for"]) + " needs notice to Illinois "
            "applicants and employees (775 ILCS 5/2-102(L))."],
            ["Post the Illinois AI notice for applicants and in the employee handbook.",
             "Check the tool for discriminatory effect and that it doesn't use ZIP code as a proxy."])
    if law_id == "IL-VIDEO":
        if not t["video_interview_analysis"]:
            return None
        if emp.get("jobs_in") is None:
            return _r(law_id, "possibly covered", [
                "AI analyzes applicant video interviews. The Act covers positions based in Illinois; where the jobs "
                "are based wasn't given (employer.jobs_in), so this assumes Illinois applicants apply for Illinois "
                "jobs."], ["Set employer.jobs_in.", "Before each interview: notice, explanation of how the AI "
                           "works and what it looks at, and written consent.",
                           "Delete videos within 30 days of a request."])
        return _r(law_id, "likely covered", ["AI analyzes applicant video interviews for Illinois-based jobs."],
                  ["Before each interview: notice, explanation of how the AI works and what it looks at, and "
                   "written consent.", "Delete videos within 30 days of a request.",
                   "If AI alone picks who gets an in-person interview, report race/ethnicity data by Dec 31."])
    if law_id == "NYC":
        if admin_only or not inf:
            return _r(law_id, "likely not covered", ["No score, classification or recommendation."], []) \
                if admin_only else _r(law_id, "check", ["What the tool outputs is unknown."], [])
        if "hiring" not in t["used_for"] and "promotion" not in t["used_for"]:
            return _r(law_id, "likely not covered", ["LL 144 covers hiring and promotion decisions only."], [])
        if t["human_review"] == "independent":
            r = "possibly covered"
            why = ["It is an AEDT only if its output is relied on alone, weighted more than any other criterion, "
                   "or used to overrule a person; with independent review it may not be."]
        else:
            r = "likely covered"
            why = ["Its " + out_nouns(inf) + " appears to substantially assist or replace the decision."]
        todo = ["Bias audit by an independent auditor within one year before use; publish the summary.",
                "Notify NYC-resident candidates at least 10 business days before use.",
                "Publish (or answer within 30 days) the data type, source and retention policy."]
        if t["bias_audit_date"]:
            age = ((today or dt.date.today()) - t["bias_audit_date"]).days
            if age > 365:
                why.append(f"The bias audit dated {t['bias_audit_date']} is more than a year old: get a new "
                           "audit before using the tool.")
                todo.insert(0, "Get a new bias audit before using the tool again (the last one is over a year old).")
        else:
            why.append("No bias audit date given.")
        return _r(law_id, r, why, todo)
    if law_id == "DE":
        if not t["vendor_report_outside_fcra"]:
            return None
        return _r(law_id, "possibly covered", [
            "A vendor's report or profile (not an FCRA consumer report) is used to deny Delaware residents."],
            ["Expect the vendor's contract to require you to send an adverse action notice with the data relied "
             "on, the right to get information from the vendor, and a human review."])
    if law_id == "MD":
        if not t["facial_recognition"]:
            return None
        if emp.get("jobs_in") is None:
            return _r(law_id, "possibly covered", [
                "Facial recognition during interviews. Maryland's law covers applicants for jobs; where the jobs "
                "are based wasn't given (employer.jobs_in)."], ["Set employer.jobs_in.",
                                                                "Get a signed waiver before the interview."])
        return _r(law_id, "likely covered", ["Facial recognition during interviews for Maryland jobs."],
                  ["Get a signed waiver before the interview."])
    return None


def _r(law_id, r, why, todo):
    return {"law": law_id, "law_name": LAWS[law_id]["short"], "reading": r, "why": why, "todo": todo}


def inventory(answers, today=None):
    emp = answers["employer"]
    rows = []
    for t in answers["tools"]:
        rs = []
        for law_id in LAWS:
            if not law_applies_to_places(law_id, emp["hires_in"], emp.get("jobs_in")):
                continue
            x = reading(t, law_id, emp, today)
            if x:
                rs.append(x)
        rows.append({"tool": t["name"], "vendor": t["vendor"], "outputs": t["outputs"],
                     "human_review": t["human_review"], "readings": rs})
    return rows


def laws_in_play(answers, today=None):
    """Law ids where at least one tool reads likely/possibly covered or check."""
    ids = []
    for row in inventory(answers, today):
        for r in row["readings"]:
            if r["reading"] != "likely not covered" and r["law"] not in ids:
                ids.append(r["law"])
    return [i for i in LAWS if i in ids]


# ------------------------------------------------------------------ dates

DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d", "%d %b %Y", "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y",
                "%d %B %Y", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y %H:%M", "%m/%d/%Y %I:%M %p",
                "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%fZ")


def _local_tz():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo("America/Denver")
    except Exception:   # no tz database: Mountain Standard Time
        return dt.timezone(dt.timedelta(hours=-7))


def parse_date(v):
    """Date from many formats. A timestamp with a UTC offset or Z is turned into the Colorado local date,
    so 2027-01-13T02:00:00Z (7 pm on Jan 12 in Denver) counts as Jan 12."""
    if v is None:
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = str(v).strip()
    if not s:
        return None
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)\s*(Z|[+-]\d{2}:?\d{2})", s)
    if m:
        off = m.group(3).replace("Z", "+00:00")
        if ":" not in off:
            off = off[:3] + ":" + off[3:]
        try:
            stamp = dt.datetime.fromisoformat(f"{m.group(1)}T{m.group(2)}{off}")
            return stamp.astimezone(_local_tz()).date()
        except ValueError:
            pass
    s2 = s
    for f in DATE_FORMATS:
        try:
            return dt.datetime.strptime(s2, f).date()
        except ValueError:
            pass
    m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
    if m:
        try:
            return dt.date.fromisoformat(m.group(1))
        except ValueError:
            return None
    return None


def add_days(start, n, kind="calendar"):
    if kind == "calendar":
        return start + dt.timedelta(days=n)
    d, left = start, n
    while left > 0:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            left -= 1
    return d


def sub_business_days(end, n):
    d, left = end, n
    while left > 0:
        d -= dt.timedelta(days=1)
        if d.weekday() < 5:
            left -= 1
    return d


def deadline(law_id, kind, start):
    n, unit, what = LAWS[law_id]["deadlines"][kind]
    return add_days(start, n, unit), n, unit, what


# ------------------------------------------------------------------ ATS exports

COLS = {
    "name": ["candidate name", "candidate", "name", "full name", "applicant name", "applicant"],
    "first": ["first name", "firstname", "given name"],
    "last": ["last name", "lastname", "surname", "family name"],
    "email": ["email", "email address", "e-mail", "candidate email", "primary email"],
    "job": ["job", "job title", "position", "role", "requisition", "job name", "opening", "posting", "job opening"],
    "status": ["status", "stage", "current stage", "disposition", "application status", "outcome",
               "result", "candidate status", "application state"],
    "disqualified": ["disqualified", "is disqualified", "rejected", "is rejected"],
    "reason": ["rejection reason", "reject reason", "disposition reason", "reason", "archive reason",
               "disqualification reason", "rejected reason", "reason for rejection"],
    "decided": ["rejected at", "rejected on", "date rejected", "rejection date", "disqualified at",
                "disqualified on", "archived at", "archived on", "decision date", "disposition date",
                "status changed", "status changed at", "date", "last activity", "last activity date", "updated at"],
    "location": ["location", "candidate location", "city", "address", "residence", "home location"],
    "state": ["state", "candidate state", "province", "state/province", "region"],
    "id": ["id", "candidate id", "application id", "applicant id"],
    "tool": ["tool", "ai tool", "screening tool", "source tool"],
}
REJECT_WORDS = ("reject", "declin", "disqualif", "not selected", "not moving forward", "unsuccessful",
                "no hire", "not hired", "knocked out", "screened out", "turned down")
REJECT_RE = re.compile(r"\bdq\b|" + "|".join(re.escape(w) for w in REJECT_WORDS), re.I)
# Date columns that may move after the decision (any later activity), so a deadline counted from them can be late.
WEAK_DATE_COLS = ("date", "last activity", "last activity date", "updated at", "status changed",
                  "status changed at")
# The candidate's own choice or a good outcome, never an adverse decision.
NOT_REJECT = re.compile(r"\bnot (?:a )?reject|\bnot disqualif|declined (?:the )?offer|offer declined|"
                        r"candidate\b.{0,20}\b(?:declin|turned down|withdr|rejected (?:the|our) offer)|"
                        r"\b(?:declined|withdrawn|rejected) by (?:the )?candidate|turned down (?:the |our )?offer|"
                        r"withdr[ae]w|\bwithdrawn\b|\bhired\b|offer accepted|accepted (?:the |our )?offer|"
                        r"\bplaced\b|no longer interested|took another|accepted another|ghosted|no.?show", re.I)
OTHER_HIRED = re.compile(r"\b(?:hired|placed|selected|chose|went with|moved forward with)\s+(?:someone|somebody|"
                         r"another|other|a different|an internal|a more)\w*|\b(?:another|other|different|internal)\s+"
                         r"(?:candidate|applicant|person|hire)s?\s+(?:was |were |got |has been )?(?:hired|placed|"
                         r"selected)|\bposition\s+(?:was\s+|has been\s+)?(?:filled|hired)", re.I)
TRUE_WORDS = {"true", "yes", "y", "1", "x"}


def rejection_state(status, reason="", disqualified="", rejected_on=""):
    """Return 'yes', 'no' or 'unclear' for one ATS row."""
    st, rs = (status or "").lower(), (reason or "").lower()
    # "another candidate was hired" / "position filled" is about someone else: it doesn't undo a rejection
    rs_self = OTHER_HIRED.sub(" ", rs)
    if NOT_REJECT.search(st) or (NOT_REJECT.search(rs_self) and not REJECT_RE.search(st)):
        return "no"
    if (disqualified or "").strip().lower() in TRUE_WORDS:
        return "yes"
    if REJECT_RE.search(st):
        return "yes"
    if "archiv" in st:
        # Lever-style: archived means rejected only when the archive reason is an employer decision.
        return "yes" if rs.strip() else "unclear"
    if not st and (rs.strip() or (rejected_on or "").strip()):
        return "yes"
    return "no"
SCORE_WORDS = ("score", "match", "rating", "fit", "rank", "grade", "percentile", "recommend")


def _hdr(h):
    return re.sub(r"[\s_]+", " ", (h or "").strip().lower().lstrip("\ufeff"))


def map_columns(headers):
    norm = [_hdr(h) for h in headers]
    found = {}
    for key, names in COLS.items():
        for n in names:
            if n in norm and norm.index(n) not in found.values():
                found[key] = norm.index(n)
                break
    # "state" can be the application state in some exports: only use it as a place when it looks like one.
    return found


def read_ats(path_or_text):
    """Read an ATS export (CSV/TSV text or path). Returns (rows, info)."""
    text = path_or_text
    if os.path.isdir(str(path_or_text)):
        raise InputError(f"{path_or_text} is a folder. Pass the CSV file inside it.")
    if os.path.exists(str(path_or_text)):
        with open(path_or_text, "rb") as f:
            data = f.read()
        if data[:2] == b"PK":
            raise InputError("That looks like an Excel or zip file. Export the candidates as CSV and try again.")
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                text = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
    if not str(text).strip():
        raise InputError("The applicant export is empty.")
    sample = text[:4096]
    delim = "\t" if sample.count("\t") > sample.count(",") else (";" if sample.count(";") > sample.count(",") else ",")
    rd = list(csv.reader(io.StringIO(text), delimiter=delim))
    rd = [r for r in rd if any(c.strip() for c in r)]
    if len(rd) < 2:
        raise InputError("The applicant export has no data rows.")
    headers = rd[0]
    cols = map_columns(headers)
    if "name" not in cols and not ("first" in cols or "last" in cols) and "email" not in cols:
        raise InputError("Couldn't find a name or email column in the export. Columns seen: " + ", ".join(headers))
    score_cols = [h for i, h in enumerate(headers) if any(w in _hdr(h) for w in SCORE_WORDS)
                  and i not in cols.values()]
    rows = []
    for r in rd[1:]:
        r = r + [""] * (len(headers) - len(r))

        def g(k):
            return r[cols[k]].strip() if k in cols else ""
        name = g("name") or " ".join(x for x in (g("first"), g("last")) if x)
        state_val = g("state")
        loc_code, st_code = place_code(g("location")), place_code(state_val)
        # a State column beats a location that names no US state ("Remote - US")
        place = loc_code if (loc_code in US_STATE_CODES or loc_code == "NYC" or not st_code) else st_code
        status = g("status")
        rejected_on = g("decided") if "decided" in cols and re.search(
            r"reject|disqualif", headers[cols["decided"]], re.I) else ""
        rej = rejection_state(status, g("reason"), g("disqualified"), rejected_on)
        rows.append({
            "name": name, "email": g("email"), "job": g("job"), "status": status, "reason": g("reason"),
            "decided_raw": g("decided"), "decided": parse_date(g("decided")), "place": place,
            "location_raw": g("location") or state_val, "id": g("id"), "tool": g("tool"),
            "rejected": rej == "yes", "unclear": rej == "unclear",
            "scores": {h: r[headers.index(h)].strip() for h in score_cols if r[headers.index(h)].strip()},
        })
    info = {"columns": {k: headers[i] for k, i in cols.items()}, "score_columns": score_cols,
            "rows": len(rows), "rejected": sum(1 for x in rows if x["rejected"]), "delimiter": delim,
            "unclear": [x["name"] for x in rows if x["unclear"]], "warnings": []}
    if "status" not in cols and "disqualified" not in cols and "reason" not in cols:
        info["warnings"].append("No status, disqualified or rejection reason column found, so no one can be "
                                "counted as rejected. Columns seen: " + ", ".join(headers))
    if info["unclear"]:
        info["warnings"].append(f"{len(info['unclear'])} archived row(s) have no archive reason, so it's unclear "
                                "whether they were rejected: " + ", ".join(info["unclear"][:10]) +
                                (" ..." if len(info["unclear"]) > 10 else "") + ". Check them in the ATS.")
    if "decided" in cols and _hdr(headers[cols["decided"]]) in WEAK_DATE_COLS:
        info["weak_date"] = headers[cols["decided"]]
        info["warnings"].append(f"The decision date comes from the '{headers[cols['decided']]}' column, which can "
                                "change after the decision (later activity). Deadlines count from the decision, so "
                                "check these dates or export a rejection-date column.")
    no_place = [x["name"] for x in rows if x["rejected"] and not x["place"] and x["location_raw"]]
    if no_place:
        info["warnings"].append("Couldn't tell the state for: " + ", ".join(no_place[:10]) +
                                ". Fix the location (e.g. 'Denver, CO').")
    return rows, info


# ------------------------------------------------------------------ output

def fill(text, values):
    """Replace {key} placeholders; missing values become [Key] brackets for the user to fill."""
    def rep(m):
        k = m.group(1)
        v = values.get(k)
        if v is None or (isinstance(v, str) and (not v.strip() or BRACKET.fullmatch(v.strip()))):
            return v.strip() if isinstance(v, str) and BRACKET.fullmatch(v.strip() or "x") else \
                "[" + k.replace("_", " ") + "]"
        return str(v)
    return re.sub(r"\{([a-z_]+)\}", rep, text)


def brackets(text):
    return sorted(set(BRACKET.findall(text)))


CSS = ("body{font:16px/1.55 -apple-system,Segoe UI,Roboto,Arial,sans-serif;max-width:46rem;margin:2rem auto;"
       "padding:0 1rem;color:#1a1a1a}h1{font-size:1.5rem}h2{font-size:1.2rem;margin-top:1.6rem}"
       "code{background:#f3f3f3;padding:0 .2rem}.note{border-left:4px solid #b26b00;background:#fff7e8;"
       "padding:.6rem .9rem;font-size:.9rem}.fill{background:#fff2a8}table{border-collapse:collapse}"
       "td,th{border:1px solid #ccc;padding:.3rem .5rem;text-align:left}@media print{.note{display:none}}")


def md_to_html(md, title):
    """Tiny markdown to HTML for the kit's own documents (headings, lists, bold, links, tables, paragraphs)."""
    out, para, in_ul, in_table = [], [], False, False

    def inline(s):
        s = html.escape(s, quote=True)
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+|mailto:[^)\s]+)\)", r'<a href="\2">\1</a>', s)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        s = re.sub(r"(\[[^\]<>\n]{1,80}\])(?!\()", r'<span class="fill">\1</span>', s)
        return s

    def flush():
        nonlocal para
        if para:
            out.append("<p>" + "<br>".join(inline(p) for p in para) + "</p>")
            para = []
    for line in md.splitlines():
        s = line.rstrip()
        if s.startswith("|"):
            flush()
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                continue
            if not in_table:
                out.append("<table>")
                in_table = True
                out.append("<tr>" + "".join(f"<th>{inline(c)}</th>" for c in cells) + "</tr>")
            else:
                out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in cells) + "</tr>")
            continue
        if in_table:
            out.append("</table>")
            in_table = False
        if s.startswith(("- ", "* ")):
            flush()
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append("<li>" + inline(s[2:]) + "</li>")
            continue
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if not s:
            flush()
            continue
        m = re.match(r"(#{1,3}) (.*)", s)
        if m:
            flush()
            n = len(m.group(1))
            out.append(f"<h{n}>{inline(m.group(2))}</h{n}>")
        elif s.startswith("> "):
            flush()
            out.append(f'<p class="note">{inline(s[2:])}</p>')
        else:
            para.append(s)
    flush()
    if in_ul:
        out.append("</ul>")
    if in_table:
        out.append("</table>")
    return ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" "
            "content=\"width=device-width,initial-scale=1\"><title>" + html.escape(title) + "</title><style>"
            + CSS + "</style></head><body>\n" + "\n".join(out) + "\n</body></html>\n")


def md_table(headers, rows):
    def c(x):
        return str(x).replace("|", "\\|").replace("\n", " ")
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(c(x) for x in r) + " |" for r in rows]
    return "\n".join(lines)


def write_text(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_keep_edits(path, text):
    """Write `text` to `path`, but never over a file the user already edited: if `path` exists with other
    content, write `<name>.new<ext>` next to it instead. Returns the path written."""
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as f:
            if f.read() == text:
                return path
        root, ext = os.path.splitext(path)
        path = root + ".new" + ext
    write_text(path, text)
    return path


def read_text_any(path):
    """Read a text file saved as UTF-8 or by Excel on Windows (cp1252). Returns (text, encoding)."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as e:
        raise InputError(f"Can't read {path}: " + ("it is a folder; pass the file inside it." if os.path.isdir(path)
                                                   else (e.strerror or str(e)) + "."))
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace"), "utf-16-le" if raw[0] == 0xff else "utf-16-be"
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace"), "utf-8"


def today_arg(s):
    if not s:
        return dt.date.today()
    d = parse_date(s)
    if not d:
        raise InputError(f"--today '{s}' is not a date (YYYY-MM-DD).")
    return d


__all__ = ["DISCLAIMER", "LAST_CHECKED", "LAWS", "HUMAN_REVIEW", "TEMPLATE", "InputError", "load_answers",
           "inventory", "laws_in_play", "reading", "parse_date", "add_days", "sub_business_days", "deadline",
           "read_ats", "fill", "brackets", "md_to_html", "md_table", "write_text", "place_code", "today_arg"]
