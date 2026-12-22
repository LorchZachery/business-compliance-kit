---
name: ai-hiring-notice-kit
description: AI hiring compliance kit for employers using AI or automated tools to screen, score, rank or reject job applicants or decide promotions. Checks each tool against the new rules (Colorado SB 26-189 and its AG rules from January 1 2027, California CCPA automated decisionmaking rules, Illinois HB 3773 and AI Video Interview Act, NYC Local Law 144, Delaware, Maryland), then writes the documents they ask for (Colorado point-of-interaction notice, California pre-use notice and opt-out, Illinois AI notice, NYC AEDT notice, video interview consent, plus the 30-day Colorado rejection letters (adverse outcome disclosures) for every rejected applicant in an ATS export, a rights page and a deadline tracker for information, data and human review requests). Use when someone asks what the Colorado AI Act or SB 189 requires employers to do, needs an AI hiring disclosure or notice, has to explain a rejection an AI tool played a part in, or asks if an ATS match score is covered. Drafts for counsel; not legal advice.
license: MIT
compatibility: Python 3.9+ standard library only. Works offline on the user's own files; no account, no upload.
metadata:
  author: Lorch Labs LLC
  version: "1.0.1"
---

# AI Hiring Notice Kit

Employers that let software score, rank, filter or reject applicants now owe notices, rejection explanations and
request handling under several state and city rules, most starting **January 1, 2027**. The rules are newer than
your training data. **Don't answer from memory and don't write these documents freehand**: run the scripts, which
hold the rules as checked against primary sources (`references/laws.md`, dated), and report what they print.

## Ground rules (always)

- **Not legal advice.** Say so once, plainly, and that everything is a draft for the employer's lawyer. Never tell
  the user they comply, are exempt, or are not covered. Report the script's reading ("likely covered", "possibly
  covered", "likely not covered", "check") as a reading of the rule's words, and say what would change it.
- **Never invent facts.** The answers file is the user's. Ask; don't guess what a tool outputs, who reviews it,
  or where applicants live. Leave `[brackets]` for what they don't know.
- **Never write a rejection reason for them.** Reasons come from `--reason` or the ATS export's rejection-reason
  column. If there is none, the letter keeps a bracket; tell the user which letters still need one.
- **Dates come from the scripts** (`deadlines.py`, `adverse_letters.py`). Don't add days in your head.
- **Rules can change.** If today is well past the "checked" date in `references/laws.md`, tell the user to confirm
  nothing changed (the Colorado AG page, CPPA, IDHR) before relying on it.

## Workflow

Scripts are in `scripts/`. Every script takes `--help` and `--json`. On Windows, use `py` (or `python`) if `python3` isn't found.

1. **Answers file.** `python3 scripts/check_tools.py --template > answers.json`, then fill it in with the user using
   the questions in `references/answers-format.md`: where applicants and employees live, every tool (including
   the ATS's built-in AI match score, assessments, video interviews, background screening, and ChatGPT/Claude used
   to read resumes), what each produces, and who reviews it.
2. **Check.** `python3 scripts/check_tools.py answers.json [--ats candidates.csv]`. Walk through each tool's
   reading per law, the reasons, and its to-do list. With `--ats` it also counts applicants by place, lists
   score/match columns, and flags places missing from `hires_in`. Read out the warnings.
3. **Kit.** With the user's go-ahead: `python3 scripts/make_kit.py answers.json --output ai-hiring-kit`. It writes
   only what the laws in play need: notices (markdown and HTML), a rights and requests page, the request-handling
   procedure with every deadline, vendor questions, a human review record template, and blank request and
   decision logs. Name the files, what each is for, and the brackets still to fill (the script lists them).
