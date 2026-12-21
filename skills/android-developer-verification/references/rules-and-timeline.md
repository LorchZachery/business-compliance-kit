# Android developer verification: rules, rollout timeline and sources

Last verified: 2026-12-17. Not legal advice.

Google changes these dates and details often. **Before you advise, search the web** (for example "Android developer verification 2027 rollout", "developer.android.com developer-verification timeline") and tell the user what changed since this date. Prefer Google's own pages: developer.android.com/developer-verification, the Android Developers Blog, and the Android Developer Console and Play Console Help Centers.

`scripts/rules.json` holds the same dates for `scripts/checklist.py`. Update both together; a test checks they match.

Conventions in this file: each fact names its source and the date the source shows (or "undated"). Anything marked **(unverified)** could not be confirmed from a source on 2026-12-17; say so when you repeat it.

## What the rule is

- Apps must be registered by a verified developer before users can install them on **certified Android devices**. The requirement applies "regardless of your app's download source". Source: [guides](https://developer.android.com/developer-verification/guides) (undated, read 2026-12-17).
- It applies to certified devices running **Android 8 (API level 26) or higher**. The check is delivered through Google Play services. Source: [FAQ](https://developer.android.com/developer-verification/guides/faq) (entry updated 2026-11-10).
- Google runs the check through a system service called **Android Developer Verifier**. Google said users would see it in Google system services settings from April 2026 (2026-03-30 blog) and that the service would roll out to most devices from June 2026 (2026-06-18 blog). Sources: [2026-03-30 post](https://developer.android.com/blog/posts/android-developer-verification-rolling-out-to-all-developers-on-play-console-and-android-developer-console), [2026-06-18 post](https://developer.android.com/blog/posts/android-developer-verification-building-a-safer-ecosystem-together).
- Two steps for developers: **verify your identity**, then **register your package names** with the SHA-256 fingerprint of each signing certificate. Source: [guides](https://developer.android.com/developer-verification/guides).
- What users see when an unregistered app is blocked: "a system dialog letting them know the install is blocked". Source: [resources](https://developer.android.com/developer-verification/guides/resources) (undated).

## Timeline

| Date | What happened or happens | Source |
|---|---|---|
| 2025-08 | Program announced. | [2026-11-19 post](https://developer.android.com/blog/posts/android-developer-verification-2027) links the August 2025 announcement |
| 2026-03 | Verification opened to all developers in the Android Developer Console and Play Console. | [2026-03-30 post](https://developer.android.com/blog/posts/android-developer-verification-rolling-out-to-all-developers-on-play-console-and-android-developer-console) |
| 2026-06 | Verification system service rolled out to devices; limited distribution early access. | [guides](https://developer.android.com/developer-verification/guides) timeline figure |
| 2026-07 | Android Developer ID Status API launched globally; Console API and limited distribution early access. | [guides](https://developer.android.com/developer-verification/guides) timeline figure |
| 2026-08 | Developer Console API, limited distribution accounts and the advanced flow launched globally. | [landing page](https://developer.android.com/developer-verification), [2026-11-19 post](https://developer.android.com/blog/posts/android-developer-verification-2027) |
| **2026-09-30** | Protections live in **Brazil, Indonesia, Singapore and Thailand** for installs from the **participating stores** (below), on certified devices running Android 8+. | [landing page](https://developer.android.com/developer-verification), [guides](https://developer.android.com/developer-verification/guides), [2026-11-19 post](https://developer.android.com/blog/posts/android-developer-verification-2027) ("successfully went live on September 30") |
| **2027-01** | **Global rollout begins** with the seven participating stores, then "gradually expand[s] to all countries to cover all installation sources on certified Android devices over several months". | [2026-11-19 post](https://developer.android.com/blog/posts/android-developer-verification-2027) |
| **2027-03** (target 2027-03-01) | Google's guide for app distributors says protections "will be in effect for other stores by March 2027" and its sample developer emails use **March 1, 2027** as the date to finish registration. | [distributor resources](https://developer.android.com/developer-verification/guides/distributor-resources) (undated, read 2026-12-17) |

Per-country dates for 2027 were **not published** as of 2026-12-17. Do not invent them. `checklist.py` reports "rolling out" between January and March 2027 for countries outside the first four.

### Participating stores (2026 phase and start of 2027)

Google Play, Samsung Galaxy Store, HONOR App Market, OPPO App Market (OPlus), Transsion Palm Store, vivo V-Appstore, Xiaomi GetApps. Sources: [guides](https://developer.android.com/developer-verification/guides), [2026-06-18 post](https://developer.android.com/blog/posts/android-developer-verification-building-a-safer-ecosystem-together), [2026-11-19 post](https://developer.android.com/blog/posts/android-developer-verification-2027).

### Scope of the 2026 phase

- Only installs from the participating stores were checked. "If you distribute your app through other stores, or if users sideload your app directly, these new verification requirements won't apply to your app yet." Source: [FAQ](https://developer.android.com/developer-verification/guides/faq) (entry updated 2026-07-15).
- Form factors: apps on Google Play must be registered for all form factors. Outside Play, enforcement "will only apply to mobile and tablet form factors in the selected regions". Source: FAQ (entry updated 2026-07-15). Whether 2027 enforcement outside Play covers TV, Wear OS and Auto is **(unverified)**.
- Unregistered apps can still be installed with ADB or the advanced flow. Source: [2026-06-18 post](https://developer.android.com/blog/posts/android-developer-verification-building-a-safer-ecosystem-together).

## Who must do what

| Developer | Console | Identity | Package names |
|---|---|---|---|
| Only on Google Play | Play Console | Existing Play verification counts for most developers. | Over 99% of Play apps were registered automatically. Check the Android developer verification page in Play Console. |
| On and outside Play | Play Console | Same as above. | Register outside-Play apps and extra signing keys in Play Console. |
| Only outside Play | Android Developer Console (android.google.com/developerconsole) | Full distribution (ID) or limited distribution (no ID). | Register each package name and key yourself. |

Sources: [guides](https://developer.android.com/developer-verification/guides), [Play Console guide](https://developer.android.com/developer-verification/guides/google-play-console), [2026-06-18 post](https://developer.android.com/blog/posts/android-developer-verification-building-a-safer-ecosystem-together).

Accounts and fees at a glance (details in `account-types.md`):

- Android Developer Console **full distribution**: $25, government ID (individuals) or D-U-N-S number and verified website (organizations), unlimited installs. Source: FAQ (entry updated 2026-03-25), [full distribution](https://developer.android.com/developer-verification/guides/full-distribution).
- **Limited distribution**: free, no government ID, up to **50** invited devices (20 at the August 2026 launch, raised to 50 per the 2026-11-19 post). Source: [limited distribution](https://developer.android.com/developer-verification/guides/limited-distribution), FAQ (entry updated 2026-11-30).
- Play developers: no new fee.

## Exceptions and ways around the block

- **ADB:** "you are free to install apps without verification with ADB". The advanced flow's waiting period does not apply to ADB. Source: FAQ (entries updated 2025-09-03 and 2026-03-23).
- **Advanced flow** (power users, launched August 2026): a one-time device setup. Details in `sideloading-and-alt-stores.md`.
- **Enterprise:** "Apps distributed through your organization store, on managed devices, won't need to complete the verification requirements." Google still recommends registering them. Source: FAQ (entry updated 2025-09-03). Google's Android Enterprise help page "Android developer verification for private apps" (support.google.com/work/android/answer/17266330) was **not reachable from this session**; a search snippet of it says private apps distributed only to managed devices or work profiles do not need registration **(unverified)**. A third-party Android Enterprise FAQ (bayton.org) says public apps on managed devices have an extension to September 2027 **(unverified)**.
- **Sanctioned countries:** developers there cannot verify, and "the Android developer verification checks won't run on certified Android devices physically located in comprehensively sanctioned countries". Google gives no country list. Source: FAQ (entry updated 2026-09-30).
- **Uncertified devices** (for example, many custom ROMs without Google certification) are outside the rule, which applies to certified devices. Source: guides. Which specific ROMs are certified is **(unverified)**; check android.com/certified.

## APIs and tools

- **Android Developer ID Status API**: `GET https://androiddeveloperidstatus.googleapis.com/v1/packages/{package}/packageRegistrationStatus:check[?certificateFingerprint={lowercase hex}]` with header `X-Goog-Api-Key`. States: `REGISTERED`, `NOT_REGISTERED`, `REGISTERED_WITH_ANOTHER_CERTIFICATE_FINGERPRINT`. Default quota 1,000 requests per day per project. Source: [check registration status](https://developer.android.com/developer-verification/guides/check-registration-status).
- **Android Developer Console API**: registers package names and keys, including proof of ownership. OAuth 2.0 only, scope `https://www.googleapis.com/auth/androiddeveloperconsole`; service accounts and API keys cannot be used. Source: [Console API guide](https://developer.android.com/developer-verification/guides/developer-console-api).
- **Android Studio** (Panda 4 and later) shows the registration status when you generate a signed App Bundle or APK. Source: FAQ (entry updated 2026-06-18).

## What happens if you do nothing

"If you don't verify your identity and register your apps by September 30, 2026, your apps cannot be installed from participating stores in select regions on certified Android devices." Source: FAQ (entry dated 2025-09-30). The 2026-06-18 post also warned that unregistered Play apps risked removal from Google Play. As coverage expands in 2027, the same applies to all sources in each country it reaches, except for users who enable the advanced flow or use ADB.

## Search queries for re-checking

- "Android developer verification" site:developer.android.com
- "Android developer verification 2027" rollout countries
- "Android Developer Console" limited distribution devices
- "advanced flow" Android unverified apps
- F-Droid "developer verification" (for the open-source community's position)

## Source list (all read 2026-12-17)

- https://developer.android.com/developer-verification
- https://developer.android.com/developer-verification/guides
- https://developer.android.com/developer-verification/guides/faq
- https://developer.android.com/developer-verification/guides/resources
- https://developer.android.com/developer-verification/guides/android-developer-console
- https://developer.android.com/developer-verification/guides/full-distribution
- https://developer.android.com/developer-verification/guides/limited-distribution
- https://developer.android.com/developer-verification/guides/google-play-console
- https://developer.android.com/developer-verification/guides/open-source-app-registration
- https://developer.android.com/developer-verification/guides/check-registration-status
- https://developer.android.com/developer-verification/guides/developer-console-api
- https://developer.android.com/developer-verification/guides/distributor-resources
- https://developer.android.com/developer-verification/guides/pdf-guides/pdc-guide.pdf (Play Console guide, March 2026)
- https://developer.android.com/blog/posts/android-developer-verification-balancing-openness-and-choice-with-safety (2026-03-19)
- https://developer.android.com/blog/posts/android-developer-verification-rolling-out-to-all-developers-on-play-console-and-android-developer-console (2026-03-30, note added 2026-09-29)
- https://developer.android.com/blog/posts/android-developer-verification-building-a-safer-ecosystem-together (2026-06-18)
- https://developer.android.com/blog/posts/android-developer-verification-2027 (2026-11-19)
- https://developer.android.com/studio/publish/app-signing (Play App Signing)

Not reachable from the session that wrote this file (network policy): support.google.com, android-developers.googleblog.com, f-droid.org. Facts that only those pages carry are marked (unverified).
