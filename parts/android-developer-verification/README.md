# Android Developer Verification: Register Your Package Names and Signing Keys (Android Developer Console, Play Console, 2026-2027 Rollout)

An open-source agent skill that gets an Android app ready for **Android developer verification**, Google's requirement that apps installed on certified Android devices come from a verified developer who registered each package name and signing key. It reads your repo and your APK and AAB files to find the exact package names and **SHA-256 certificate fingerprints** you must register. It tells you whether to use the **Android Developer Console** or **Play Console** and which account type fits. It also checks where the rollout stands in your users' countries.

**[Android developer verification guide and FAQ on lorchlabs.com](https://lorchlabs.com/skills/android-developer-verification)**

It works in Claude Code, Claude.ai, ChatGPT, Codex, Cursor, GitHub Copilot, Gemini CLI and other agents that support [Agent Skills](https://agentskills.io). Its helper scripts are plain Python 3 with no dependencies, and they never read or print keystore passwords.

> **Not legal advice, and not affiliated with Google.** Google changes these rules often. The skill cites Google's pages with dates and re-checks them on the web when it can.

**Quick install** for Claude Code, Codex, Cursor, GitHub Copilot, Gemini CLI and other agents:

```bash
npx skills add LorchZachery/android-developer-verification
```

The Claude Code plugin, Claude.ai and ChatGPT steps are under [Install](#install).

## Questions it answers

- What is **Android developer verification**, and does it apply to my app?
- **Android developer verification 2026**: what happened on September 30, 2026 in Brazil, Indonesia, Singapore and Thailand?
- **Android developer verification rollout**: when does it reach my country in 2027?
- **Android developer verification and sideloading**: can users still install my APK from my website, GitHub or F-Droid? What is the "advanced flow"? Does ADB still work?
- What is the **Android Developer Console**, and do I need it if I am already on Google Play? (**Android Developer Console vs Play Console**)
- **Android Developer Console limited distribution**: can I share a hobby app without ID or a fee, and with how many devices?
- **Android developer verification: register package name.** How do I prove I own the package name and key (`adi-registration.properties`)?
- Which **SHA-256 fingerprint** do I register when I use **Play App Signing**: the upload key or the app signing key?
- Which package names does my app actually ship? (product flavors, build types, `applicationIdSuffix`, React Native, Expo, Flutter)
- What about F-Droid, other app stores, enterprise apps and lost signing keys?

## What it does

1. **Repo scan** (`scan_project.py`). It lists every `applicationId` that would ship, for each product flavor and build type. It reads Groovy and Kotlin DSL Gradle files, `applicationIdSuffix`, namespace fallback, applied scripts, simple variables and `gradle.properties`, plus React Native, Expo (`app.json`, `app.config.*`), Flutter, Capacitor and Cordova configs. Values it cannot resolve are reported as **unresolved**, never guessed. It also lists signing configs and keystore paths, warns when a keystore password is committed in plain text (without printing it), judges whether **Play App Signing** is likely, and shows the distribution channels the repo hints at.
2. **Fingerprints** (`cert_fingerprint.py`). It reads the SHA-256 and SHA-1 signing certificate fingerprints from an **APK** (APK Signature Scheme v1, v2, v3 and v3.1, including key-rotation lineage), an **AAB**, or a PEM/DER certificate. It also reads the package name and version from the APK's binary manifest or the bundle's manifest. For a keystore it prints the exact `keytool` command instead, so you type the password into keytool and nowhere else.
3. **Checklist** (`checklist.py`). For each package name it says which fingerprint to register and why, and lists the gaps: upload key only, debug key, F-Droid's key, unresolved name, `com.example` template id, committed secrets. It names the console and account type, gives the enforcement status by country on any date, and writes a ready **Android Developer ID Status API** command.
4. **Current rules with sources.** It explains the timeline, account types, fees, identity documents, the package name rules (including who wins a shared package name), Play App Signing, the advanced flow, ADB, F-Droid and enterprise exceptions. Every fact carries a source URL and date.

## Android developer verification rollout

Last verified **2026-12-17** from Google's developer.android.com pages. The skill re-checks this every time it runs.

| When | Where | What is checked |
|---|---|---|
| 2026-09-30 | Brazil, Indonesia, Singapore, Thailand | Installs and updates from seven participating stores (Google Play, Samsung Galaxy Store, HONOR, OPPO, Transsion, vivo, Xiaomi) on certified devices running Android 8+ |
| January 2027 | Global rollout begins | The same seven stores first, then all countries "over several months" |
| By March 2027 (target 2027-03-01) | Other stores | Google's distributor guide: protections "in effect for other stores by March 2027", covering all installation sources |

Per-country dates for 2027 were not published as of 2026-12-17. ADB installs are always exempt, and users can install unregistered apps after a one-time **advanced flow** setup (developer options, a 24-hour wait, then confirmation). Details and sources: [`references/rules-and-timeline.md`](skills/android-developer-verification/references/rules-and-timeline.md).

## Android Developer Console vs Play Console

| You distribute | Console | Fee | Identity |
|---|---|---|---|
| On Google Play (and maybe elsewhere) | Play Console | None new | Your Play verification usually counts. Play registered over 99% of Play apps automatically. |
| Only outside Play, publicly | Android Developer Console, **full distribution** | $25 | ID and proof of address (individual), or D-U-N-S number and verified website (organization) |
| Only outside Play, to a few people | Android Developer Console, **limited distribution** | Free | No government ID; up to 50 invited devices |

## Example output

`cert_fingerprint.py` on the release APK of [Aegis Authenticator](https://github.com/beemdevelopment/Aegis) (v3.4.3 from GitHub releases). The SHA-256 matches the fingerprint the Aegis README publishes:

```text
- Package name: com.beemdevelopment.aegis (version 3.4.3, code 82)
- Signature schemes found: v1, v2

| SHA-256 (what the consoles ask for) | C6:DB:80:A8:E1:4E:52:30:C1:DE:84:15:EF:82:0D:13:DC:90:1D:8F:E3:3C:F3:AC:B5:7B:68:62:D8:58:A8:23 |
| SHA-256, lowercase hex (Developer ID Status API) | c6db80a8e14e5230c1de8415ef820d13dc901d8fe33cf3acb57b6862d858a823 |
| SHA-1 | 59:FB:63:B7:1F:CE:95:74:6C:EB:1E:1A:CB:2C:2E:45:E5:FF:13:50 |
| Subject | CN=Beem Development |
| Valid until | 2044-02-03 |
```

`scan_project.py` on [AntennaPod](https://github.com/AntennaPod/AntennaPod). It has two modules, a product flavor defined in a separate `apply from:` script, no `applicationId` (so the namespace is used), and signing passwords with literal fallbacks:

```text
| Package name | Variants | Module | Signing config |
| `de.danoeh.antennapod` | app:freeRelease, app:playRelease, app-wearos:freeRelease, app-wearos:playRelease | app/build.gradle, app-wearos/build.gradle | releaseConfig |

Debug-only package names (installed with ADB ...): `de.danoeh.antennapod.debug`

- `releaseConfig` in `app/build.gradle:20`: keystore `app/keystore` (not in repo), alias `alias`
  - Passwords come from: storePassword: property with literal default, keyPassword: property with literal default
  - Warning: storePassword falls back to a literal default in app/build.gradle:24 (value not shown). ...

## Google Play App Signing: probable
- F-Droid: store link (README.md)
- Google Play: store link (README.md); plugin (app/build.gradle); Gradle Play Publisher listing folder ...
```

## Install

### Claude Code, Codex, Cursor, GitHub Copilot, Gemini CLI and other agents

```
npx skills add LorchZachery/android-developer-verification
```

This uses the open-source [`skills` CLI](https://github.com/vercel-labs/skills), which installs into the right folder for each supported agent.

### Claude Code plugin

```
/plugin marketplace add LorchZachery/android-developer-verification
/plugin install android-developer-verification@android-developer-verification
```

### Claude.ai and ChatGPT

1. Download `android-developer-verification.zip` from this repo's [Releases page](https://github.com/LorchZachery/android-developer-verification/releases).
2. Upload it:
   - **Claude.ai:** open the skills or plugins area, then use the upload option. In the current layout that is Plugins (or Customize → Skills) → Add → Upload. Code execution must be turned on in Settings → Capabilities.
   - **ChatGPT:** open Skills (under Plugins in the sidebar), then Add → Upload from your computer. At the time of writing, Skills in ChatGPT are available on Business, Enterprise, Healthcare and Edu plans, and workspace admins may need to allow uploads.

Menu names change often. If a step does not match what you see, check the [Claude help center](https://support.claude.com/en/articles/12512180-use-skills-in-claude) or the [OpenAI help center](https://help.openai.com/en/articles/20001066).

### Remote MCP server: ChatGPT, Claude and other apps, nothing to install

The same scripts also run as a free remote MCP server. No account, no sign-in:

```text
https://android-mcp.lorchlabs.com/mcp
```

- **ChatGPT**: open **Plugins**, choose **+**, then **Add custom MCP server**, paste the URL and pick **No authentication**.
- **Claude**: **Customize > Connectors > Add custom connector**, paste the URL, choose **No sign-in**.
- **Claude Code**: `claude mcp add --transport http android-developer-verification https://android-mcp.lorchlabs.com/mcp`
- **Codex**: `codex mcp add android-developer-verification --url https://android-mcp.lorchlabs.com/mcp`

Files are processed in memory and deleted when the tool finishes. Setup for VS Code, Cursor and other clients: [lorchlabs.com/mcp](https://lorchlabs.com/mcp).

### Manual

Copy `skills/android-developer-verification` into your agent's skills folder:

- Claude Code: `~/.claude/skills/`
- Codex, Cursor, GitHub Copilot, Gemini CLI and many others: `.agents/skills/` (per project) or `~/.agents/skills/` (for your user)

## Use it

Ask your agent in plain words. For example:

- "Get this app ready for Android developer verification."
- "Which package names and SHA-256 fingerprints do I need to register?"
- "I only ship on GitHub releases and F-Droid. Which Android Developer Console account do I need?"
- "When does developer verification reach users in Germany and Brazil?"

Or run the scripts yourself:

```bash
python3 skills/android-developer-verification/scripts/scan_project.py /path/to/app --json > scan.json
python3 skills/android-developer-verification/scripts/cert_fingerprint.py app-release.apk --json > certs.json
python3 skills/android-developer-verification/scripts/checklist.py --scan scan.json --certs certs.json --countries BR,US,DE
```

## FAQ

**Do I need to do anything if I only publish on Google Play?**
Usually not. Play registered over 99% of Play apps automatically, and your Play identity verification counts. Check the Android developer verification page in Play Console for any app marked not registered.

**Can users still sideload apps?**
Yes. A registered app installs from any source as before. For an unregistered app, users need ADB or the one-time advanced flow, which includes a 24-hour wait.

**Which fingerprint do I register with Play App Signing?**
Play registers its app signing key for Play installs. Register the key that signs the APKs you ship outside Play. An app bundle (`.aab`) is signed with your upload key, which is usually not what users' devices see. The scripts point this out.

**How does package name registration work?**
Enter the package name and the SHA-256 of your signing certificate. For a package name already in use, you also add the console's snippet to `assets/adi-registration.properties`, sign an APK with the same key and upload it.

**Does the skill handle my keystore password?**
No. It never asks for, reads or prints passwords or private keys. For keystores it prints the `keytool` command, and keytool asks for the password itself. If the scan finds a committed password, it reports the file and line, not the value.

**Does it upload my code or APKs anywhere?**
No. The scripts run locally and only read files. Your agent searches the web only for Google's public pages.

**Is this legal advice?**
No. It is an engineering aid. Check Google's current pages before you rely on a date.

## For maintainers

- **Release zip** (the skill folder at the top level, as Claude.ai expects):

  ```bash
  cd skills && zip -r ../android-developer-verification.zip android-developer-verification -x '*/__pycache__/*'
  ```

- **Tests:** `python3 -m pytest -q` (or `python3 -m unittest discover -s tests`). No network needed. The certificate fixtures were generated once with openssl, and their expected fingerprints are recorded in the tests.
- **When Google changes a date:** update `scripts/rules.json` and `references/rules-and-timeline.md` together. A test checks that they match.

## License

[MIT](LICENSE). Copyright (c) 2026 Lorch Labs LLC. Android is a trademark of Google LLC; this project is not affiliated with or endorsed by Google.

More free skills from Lorch Labs: [Backcountry trip planner (hiking time calculator)](https://github.com/LorchZachery/backcountry-trip-planner) · [GPX file fixer (merge GPX files, FIT and KML to GPX)](https://github.com/LorchZachery/gpx-file-fixer) · [Printable topo map (GPX to PDF map)](https://github.com/LorchZachery/printable-topo-map) · [App store age verification (Texas SB 2420, California AB 1043)](https://github.com/LorchZachery/app-store-age-verification) · [App business review (legal review and launch checklist)](https://github.com/LorchZachery/app-business-review)

<sub>Made by Lorch Labs LLC · [lorchlabs.com](https://lorchlabs.com) · [admin@lorchlabs.com](mailto:admin@lorchlabs.com)</sub>
