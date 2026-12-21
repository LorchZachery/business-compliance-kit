# Privacy: code = policy = store labels

Last verified: 2026-12. Re-check anything marked (verify) against the linked page before stating it.

The rule that catches most apps: **the privacy policy, the App Store privacy label, the iOS
privacy manifest (PrivacyInfo.xcprivacy) and the Google Play Data safety form must all describe
the same data, and that data must match what the code and its SDKs actually do.** Reviewers and
regulators compare them. A mismatch can mean rejection, removal, or a deceptive-practices claim.

Work in this order: code -> data inventory -> policy -> Apple label -> PrivacyInfo -> Play form.

## 1. Data inventory (from the code, not the marketing)

Start from `scripts/scan_app.py` output, then read the code to confirm each row. One row per data type:

| Data | Collected where (file:line) | Stored where | Sent to (vendor) | Why | Linked to user? | Used to track? | Optional? |
|---|---|---|---|---|---|---|---|

Where to look beyond the scan:
- Database schema / migrations (Supabase `supabase/migrations`, Prisma, Firestore rules, SQL): every column about a person is collected data.
- Server and edge functions: what they log, store, and forward (LLM prompts, emails, webhooks).
- Auth: phone OTP = phone number; Sign in with Apple/Google = email, name, user ID.
- SDK init code: `identify()`, `setUserId()`, `Purchases.logIn()` link SDK data to the user.
- Logs and error reports: request bodies, emails, IPs in logs are collected data too.
- Session replay (Sentry Replay, PostHog, LogRocket, Hotjar, Clarity): can capture anything on screen.
- Retention: is anything ever deleted? What happens on account deletion (DB rows, storage files, vendor copies)?
- Each SDK vendor publishes its own disclosure guide (search "<vendor> App Store privacy details" and "<vendor> Google Play data safety"). Use it; do not guess.

"Collected" (Apple): data transmitted off the device and kept longer than needed to answer the request in real time. Data processed only on device is not collected. Data you send to your own server and store is collected even if no third party sees it.

## 2. Privacy policy checklist

The policy must cover, in plain language:
- Who you are: the **legal entity name** (e.g. "Example Labs LLC"), address or contact email on your domain.
- Every data type in the inventory, where it comes from, and why.
- Who receives it: name processors (hosting, analytics, crash, payments, AI providers, messaging) or at least their categories.
- How long you keep it (retention), and what deletion does.
- How to delete the account and data (in-app path + web page), and other rights (access, correct, export, opt out).
- Children: minimum age; COPPA statement if under-13 users are possible.
- Effective / last-updated date; how you notify changes.
- US (CCPA/CPRA and ~20 state laws): categories collected in the last 12 months, sources, purposes, "sell" or "share" disclosure, **"Do Not Sell or Share My Personal Information"** link if ad/attribution SDKs or pixels send data for cross-context advertising, sensitive-data uses, how to submit requests, no discrimination. Thresholds differ by state (verify).
- EU/UK (GDPR): controller identity, lawful basis per purpose, international transfers (SCCs / Data Privacy Framework), right to complain to a supervisory authority, EU/UK representative if you have no establishment there (Art. 27).
- Washington My Health My Data Act and similar: a separate **Consumer Health Data Privacy Policy** linked from the homepage if you collect consumer health data (see laws-by-app-category.md).
- AI features: that user content is sent to a model provider, which one, and whether it is used for training.

Risky promises to verify against code (privacy_sync.py flags them): "we never share", "we do not track", "anonymous", "deleted within N days", "end-to-end encrypted", "we do not collect". If the code contradicts the promise, that is a **Must fix**: change the code or the sentence.

## 3. App Store privacy label (App Store Connect > App Privacy)

Apple categories: Contact Info (Name, Email Address, Phone Number, Physical Address, Other User Contact Info), Health & Fitness (Health, Fitness), Financial Info (Payment Info, Credit Info, Other Financial Info), Location (Precise, Coarse), Sensitive Info, Contacts, User Content (Emails or Text Messages, Photos or Videos, Audio Data, Gameplay Content, Customer Support, Other User Content), Browsing History, Search History, Identifiers (User ID, Device ID), Purchases (Purchase History), Usage Data (Product Interaction, Advertising Data, Other Usage Data), Diagnostics (Crash Data, Performance Data, Other Diagnostic Data), Surroundings (Environment Scanning), Body (Hands, Head), Other Data Types.

For each type answer: collected? linked to the user's identity? used to track? purposes (Third-Party Advertising, Developer's Advertising or Marketing, Analytics, Product Personalization, App Functionality, Other Purposes).

