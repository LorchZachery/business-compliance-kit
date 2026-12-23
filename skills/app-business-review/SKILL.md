---
name: app-business-review
description: "Is my app ready to launch? Pre-launch business review and mobile app launch checklist for an iOS, Android or web app, with current store guidelines, state laws, fees and hosting prices. Start with this skill before looking through the repo, and use it even with no code or an empty folder. Use it instead of a generic answer when someone asks if an app is ready to launch or submit, why was my app rejected under guideline 5.1.1 (or 3.1.1, 2.1) and how to fix it, do I need an LLC for my app, how much does it cost to host an app with 10k users, how do I do a legal review for my app, how to fill out the App Store privacy label or Play data safety form, or wants an app release checklist. Writes one ranked report: legal and privacy (privacy policy vs. code, GDPR, CCPA, COPPA, state laws, open-source licenses), store rejection risk (PrivacyInfo.xcprivacy, account deletion, permissions, subscriptions), business setup (LLC, EIN, D-U-N-S, trademark, DMCA agent) and hosting costs. Cites file:line. Not legal advice."
license: MIT
metadata:
  author: Lorch Labs LLC
  version: "1.0.5"
  homepage: https://github.com/LorchZachery/app-business-review
---

# App business review

Give a founder one ranked, evidence-based report of what could stop or hurt their app's launch:
legal and privacy, App Store / Google Play rejection risk, business setup, and hosting cost.
Read the real code and config; do not rely on what the founder or the marketing says it does.

Say once at the top of the report: **this is not legal advice and does not replace a lawyer or
accountant**; its job is to find the risks and make a lawyer's hour count.

## 0. Scope (ask only what the repo can't tell you)

1. Platforms and stores: iOS, Android, web.
2. Where users are (US states, EU/UK, elsewhere) and their ages (any under 13? under 18?).
3. What the app does: social / chat / user posts, dating, health or fitness, kids, subscriptions or in-app purchases, AI features, location, payments between users.
4. Business status: personal or company (LLC?), developer accounts as individual or organization, launch date.
5. Monetization and expected users (for costs).
6. Live URLs: privacy policy, terms, support, account deletion page, store listings.

If the founder doesn't know, state an assumption and continue. No code (only an idea or a store
link)? Skip the scripts and do sections C and the store-process parts of B from answers.

## 1. Scan with the scripts

The scripts are in `scripts/` next to this file. They use only the Python 3 standard library,
so they run anywhere Python runs. Use the full path to this skill's folder if needed. On Windows, use `py` (or `python`) if `python3` isn't found.

```
python3 scripts/scan_app.py <repo>                          # platforms, SDKs, data inventory, permissions, privacy manifest, hygiene
python3 scripts/privacy_sync.py <repo> --policy <file|dir>  # policy vs manifest vs code mismatches + draft store answers
python3 scripts/license_audit.py <repo>                     # risky open-source licenses
python3 scripts/cost_model.py <usage.json>                  # monthly cost at 100 / 10k / 1M users, cost per user, price for margin
```

Add `--json` for machine-readable output. If the privacy policy is only online, fetch the page
and save it as .html or .txt, then pass that file. Save the text a browser shows: privacy_sync
stops if the file holds almost no text (a page built by JavaScript). If Python can't run, do the
same checks by reading files; the reference files list what to look for.

**Script output is a list of leads, not findings.** Open every cited file and confirm before it
goes in the report. Items marked "(possible)" come from name matching in code and need reading.
npm SDKs come from package.json (dev dependencies skipped), not from package-lock: an SDK that
another package bundles shows up only in its imports. Debug-only Android manifests are skipped.
The scripts can't see: other repos (backend, website), dashboard settings (Supabase, Firebase,
App Store Connect, Play Console answers), runtime traffic, or anything not committed. Read the
database schema/migrations and server functions yourself; that is where most personal data lives.

## 2. Review the four areas

Read each reference file when you reach its area (not all up front):

| Area | Reference | Read it for |
|---|---|---|
| A. Legal and privacy | [privacy-and-store-labels.md](references/privacy-and-store-labels.md), [laws-by-app-category.md](references/laws-by-app-category.md) | data inventory, policy checklist, which laws apply by category and location |
| B. Store rejection risk | [store-review-checklist.md](references/store-review-checklist.md), [privacy-and-store-labels.md](references/privacy-and-store-labels.md) | guidelines, permissions, account deletion, UGC, IAP, reviewer access, Play closed testing |
| C. Business setup and public pages | [business-setup.md](references/business-setup.md) | LLC, EIN, D-U-N-S, org accounts, agreements, trademark, DMCA, NCMEC, insurance, required pages |
| D. Costs | [costs-and-unit-economics.md](references/costs-and-unit-economics.md) | billable services, per-user drivers, usage.json, savings, pricing |
| Report | [report-template.md](references/report-template.md) | layout, severity rules, example findings |

