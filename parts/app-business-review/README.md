# App Business Review: Legal Review, App Store Rejection Check & Mobile App Launch Checklist

**Is my app ready to launch?** This free, open-source agent skill reads your app's real code and config and gives you one ranked report: legal and privacy risks, App Store and Google Play rejection risks, the business setup you still need (LLC, D-U-N-S, developer accounts), and what hosting will cost per user. It drafts your **App Store privacy label**, **PrivacyInfo.xcprivacy** entries and **Google Play Data safety** answers from what your code actually does, and checks that your privacy policy says the same thing. Every finding points to a `file:line` or a URL. Works in Claude Code, Claude.ai, ChatGPT, Codex, Cursor, GitHub Copilot, Gemini CLI and other agents that support skills.

**[App launch checklist guide and FAQ on lorchlabs.com](https://lorchlabs.com/skills/app-business-review)**

**Quick install** for Claude Code, Codex, Cursor, GitHub Copilot, Gemini CLI and other agents:

```bash
npx skills add LorchZachery/app-business-review
```

The Claude Code plugin, Claude.ai and ChatGPT steps are under [Install](#install).

## Questions it answers

- How do I do a **legal review for my app** before launch? Is my app ready to launch?
- What goes on a **mobile app launch checklist**, an **iOS app launch checklist** or an **app release checklist**?
- **Why was my app rejected** by App Review? What are the common **App Store rejection reasons**? (an **App Store rejection guide** for **App Store review guidelines 5.1.1**, **App Store review guidelines 3.1.1**, 3.1.2, 2.1, 4.8 and 5.1.2)
- How do I fill out the **App Store privacy label** (Apple's **privacy nutrition labels**)?
- How do I fill out the **Google Play data safety form**?
- Do I need a **privacy manifest on iOS** (**privacy manifest iOS** file PrivacyInfo.xcprivacy)? Which required reason APIs does my app use? (works as a **privacy manifest generator**: it drafts the entries from your code)
- What should the **privacy policy for my app** say, and does it match what my app actually collects? Do I need a **privacy policy for an app that collects no data**?
- **Do I need an LLC for my app? Should I create an LLC for my app?** Do I need a **D-U-N-S number for an Apple developer** account?
- Why does the App Store show my personal name instead of my company name?
- How do I get through Google Play's 12 testers / 14 days closed testing?
- What legal pages does my app need? (privacy policy, terms, account deletion page, child safety standards)
- Do I need a DMCA agent or NCMEC registration for a social app?
- Which US state laws apply to my subscription, health, dating or AI app?
- Are my open-source licenses safe for a commercial app (GPL, AGPL)?
- **How much does it cost to host an app** at 100, 10,000 and 1,000,000 users? What should I charge?

## What it checks

| Area | What you get |
|---|---|
| **Legal and privacy** | A data inventory built from your code and SDKs; mismatches between code, privacy policy and store answers; risky promises ("we never share your data"); which laws apply (GDPR, CCPA, COPPA, state auto-renewal, health data, dating safety, TAKE IT DOWN Act, AI chatbot laws); open-source license risks; terms of service gaps. |
| **App Store / Google Play rejection risk** | Vague permission strings, missing required-reason APIs, App Tracking Transparency, account deletion (in app and web), user-generated content tools (report, block), Sign in with Apple, in-app purchase and subscription screen rules, consent before sending data to third-party AI, reviewer demo login, seed data and test OTP numbers left in, target API level, restricted Android permissions, Play closed testing. |
| **Business setup** | LLC, EIN, bank account, D-U-N-S, organization developer accounts, Apple Paid Apps Agreement and Play payments profile, trademark clearance, DMCA designated agent, NCMEC registration, insurance, EU trader status, and the public pages your app needs. |
| **Hosting cost** | Monthly cost at 100 / 10k / 1M users, cost per user, the biggest cost drivers with `file:line`, price cliffs, and the price you need for your target gross margin. |

Output is one report ranked **Must fix / Should fix / Nice to have**. Each finding says what it is, why it matters, the fix, and what happens if you skip it. It ends with what was not checked and questions to take to a lawyer.

## Example output

From `privacy_sync.py` on a small native iOS test app:

```
Must fix: 3 | Should fix: 2 | Nice to have: 1

| Severity | Area | Finding | Evidence |
|---|---|---|---|
| must | PrivacyInfo.xcprivacy | Required-reason API not declared: NSPrivacyAccessedAPICategoryDiskSpace | MyApp/Settings.swift:10 volumeAvailableCapacityForImportantUsageKey |
| must | PrivacyInfo.xcprivacy | Required-reason API not declared: NSPrivacyAccessedAPICategorySystemBootTime | MyApp/Settings.swift:7 systemUptime |
| must | Tracking | Ads/attribution SDK present but NSPrivacyTracking is false | Google AdMob / Ad ID |
| should | PrivacyInfo.xcprivacy | Collected by the app but not declared: Device ID, Photos or Videos, Purchase History | ... |
```

And from `cost_model.py` with the example usage file:

```
| Service | 100 users | 10,000 users | 1,000,000 users |
|---|---|---|---|
| LLM input tokens | $2.40 | $240.00 | $24,000.00 |
| Supabase egress | $0.00 | $202.50 | $22,477.50 |
| **Total** | **$38.75** | **$839.15** | **$82,102.65** |
| Price per paying user for 75% gross margin | $36.47 | $7.90 | $7.73 |
```

## Install

### Claude Code, Codex, Cursor, GitHub Copilot, Gemini CLI and other agents

```
npx skills add LorchZachery/app-business-review
```

This uses the open [skills CLI](https://github.com/vercel-labs/skills), which installs into the right folder for the agents it finds.

### Claude Code plugin

```
/plugin marketplace add LorchZachery/app-business-review
/plugin install app-business-review@app-business-review
```

### Claude.ai

1. Download `app-business-review.zip` from this repo's [Releases](https://github.com/LorchZachery/app-business-review/releases) page.
2. Make sure code execution is turned on (Settings > Capabilities).
3. Upload the zip as a skill. In current versions this is under **Customize > Skills > + > Create skill > Upload a skill** (newer versions may show **Plugins > Add > Upload plugin**). Menu names change; see Anthropic's help article "Use skills in Claude" if yours look different.

### ChatGPT

1. Download `app-business-review.zip` from [Releases](https://github.com/LorchZachery/app-business-review/releases).
2. In the sidebar open **Plugins**, choose the **Skills** tab, then **Add > Upload from your computer** (some versions: **Skills > Create > Upload**).

As of December 2026, skills in ChatGPT are available on Business, Enterprise, Healthcare and Edu workspaces, and an admin may need to allow skill uploads. Check OpenAI's help article "Skills in ChatGPT" for your plan.

### Remote MCP server: ChatGPT, Claude and other apps, nothing to install

The same scripts also run as a free remote MCP server. No account, no sign-in:

```text
https://appreview-mcp.lorchlabs.com/mcp
```

- **ChatGPT**: open **Plugins**, choose **+**, then **Add custom MCP server**, paste the URL and pick **No authentication**.
- **Claude**: **Customize > Connectors > Add custom connector**, paste the URL, choose **No sign-in**.
- **Claude Code**: `claude mcp add --transport http app-business-review https://appreview-mcp.lorchlabs.com/mcp`
- **Codex**: `codex mcp add app-business-review --url https://appreview-mcp.lorchlabs.com/mcp`

Files are processed in memory and deleted when the tool finishes. Setup for VS Code, Cursor and other clients: [lorchlabs.com/mcp](https://lorchlabs.com/mcp).

### Manual install (any agent)

Copy the `skills/app-business-review` folder into your agent's skills folder, for example `~/.claude/skills/` for Claude Code. Other agents use their own folder; check their docs.

## How to use it

Open your app's repository in your agent and ask in plain words, for example:

- "Do a business review of this app before I launch."
- "Is this app ready for the App Store? What will get it rejected?"
- "Fill out the App Store privacy label and Google Play Data safety form from this code."
- "Does our privacy policy at https://example.com/privacy match what the app collects?"
- "How much will this cost to host at 10k users, and what should I charge?"

The skill asks a few questions the code can't answer (where your users are, whether you have an LLC, how you make money), then writes the report.

## Run the scripts yourself

The skill ships four scripts. They need only Python 3.8+ with the standard library (no `pip install`), run offline, and send nothing anywhere. Add `--json` for JSON output.

```
python3 skills/app-business-review/scripts/scan_app.py path/to/app
python3 skills/app-business-review/scripts/privacy_sync.py path/to/app --policy privacy.html
python3 skills/app-business-review/scripts/license_audit.py path/to/app
python3 skills/app-business-review/scripts/cost_model.py skills/app-business-review/assets/example-usage.json
```

| Script | What it does |
|---|---|
| `scan_app.py` | Detects platforms; parses package.json (direct dependencies, not dev-only), Podfile.lock, Package.resolved, Gradle and version catalogs, pubspec, requirements / pyproject, Deno imports; flags known SDKs (analytics, ads, crash, session replay, payments, auth, AI, maps, push, chat); iOS usage strings (vague ones flagged); Android permissions (restricted ones flagged); privacy manifests and required-reason API use; account deletion, report/block, restore purchases; seed data, test OTPs, placeholder text, http:// URLs, gmail support addresses. |
| `privacy_sync.py` | Compares the code's data inventory with PrivacyInfo.xcprivacy and your privacy policy, both directions; flags risky promises; drafts App Store label and Play Data safety answers. |
| `license_audit.py` | Reads licenses from package-lock / node_modules, Python METADATA and CocoaPods acknowledgements; flags AGPL, GPL, LGPL, SSPL, BUSL, non-commercial and unknown licenses. |
| `cost_model.py` | Turns services, unit prices and per-user usage into a monthly cost table, cost per user and price for a target margin. Prices are inputs you look up, not built-in numbers. |

Tests: `python3 -m unittest discover -s tests`

## FAQ

**Do I need a privacy policy for an app that collects no data?**
Yes. Apple asks for a privacy policy link for every app, and Google Play asks for one in every app's store listing. It can be short and say that you collect nothing, but it must be true: check every SDK first, because analytics, crash and ad SDKs usually collect data even when your own code does not. The skill builds that list from your code.

**Should I create an LLC for my app?**
Many solo developers do, mainly to keep the business separate from personal assets and so the stores show a company name instead of yours (that also needs a D-U-N-S number). It costs a state filing fee and, in some states, a yearly fee. The skill lists the steps in order and the questions to ask an accountant or lawyer; it does not decide for you.

**How much does it cost to host an app?**
Two parts. Store fees: the Apple Developer Program is a yearly fee and Google Play charges a one-time registration fee (check both official pages for current prices). Hosting: many small apps fit in free tiers at first, then cost grows with users, storage, bandwidth and AI API calls. The skill's `cost_model.py` gives a monthly cost at 100, 10k and 1M users and the cost per user, from the services your code actually uses.

**Is this legal advice?**
No. It finds risks and prepares good questions for a lawyer and accountant. It does not replace them.

**Does it upload my code?**
The scripts run on your machine and make no network calls. The AI agent you use reads your code under that product's own terms.

**Which frameworks does it understand?**
Native iOS (Swift, Objective-C, CocoaPods, Swift Package Manager), Android (Kotlin, Java, Gradle, version catalogs), React Native and Expo (app.json permissions and privacy manifests), Flutter, web apps (Next.js, React, Vue, Svelte), Python backends and Supabase Edge Functions. The agent reads anything else by hand.

**Can it fill in App Store Connect and Play Console for me?**
It drafts the answers from your code. You review them and enter them yourself.

**How current are the App Store and Google Play rules?**
Each reference file has a "last verified" date, and the skill tells the agent to check the official page before stating any date, fee or number. Rules change often; trust the official page over this repo.

**Does it work if I only have an idea and no code yet?**
Yes. It skips the code scan and covers business setup, required pages, store process and costs from your answers.

**What about age verification and app store accountability laws?**
It flags when they may apply and recommends a dedicated age-assurance review, such as the companion skill [app-store-age-verification](https://github.com/LorchZachery/app-store-age-verification) (Texas SB 2420, California AB 1043, Declared Age Range and Play Age Signals).

## Releases

Each GitHub release has `app-business-review.zip` attached: the skill folder, ready to upload to Claude.ai or ChatGPT.

## Not legal advice

This project and its output are for information only. They are not legal, tax or financial advice, and using them does not create an attorney-client relationship. Laws and store policies change; verify everything with official sources and a qualified professional.

## License

[MIT](LICENSE)

More free skills from Lorch Labs: [Backcountry trip planner (hiking time calculator)](https://github.com/LorchZachery/backcountry-trip-planner) · [GPX file fixer (merge GPX files, FIT and KML to GPX)](https://github.com/LorchZachery/gpx-file-fixer) · [Printable topo map (GPX to PDF map)](https://github.com/LorchZachery/printable-topo-map) · [App store age verification (Texas SB 2420, California AB 1043)](https://github.com/LorchZachery/app-store-age-verification) · [Android developer verification (package name and signing key)](https://github.com/LorchZachery/android-developer-verification)

<sub>Made by Lorch Labs LLC · [lorchlabs.com](https://lorchlabs.com) · [admin@lorchlabs.com](mailto:admin@lorchlabs.com)</sub>
