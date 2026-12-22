# Business Compliance Kit: 1099s, AI Hiring Notices, Right to a Human, App Age Verification, Android Developer Verification, App Launch Review, California SaaS Tax and Debt Collector Limits

**Eight free agent skills for the new rules of 2026 and 2027, in one install.** Each one reads your real files (payment exports, your ATS export, a chat transcript, your app's code, your APK) and applies rules that are newer than most AI models, as checked against the primary sources, with tested Python scripts doing the math.

Works with **Claude Code, Claude.ai, ChatGPT, OpenAI Codex, Cursor, GitHub Copilot, Gemini CLI** and any agent that supports the open [Agent Skills](https://agentskills.io) format. The scripts are plain Python 3.9+ with no dependencies and work offline on your own files.

> **Not legal or tax advice.** Each skill says what the rules say as of the date in its references folder, and never tells you that you comply. Have a lawyer or accountant review the result.

## Install

```bash
npx skills add LorchZachery/business-compliance-kit
```

Claude Code: `/plugin install business-compliance-kit --marketplace LorchZachery/business-compliance-kit` (or `/plugin marketplace add LorchZachery/business-compliance-kit`, then `/plugin install business-compliance-kit`).

Your agent picks the right skill from your question. You can also install just one part with `npx skills add LorchZachery/business-compliance-kit --skill <name>`.

## What's inside

| Skill | For | Rules covered | Guide |
|---|---|---|---|
| [1099 Contractor Sorter](#who-needs-a-1099-for-2026) | Small businesses paying contractors | $2,000 1099-NEC threshold for 2026 payments, state thresholds, Feb 1 2027 deadline | [lorchlabs.com/skills/1099-contractor-sorter](https://lorchlabs.com/skills/1099-contractor-sorter) |
| [AI Hiring Notice Kit](#ai-hiring-notices-colorado-sb-26-189-california-illinois-nyc) | Employers using AI in hiring | Colorado SB 26-189, California ADMT, Illinois HB 3773, NYC Local Law 144 | [lorchlabs.com/skills/ai-hiring-notice-kit](https://lorchlabs.com/skills/ai-hiring-notice-kit) |
| [Talk to a Human](#talk-to-a-human-california-ab-1609) | Customers stuck with a chatbot | California AB 1609 (from Jan 1 2027) | [lorchlabs.com/skills/talk-to-a-human](https://lorchlabs.com/skills/talk-to-a-human) |
| [App Store Age Verification](#app-store-age-verification-laws) | App developers | Texas SB 2420, Utah, Louisiana, Alabama, California AB 1043 | [lorchlabs.com/skills/app-store-age-verification](https://lorchlabs.com/skills/app-store-age-verification) |
| [Android Developer Verification](#android-developer-verification) | Android developers | Google's developer verification rollout, 2026-2027 | [lorchlabs.com/skills/android-developer-verification](https://lorchlabs.com/skills/android-developer-verification) |
| [App Business Review](#is-my-app-ready-to-launch) | Anyone shipping an app | Privacy law, App Store and Google Play review rules | [lorchlabs.com/skills/app-business-review](https://lorchlabs.com/skills/app-business-review) |
| [California SaaS Tax Checker](#california-tax-on-saas-and-apps) | Anyone selling software | California SB 122 sales tax on digital products (from Jan 1 2027) | [lorchlabs.com/skills/california-saas-tax-checker](https://lorchlabs.com/skills/california-saas-tax-checker) |
| [Debt Collector Call Checker](#debt-collector-contact-limits) | People contacted by collectors, and businesses that collect | NYC SHIELD Rule (from Jan 1 2027), federal Regulation F call limits | [lorchlabs.com/skills/debt-collector-call-checker](https://lorchlabs.com/skills/debt-collector-call-checker) |

## Who needs a 1099 for 2026?

For payments made in 2026, a business files Form 1099-NEC only for payees it paid **$2,000 or more** (it was $600), due **February 1, 2027**. Give your agent a year of QuickBooks, Xero, bank, PayPal or Venmo exports and the **1099 Contractor Sorter** totals each payee by payment date, leaves out card and payment-app payments (the processor files a 1099-K), payroll, transfers and goods, flags corporations and missing W-9s, and adds states that kept a lower threshold (Wisconsin, Mississippi, Montana, DC and Hawaii $600, New Jersey $1,000, Oklahoma $750, Alabama $1,500). [Full guide](https://lorchlabs.com/skills/1099-contractor-sorter) · [skill](skills/1099-contractor-sorter/SKILL.md)

## AI hiring notices: Colorado SB 26-189, California, Illinois, NYC

Employers that use AI to screen, score, rank or reject applicants face new notice and rejection-letter rules, most from **January 1, 2027**. The **AI Hiring Notice Kit** checks each tool against the rules, writes the notices, the 30-day Colorado rejection disclosures for every rejected applicant in your ATS export, a rights page and a deadline tracker. [Full guide](https://lorchlabs.com/skills/ai-hiring-notice-kit) · [skill](skills/ai-hiring-notice-kit/SKILL.md)

## Talk to a human: California AB 1609

From **January 1, 2027**, big companies must let California customers ask for a person on every customer service channel and connect them within **15 minutes** or set a callback within one business day. **Talk to a Human** checks whether the law covers a company, gives the exact words to type or say, logs the wait and drafts a complaint to the Attorney General. [Full guide](https://lorchlabs.com/skills/talk-to-a-human) · [skill](skills/talk-to-a-human/SKILL.md)

## App store age verification laws

Texas SB 2420 and the Utah, Louisiana and Alabama App Store Accountability Acts, and California AB 1043, ask apps to use the app stores' age signals. **App Store Age Verification** works out which laws apply, checks their current court status, scans your code and writes Apple Declared Age Range and Google Play Age Signals code for iOS, Android, React Native and Flutter. [Full guide](https://lorchlabs.com/skills/app-store-age-verification) · [skill](skills/app-store-age-verification/SKILL.md)

## Android developer verification

Google requires apps installed on certified Android devices to come from a verified developer who registered each package name and signing key. **Android Developer Verification** finds every package name and SHA-256 signing fingerprint in your repo, APKs and AABs, picks Play Console or the Android Developer Console, and builds the registration checklist. [Full guide](https://lorchlabs.com/skills/android-developer-verification) · [skill](skills/android-developer-verification/SKILL.md)

## Is my app ready to launch?

**App Business Review** reads your app's code and config and gives one ranked report: legal and privacy risks, App Store and Google Play rejection risks, business setup (LLC, D-U-N-S, developer accounts) and hosting cost per user, and drafts your App Store privacy label, PrivacyInfo.xcprivacy and Google Play Data safety answers. [Full guide](https://lorchlabs.com/skills/app-business-review) · [skill](skills/app-business-review/SKILL.md)

## California tax on SaaS and apps

From **January 1, 2027**, California taxes prewritten software that is downloaded or used online. **California SaaS Tax Checker** says whether what you sell is taxed, whether the app store or you collect it, and reads your Stripe, Paddle, Gumroad or Google Play export to find California customers, track the $500,000 line for out-of-state sellers and estimate the tax. [Full guide](https://lorchlabs.com/skills/california-saas-tax-checker) · [skill](skills/california-saas-tax-checker/SKILL.md)

## Debt collector contact limits

From **January 1, 2027**, New York City limits collectors to **three contacts per account in seven days**, on all channels together. **Debt Collector Call Checker** checks a contact log against that rule and the federal call limits, and drafts a complaint or a stop letter. A business can use it on its own log to see when it may contact an account again. [Full guide](https://lorchlabs.com/skills/debt-collector-call-checker) · [skill](skills/debt-collector-call-checker/SKILL.md)

## Remote MCP server

Use the first six skills' tools with no install from any MCP client: `https://compliance-mcp.lorchlabs.com/mcp`. The California SaaS Tax Checker and Debt Collector Call Checker aren't on the server yet; install the kit to use them.

## Tests

`python3 tests/run_all.py` runs every skill's own tests in its original layout, plus the kit's packaging tests. The standalone README and manifests of each skill are kept in `parts/<name>/`.

## License

[MIT](LICENSE)

<sub>Made by Lorch Labs LLC · [lorchlabs.com](https://lorchlabs.com) · [admin@lorchlabs.com](mailto:admin@lorchlabs.com)</sub>