4. **Rejections.** For Colorado decisions a covered tool influenced, write the 30-day adverse outcome disclosures:
   - one person: `python3 scripts/adverse_letters.py answers.json --tool "Match Score" --person "Ana Ruiz" --decided 2027-01-12 --role "Dental Hygienist" --reason "<their words>"`
   - a whole ATS export: `python3 scripts/adverse_letters.py answers.json --ats candidates.csv --tool "Match Score" --today YYYY-MM-DD`
   It writes one letter per rejected Colorado applicant (`--places CO,unknown` to include rows without a location),
   flags overdue ones, and adds the decisions to the kit's `ai-hiring-kit/logs/decisions-log.csv` (or `--log PATH`; existing rows are never overwritten, and re-running doesn't add duplicates). Only employer rejections count: declined offers, withdrawals,
   hires and "not rejected" rows are skipped, and archived rows with no archive reason are listed for the user to
   check. Decisions before 2027-01-01 are skipped (Colorado covers decisions on or after it). Add
   `--automatic-denial` or `--incomplete` only when the user says those caused the outcome (Colorado requires
   saying so); never assume a knockout tool decided alone. Give the send-by dates.
5. **Track.** `python3 scripts/deadlines.py ai-hiring-kit/logs/requests-log.csv ai-hiring-kit/logs/decisions-log.csv --today YYYY-MM-DD` lists
   every open request and unsent disclosure by due date (exit code 1 when something is overdue). For one request:
   `--type human_review --law CO --received 2027-01-05`. NYC notice lead time: `--type notice --law NYC
   --received <planned first-use date>` gives the latest date to notify candidates.
6. **Say what isn't done.** The kit doesn't do NYC's independent bias audit or California's risk assessment,
   doesn't publish anything, and doesn't keep records over time; the user must post the notices, set up the request
   form and inbox, and send the letters. It writes no Delaware adverse action notice yet (only the procedure), and
   it writes English only: if `languages` lists others, the notices need translating.

## What the rules ask (summary; details and sources in references/laws.md)

| Law | Reaches | Key duties |
|---|---|---|
| Colorado SB 26-189 + 4 CCR 904-6 (2027-01-01) | Colorado residents | Notice before use; adverse outcome disclosure within 30 days; info requests 15 days; data access/correction 45; human review confirm 10, finish 45; records 3 years |
| California CCPA ADMT rules (2027-01-01) | CA residents, CCPA businesses, tools deciding without qualifying human involvement | Pre-use Notice; opt-out or appeal/hiring exception; access requests; risk assessment |
| Illinois HB 3773 (2026-01-01) | Illinois applicants and employees | Notice of AI use (detailed rules withdrawn); no discriminatory effect; no ZIP-code proxies |
| Illinois AI Video Interview Act | Illinois-based jobs | Notice, explanation and consent before AI-analyzed video interviews; delete within 30 days on request |
| NYC Local Law 144 | NYC residents | Bias audit within a year; notice 10 business days before use; data info within 30 days |
| Delaware DPDPA amendments (2027-01-01) | Delaware residents, non-FCRA vendor reports | Adverse action notice, data relied on, human review |
| Maryland | Maryland interviews | Signed waiver before facial recognition |

Colorado's presumption matters most: a score, rank, recommendation or classification that the decision maker sees,
that screens applicants, or that decides alone is presumed to materially influence the decision. A human glancing
at the score doesn't rebut it; documented independent review can. Tools that only summarize, draft, schedule or
route are excluded.

## Inputs

- **Answers file**: JSON, see `references/answers-format.md`.
- **ATS export**: CSV or TSV (comma, semicolon or tab) from Greenhouse, Lever, Workable, BambooHR and others.
  Recognizes name or first/last, email, job, status/stage, rejection reason, rejected/decision date, location or
  state, and score/match columns. Rows count as rejected when the status says rejected, declined, archived,
  disqualified or not selected. Excel files: export as CSV first.

## Troubleshooting

- "Couldn't find a name or email column": show the user the columns it printed and ask which is which; rename
  headers in a copy.
- Applicants with no location: Colorado reaches Colorado residents; ask the user how they know where people live,
  or include them with `--places CO,unknown` and say so.
- Video interviews or facial recognition: Illinois and Maryland go by where the **job** is based. Set
  `employer.jobs_in`; without it those readings stay "possibly covered".
- "decision date comes from the 'Last activity' column": that date can move after the decision, so deadlines
  may be late. Ask for an export with a rejection-date column, or check the dates with the user.
- Re-running `make_kit.py` keeps existing logs; it only rewrites the documents.
- A tool the user isn't sure about: run the check both ways (`human_review` glance vs independent) and show the
  difference.
