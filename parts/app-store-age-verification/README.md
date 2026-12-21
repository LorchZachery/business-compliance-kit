# App Store Age Verification Law Compliance for Developers: Texas SB 2420, California AB 1043, Declared Age Range API & Play Age Signals API

An open-source agent skill that helps app developers comply with US **app store age verification** and **age assurance** laws. It works out which laws apply to your app and checks their current status on the web. It scans your codebase, then writes the code for **Apple's Declared Age Range API** and **Google's Play Age Signals API**, for iOS, Android, React Native/Expo and Flutter.

**[Age verification law guide and FAQ on lorchlabs.com](https://lorchlabs.com/skills/app-store-age-verification)**

It works in Claude Code, Claude.ai, ChatGPT, Codex, Cursor, GitHub Copilot, Gemini CLI and other agents that support [Agent Skills](https://agentskills.io). It is vendor-neutral: no paid age-verification service and no SDK lock-in. Its helper scripts are plain Python 3 with no dependencies.

> **Not legal advice.** These laws are in active litigation and change often. The skill makes your agent verify their current status on the web every time and cite its sources with dates. Have a lawyer review the result.

**Quick install** for Claude Code, Codex, Cursor, GitHub Copilot, Gemini CLI and other agents:

```bash
npx skills add LorchZachery/app-store-age-verification
```

The Claude Code plugin, Claude.ai and ChatGPT steps are under [Install](#install).

## Questions it answers

- How do I add **age verification for apps** like mine? **How to verify age on App Store** and Google Play accounts, and what does my app receive?
- Does the **Texas app store age verification law** (SB 2420, the **App Store Accountability Act**) apply to my app, and is it in effect after the lawsuit?
- What does **California AB 1043**, the **Digital Age Assurance Act**, require from developers on January 1, 2027? (It is often called the **California app store age verification law**, but it puts the duty on operating systems, then on apps.)
- When do the **Utah app store age verification law**, the **Louisiana app store age verification law** and the **Alabama app store age verification law** start? What about Colorado SB26-051?
- How do I use Apple's **Declared Age Range API** in SwiftUI, do I need the **Declared Age Range entitlement**, and what changed in iOS 26.2, 26.4 and 26.5?
- How do I get parental consent for a "significant change" with PermissionKit?
- How do I call the **Play Age Signals API** in Kotlin, and why did `userStatus()` disappear?
- How do I use the **Play Age Signals API in React Native** (Expo) or **Flutter**?
- What does **age verification for dating apps** and other 18+ apps (gambling, mature content) need?
- What should I store on my server: a birthdate or only an age bracket?
- How do I test age signals in Apple's sandbox and with Google's `FakeAgeSignalsManager`?
- What do I change in my privacy policy, App Store age rating, privacy label and Google Play Data safety form?

## What it does

1. **Applicability.** It asks where you distribute, who your audience is and what category your app is in, then lists the laws that apply and your duties under each (`scripts/applicability.py`).
2. **Live legal check.** It searches the web for the current status of each law, such as court rulings, amendments and new states, and cites sources with dates.
3. **Repo scan.** `scripts/scan_age_gating.py` finds platforms and minimum iOS/Android versions, age-signal API usage (including removed APIs), birthday pickers, **pre-filled birthdays**, "are you 18" gates, and age fields in database schemas. Every finding comes with `file:line`.
4. **Implementation.**
   - **iOS:** SwiftUI with Declared Age Range, PermissionKit and `AppStore.ageRatingCode`.
   - **Android:** Kotlin with Play Age Signals 0.0.6.
   - **React Native / Expo and Flutter:** `expo-age-range` and `age_range_signals`.
   - **Fallback:** a neutral birthday gate for when no signal is available.
   - **Server side:** stores only the age bracket, handles consent revocation (`RESCIND_CONSENT`), and keeps an audit log without over-collecting.
5. **Store and privacy updates.** It covers the privacy policy, age rating, App Store privacy label and Google Play Data safety form.
6. **Test plan.** It covers Apple sandbox Age Assurance scenarios, Play license testers and fakes, and a 15-case test matrix.
7. **Report.** It ranks findings as **Must fix / Should fix / Nice to have**, with evidence, followed by questions for your lawyer.

## US law status

Last verified **2026-12-17**. The skill re-checks this on the web every time it runs.

| Law | What developers must do | Effective | Status |
|---|---|---|---|
| **Texas SB 2420**, App Store Accountability Act | Use the store's age and parental-consent data; rate the app and each in-app purchase; notify stores before significant changes; limit use of the data and delete it | 2026-01-01 | **Enforceable.** The Fifth Circuit stayed the injunction on 2026-06-04, and the appeal is pending. Apple and Google apply it to new Texas accounts. |
| **Utah SB 142**, amended by HB 498 | Verify through the store at download, at purchase and on significant changes; private right of action | 2027-05-06 | Upcoming |
| **Louisiana** HB 570, replaced by HB 977 (Act 185) | Rely on store signals; do not sell age data | 2027-07-01 | Upcoming |
| **Alabama HB 161** (Act 2026-59) | Verify through the store; use the lowest age category | 2027-01-01 | Enforcement on hold until the Attorney General's rules take effect (July 2027 at the earliest) |
| **California AB 1043**, Digital Age Assurance Act (amended by AB 1856) | Request the OS age signal at download and launch, and treat it as the primary indicator of age | 2027-01-01 | Upcoming. AB 1856 exempts open-source operating systems and app stores (not apps). |
| **Colorado SB26-051** | Request the OS age signal at first launch or account creation | 2028-07-01 | Upcoming |

The full details and sources are in [`references/laws.md`](skills/app-store-age-verification/references/laws.md).

## Install

### Claude Code, Codex, Cursor, GitHub Copilot, Gemini CLI and other agents

```
npx skills add LorchZachery/app-store-age-verification
```

This uses the open-source [`skills` CLI](https://github.com/vercel-labs/skills), which installs into the right folder for each supported agent.

### Claude Code plugin

```
/plugin marketplace add LorchZachery/app-store-age-verification
/plugin install app-store-age-verification@app-store-age-verification
```

### Claude.ai and ChatGPT

1. Download `app-store-age-verification.zip` from this repo's [Releases page](https://github.com/LorchZachery/app-store-age-verification/releases).
2. Upload it:
   - **Claude.ai:** open the skills or plugins area, then use the upload option. In the current layout that is Plugins (or Customize → Skills) → Add → Upload. Code execution must be turned on in Settings → Capabilities.
   - **ChatGPT:** open Skills (under Plugins in the sidebar), then Add → Upload from your computer. At the time of writing, Skills in ChatGPT are available on Business, Enterprise, Healthcare and Edu plans, and workspace admins may need to allow uploads.

Menu names change often. If a step does not match what you see, check the [Claude help center](https://support.claude.com/en/articles/12512180-use-skills-in-claude) or the [OpenAI help center](https://help.openai.com/en/articles/20001066).

### Remote MCP server: ChatGPT, Claude and other apps, nothing to install

The same scripts also run as a free remote MCP server. No account, no sign-in:

```text
https://ageverify-mcp.lorchlabs.com/mcp
```

- **ChatGPT**: open **Plugins**, choose **+**, then **Add custom MCP server**, paste the URL and pick **No authentication**.
- **Claude**: **Customize > Connectors > Add custom connector**, paste the URL, choose **No sign-in**.
- **Claude Code**: `claude mcp add --transport http app-store-age-verification https://ageverify-mcp.lorchlabs.com/mcp`
- **Codex**: `codex mcp add app-store-age-verification --url https://ageverify-mcp.lorchlabs.com/mcp`

Files are processed in memory and deleted when the tool finishes. Setup for VS Code, Cursor and other clients: [lorchlabs.com/mcp](https://lorchlabs.com/mcp).

### Manual

Copy `skills/app-store-age-verification` into your agent's skills folder:

- Claude Code: `~/.claude/skills/`
- Codex, Cursor, GitHub Copilot, Gemini CLI and many others: `.agents/skills/` (per project) or `~/.agents/skills/` (for your user)

## Use it

Ask your agent in plain words. For example:

- "Add age verification to this app for Texas and California."
- "Is my dating app compliant with the App Store Accountability Act?"
- "Implement Declared Age Range and Play Age Signals in this React Native app."

You can also run the scripts yourself:

```bash
python3 skills/app-store-age-verification/scripts/applicability.py --states ALL --audience adults_only --category dating --accounts
python3 skills/app-store-age-verification/scripts/scan_age_gating.py /path/to/your/app
```

## FAQ

**Is Texas SB 2420 in effect?**
Yes, as of 2026-12-17. A federal court blocked it in December 2025. The Fifth Circuit stayed that injunction on 2026-06-04, and the Supreme Court declined to step in on 2026-07-06. The appeal is still pending, and the skill checks for a newer ruling each time it runs.

**Do I need age verification if my app is not for kids?**
Usually yes. These laws cover almost every app in a covered store, not only kids' apps. In Texas, for example, you must use the store's age data, rate your app and its in-app purchases, and notify the stores before a significant change.

**What is Apple's Declared Age Range API?**
It is an iOS 26+ framework that returns an age range (for example 13-15 or 18+) instead of a birthdate. iOS 26.2 adds `isEligibleForAgeFeatures`, and iOS 26.4 adds `requiredRegulatoryFeatures` and the significant-update acknowledgment. Parental consent for significant changes uses PermissionKit.

**What happened to `userStatus()` in Play Age Signals?**
It was removed after version 0.0.3. Version 0.0.6 uses `requestAgeSignalsAccess`, `checkAgeSignals`, `ageRangeSource` and `significantChangeStatus` instead. The scanner flags the old calls.

**What is an age gate for an 18+ app?**
A check that blocks users under 18. With this skill, the platform age signal comes first. A neutral birthday gate is used only when no signal is available, and it never shows a pre-filled date.

**Should I store users' birthdays?**
Usually not. Store the age bracket, where it came from and when you checked. Texas requires deleting the store-provided data once verification is done.

**Does it upload my code anywhere?**
No. The scripts run locally and only read files. Your agent searches the web for public legal information.

**Is this legal advice?**
No. It is an engineering aid, and it ends every report with questions for your lawyer.

## For maintainers

- **Release zip** (the skill folder at the top level, as Claude.ai expects):

  ```bash
  cd skills && zip -r ../app-store-age-verification.zip app-store-age-verification -x '*/__pycache__/*'
  ```

- **Tests:** `python3 -m unittest discover -s tests`
- **When a law changes:** update `scripts/laws.json` and `references/laws.md` together. A test checks that they match.

## License

[MIT](LICENSE). Copyright (c) 2026 Lorch Labs LLC.

More free skills from Lorch Labs: [Backcountry trip planner (hiking time calculator)](https://github.com/LorchZachery/backcountry-trip-planner) · [GPX file fixer (merge GPX files, FIT and KML to GPX)](https://github.com/LorchZachery/gpx-file-fixer) · [Printable topo map (GPX to PDF map)](https://github.com/LorchZachery/printable-topo-map) · [App business review (legal review and launch checklist)](https://github.com/LorchZachery/app-business-review) · [Android developer verification (package name and signing key)](https://github.com/LorchZachery/android-developer-verification)

<sub>Made by Lorch Labs LLC · [lorchlabs.com](https://lorchlabs.com) · [admin@lorchlabs.com](mailto:admin@lorchlabs.com)</sub>
