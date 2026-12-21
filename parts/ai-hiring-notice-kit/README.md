# AI Hiring Notice Kit: Colorado SB 26-189, California ADMT, Illinois and NYC AI Hiring Notices and Rejection Letters

An open-source **AI agent skill** for Claude, ChatGPT, Codex and other agents, for employers that use AI in hiring: AI or automated tools that screen, score, rank or reject job applicants. Tell your AI assistant which tools you use and where your applicants live, and it checks each tool against the new rules, most of which start **January 1, 2027**, then writes the notices, the 30-day Colorado rejection letters for every rejected applicant in your ATS export, a rights and requests page, and a deadline tracker.

The rules are newer than most AI models, and the details matter (15, 30, 45 and 10-day clocks, what a rejection letter must say about the tool's role, when a human in the loop counts). This skill gives the assistant **the rules as checked against the primary sources** and **tested Python scripts** that do the reading and the date math, so it doesn't improvise them.

> **Not legal advice.** The kit drafts documents and summarizes what the rules say as of the date in [laws.md](skills/ai-hiring-notice-kit/references/laws.md). It never tells you that you comply or are exempt. Have an employment lawyer review everything before you use it.

Works with **Claude Code, Claude.ai, ChatGPT, OpenAI Codex, Cursor, GitHub Copilot, Gemini CLI** and any agent that supports the open [Agent Skills](https://agentskills.io) format. The scripts are plain Python 3.9+ with no dependencies, and work offline on your own files.

**Guide and FAQ:** [lorchlabs.com/skills/ai-hiring-notice-kit](https://lorchlabs.com/skills/ai-hiring-notice-kit)

## Questions it answers

### What does the Colorado AI Act (SB 26-189) require of employers?
From January 1, 2027, if a tool's score, ranking, recommendation or classification materially influences a hiring, promotion, pay or firing decision about a Colorado resident, you must give notice before using it, send a plain-language **adverse outcome disclosure within 30 days** of a rejection the tool influenced, answer requests for more information in 15 days, handle data access and correction in 45, offer meaningful human review (confirm in 10 days, finish in 45), and keep records 3 years. The Attorney General's final rules (4 CCR 904-6) say what the letters must contain. `check_tools.py` reads each of your tools against them.

### Is my ATS's AI match score covered?
Probably, under Colorado's presumption: a score or ranking the hiring manager sees, that screens applicants, or that decides alone is presumed to materially influence the decision. A person glancing at the score doesn't rebut it; documented independent review can. Tools that only summarize, draft, schedule or route are excluded. The check explains the reading for each tool and what would change it.

### How do I write the rejection letter Colorado requires?
`adverse_letters.py answers.json --ats candidates.csv` writes one letter per rejected Colorado applicant in a Greenhouse, Lever, Workable or BambooHR export, with the decision, the tool's specific role (including human reviewers, automatic denial factors and incomplete information), how to request more information, and the person's rights, plus the send-by date. Reasons come only from you or your export's rejection-reason column; missing ones stay as a bracket to fill.

### What notices do California, Illinois and NYC (Local Law 144) require?
California's CCPA automated decisionmaking rules (2027-01-01) need a Pre-use Notice, an opt-out or a qualifying exception, and access requests, when a tool decides without qualifying human involvement. Illinois (HB 3773, since 2026) requires notice whenever AI is used in employment decisions, and consent before AI analyzes video interviews. NYC Local Law 144 needs a bias audit within a year and notice 10 business days before use. `make_kit.py` writes the drafts each law in play asks for.

### How do I track the deadlines?
`deadlines.py ai-hiring-kit/logs/requests-log.csv ai-hiring-kit/logs/decisions-log.csv` lists every open request and unsent disclosure by due date and flags what's overdue.

## Install

```bash
npx skills add LorchZachery/ai-hiring-notice-kit
```

Claude Code: `/plugin marketplace add LorchZachery/ai-hiring-notice-kit`, then `/plugin install ai-hiring-notice-kit`.

### Remote MCP server: ChatGPT, Claude and other apps, nothing to install

The same scripts also run as a free remote MCP server. No account, no sign-in:

```text
https://hiring-mcp.lorchlabs.com/mcp
```

- **ChatGPT**: open **Plugins**, choose **+**, then **Add custom MCP server**, paste the URL and pick **No authentication**.
- **Claude**: **Customize > Connectors > Add custom connector**, paste the URL, choose **No sign-in**.
- **Claude Code**: `claude mcp add --transport http ai-hiring-notice-kit https://hiring-mcp.lorchlabs.com/mcp`
- **Codex**: `codex mcp add ai-hiring-notice-kit --url https://hiring-mcp.lorchlabs.com/mcp`

Files are processed in memory and deleted when the tool finishes. Setup for VS Code, Cursor and other clients: [lorchlabs.com/mcp](https://lorchlabs.com/mcp).

## Example

```text
$ python3 scripts/check_tools.py answers.json
| Tool               | Law                | Reading             |
| Match Score        | Colorado SB 26-189 | likely covered      |
| Knockout questions | Colorado SB 26-189 | likely covered      |
| ChatGPT            | Colorado SB 26-189 | likely not covered  |

$ python3 scripts/adverse_letters.py answers.json --ats candidates.csv --tool "Match Score"
| Person    | Job               | Decided    | Send by    | Status   |
| Ana Ruiz  | Dental Hygienist  | 2027-01-12 | 2027-02-11 | ok       |
```

## Scripts

| Script | What it does |
|---|---|
| `check_tools.py` | Reads your answers (and optionally an ATS export) and prints each tool's reading per law, why, and the to-do list. `--template` starts an answers file; `--laws` prints the rules with sources. |
| `make_kit.py` | Writes the notices, rights page, request procedure, vendor questions, human review record and logs (markdown and HTML). |
| `adverse_letters.py` | Colorado adverse outcome disclosures, one person or a whole ATS export, with send-by dates. |
| `deadlines.py` | Due dates for information, data, correction, human review, opt-out and appeal requests, and unsent disclosures. |

## Laws covered (checked 2026-12-18)

Colorado SB 26-189 and 4 CCR 904-6 · California CCPA ADMT regulations (11 CCR 7200-7222) · Illinois HB 3773 (775 ILCS 5/2-102(L)) · Illinois AI Video Interview Act (820 ILCS 42) · NYC Local Law 144 · Delaware DPDPA amendments · Maryland facial recognition waiver. Sources and summaries in [laws.md](skills/ai-hiring-notice-kit/references/laws.md).

## License

[MIT](LICENSE)

<sub>Made by Lorch Labs LLC · [lorchlabs.com](https://lorchlabs.com) · [admin@lorchlabs.com](mailto:admin@lorchlabs.com)</sub>
