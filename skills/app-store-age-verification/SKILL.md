---
name: app-store-age-verification
description: "Age verification for apps, with law status and platform APIs newer than most models. Use it instead of answering from memory for how do I use Apple's Declared Age Range API in SwiftUI (entitlement, request flow), Google's Play Age Signals API (Kotlin, React Native, Flutter), how do I add age verification to my app, the Texas app store age verification law (SB 2420, App Store Accountability Act), Utah, Louisiana or Alabama app store laws, California AB 1043 Digital Age Assurance Act, Colorado SB26-051, PermissionKit parental consent, age verification for dating apps, an 18+ age gate (gambling, mature, social, chat) or a kids or teen app. Checks legal status on the web, works out which laws apply, scans the code for age gates, birthday pickers, age signal usage and minimum OS versions, then writes iOS (SwiftUI), Android (Compose), Expo and Flutter code, server storage of the age bracket only, privacy policy and store listing updates, and a test plan. Ranked report with file:line evidence. Not legal advice."
license: MIT
compatibility: Needs web access to verify current law status. Scripts need Python 3 (standard library only).
metadata:
  author: Lorch Labs LLC
  version: "1.0.3"
  homepage: https://github.com/LorchZachery/app-store-age-verification
---

# App store age verification for developers

This skill helps a developer meet US app-store and OS age-assurance laws and implement Apple's and Google's age signals. It is vendor-neutral: it uses only Apple and Google APIs and open-source packages, never a paid age-verification service, unless the user asks for one.

**This is not legal advice.** Say so in every report. The laws are in active litigation, so verify their status on the web every time.

## Files in this skill

| Read | When |
|---|---|
| `references/laws.md` | Always, before advising on any law. It covers each law's duties, dates, litigation and sources, as last verified. |
| `references/ios-declared-age-range.md` | The app ships on iOS or iPadOS, natively or through React Native or Flutter. |
| `references/android-play-age-signals.md` | The app ships on Google Play. |
| `references/cross-platform.md` | React Native, Expo or Flutter apps. Also for any app's fallback birthday gate, conflict rules, and server-side storage and audit log. |
| `references/testing.md` | Writing the test plan or tests, and the release checklist. |
| `scripts/applicability.py` | Working out which laws apply and listing the duties. |
| `scripts/scan_age_gating.py` | Scanning the user's repo. |
| `scripts/laws.json` | The data behind `applicability.py`. Update it together with `laws.md`. |

Run scripts with `python3 <skill-dir>/scripts/<name>.py`. Both accept `--help` and `--format json|markdown`. They only read files and never change the user's repo. On Windows, use `py` (or `python`) if `python3` isn't found.

## Workflow

### 1. Learn the app

Ask only what you cannot find in the code or store listing:

- **Distribution:** which US states, or nationwide (the default for store apps), and any other countries.
- **Audience:** general, kids (under 13), teens, or adults only (18+).
- **Category:** dating, gambling, mature (mature content), social, chat, ugc (user-generated content), kids, games, education, or general. Pass these exact words to `applicability.py --category`.
- **Features:** accounts, in-app purchases, ads.
- **Licensing:** is it distributed under an open-source license? Colorado exempts open-source apps. California's open-source exemption (AB 1856) covers operating systems and app stores, not apps.
- **Platforms:** iOS, Android, React Native/Expo, Flutter, web.

### 2. Work out which laws apply

```bash
python3 scripts/applicability.py --states ALL --audience adults_only --category dating --accounts --iap
# or: python3 scripts/applicability.py --input answers.json --format json
```

This prints each law that applies, with its status, effective date, enforcement and a duty checklist. It also prints duties that come from the app's profile (18+, kids, social) and questions for a lawyer. It warns when its data is more than 30 days old or when an effective date has passed since it was last verified.

### 3. Verify the current legal status on the web (always)

For every law that applies, search the web before you advise. Use queries like these:

- "Texas SB 2420 Fifth Circuit decision"
- "Utah HB 498 app store accountability effective date"
- "California AB 1043 Digital Age Assurance Act 2027"
- "Alabama app store accountability act CCIA v. Marshall"
- "Apple developer news age assurance"
- "Play Age Signals release notes"

Also search for new state laws, for example "app store age verification law signed".

Rules for sources:

- Prefer primary sources: statute text, court opinions, attorney general releases, Apple Developer News, Google Play Console Help.
- Give every legal claim a source URL and its date.
- If what you find contradicts `references/laws.md`, trust the newer primary source and tell the user what changed.
- If you cannot search, say so and present the reference data as "last verified <date>".

### 4. Scan the codebase

```bash
python3 scripts/scan_age_gating.py /path/to/app
python3 scripts/scan_age_gating.py /path/to/app --format json > age-scan.json
```

The scanner reports:

