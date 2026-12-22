---
name: debt-collector-call-checker
description: Check whether a debt collector contacted someone too often, using New York City's SHIELD Rule (6 RCNY 5-77, from January 1 2027, three contacts per account in seven days on all channels together, none after the person responds) and the federal call limits (Regulation F, seven calls in seven days). Logs calls, voicemails, texts and emails, imports a phone call log, leaves out contacts that don't count, flags calls outside 8 a.m. to 9 p.m., contact after a stop request and messages without consent, and drafts a complaint to the city or the CFPB and a letter to the collector. Use when someone says a debt collector keeps calling or texting, asks how many times a collector can call, asks about debt collector harassment, wants to stop collection calls or complain about a collector, or asks what the NYC SHIELD Rule requires. Also for a business or collection agency checking its own contact log and the next date it may contact an account. Not legal advice.
license: MIT
compatibility: Python 3.9+ standard library only. Works offline; no account, no upload.
metadata:
  author: Lorch Labs LLC
  version: "1.0.1"
---

# Debt Collector Call Checker

New York City's SHIELD Rule starts **January 1, 2027**. It limits a debt collector to **three contacts per account in
seven days**, counting calls, voicemails, texts, emails and social messages together, and **no more in that period once
the person responds**. It is newer than your training data, and its counting rules are easy to get wrong. **Don't answer
from memory or count by hand**: run the scripts and report what they print. Rules and sources: `references/rules.md`.

## Ground rules

- **Not legal advice.** Say so once. Findings are "possible violations", or "check" when a fact is missing.
- **Ask where the person lives.** The city rule protects people living in New York City. Everyone in the US has the
  federal limits, which cover phone calls only and generally outside collectors, not the original creditor.
- **Never invent a contact, time or quote.** Everything comes from the user's log, call history or messages.
- **Never tell anyone to ignore court papers.** Stopping contact doesn't erase the debt or stop a lawsuit.
- If they may be sued, or money was taken, point them to a lawyer or free legal aid (in New York City, call 311).

## Workflow

Scripts are in `scripts/`; each takes `--help`, and the report and draft take `--json`. On Windows use `py` if `python3` isn't found.

1. **Get the contacts into a log.**
   - Phone export (CSV): `python3 scripts/contact_log.py import calls.csv --collector "ABC Recovery" --number 800-555-0100`.
     Repeat `--number` for each number they call from. Only those numbers are read. Read out every
     "Check" line it prints and fix those rows in the log first.
   - Screenshots or notes: add each one.
     `python3 scripts/contact_log.py add --collector "ABC Recovery" --channel call --at "2027-01-05 09:10" --result no-answer`
   - What the person did counts too: `--from me --channel call --result talked`, `--from me --channel email --result stop`
     (stop everything), `--result stop-channel` (stop using that channel).
   - Results: no-answer, talked, voicemail, replied, not-connected, blocked. Flags: `requested` (they asked for this
     contact), `consent`, `work`, `required`, `court`, `consent-request`.
   - A missed call and the voicemail it left are one contact: log it once, as voicemail.
   - Different debts need different `--account` values, because the limit is per account. If one debt has an account number,
     put it on all of that debt's rows. A stop request with no account covers every account of that collector.
   - Importing the same file again adds only new calls.
2. **Check it.** `python3 scripts/contact_log.py report collector-log.csv --nyc yes`
   Add `--original-creditor yes` if it is the company first owed the money. Read out the findings, what wasn't counted
   and why, and any rows it couldn't read. Exit code 1 means it found a possible violation.
3. **Complain or stop the contact**, only if they want to:
   `python3 scripts/draft_complaint.py collector-log.csv --collector "ABC Recovery" --nyc yes --letter limit`
   (`--letter stop` asks them to stop all contact). Tell the user which `[brackets]` to fill. You don't send anything.

**A business checking itself:** put its dialer or CRM export in the log columns (`time, from, channel, collector, account,
result, flags, note`; `from` is `them` for the business's own contacts), or use `import --kept-by collector`. Then
`report FILE --nyc yes --as-of YYYY-MM-DD` shows the next allowed date for a message and for a call on every account.
Any business that regularly collects its own overdue consumer accounts can be covered, not only agencies.

## The limits

| Rule | New York City, from January 1, 2027 | Federal |
|---|---|---|
| How often | 3 in 7 days per account, all channels | Over 7 calls in 7 days per debt is presumed harassment |
| After a response | None for the rest of that 7-day period | No call within 7 days of a phone conversation |
| Seven days | Start on the date of the first contact | Any 7 days in a row |
| Hours | After 8 a.m. and before 9 p.m. Eastern | Not checked by this skill |
| Not counted | Letters, contacts the person starts, first reply to a request, undelivered, lawsuit papers | Calls that didn't connect, calls made with consent |

The scripts treat a phone conversation as a response under the city rule. That is our reading; the rule says "responded".

## Troubleshooting

- "can't read time": use `YYYY-MM-DD HH:MM` in Eastern Time (a time with a UTC offset is converted). A date alone works, but the hours check is skipped.
- A row marked "check": ask the user the missing fact (written consent, whether it is a work number), add the flag, run again.
- Contacts before January 1, 2027 are checked against the city's older rule (more than two in seven days).