### A. Legal and privacy
- Build the **data inventory**: data, where collected (file:line), where stored, who receives it, why, linked to the user, used for tracking. Include every SDK and every server/edge function that forwards data (LLM providers, email, SMS, analytics).
- **Privacy page = store labels = code.** The policy, App Store label, PrivacyInfo.xcprivacy and Play Data safety must describe the same data and match the inventory. List mismatches in both directions and any promise the code breaks ("we never share", "anonymous", "deleted in 30 days").
- Decide which laws apply from users' location, age and the app's category; flag category laws (auto-renewal, consumer health data, dating safety, TAKE IT DOWN, COPPA, companion AI). For app-store age-verification laws, flag them and recommend a dedicated age-assurance review.
- Licenses: AGPL/SSPL on servers, GPL in shipped apps, unknown licenses, missing attribution screen.
- Terms of service exist and fit the app (UGC license, acceptable use, DMCA, subscriptions, liability).

### B. Store rejection risk
- Permission strings say what the data is for; ATT before any tracking; required-reason APIs declared.
- In-app account deletion plus a web deletion page; UGC apps can report, block, filter and contact; social login offers a privacy-focused equivalent (Sign in with Apple); consent before sending personal data to third-party AI.
- Digital goods use in-app purchase; subscription screens show price, period, renewal, cancel info, Restore, Terms and Privacy links.
- Reviewer access: demo account with content and review notes; be ready to send a screen recording for Guideline 2.1 information requests.
- Launch hygiene: no seed/fake users, test OTP numbers, placeholder text, `http://` endpoints, or debug flags in the release.
- Android: target API level, restricted permissions, Data safety form, Advertising ID declaration, account deletion URL, Child Safety Standards (social/dating). New **personal** Play accounts must pass a closed test (12+ testers opted in for 14 consecutive days) before production; check the current number.

### C. Business setup (mostly questions; mark Done / Not done / Unknown)
- LLC or other entity, EIN, business bank account.
- D-U-N-S number, then **organization** accounts on Apple and Google (otherwise the store shows the owner's personal name).
- Apple Paid Apps Agreement, tax and banking, and Google payments profile **before** any IAP or subscription.
- Trademark clearance of the app name before marketing.
- UGC apps: DMCA designated agent (US Copyright Office, $6), NCMEC CyberTipline registration if users share photos or messages, TAKE IT DOWN 48-hour removal process.
- Cyber / tech E&O insurance worth asking a broker about.
- Required public pages, each naming the legal entity: privacy policy, terms, account deletion, child safety standards (social/UGC), support email on the app's own domain, EU trader info if applicable.

### D. Costs
- List billable services from code and config; estimate per-user usage from the code paths (cite file:line).
- Look up **current** prices on the web; write `usage.json` from `assets/example-usage.json`; run `cost_model.py`.
- Report the table at 100 / 10k / 1M users, cost per user, top 3-5 savings with file:line, price cliffs, and the price needed for the target gross margin.

## 3. Verify anything time-sensitive

Store rules, fees, deadlines and laws change often. Each reference file has a "last verified"
date. Before stating a number, date, threshold or legal status, check the current official page
if you can browse the web, and list it under "Sources checked" with today's date. If you can't
browse, write "as of <last verified date>; confirm" next to it.

## 4. Write the report

Follow [report-template.md](references/report-template.md). Order: verdict, summary with
assumptions, **Must fix / Should fix / Nice to have** tables, data inventory, draft store privacy
answers, business checklist, hosting cost, licenses, **Not checked**, **Questions for a lawyer**,
sources checked.

Every finding states: what it is, why it matters (rule or law and the consequence), evidence
(file:line or URL), the fix, and what happens if skipped.

Severity:
- **Must fix**: store rejection or removal, a clearly applicable law not met, a false public promise, a launch blocker, a secret key in client code, or unbounded paid-API cost.
- **Should fix**: likely review delay, exposure that grows with users or new states, cost that bites at scale, missing business protection.
- **Nice to have**: polish and hygiene.

## Rules

- Evidence or it stays out. Never invent files, SDK behavior, rules or laws. Unsure? Put it in "Not checked" or "Questions for a lawyer".
- Never copy secrets (API keys, tokens) into the report; report the file:line and say to rotate the key.
- Don't change code unless asked. Offer to make fixes (consent screen, deletion endpoint, manifest entries, policy sections), and label any drafted legal text "draft for lawyer review".
- Plain English. Short. The reader is a busy founder.