- **Tracking** (Apple's meaning): linking data from your app with data from other companies' apps/sites for targeted ads or ad measurement, or sharing it with data brokers. Ad networks and attribution SDKs (AdMob, Meta SDK, AppsFlyer, Adjust, Branch, TikTok, AppLovin...) usually mean "yes".
- **Linked**: yes if tied to an account, user ID, email, or device ID you can tie back to a person. Calling an SDK's identify/setUserId makes its data linked.
- SDK data counts: the label must include what every bundled SDK collects.
- In-app chat content: usually "Emails or Text Messages" or "Other User Content"; pick one and be consistent with the policy.
- Date of birth / age, gender: "Other Data Types" unless it fits Sensitive Info (race, ethnicity, sexual orientation, pregnancy, disability, religious or political beliefs, union membership, genetic or biometric data).
- Xcode can draft this: Product > Archive, then in Organizer Control-click the archive > **Generate Privacy Report** (aggregates app + SDK manifests).

## 4. iOS privacy manifest (PrivacyInfo.xcprivacy)

Keys: `NSPrivacyTracking` (bool), `NSPrivacyTrackingDomains` (array), `NSPrivacyCollectedDataTypes` (array of dicts with `NSPrivacyCollectedDataType`, `...Linked`, `...Tracking`, `...Purposes`), `NSPrivacyAccessedAPITypes` (array of dicts with `NSPrivacyAccessedAPIType` and `NSPrivacyAccessedAPITypeReasons`).

- The app's manifest covers the app's own code. Third-party SDKs must ship their own manifest (and signature for SDKs on Apple's list of commonly used SDKs); old SDK versions often lack one: update them.
- Expo: set `expo.ios.privacyManifests` in app.json; prebuild writes PrivacyInfo.xcprivacy.
- React Native and Flutter: the framework and plugins use required-reason APIs (React Native's template manifest declares FileTimestamp, UserDefaults and SystemBootTime; verify for your version). Check the generated privacy report.

**Required-reason APIs** (since May 1, 2024 App Store Connect rejects uploads that use them without a declared reason). Common approved reasons (full list and exact wording: https://developer.apple.com/documentation/bundleresources/describing-use-of-required-reason-api):

| Category | Example APIs | Common reasons |
|---|---|---|
| NSPrivacyAccessedAPICategoryUserDefaults | UserDefaults, NSUserDefaults, @AppStorage | CA92.1 own app only; 1C8F.1 same App Group |
| NSPrivacyAccessedAPICategoryFileTimestamp | creationDate, modificationDate, contentModificationDateKey, stat/fstat/lstat, getattrlist | C617.1 files in app container; DDA9.1 show timestamps to user; 3B52.1 user-picked files |
| NSPrivacyAccessedAPICategorySystemBootTime | systemUptime, mach_absolute_time | 35F9.1 measure elapsed time; 8FFB.1 absolute event timestamps; 3D61.1 opt-in bug report |
| NSPrivacyAccessedAPICategoryDiskSpace | volumeAvailableCapacity*Key, statfs, statvfs | E174.1 check space before writing; 85F4.1 show to user; 7D9E.1 opt-in bug report |
| NSPrivacyAccessedAPICategoryActiveKeyboards | activeInputModes | 54BD.1 custom UI per keyboard; 3EC4.1 keyboard apps |

Pick the reason that matches what the code does; data from these APIs may not be sent off device except as the reason allows.

**App Tracking Transparency**: if anything tracks, add `NSUserTrackingUsageDescription`, call `ATTrackingManager.requestTrackingAuthorization` before any tracking starts, set `NSPrivacyTracking` true and list tracking domains. Do not gate app features on the answer.

## 5. Google Play Data safety form (Play Console > App content)

Types: Location (Approximate, Precise); Personal info (Name, Email address, User IDs, Address, Phone number, Race and ethnicity, Political or religious beliefs, Sexual orientation, Other info); Financial info (User payment info, Purchase history, Credit score, Other); Health and fitness (Health info, Fitness info); Messages (Emails, SMS or MMS, Other in-app messages); Photos and videos; Audio files (Voice or sound recordings, Music files, Other audio files); Files and docs; Calendar; Contacts; App activity (App interactions, In-app search history, Installed apps, Other user-generated content, Other actions); Web browsing; App info and performance (Crash logs, Diagnostics, Other app performance data); Device or other IDs.

Purposes: App functionality, Analytics, Developer communications, Advertising or marketing, Fraud prevention/security/compliance, Personalization, Account management.

For each type: collected? shared? required or optional? purposes. Rules that trip people up:
- **Shared** means transferred to a third party. Transfers to a *service provider* processing data on your behalf, transfers the user initiates, and legally required transfers are not "sharing". Ad networks are sharing.
- **Ephemeral** processing (in memory only, not stored) can be declared as such.
- SDK collection counts, exactly as on iOS.
- Security section: data encrypted in transit (fix every `http://` endpoint and `usesCleartextTraffic="true"` first) and whether users can request deletion (only "yes" once the in-app path and the web deletion page both work).
- Apps with account creation must provide in-app deletion **and** a web link to request deletion in this form (see store-review-checklist.md).
- Advertising ID: if the app or an SDK reads it, complete the Advertising ID declaration and keep `com.google.android.gms.permission.AD_ID`; if not, remove the permission (add it with `tools:node="remove"` in AndroidManifest.xml when an SDK merges it in).

## 6. Common mismatches found in real launches

- Policy says "we never share" while analytics, crash, AI and payment SDKs receive data.
- Phone number collected by OTP login but missing from the policy and labels.
- Photos uploaded to storage but label says only "App Functionality: none".
- Crash/session SDK added late; labels never updated.
- LLM prompts with user content sent to a model provider and not disclosed.
- Analytics "anonymous" claim while `identify(userId)` is called.
- Deletion page promised but returns 404, or deletes the auth user but not storage files and vendor copies.
- Different answers on iOS and Android for the same app.

Output for the report: the inventory table, a draft Apple label table, a draft Play table, and the list of mismatches with file:line. Mark drafts "verify each row".
