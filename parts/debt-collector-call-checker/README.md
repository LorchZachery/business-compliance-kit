# Debt Collector Call Checker: NYC SHIELD Rule and Federal Call Limits

**[Guide and FAQ on lorchlabs.com](https://lorchlabs.com/skills/debt-collector-call-checker)**

Debt Collector Call Checker is a free agent skill for Claude, ChatGPT, Codex and other AI agents. It checks a log of calls, voicemails, texts and emails from a debt collector against New York City's new contact limits and the federal ones, and drafts a complaint if they were broken. Businesses that collect can check their own logs with it.

> **Not legal advice.** The rules are as read on the date in [rules.md](skills/debt-collector-call-checker/references/rules.md).

Works with **Claude Code, Claude.ai, ChatGPT, OpenAI Codex, Cursor, GitHub Copilot, Gemini CLI** and any agent that supports the open [Agent Skills](https://agentskills.io) format. The scripts are plain Python 3.9+ with no dependencies and work offline.

## Questions it answers

### How many times can a debt collector contact me?
In New York City, from **January 1, 2027**: three times per account in seven days, counting calls, voicemails, texts and emails together, and not again in that period once you respond. Everywhere in the US, more than seven calls in seven days about one debt is presumed to be harassment.

### Does a missed call count?
Yes. Attempts and voicemails count. Letters, contacts you start and calls that never connect don't.

### Can a debt collector text or email me?
In New York City they need your written consent, or your own recent use of that address or number with them. You can take consent back.

### How do I make them stop?
Tell them, and keep a record. The skill drafts the letter. Stopping contact doesn't erase the debt, so never ignore court papers.

### Does the rule cover my business?
It can, if you regularly collect overdue consumer accounts from New York City residents, even your own. `contact_log.py report --as-of` shows the next allowed date for each account.

## Install

```bash
npx skills add LorchZachery/business-compliance-kit --skill debt-collector-call-checker
```

## Scripts

| Script | What it does |
|---|---|
| `contact_log.py` | Adds contacts, imports a phone or dialer export, checks the limits. |
| `draft_complaint.py` | Complaint text for New York City or the CFPB, and a letter to the collector. |

## License

[MIT](LICENSE)

<sub>Made by Lorch Labs LLC · [lorchlabs.com](https://lorchlabs.com) · [admin@lorchlabs.com](mailto:admin@lorchlabs.com)</sub>
