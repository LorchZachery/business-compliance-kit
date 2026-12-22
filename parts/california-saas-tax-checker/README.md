# California SaaS Tax Checker: SB 122 Sales Tax on Software from January 1, 2027

**[Guide and FAQ on lorchlabs.com](https://lorchlabs.com/skills/california-saas-tax-checker)**

California SaaS Tax Checker is a free agent skill for Claude, ChatGPT, Codex and other AI agents. It tells you whether what you sell is taxed under California's new sales tax on software, who has to collect it, and what your own sales export says you'd owe.

> **Not tax advice.** The rules are as read on the date in [rules.md](skills/california-saas-tax-checker/references/rules.md). The state's regulations are emergency rules and can change.

Works with **Claude Code, Claude.ai, ChatGPT, OpenAI Codex, Cursor, GitHub Copilot, Gemini CLI** and any agent that supports the open [Agent Skills](https://agentskills.io) format. The scripts are plain Python 3.9+ with no dependencies and work offline.

## Questions it answers

### Is SaaS taxable in California?
Yes, from **January 1, 2027**. SB 122 taxes prewritten software that is downloaded or used online, including SaaS, apps, APIs, plugins and AI tools. Before that date it wasn't taxed.

### What isn't taxed?
E-books, music, video, digital art, entertainment video games, crypto, hosting that runs the customer's own software, custom software for one customer, and services that are mainly human work.

### I sell through the App Store or Google Play. Do I have to do anything?
The store is treated as the retailer and collects the tax on sales through it. Sales from your own website are yours to handle.

### Do I have to register if I'm outside California?
If you have a physical presence there, or more than **$500,000** a year in California sales, counting app store sales. A seller based in California registers from the first direct sale.

### What about an annual plan sold in 2026?
The date access starts decides, not the payment date. A term that began in 2026 isn't taxed. Its renewal in 2027 is.

## Install

```bash
npx skills add LorchZachery/business-compliance-kit --skill california-saas-tax-checker
```

## Scripts

| Script | What it does |
|---|---|
| `check_product.py` | One product: taxed or not, who collects, next steps. `--list` shows every kind. |
| `check_sales.py` | Reads sales exports, finds California customers, tracks the $500,000 line, estimates the tax. |

## License

[MIT](LICENSE)

<sub>Made by Lorch Labs LLC · [lorchlabs.com](https://lorchlabs.com) · [admin@lorchlabs.com](mailto:admin@lorchlabs.com)</sub>