- **Platforms and versions:** platforms, iOS deployment target, Android minSdk, targetSdk and compileSdk, and the version of the `age-signals` dependency.
- **API usage:** Declared Age Range, PermissionKit, StoreKit `ageRatingCode`, `RESCIND_CONSENT`, Play Age Signals, and cross-platform packages. It also flags deprecated and removed API usage.
- **Age-related code:** birthday pickers, pre-filled birthdays, "are you 18" gates, and age or birthdate columns in schemas and migrations.
- **Hints:** app-category hints, plus suggested Must/Should/Nice items.

It only matches patterns. Open every file it cites and confirm the finding before you report it. Then search by hand for what it cannot see:

- server-side age checks;
- where age data is sent to analytics or ad SDKs;
- the App Store Server Notifications handler.

### 5. Plan and implement

Read the platform references first. Then build:

1. **The signal check, on first launch and every launch.** The platforms cache the answer.
   - iOS: `isEligibleForAgeFeatures`, then `requiredRegulatoryFeatures`, then `requestAgeRange(ageGates: 13, 16, 18)`.
   - Android: `getApplicableAgeFeatures`, then `requestAgeSignalsAccess`, then `checkAgeSignals`.
   - Map the result to one of the brackets under 13, 13-15, 16-17, 18+ or unknown, using the **lower bound**.
2. **The fallback when there is no signal.**
   - It covers older OS versions, web, no store account, users who decline where sharing is optional, and errors after retries for users the platform marks as not regulated.
   - Use a neutral birthday gate whose picker starts empty. Never default a birthday.
   - Never offer the fallback to a regulated user (iOS `isEligibleForAgeFeatures == true`, Android `MANDATORY_SHARING`) or when you cannot tell. Android `VERIFICATION_REQUIRED` and errors for these users keep minor restrictions on and retry on the next launch. Ask counsel how long to keep retrying.
3. **Enforcement.**
   - **18+ apps:** block or restrict every bracket below 18. A self-declared birthday can never raise the bracket above a signal.
   - **Teens:** protective defaults.
   - **Under 13:** COPPA.
4. **Significant changes.**
   - Define what counts as significant, with a lawyer.
   - Put each change behind a flag.
   - For minors, ask for parental consent: PermissionKit `AskCenter` with `SignificantAppUpdateTopic` on iOS, and Play Console significant-change declarations read through `significantChangeStatus` on Android.
   - For adults, show the adult acknowledgment where it is required.
   - Treat an `AppStore.ageRatingCode` change as a significant change.
5. **The server side.**
   - **Data:** store only the bracket, its source, the platform, the Google `installId`, the consent state and when it was checked. Never store a birthdate you do not need, or raw payloads.
   - **Enforcement:** enforce on the server too, and accept upward bracket changes only from a platform signal.
   - **Revocation:** handle `RESCIND_CONSENT` and Play's revoked-approvals list.
   - **Audit log:** record events (check, consent, revocation) with no personal data.
   - **Sharing:** never send age data to analytics or ads.
6. **Store listing and privacy.**
   - Update the privacy policy: what age data is collected, from which platform, for what purpose, how long it is kept, and that it is not shared.
   - Update the App Store age rating and privacy label, and Google Play's content rating (IARC) and Data safety form.
   - For Texas, rate each in-app purchase.

Write code that matches the project's existing style, architecture and minimum OS. Gate new APIs with `#available` or SDK checks. Check Apple and Google API names against current docs before you finalize. If the user's toolchain is newer than the references, fetch the docs again.

### 6. Test plan

Use `references/testing.md`: Apple sandbox Age Assurance scenarios and Revoke App Consent, Google `FakeAgeSignalsManager` and license testers, and the 15-case matrix.

### 7. Report

Use this structure:

```markdown
# Age verification compliance report: <app>  (<date>)

> Not legal advice. Laws below were verified on the web on <date>; they are in active litigation and change often.

## Laws that apply
| Law | Status (verified <date>) | Effective | What it requires of you | Source |

## Must fix
1. <problem>. Evidence: `path/file.swift:42`. Law: <law / platform rule>. Fix: <specific change, code location>.

## Should fix
...

## Nice to have
...

## Implementation plan
<ordered steps, files to add or change, code>

## Store listing and privacy updates

## Test plan

## Questions for a lawyer
- ...

## What I could not verify
```

How to rank:

- **Must:** violates a law already in effect for the user's distribution, breaks a platform rule, or lets minors into an 18+ app. Examples: a default birthday, no signal check for Texas users, deprecated APIs that stop returning data, no `RESCIND_CONSENT` handling.
- **Should:** needed before an upcoming effective date, such as California on 2027-01-01, or a significant gap in data minimization.
- **Nice:** hardening, tests, documentation.

Cite `file:line` for every code finding. Cite a URL and date for every legal claim.

## Rules

- **Do not overstate.** Say "likely applies" or "ask counsel" when it is unclear. Never promise compliance.
- **Collect less.** Prefer brackets over birthdates, and do not add ID or selfie checks unless the user asks. The platforms already handle verification.
- **Stay vendor-neutral.** Mention paid age-verification vendors only if the user asks.
- **Stay in scope.** For non-US laws (Brazil, Australia, UK, EU) and state social-media laws, point out that they may apply and that this skill does not cover them in depth.
