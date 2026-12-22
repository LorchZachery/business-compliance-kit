"""Debt collector contact limits: New York City's SHIELD Rule and the federal call limits. Shared by the scripts.

Sources, checked on CHECKED: 6 RCNY 5-77(b) as amended by the notice of adoption published 2026-02-26 (in effect
2027-01-01); 12 CFR 1006.14(b) (Regulation F). See references/rules.md. Python 3.9+ standard library only.
"""
import csv
import datetime as dt
import io
import re

CHECKED = "2026-12-22"
START = dt.date(2027, 1, 1)
WEEK = dt.timedelta(days=7)
NYC_MAX, OLD_NYC_MAX, FED_MAX = 3, 2, 7
FIELDS = ["time", "from", "channel", "collector", "account", "result", "flags", "note"]
CHANNELS = ["call", "voicemail", "text", "email", "social", "chat", "letter", "in-person"]
ELECTRONIC = {"text", "email", "social", "chat"}
RESULTS = ["", "no-answer", "talked", "voicemail", "replied", "not-connected", "blocked", "stop", "stop-channel"]
FLAGS = {"consent": "you gave written consent to this channel", "requested": "you asked them to contact you",
         "work": "work phone or email", "required": "legally required notice not about collecting",
         "court": "served or filed in a lawsuit", "consent-request": "only asked for permission to use email or text"}
DISCLAIMER = ("Not legal advice. This checks your log against the rules as read on %s. Whether something is a violation "
              "is for the agency or a court to decide." % CHECKED)

CHANNEL_WORDS = [("voicemail", "voicemail|vm|limited.content"), ("text", "text|txt|sms|mms|whatsapp"), ("email", "e-?mail"),
                 ("social", "social|facebook|instagram|messenger|linkedin"), ("chat", "chat"),
                 ("letter", "letter|mail|post|fedex|ups"), ("in-person", "person|visit|door"), ("call", "call|phone|dial")]
TIME_FORMATS = ["%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %I:%M %p",
                "%m/%d/%Y %I:%M %p",
                "%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %H:%M", "%m/%d/%Y %H:%M:%S", "%m/%d/%y %I:%M %p", "%m/%d/%y %H:%M",
                "%b %d, %Y %I:%M %p", "%B %d, %Y %I:%M %p", "%b %d, %Y %I:%M:%S %p", "%d %b %Y %H:%M", "%d-%b-%Y %H:%M"]
# written without a colon or comma, as people type them
TIME_FORMATS += ["%b %d %Y %I:%M %p", "%B %d %Y %I:%M %p", "%Y-%m-%d %I %p", "%m/%d/%Y %I %p",
                 "%m/%d/%y %I %p", "%b %d, %Y %I %p", "%b %d %Y %I %p"]
DATE_FORMATS = ["%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%b %d %Y"]


def eastern(utc):
    """Naive UTC datetime to naive US Eastern time (second Sunday of March to first Sunday of November is EDT)."""
    def sunday(month, nth):
        first = dt.datetime(utc.year, month, 1)
        return first + dt.timedelta(days=(6 - first.weekday()) % 7 + 7 * (nth - 1))
    summer = sunday(3, 2) + dt.timedelta(hours=7) <= utc < sunday(11, 1) + dt.timedelta(hours=6)
    return utc - dt.timedelta(hours=4 if summer else 5)


def parse_time(s):
    """(Eastern datetime, has a time of day). A time with a UTC offset is converted. Raises ValueError."""
    raw = (s or "").strip()
    if re.fullmatch(r"1\d{12}", raw):  # Android call log export, milliseconds since 1970
        return eastern(dt.datetime(1970, 1, 1) + dt.timedelta(seconds=int(raw) // 1000)), True
    m = re.fullmatch(r"(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d)(?::\d\d(?:\.\d+)?)?\s?(?:(Z|UTC)|([+-])(\d\d):?(\d\d))", raw)
    if m:
        t = dt.datetime.strptime(m.group(1) + " " + m.group(2), "%Y-%m-%d %H:%M")
        if m.group(4):
            t -= (1 if m.group(4) == "+" else -1) * dt.timedelta(hours=int(m.group(5)), minutes=int(m.group(6)))
        return eastern(t), True
    s = re.sub(r"\s+", " ", (s or "").replace("\u202f", " ").replace(" at ", " ").strip())
    s = re.sub(r"(?i)(?<![a-z])([ap])\.?m\.?$", lambda m: m.group(1).upper() + "M", s)
    s = re.sub(r"(?i)^(mon|tue|wed|thu|fri|sat|sun)[a-z]*,? ", "", s)
    s = re.sub(r"(\d)([AP]M)$", r"\1 \2", s)
    for f in TIME_FORMATS:
        try:
            return dt.datetime.strptime(s, f), True
        except ValueError:
            pass
    for f in DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, f), False
        except ValueError:
            pass
    raise ValueError("can't read time %r; use YYYY-MM-DD HH:MM" % s)


def channel_of(s):
    s = (s or "").strip().lower()
    if s in CHANNELS:
        return s
    return next((c for c, pat in CHANNEL_WORDS if re.search(r"\b(%s)" % pat, s)), None)


RESULT_WORDS = [(None, r"do not (?:contact|call)|\bdnc\b|wrong"),  # a person has to read these
                ("no-answer", r"\bno contact|not contacted|unable|not reached|never|didn.?t"),
                ("not-connected", r"busy|fail|disconnect|not.connected|invalid|bounced|undeliver|out of service"),
                ("no-answer", r"no.?answer|unanswered|miss|reject|declin|not answered|abandon"),
                ("voicemail", r"voice.?mail|\bvm\b|message|machine"), ("blocked", r"block"),
                ("talked", r"contact|answered|spoke|talk|connected|promise|conversation|\brpc\b"),
                ("replied", r"repl")]
HEADERS = {"time", "date", "date time", "datetime", "date/time", "timestamp", "call date", "start time", "from", "to", "number",
           "phone number", "phone", "caller", "channel", "type", "call type", "direction", "duration", "disposition", "account",
           "account number", "collector", "result", "status", "minutes", "min"}


def result_of(s):
    """One of RESULTS from a dialer's or a person's words; None if it can't be read."""
    s = (s or "").strip().lower()
    s = re.sub(r"[\s_]+", " ", s)
    slug = s.replace(" ", "-")
    return slug if slug in RESULTS else next((r for r, pat in RESULT_WORDS if re.search(pat, s)), None)


def pick(row, names):
    return next((row[n] for n in names if row.get(n)), "")


def when_of(row):
    """The time cell, or separate date and time cells joined."""
    if row.get("date") and row.get("time") and not re.search(r"\d{4}|/", row["time"]):
        return row["date"] + " " + row["time"]
    return pick(row, ["time", "date time", "datetime", "date/time", "timestamp", "call date", "start time", "date"])


def account_of(row):
    return pick(row, ["account", "account number", "account #", "account id", "acct", "acct #", "account no"])


def read_csv(path):
    """[(line number, {header: cell})]. Skips title lines above the headers."""
    with open(path, "rb") as fh:
        raw = fh.read()
    try:
        text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")
    head = "\n".join(text.split("\n")[:10])
    reader = csv.reader(io.StringIO(text), delimiter=max("\t;,", key=head.count))
    rows = [(reader.line_num, r) for r in reader if any(c.strip() for c in r)]
    if not rows:
        return []
    clean = lambda h: re.sub(r"\s+", " ", h.replace("_", " ").strip().lower())  # noqa: E731
    top = max(range(min(10, len(rows))), key=lambda i: (sum(clean(c) in HEADERS for c in rows[i][1]), -i))
    headers = [clean(h) for h in rows[top][1]]
    return [(n, dict(zip(headers, (c.strip() for c in r)))) for n, r in rows[top + 1:]]


def load_log(path):
    """(contacts sorted by time, problems). A row the script can't read is reported, never dropped silently."""
    out, problems = [], []
    for n, r in read_csv(path):
        if not any(r.values()):
            continue
        try:
            when, timed = parse_time(when_of(r))
        except ValueError as e:
            problems.append("line %d: %s" % (n, e))
            continue
        ch = channel_of(r.get("channel"))
        who = {"collector": "them", "agency": "them", "i": "me", "myself": "me"}.get(*[(r.get("from") or "them").lower()] * 2)
        result = result_of(r.get("result"))
        if ch is None or who not in ("them", "me") or result is None:
            problems.append("line %d: check channel %r, from %r (them or me) and result %r" %
                            (n, r.get("channel"), r.get("from"), r.get("result")))
            continue
        flags = {f for f in re.split(r"[\s;,|]+", (r.get("flags") or "").lower()) if f}
        for f in sorted(flags - set(FLAGS)):
            problems.append("line %d: flag %r isn't one I know, so it was ignored" % (n, f))
        out.append({"line": n, "time": when, "timed": timed, "from": who, "channel": ch, "result": result,
                    "collector": r.get("collector") or "(collector not named)", "account": account_of(r),
                    "flags": flags & set(FLAGS), "note": r.get("note") or ""})
    out.sort(key=lambda c: (c["time"], c["line"]))
    return out, problems


UNSURE = ("not-connected", "blocked")


def excluded(c, previous):
    """Why New York City doesn't count this contact toward the limit, or None. previous: the contact before it."""
    if c["channel"] == "letter":
        return "mailed or delivered letter (D)(I)"
    if c["result"] == "not-connected":
        return "didn't connect or bounced (D)(V)"
    if c["result"] == "blocked":
        return "your phone blocked it, so it may not have connected (D)(V)"
    if "requested" in c["flags"]:
        return "first reply to your request (D)(III)"
    if previous and previous["from"] == "me" and previous["channel"] == c["channel"] and c["channel"] in ("chat", "email"):
        return "first reply to your %s (D)(III)-(IV)" % c["channel"]
    if "consent-request" in c["flags"]:
        return "one message asking for consent (D)(VI)"
    if "required" in c["flags"]:
        return "legally required, not about collecting (D)(VII)"
    if "court" in c["flags"]:
        return "part of a lawsuit (D)(VIII)"
    return None


def stamp(c):
    return c["time"].strftime("%Y-%m-%d %H:%M" if c["timed"] else "%Y-%m-%d")


def finding(severity, rule, law, text, contacts):
    return {"severity": severity, "rule": rule, "law": law, "text": text, "lines": [c["line"] for c in contacts],
            "times": [stamp(c) for c in contacts]}


def responded(c):
    return c["result"] in ("talked", "replied") or (c["from"] == "me" and c["result"] not in ("no-answer", "not-connected", "blocked"))


def contacted_after_stop(c, stop):
    """Same or next day, or a call that may not have connected: too soon or too unsure to call a violation."""
    return "check" if (c["time"].date() - stop["time"].date()).days <= 1 or c["result"] in UNSURE else "possible violation"


def check_nyc(log):
    """Findings, windows and exclusions for one account."""
    out, windows, skipped, counted = [], [], [], []
    prev, asked_consent = None, False
    for c in log:
        if c["from"] == "them":
            why = excluded(c, prev)
            if why and "consent-request" in c["flags"] and "(D)(VI)" in why:
                why, asked_consent = (None if asked_consent else why), True  # only one is free
            if why:
                skipped.append({"time": stamp(c), "why": why, "line": c["line"]})
            else:
                counted.append(c)
        prev = c

    # The seven-day period starts on the date of the first contact: (b)(1)(iii)(C)
    for law_start, law_end, limit in ((dt.date.min, START, OLD_NYC_MAX), (START, dt.date.max, NYC_MAX)):
        todo = [c for c in counted if law_start <= c["time"].date() < law_end]
        new_rule = limit == NYC_MAX
        flagged = set()
        while todo:
            first = todo[0]["time"].date()
            group = [c for c in todo if c["time"].date() < first + WEEK]
            todo = todo[len(group):]
            reply = None
            for c in log:
                if responded(c) and first <= c["time"].date() < first + WEEK and c["time"] >= group[0]["time"]:
                    reply = c
                    break
            late = [c for c in group if reply and (c["time"], c["line"]) > (reply["time"], reply["line"])]
            windows.append({"start": first, "end": first + WEEK - dt.timedelta(days=1), "count": len(group),
                            "limit": limit, "responded": stamp(reply) if reply else None})
            if len(group) > limit:
                flagged.update(id(c) for c in group)
                if new_rule:
                    out.append(finding("possible violation", "more than 3 contacts in 7 days", "6 RCNY 5-77(b)(1)(iii)(A)(1)",
                                       "%d contacts from %s to %s. The limit is 3, on all channels together." %
                                       (len(group), first, windows[-1]["end"]), group))
                else:
                    out.append(finding("check", "more than 2 contacts in 7 days (rule before 2027)", "former 6 RCNY 5-77(b)(1)(iv)",
                                       "%d contacts from %s to %s. The rule before January 1, 2027 assumed more than 2 a week was "
                                       "too many." % (len(group), first, windows[-1]["end"]), group))
            if late and new_rule:
                flagged.update(id(c) for c in late)
                how = {"talked": "you talked with them", "replied": "you replied"}.get(reply["result"], "you contacted them")
                out.append(finding("possible violation", "contact after you responded", "6 RCNY 5-77(b)(1)(iii)(A)(2)",
                                   "%d more contact%s in the same 7 days after %s on %s." %
                                   (len(late), "" if len(late) == 1 else "s", how, stamp(reply)), late))
        if new_rule:
            new = [c for c in counted if c["time"].date() >= START]
            for i in range(len(new) - NYC_MAX):
                run = new[i:i + NYC_MAX + 1]
                if run[-1]["time"].date() - run[0]["time"].date() < WEEK and not any(id(c) in flagged for c in run):
                    out.append(finding("check", "4 contacts in 7 days across two counting periods", "6 RCNY 5-77(b)(1)(iii)(C)",
                                       "%s to %s has 4 contacts, but the rule counts from the first contact of each period, so "
                                       "they fall in two periods." % (stamp(run[0]), stamp(run[-1])), run))
                    flagged.update(id(c) for c in run)

    # The rule doesn't say how a period that began in 2026 is counted
    for w in windows:
        over = [c for c in counted if START <= c["time"].date() <= w["end"]]
        if w["start"] < START and over and (w["responded"] or w["count"] + len(over) > NYC_MAX):
            out.append(finding("check", "seven days that cross January 1, 2027", "6 RCNY 5-77(b)(1)(iii)",
                               "%d contact%s in 2027, in seven days that began on %s. The rule doesn't say whether contacts or "
                               "replies from 2026 count, so ask DCWP." % (len(over), "" if len(over) == 1 else "s", w["start"]), over))

    stop, stopped_channels, written = None, {}, 0
    for c in log:
        if c["from"] == "me":
            if c["result"] == "stop":
                stop = c
            elif c["result"] == "stop-channel":
                stopped_channels[c["channel"]] = c
            continue
        if c["time"].date() < START or {"required", "court"} & c["flags"]:
            continue
        if c["timed"] and c["channel"] != "letter" and c["result"] != "not-connected" \
                and not (8 <= c["time"].hour < 21) and "requested" not in c["flags"]:
            out.append(finding("check" if c["result"] == "blocked" else "possible violation", "contact outside 8 a.m. to 9 p.m.", "6 RCNY 5-77(b)(1)(i)",
                               "%s at %s Eastern." % (c["channel"].capitalize(), c["time"].strftime("%H:%M")), [c]))
        elif c["timed"] and (c["time"].hour, c["time"].minute) == (8, 0) and c["channel"] != "letter" \
                and c["result"] != "not-connected":
            out.append(finding("check", "contact at exactly 8 a.m.", "6 RCNY 5-77(b)(1)(i)",
                               "The rule allows contact after 8 a.m. The log shows 08:00, without seconds.", [c]))
        if stop and "requested" not in c["flags"]:
            one_ok = c["channel"] in ELECTRONIC | {"letter"} and written == 0
            written += c["channel"] in ELECTRONIC | {"letter"}
            out.append(finding("check" if one_ok else contacted_after_stop(c, stop), "contact after you told them to stop",
                               "6 RCNY 5-77(b)(4)", "%s after your stop request on %s. They get a reasonable time to act on it%s." % (
                                   c["channel"].capitalize(), stamp(stop), ", and may send one written notice that they are "
                                   "ending efforts or plan a specific legal step" if one_ok else ""), [c]))
        elif c["channel"] in stopped_channels and "requested" not in c["flags"]:
            out.append(finding(contacted_after_stop(c, stopped_channels[c["channel"]]), "used a channel you told them not to use", "6 RCNY 5-77(b)(8)",
                               "%s after you opted out of it on %s." % (c["channel"].capitalize(), stamp(stopped_channels[c["channel"]])), [c]))
        if "work" in c["flags"] and "consent" not in c["flags"]:
            out.append(finding("possible violation", "work phone or email without written consent", "6 RCNY 5-77(b)(6)",
                               "Applies if they knew or should have known your employer provides it.", [c]))
        if c["channel"] in ELECTRONIC and not c["flags"] & {"consent", "consent-request", "requested"}:
            used = [m for m in log if m["from"] == "me" and m["channel"] == c["channel"] and m["time"] <= c["time"]
                    and (c["time"] - m["time"]).days <= 60]
            if not used:
                out.append(finding("check", "electronic message without logged consent", "6 RCNY 5-77(b)(5), (7)",
                                   "%s. They need your written consent, or your own use of that address or number with them in the "
                                   "last 60 days. An original creditor can rely on consent you gave earlier." % c["channel"].capitalize(), [c]))
    return out, windows, skipped


def federal_calls(log):
    """The calls Regulation F counts."""
    return [c for c in log if c["from"] == "them" and c["channel"] in ("call", "voicemail")
            and c["result"] not in UNSURE and not c["flags"] & {"requested", "consent"}]


def check_federal(log):
    """12 CFR 1006.14(b): phone calls only, per debt."""
    calls = federal_calls(log)
    out, i = [], 0
    while i < len(calls):
        run = [c for c in calls[i:] if c["time"].date() - calls[i]["time"].date() < WEEK]
        if len(run) > FED_MAX:
            out.append(finding("possible violation", "more than 7 calls in 7 days (federal)", "12 CFR 1006.14(b)(2)(i)(A)",
                               "%d calls from %s to %s. Over 7 is presumed to be harassment." %
                               (len(run), stamp(run[0]), stamp(run[-1])), run))
            i += len(run)
        else:
            i += 1
    done = set()
    for t in log:
        if t["result"] != "talked" or t["channel"] not in ("call", "voicemail"):
            continue
        late = [c for c in calls if c["time"] > t["time"] and c["time"].date() - t["time"].date() < WEEK and c["line"] not in done]
        if late:
            done.update(c["line"] for c in late)
            out.append(finding("possible violation", "call within 7 days of a phone conversation (federal)",
                               "12 CFR 1006.14(b)(2)(i)(B)", "%d call%s after you talked on %s. The day you talked is day 1." %
                               (len(late), "" if len(late) == 1 else "s", stamp(t)), late))
    return out


def check_federal_stop(log):
    """Contact after a stop request, outside New York City: 15 U.S.C. 1692c(c)."""
    stop = next((c for c in log if c["from"] == "me" and c["result"] == "stop"), None)
    late = [c for c in log if stop and c["from"] == "them" and c["time"] > stop["time"]
            and not c["flags"] & {"requested", "required", "court"}]
    if not late:
        return []
    written = stop["channel"] not in ("call", "voicemail", "in-person")
    return [finding("check", "contact after you told them to stop (federal)", "15 U.S.C. 1692c(c)",
                    "%d contact%s after your stop request on %s. Federal law requires a collector to stop after it gets a written "
                    "request%s. It may still send a notice that it is ending efforts or plans a specific legal step." %
                    (len(late), "" if len(late) == 1 else "s", stamp(stop), "" if written else "; yours was spoken, so send one in writing"), late)]


def next_call(log, day):
    """First date from `day` on which one more call stays within the federal limits."""
    calls = [c["time"].date() for c in federal_calls(log)]
    talks = [c["time"].date() for c in log if c["result"] == "talked" and c["channel"] in ("call", "voicemail")]
    while any(t <= day < t + WEEK for t in talks) or sum(d <= day < d + WEEK for d in calls) >= FED_MAX:
        day += dt.timedelta(days=1)
    return day


def same_name(s):
    """ABC Recovery, abc recovery and ABC Recovery Inc. are one collector."""
    s = re.sub(r"[^\w\s&]", "", s.lower()).strip()
    return re.sub(r"\s+(inc|llc|corp|corporation|co|company|ltd|lp|llp)$", "", re.sub(r"\s+", " ", s))


def analyze(log, nyc=True, original_creditor=False, as_of=None):
    """One result per collector and account."""
    groups = {}
    for c in log:
        groups.setdefault((same_name(c["collector"]), c["account"].lower()), []).append(c)
    # A stop with no account number covers every account that collector has
    mixed = set()
    for (name, account), g in list(groups.items()):
        named = [k for k in groups if k[0] == name and k[1]]
        if account or not named:
            continue
        everywhere = [c for c in g if c["from"] == "me" and c["result"] in ("stop", "stop-channel")]
        for k in named:
            groups[k] = sorted(groups[k] + everywhere, key=lambda c: (c["time"], c["line"]))
        if any(c["from"] == "them" for c in g):
            mixed.add((name, ""))
        else:
            del groups[(name, "")]
    results = []
    for key, g in groups.items():
        found, windows, skipped = check_nyc(g) if nyc else ([], [], [])
        if not original_creditor:
            found += check_federal(g) + ([] if nyc else check_federal_stop(g))
        if key in mixed:
            theirs = [c for c in g if c["from"] == "them"]
            found.append(finding("check", "contacts with no account number", "6 RCNY 5-77(b)(1)(iii)(B)" if nyc else "12 CFR 1006.14(b)(4)",
                                 "This collector also has contacts under a named account. The limits count each account "
                                 "separately, so add the account to these rows if you know it.", theirs))
        found.sort(key=lambda f: (f["severity"] != "possible violation", f["times"][0]))
        r = {"collector": g[0]["collector"], "account": next((c["account"] for c in g if c["account"]), ""), "contacts": sum(c["from"] == "them" for c in g),
             "first": stamp(g[0]), "last": stamp(g[-1]), "findings": found,
             "windows": [dict(w, start=str(w["start"]), end=str(w["end"])) for w in windows], "not_counted": skipped}
        if as_of:
            day = as_of
            # A period that began in 2026 is treated as still running, which is the safe reading
            for w in windows:
                if w["start"] <= day <= w["end"] and (w["responded"] or w["count"] >= w["limit"]):
                    day = w["end"] + dt.timedelta(days=1)
            stopped = next((stamp(c) for c in g if c["from"] == "me" and c["result"] == "stop"), None)
            r["next_contact"] = "none, stop request on " + stopped if stopped else str(day)
            r["next_call"] = r["next_contact"] if stopped or original_creditor else str(next_call(g, day))
            r["opted_out"] = sorted({c["channel"] for c in g if c["from"] == "me" and c["result"] == "stop-channel"})
        results.append(r)
    return results
